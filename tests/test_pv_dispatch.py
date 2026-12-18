"""PV allocation tests. All input powers are synthetic."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase

import voluptuous as vol

from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.battery_cycle import CycleState
from custom_components.open_hems.outputs import controlled_outputs
from custom_components.open_hems.pv_dispatch import PVDispatch
from custom_components.open_hems.pv_planning import (
    Allocation,
    ChargePlan,
    allocate,
    charge_plan,
    whole_steps,
)
from custom_components.open_hems.workspace import (
    validate_battery_sources,
    validate_workspace,
)

NOW = datetime(2026, 4, 1, 11, tzinfo=UTC)
GRID = {"grid_limits": {"l1": "sensor.mains", "import_positive": True}}
HEAT = {
    "id": "heat",
    "name": "Heizung",
    "mode": "pv",
    "control": "feed_in",
    "min_power_w": 750,
    "max_power_w": 5250,
    "step_w": 750,
    "enabled": True,
    "output": "number.feed_in",
    "power": "sensor.heater",
    "phases": [{"phase": "l1", "maximum": 23}],
}
EV = {
    "id": "car",
    "name": "Auto",
    "mode": "pv",
    "control": "amps",
    "min_power_w": 1380,
    "max_power_w": 3680,
    "step_w": 230,
    "enabled": True,
    "output": "number.amps",
    "power": "sensor.car",
    "phases": [{"phase": "l1", "maximum": 16}],
}
CYCLE = {
    "enabled": True,
    "pv_release": "none",
    "mode_entity": "select.mode",
    "grid_charge_switch": "switch.grid",
    "upper_soc": 80,
    "lower_soc": 78,
    "after_upper_soc_mode": "automatic",
    "dispatch": {
        "strategy": "fast",
        "capacity_kwh": 15.79,
        "charge_w": 5000,
        "efficiency": 95,
        "reserve_pct": 0,
        "margin_w": 50,
        "loads": [{"load": "heat"}, {"load": "car"}],
    },
}


class DispatchTest(TestCase):
    def choose(
        self,
        watts,
        *,
        charging=False,
        priority=0,
        running=None,
        measured=0,
        export=0,
        plan=None,
        locked=False,
    ) -> Allocation | None:
        return allocate(
            [HEAT, EV],
            {"heat": 0, "car": priority},
            plan or ChargePlan(5000),
            free_w=watts,
            export_w=export,
            charging=charging,
            margin_w=50,
            running=running,
            measured_w=measured,
            locked=locked,
        )

    def test_charge_at_full_pv_until_1400_instead_of_stranding_500_w(self):
        plan = charge_plan(
            CYCLE,
            NOW,
            NOW + timedelta(hours=4),
            [(4, 2400)],
            soc=44,
            baseline_w=400,
            smallest_w=750,
        )
        self.assertAlmostEqual(plan.required_wh, 5983.58, places=2)
        self.assertEqual(plan.available_wh, 8000)
        self.assertEqual(plan.earliest.strftime("%H:%M"), "13:59")
        self.assertIsNone(self.choose(2000, charging=True, plan=plan))
        self.assertIsNone(self.choose(500))
        self.assertIsNone(self.choose(799))
        self.assertEqual(self.choose(800).watts, 750)
        self.assertEqual(self.choose(2000).watts, 1840)
        self.assertEqual(whole_steps(HEAT, 1950), 1500)

    def test_best_fit_priority_and_running_load(self):
        self.assertEqual(self.choose(1600).load["id"], "heat")
        self.assertEqual(self.choose(1600, priority=10).signal, 6)
        self.assertEqual(self.choose(1300, priority=10).load["id"], "heat")
        self.assertEqual(
            self.choose(1600, priority=10, running="heat", locked=True).load["id"],
            "heat",
        )
        self.assertEqual(self.choose(1600, running="heat", measured=750).signal, -850)
        self.assertEqual(self.choose(6000, charging=True, export=1000).watts, 750)
        self.assertEqual(self.choose(6000, charging=True, export=1000).signal, -1000)

    def test_optimized_only_spends_the_weak_tail_if_goal_is_reachable(self):
        cycle = deepcopy(CYCLE)
        cycle["dispatch"]["strategy"] = "optimized"

        def forecast(hours, tail):
            return charge_plan(
                cycle,
                NOW,
                NOW + timedelta(hours=5),
                [(hours, 2400), (1, tail + 400)],
                soc=44,
                baseline_w=400,
                smallest_w=750,
            )

        self.assertEqual(forecast(3, 2000).transferable_wh, 0)
        self.assertIsNone(forecast(2.5, 500).earliest)
        self.assertEqual(forecast(2.5, 500).transferable_wh, 0)
        plan = forecast(3, 500)
        self.assertEqual(plan.transferable_wh, 500)
        self.assertEqual(self.choose(2000, charging=True, plan=plan).watts, 1840)
        cycle["dispatch"]["reserve_pct"] = 20
        self.assertEqual(forecast(3, 500).transferable_wh, 0)
        cycle["dispatch"]["charge_w"] = 500
        self.assertIsNone(forecast(3, 500).earliest)

    def test_no_or_expired_forecast_cannot_preempt_battery(self):
        for end, intervals in (
            (NOW, [(1, 6000)]),
            (NOW + timedelta(hours=2), []),
            (None, [(2, 4000)]),
        ):
            plan = charge_plan(
                CYCLE, NOW, end, intervals, soc=50, baseline_w=300, smallest_w=750
            )
            self.assertIsNone(plan.available_wh)
            self.assertIsNone(self.choose(3000, charging=True, plan=plan))

    def test_contactless_profile_round_trip_and_ownership(self):
        profile = {"id": "car", "name": "Auto", "mode": "pv", "min_power_w": 1380}
        raw = validate_workspace({"loads": [profile]}, {})
        self.assertEqual(raw["loads"][0]["phases"], [])
        self.assertEqual(raw, validate_workspace(raw, {}))
        raw = validate_workspace(
            {"loads": [HEAT, profile], "battery_cycle": CYCLE}, GRID
        )
        self.assertEqual(raw, validate_workspace(raw, GRID))
        self.assertEqual(
            controlled_outputs(None, {**GRID, "workspace": raw}),
            {"number.feed_in", "select.mode", "switch.grid"},
        )
        raw["battery_cycle"]["enabled"] = False
        self.assertFalse(controlled_outputs(None, {**GRID, "workspace": raw}))

    def test_bad_settings_rejected_at_save(self):
        for change in [
            {"min_power_w": 0},
            {"step_w": 0},
            {"max_power_w": 500},
            {"control": "switch"},
            {"power": "sensor.car"},
            {"output": "number.amps"},
            {"output": "switch.x"},
            {"phases": []},
            {"phases": [{"phase": "l2", "maximum": 10}]},
            {"control": "profile"},
        ]:
            with self.subTest(change=change), self.assertRaises(vol.Invalid):
                validate_workspace(
                    {"loads": [{**HEAT, **change}, EV], "battery_cycle": CYCLE}, GRID
                )
        for ids in ([], ["car", "missing"], ["heat", "heat"]):
            cycle = deepcopy(CYCLE)
            cycle["dispatch"]["loads"] = [{"load": key} for key in ids]
            with self.assertRaises(vol.Invalid):
                validate_workspace({"loads": [HEAT, EV], "battery_cycle": cycle}, GRID)
        with self.assertRaises(vol.Invalid):
            validate_workspace(
                {"loads": [{"id": "old", "name": "Old", "mode": "switch"}]}, GRID
            )
        with self.assertRaises(vol.Invalid):
            validate_battery_sources(CYCLE, {"battery_soc_entity": "sensor.soc"})

    def test_portable_import_keeps_profiles_and_cleans_discarded_references(self):
        config = {
            "data": {
                "battery_soc_entity": "sensor.soc",
                "battery_power_entity": "sensor.battery",
                "grid_power_entity": "sensor.grid",
                "pv_power_entity": ["sensor.pv"],
            },
            "options": {
                **GRID,
                "workspace": {
                    "loads": [
                        HEAT,
                        {
                            "id": "car",
                            "name": "Auto",
                            "mode": "pv",
                            "control": "profile",
                            "min_power_w": 4140,
                        },
                    ],
                    "battery_cycle": CYCLE,
                },
            },
        }
        backup = portable_configuration(config)
        self.assertNotIn("number.feed_in", str(backup))
        self.assertNotIn("sensor.heater", str(backup))
        settings = portable_settings(backup)
        assignments = {
            field["slot"]: field["domain"] + ".sim" + str(i)
            for i, field in enumerate(
                field for setting in settings for field in setting["fields"]
            )
        }
        discarded = [
            setting["id"] for setting in settings if setting["kind"] == "grid_limits"
        ]
        draft, _ = resolve_portable(backup, assignments, discarded, set())
        workspace = draft["options"]["workspace"]
        self.assertEqual([r["id"] for r in workspace["loads"]], ["car"])
        self.assertEqual(
            workspace["battery_cycle"]["dispatch"]["loads"], [{"load": "car"}]
        )
        validate_workspace(workspace, draft["options"], core=draft["data"])


class PVGuardTests(TestCase):
    def setUp(self):
        self.states = {}
        self.core = {
            "battery_soc_entity": "sensor.soc",
            "battery_power_entity": "sensor.battery",
            "grid_power_entity": "sensor.grid",
            "pv_power_entity": ["sensor.pv"],
        }
        self.config = validate_workspace(
            {"loads": [HEAT, EV], "battery_cycle": CYCLE}, GRID, core=self.core
        )
        self.cycle = self.config["battery_cycle"]
        self.control = SimpleNamespace(
            workspace=self.config,
            hass=SimpleNamespace(states=self.states),
            battery_cycle=SimpleNamespace(
                mode="select.mode",
                state=CycleState(),
                status="battery_charging",
                command_status=None,
            ),
            _state=lambda key: self.states[key].state,
        )
        self.controller = PVDispatch(self.control)
        for key, value, unit in (
            ("pv", 2600, "W"),
            ("battery", -2000, "W"),
            ("grid", 0, "W"),
            ("soc", 44, "%"),
            ("mains", 2, "A"),
            ("heater", 0, "W"),
            ("car", 0, "W"),
        ):
            self.publish("sensor." + key, value, unit)
        self.publish("select.mode", "charge_only", None)
        self.publish("switch.grid", "off", None)
        self.publish("number.feed_in", 5250, "W", min=-30000, max=30000, step=1)
        self.publish("number.amps", 0, "A", min=0, max=16, step=1)

    def publish(self, key, value, unit, **attrs):
        self.states[key] = SimpleNamespace(
            state=str(value),
            last_reported=NOW,
            attributes={"unit_of_measurement": unit, **attrs},
        )

    def evaluate(self, amps=0, block=None):
        return self.controller.plan(
            self.config,
            GRID["grid_limits"],
            self.core,
            NOW,
            {"l1": amps},
            block=block,
            can_increase=True,
        )

    def test_optimized_hourly_profile_withdraws_early_step_when_clouds_arrive(self):
        self.cycle["dispatch"].update(deadline="16:00", strategy="optimized")
        self.controller.hourly = {
            NOW + timedelta(hours=i): 2600 if i < 3 else 1100 for i in range(4)
        }
        self.controller.updated = NOW
        plan = self.evaluate()
        self.assertEqual(plan.reason, "pv_early")
        self.assertEqual(plan.selected.watts, 1840)
        self.controller.early = True
        self.controller.running = "car"
        self.publish("sensor.car", 1840, "W")
        self.publish("sensor.battery", -160, "W")
        self.controller.hourly = {NOW: 2600, NOW + timedelta(hours=1): 800}
        self.assertEqual(self.evaluate().reason, "pv_charging")
        self.controller.updated = NOW - timedelta(hours=3)
        self.assertIsNone(self.evaluate().charge.available_wh)

    def test_missing_grid_charge_permission_phase_and_feedback_interlocks(self):
        self.publish("sensor.soc", 85, "%")
        self.assertEqual(self.evaluate().reason, "pv_waiting_mode")
        self.publish("select.mode", "automatic", None)
        self.control.battery_cycle.status = "battery_mode_automatic"
        self.publish("switch.grid", "on", None)
        self.assertEqual(self.evaluate().reason, "pv_waiting_mode")
        self.publish("switch.grid", "off", None)
        self.assertEqual(self.evaluate().selected.watts, 1840)
        self.assertEqual(
            self.evaluate(block="input_permission").reason, "input_permission"
        )
        self.assertEqual(self.evaluate(amps=21).reason, "phase_limit")
        self.publish("number.amps", 0, "W", min=0, max=16, step=1)
        self.assertEqual(self.evaluate().selected.load["id"], "heat")
        self.states["sensor.grid"].last_reported -= timedelta(seconds=6)
        self.assertEqual(self.evaluate().reason, "missing_measurement")
        self.states["sensor.grid"].last_reported -= timedelta(seconds=16)
        self.assertEqual(self.evaluate().reason, "missing_measurement")

    def test_watts_fixed_switch_and_wallbox_with_nonzero_minimum(self):
        self.publish("sensor.soc", 85, "%")
        self.publish("select.mode", "automatic", None)
        self.control.battery_cycle.status = "battery_mode_automatic"
        self.publish("number.amps", 6, "A", min=6, max=16, step=1)
        self.publish("number.feed_in", 0, "W", min=0, max=3000, step=1)
        heater, ev = self.config["loads"]
        heater.update(control="watts", max_power_w=3000)
        self.assertEqual(self.evaluate().selected.signal, 1500)
        self.publish("switch.enable", "off", None)
        ev["switch"] = "switch.enable"
        self.assertEqual(self.evaluate().selected.signal, 8)
        self.assertEqual(self.evaluate(amps=17).selected.signal, 6)
        heater.update(control="switch", switch="switch.heat", max_power_w=750)
        del heater["output"]
        self.publish("switch.heat", "off", None)
        self.publish("sensor.battery", -1000, "W")
        self.assertEqual(self.evaluate().selected.watts, 750)

    def test_profiles_never_take_a_live_slot_and_have_no_commands(self):
        self.config["loads"] = [
            {
                "id": "heat",
                "name": "Boiler",
                "mode": "pv",
                "control": "profile",
                "min_power_w": 750,
            }
        ]
        self.controller = PVDispatch(self.control)
        self.publish("sensor.soc", 85, "%")
        self.assertEqual(self.evaluate().reason, "pv_profile")
        self.assertFalse(self.controller.loads)
        self.assertFalse(
            self.controller.safe_command("number.feed_in", "set_value", 5250)
        )
