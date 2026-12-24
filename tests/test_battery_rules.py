"""Independent battery decisions and Fronius feedback on simulated HA entities."""

from copy import deepcopy
from unittest import TestCase

import homeassistant  # noqa: F401 - install the Core version's validation backend first
import voluptuous as vol
from homeassistant.core import callback
from homeassistant.helpers import entity_registry
from homeassistant.util import dt as dt_util

from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.outputs import controlled_outputs
from custom_components.open_hems.settings import _snapshot, _validated
from custom_components.open_hems.workspace import (
    split_battery_rules,
    validate_workspace,
)
from tests.test_open_hems import HomeAssistantTestCase

HARDWARE = {"mode_entity": "select.mode", "grid_charge_switch": "switch.grid"}
CORE = {"battery_soc_entity": "sensor.soc", "pv_power_entity": ["sensor.pv"]}
MODES = ["hold", "automatic", "charge_only", "discharge_only", "custom_limits"]


def rule(key, action, priority, **values):
    return {
        "id": key,
        "name": key,
        "priority": priority,
        "enabled": True,
        "action": action,
        **values,
    }


def tariff(value):
    return {"source": "tariff_level", "op": "eq", "value": value}


def scenario():
    return {
        "battery_cycle": HARDWARE,
        "battery_rules": [
            rule("Reserve", "reserve", 5, lower_soc=30),
            rule(
                "Prognose",
                "mode",
                8,
                target="automatic",
                conditions=[
                    tariff("low"),
                    {
                        "source": "entity",
                        "op": "gt",
                        "value": 15,
                        "entity": "sensor.tomorrow",
                    },
                ],
            ),
            rule("NT", "mode", 6, target="charge_only", conditions=[tariff("low")]),
            rule("HT", "mode", 6, target="automatic", conditions=[tariff("high")]),
            rule("Ziel", "charge_limit", 4, upper_soc=50),
            rule("Prioritaet", "pv_priority", 3),
        ],
    }


class RuleMigrationTest(TestCase):
    def test_v6_splits_both_tariffs_gates_and_load_references_once(self):
        old = {
            "battery_cycle": {
                **HARDWARE,
                "enabled": True,
                "lower_soc": 30,
                "upper_soc": 50,
                "rule_priority": 3.5,
                "min_surplus_w": 250,
                "stability_seconds": 60,
                "tariff_modes": {"high": "automatic", "low": "charge_only"},
                "dispatch": {
                    "loads": [{"load": "heat", "priority": 6}],
                    "strategy": "optimized",
                    "capacity_kwh": 15.8,
                    "charge_w": 4200,
                    "reserve_pct": 20,
                },
            },
            "battery_rules": [rule("battery_reserve", "mode", 9, target="automatic")],
            "loads": [{"id": "heat", "mode": "pv", "name": "Heat", "min_power_w": 500}],
        }
        original = deepcopy(old)
        saved = validate_workspace(old, {})
        self.assertEqual(old, original)
        self.assertEqual(split_battery_rules(saved), saved)
        self.assertEqual(validate_workspace(saved, {}), saved)
        self.assertEqual(
            saved["battery_cycle"], {**HARDWARE, "capacity_kwh": 15.8, "charge_w": 4200}
        )
        reserve, ht, nt, target, gate, priority, dispatch, extra = saved[
            "battery_rules"
        ]
        self.assertEqual(reserve["lower_soc"], 30)
        self.assertEqual(target["upper_soc"], 50)
        self.assertEqual(
            (ht["conditions"], nt["conditions"]), ([tariff("high")], [tariff("low")])
        )
        self.assertEqual((gate["min_surplus_w"], gate["stability_seconds"]), (250, 60))
        self.assertEqual(priority["strategy"], "optimized")
        self.assertEqual(dispatch["loads"], [{"load": "heat", "priority": 6}])
        self.assertNotEqual(reserve["id"], extra["id"])
        self.assertEqual(
            {item["priority"] for item in saved["battery_rules"][:-1]}, {3.5}
        )
        old["battery_cycle"]["enabled"] = False
        self.assertFalse(
            any(r["enabled"] for r in split_battery_rules(old)["battery_rules"][:-1])
        )

    def test_portable_backup_remaps_conditions_and_disables_missing_reserve(self):
        config = {
            "data": CORE,
            "options": {"workspace": validate_workspace(scenario(), {}, core=CORE)},
        }
        backup = portable_configuration(config)
        settings = portable_settings(backup)
        assignments = {
            f["slot"]: f["domain"] + ".test" + str(i)
            for i, f in enumerate(f for s in settings for f in s["fields"])
        }
        saved, _ = resolve_portable(backup, assignments, [], set())
        rules = saved["options"]["workspace"]["battery_rules"]
        self.assertTrue(rules[1]["conditions"][1]["entity"].startswith("sensor.test"))
        ignored = [s["id"] for s in settings if s["kind"] == "battery_soc_entity"]
        self.assertTrue(ignored)
        saved, _ = resolve_portable(backup, assignments, ignored, set())
        self.assertFalse(
            any(
                row["enabled"] for row in saved["options"]["workspace"]["battery_rules"]
            )
        )

    def test_constant_conflicting_limits_are_rejected_before_saving(self):
        cfg = scenario()
        cfg["battery_rules"][0]["lower_soc"] = 50
        with self.assertRaisesRegex(vol.Invalid, "untere Ladezustandsgrenze"):
            validate_workspace(cfg, {}, core=CORE)

    def test_strict_actions_and_inputs(self):
        for bad in (
            rule("X", "release", 5),
            rule("X", "reserve", 5, lower_soc=-1),
            rule("X", "mode", 5, target="automatic", lower_soc=30),
            rule("X", "discharge_power", 5, watts=float("nan")),
            rule("X", "charge_power", 5, watts=0),
            rule("X", "dispatch", 5, loads=[{"load": "missing"}]),
            rule("X", "pv_priority", 5, strategy="optimized"),
        ):
            with self.subTest(bad=bad), self.assertRaises(vol.Invalid):
                validate_workspace(
                    {"battery_cycle": HARDWARE, "battery_rules": [bad]}, {}, core=CORE
                )
        with self.assertRaises(vol.Invalid):
            validate_workspace(scenario(), {}, core={})


class IndependentBatteryTest(HomeAssistantTestCase):
    async def controller(self, workspace):
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = workspace
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        return self.hass.data[DOMAIN][entry.entry_id].load

    async def test_reserve_priority_forecast_and_gates(self):
        load = await self.controller(scenario())
        publish = self.hass.states.async_set
        cycle = load.battery_cycle

        def plan(soc, forecast, level):
            publish("sensor.soc", soc, {"unit_of_measurement": "%"})
            publish("sensor.tomorrow", forecast, {"unit_of_measurement": "kWh"})
            load.workspace["current_tariff_level"] = level
            return cycle.evaluate(
                load.workspace,
                load._entry.data,
                dt_util.utcnow(),
                price=None,
                window=False,
                block_priority=-10002,
                grid_block=None,
            )

        nt = plan(42, 18, "low")
        self.assertEqual(nt.mode, "automatic")
        self.assertEqual(nt.overridden, {"NT": "Prognose"})
        self.assertEqual(
            set(nt.selected), {"reserve", "mode", "charge_limit", "pv_priority"}
        )
        self.assertIsNone(cycle.state.phase)
        self.assertIsNone(cycle._task)
        self.assertEqual(plan(42, "unavailable", "low").mode, "charge_only")
        self.assertEqual(plan(42, 0, "high").mode, "automatic")
        self.assertEqual(plan(42, 18, None).mode, "charge_only")
        self.assertEqual(plan(30, 18, "low").mode, "charge_only")
        self.assertEqual(plan(29, 18, "low").constrained_by, "Reserve")
        self.assertEqual(plan("unavailable", 18, "low").mode, "hold")
        load.workspace["battery_rules"][2]["priority"] = 9
        self.assertEqual(plan(42, 18, "low").overridden, {"Prognose": "NT"})
        load.workspace["battery_rules"].append(
            rule("Winter", "reserve", 20, lower_soc=45, conditions=[])
        )
        winter = plan(42, 18, "high")
        self.assertEqual(winter.mode, "charge_only")
        self.assertEqual(winter.overridden, {"Reserve": "Winter"})
        load.workspace["battery_rules"][-1]["lower_soc"] = 50
        self.assertEqual(plan(42, 18, "high").status, "battery_limits_conflict")

    async def test_two_ceiling_feedback_and_grid_interlock(self):
        registry = entity_registry.async_get(self.hass)

        def entity(domain, suffix):
            return registry.async_get_or_create(
                domain, "fronius_modbus", "demo_battery_" + suffix
            ).entity_id

        mode = entity("select", "battery_mode")
        charge = entity("number", "charge_limit_watts")
        discharge = entity("number", "discharge_limit_watts")
        feedback = entity("binary_sensor", "battery_control_active")
        publish = self.hass.states.async_set
        calls = []
        values = {charge: 0, discharge: 0}

        def report():
            publish(
                mode,
                "custom_limits" if any(values.values()) else "hold",
                {"options": MODES},
            )
            publish(
                feedback,
                "on",
                {
                    "storage_control_mode": 3,
                    "charge_limit_percent": values[charge] / 100,
                    "discharge_limit_percent": values[discharge] / 100,
                },
            )
            for key, value in values.items():
                publish(
                    key,
                    value,
                    {
                        "unit_of_measurement": "W",
                        "device_step": 2.0,
                        "max": 10000,
                        "limit_active": True,
                    },
                )

        @callback
        def write(call):
            data = call.data
            key = data["entity_id"]
            if key == mode:
                self.assertEqual(data["option"], "hold")
                calls.append("hold")
                values.update({charge: 0, discharge: 0})
            elif key == "switch.grid":
                calls.append("off")
                publish(key, "off")
            else:
                calls.append((key, data["value"]))
                values[key] = int(data["value"] // 2) * 2
            report()

        for domain, service in (
            ("select", "select_option"),
            ("switch", "turn_off"),
            ("number", "set_value"),
        ):
            self.hass.services.async_register(domain, service, write)
        report()
        publish("switch.grid", "on")
        publish("sensor.soc", 42, {"unit_of_measurement": "%"})
        load = await self.controller(
            {
                "battery_cycle": {**HARDWARE, "mode_entity": mode},
                "battery_rules": [
                    rule("Reserve", "reserve", 3, lower_soc=30),
                    rule("MaxIn", "charge_power", 1, watts=1201),
                    rule("MaxOut", "discharge_power", 1, watts=501),
                ],
            }
        )
        cycle = load.battery_cycle
        self.assertEqual(
            controlled_outputs(self.hass, load._entry.options),
            {mode, "switch.grid", charge, discharge},
        )

        async def tick():
            cycle.update(dt_util.utcnow(), block_priority=-10002, grid_block=None)
            if cycle._task:
                await cycle._task

        for _ in range(4):
            await tick()
        self.assertEqual(calls, ["off", (charge, 1201), (discharge, 501)])
        self.assertEqual(cycle.confirmed_limits, {"charge": 1200, "discharge": 500})
        publish("sensor.soc", 30, {"unit_of_measurement": "%"})
        await tick()
        self.assertEqual(calls[-1], "hold")
        await tick()
        self.assertEqual(calls[-1], (charge, 1201))
        self.assertEqual(values[discharge], 0)
        await tick()
        self.assertEqual(cycle.confirmed_limits, {"charge": 1200})
        # A single limit in Automatic must preserve the chosen value when
        # opening the other direction. No forced charging setpoint is issued.
        load.workspace["battery_rules"][2]["enabled"] = False
        publish("sensor.soc", 42, {"unit_of_measurement": "%"})
        await tick()
        self.assertEqual(calls[-1], (discharge, 10000))
        self.assertEqual(values[charge], 1200)
        await tick()
        self.assertEqual(cycle.status, "battery_profile_active")
        self.assertEqual(cycle.confirmed_limits, {"charge": 1200})
        load.workspace["battery_rules"][1]["watts"] = 600
        await tick()
        self.assertEqual(calls[-1], "hold")
        await tick()
        self.assertEqual(calls[-1], (charge, 600))
        self.assertEqual(values[discharge], 0)
        publish(feedback, "unavailable")
        await tick()
        self.assertEqual(calls[-1], "hold")
        self.assertEqual(cycle.status, "battery_profile_unavailable")
