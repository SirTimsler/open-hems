"""Exercise inverter limits with real Home Assistant states and simulated loads."""

from datetime import timedelta
from unittest.mock import patch

from homeassistant.util import dt as dt_util

from custom_components.open_hems.island_limits import measure_reserve
from custom_components.open_hems.load_management import PHASES, WALLBOX_RULE_TARGET
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.settings import _snapshot, _validated
from tests.test_open_hems import HomeAssistantTestCase


def meters(name):
    return {p: f"sensor.{name}_{p}" for p in PHASES}


class InverterTest(HomeAssistantTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        loads = []
        for mode in ("switch", "symmetric", "asymmetric"):
            phases = [
                {"phase": p, "maximum": 16, "current": f"sensor.{mode}_{p}"}
                for p in PHASES
            ]
            load = {
                "id": mode,
                "name": mode,
                "mode": mode,
                "enabled": True,
                "switch": "switch." + mode,
                "request": "binary_sensor." + mode,
                "phases": phases,
            }
            if mode == "switch":
                load["phases"] = [{"phase": "l2", "maximum": 13}]
            if mode == "symmetric":
                load.update(common_output="number.common", minimum=6)
            if mode == "asymmetric":
                load["phase_confirmed"] = True
                for row in phases:
                    row["output"] = "number." + row["phase"]
            loads.append(load)
        draft["options"].update(
            grid_limits={**meters("grid"), "import_positive": True, "fuse_a": 35},
            wallbox={
                "enable_switch": "switch.ev",
                "request": "binary_sensor.ev",
                "current_number": "number.ev",
                "maximum_a": 16,
                **{"ev_" + p: "sensor.ev_" + p for p in PHASES},
            },
            workspace={
                "loads": loads,
                "imbalance_va": 4000,
                "voltage": meters("grid_u"),
                "island": {
                    "mode": "active",
                    "frequency": "sensor.hz",
                    "house_power": "sensor.house",
                    "limit_a": 16,
                    "limit_w": 8000,
                    "voltage": meters("u"),
                    "currents": meters("i"),
                    "available_power": ["sensor.pv1", "sensor.pv2", "sensor.bms"],
                    "source_percent": 90,
                },
            },
        )
        core, options = _validated(entry, draft, ["asymmetric"], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        self.coordinator = self.hass.data["open_hems"][entry.entry_id]
        control = self.control = self.coordinator.load
        self.now = dt_util.utcnow() + timedelta(seconds=60)
        for offset in (-30, -25, -20, -10, 0):
            self.reading("hz", 51, "Hz", offset)
            control.supply.update(self.now + timedelta(seconds=offset))
        self.assertTrue(control.supply.island)
        self.reading("house", 1100, "W")
        self.reading("bms", 8, "kW")
        self.reading("pv1", 1000, "W")
        self.reading("pv2", 0, "W")
        for phase in PHASES:
            self.reading("u_" + phase, 230, "V")
            self.reading("i_" + phase, 2, "A")
            for name in ("ev", "symmetric", "asymmetric"):
                self.reading(name + "_" + phase, 0, "A")
        for name in ("common", "ev", *PHASES):
            self.hass.states.async_set(
                "number." + name,
                16,
                {
                    "unit_of_measurement": "A",
                    "min": 0,
                    "max": 16,
                    "step": 1,
                },
            )
        for key, row in control.backup.loads.items():
            self.hass.states.async_set(row["switch"], "off")
            self.hass.states.async_set(row["request"], "on")
            control.backup.confirmed.add(key)
            control.notifications.check(key, row["name"], row["request"], self.now)
            request = control.notifications.requests[key]
            self.assertTrue(
                control.notifications.respond(request.nonce, True, self.now)
            )

    def reading(self, name, value, unit, seconds=0, **attrs):
        self.hass.states.async_set(
            "sensor." + name,
            value,
            {"unit_of_measurement": unit, **attrs},
            timestamp=(self.now + timedelta(seconds=seconds)).timestamp(),
        )

    def plan(self, key):
        return self.control.backup.plan(self.control.backup.loads[key], self.now)

    def reserve(self):
        return measure_reserve(self.control.supply, self.now).summary()

    async def test_published_reserve_matches_limits_and_expires(self):
        self.reading("i_l1", 17, "A")
        with patch.object(dt_util, "utcnow", return_value=self.now):
            await self.coordinator.async_refresh()
        data = self.coordinator.data
        self.assertEqual(data["island_remaining_l1"], -1)
        self.assertEqual(data["island_remaining_w"], 6900)
        self.assertEqual(data["island_symmetric_a"], 0)
        with patch.object(
            dt_util, "utcnow", return_value=self.now + timedelta(seconds=90)
        ):
            await self.coordinator.async_refresh()
        for key in ("island_remaining_l1", "island_remaining_w", "island_symmetric_a"):
            self.assertIsNone(self.coordinator.data[key])

    async def test_independent_limits_and_unbalanced_load(self):
        self.assertEqual(self.reserve()["symmetric_a"], 10)
        self.reading("i_l1", -14000, "mA")
        self.reading("house", 4000, "W")
        result = overview_snapshot(self.coordinator, self.now)["supply"][
            "inverter_reserve"
        ]
        self.assertEqual(result["phase_a"], {"l1": 2, "l2": 14, "l3": 14})
        self.assertEqual(result["symmetric_a"], 2)
        self.assertEqual(result["remaining_w"], 4000)
        self.assertEqual(self.plan("switch").action, "on")
        self.assertEqual(self.plan("symmetric").action, "off")
        self.reading("i_l2", 4, "A")
        self.assertEqual(self.plan("switch").reason, "phase_limit")
        self.reading("i_l2", 2, "A")
        self.reading("house", 5011, "W")
        self.assertEqual(self.plan("switch").reason, "island_power_limit")
        self.reading("house", 5010, "W")
        self.assertEqual(self.plan("switch").action, "on")
        self.reading("i_l1", 17, "A")
        self.assertEqual(self.reserve()["phase_a"]["l1"], -1)
        self.assertEqual(self.plan("switch").reason, "phase_limit")

    async def test_available_power_and_running_load(self):
        for key in ("symmetric", WALLBOX_RULE_TARGET):
            self.assertEqual(self.plan(key).targets, dict.fromkeys(PHASES, 10))
        self.reading("bms", 5000, "W")
        self.assertEqual(self.reserve()["limit_w"], 5400)
        self.assertEqual(self.plan("symmetric").writes, {"number.common": 6})
        self.assertEqual(self.plan(WALLBOX_RULE_TARGET).writes, {"number.ev": 6})
        self.reading("bms", 4, "kW")
        self.assertEqual(self.plan(WALLBOX_RULE_TARGET).action, "off")
        self.assertFalse(self.plan("symmetric").writes)
        self.hass.states.async_set("switch.ev", "on")
        for p in PHASES:
            self.reading("ev_" + p, 6, "A")
            self.reading("i_" + p, 8, "A")
        self.reading("house", 5240, "W")
        self.reading("bms", 6, "kW")
        # 1060 W still free, so a running 6 A charger may draw 7 A.
        self.assertEqual(self.plan(WALLBOX_RULE_TARGET).writes, {"number.ev": 7})
        self.reading("bms", 0, "W")
        self.assertEqual(self.reserve()["remaining_w"], -4340)
        self.assertEqual(self.plan(WALLBOX_RULE_TARGET).action, "off")

    async def test_asymmetric_reallocation_and_no_early_credit(self):
        self.reading("i_l1", 15, "A")
        self.reading("house", 4550, "W")
        self.assertEqual(self.plan("asymmetric").targets, {"l1": 1, "l2": 7, "l3": 7})
        reserve = measure_reserve(self.control.supply, self.now)
        limits = {"l1": 1, "l2": 16, "l3": 16}
        # Reducing L1 from 8 A to 1 A has not released power yet.
        capped = reserve.cap(limits, {"l1": 8, "l2": 0, "l3": 0})
        self.assertEqual(capped, {"l1": 1, "l2": 7.5, "l3": 7.5})

    async def test_no_stale_or_partial_fallback_and_recheck_before_write(self):
        self.assertEqual(self.plan("switch").action, "on")
        self.reading("pv1", "unavailable", "W")
        self.assertIsNone(self.reserve()["remaining_w"])
        with patch.object(dt_util, "utcnow", return_value=self.now):
            self.assertFalse(
                await self.control._command(
                    "switch.switch", "turn_on", backup_key="switch"
                )
            )
        self.assertNotIn("switch.switch", self.control.commands)
        self.reading("pv1", 0, "W")
        self.reading("bms", 0, "W")
        self.assertEqual(self.reserve()["limit_w"], 0)
        self.reading(
            "bms",
            8,
            "kW",
            open_hems_oldest_source=(self.now - timedelta(seconds=6)).isoformat(),
        )
        self.assertEqual(self.plan("switch").reason, "measurement_skew")
        self.reading("bms", 8, "kW")
        self.reading("u_l2", "unavailable", "V")
        self.assertIsNone(self.reserve()["symmetric_a"])
        self.assertEqual(self.plan("switch").action, "off")
        self.reading("u_l2", 230, "V")
        self.reading("i_l3", 0, "A", -16)
        self.assertEqual(self.plan("switch").action, "off")

    async def test_command_path_limits_then_stops_on_lost_source(self):
        control = self.control
        for key, row in control.backup.loads.items():
            if key != WALLBOX_RULE_TARGET:
                self.hass.states.async_set(row["request"], "off")
        calls = []

        async def command(call):
            entity = call.data["entity_id"]
            if isinstance(entity, list):
                entity = entity[0]
            value = call.data.get("value", call.service.removeprefix("turn_"))
            calls.append((entity, value))
            state = self.hass.states.get(entity)
            self.hass.states.async_set(
                entity, value, dict(state.attributes), timestamp=self.now.timestamp()
            )

        for domain, service in (
            ("number", "set_value"),
            ("switch", "turn_on"),
            ("switch", "turn_off"),
        ):
            self.hass.services.async_register(domain, service, command)
        with patch.object(dt_util, "utcnow", return_value=self.now):
            await control.backup.update(self.now)
            self.assertEqual(calls, [("number.ev", 10)])
            await control.backup.update(self.now)
            self.assertEqual(calls[-1], ("switch.ev", "on"))
            self.reading("bms", "unavailable", "W")
            await control.backup.update(self.now)
            self.assertEqual(calls[-1], ("switch.ev", "off"))
            self.assertEqual(control.wallbox_plan.reason, "island_source_missing")
