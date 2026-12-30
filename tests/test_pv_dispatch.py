"""PV allocation tests. All input powers are synthetic."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase

import homeassistant  # noqa: F401 - load the Core validation backend first
import voluptuous as vol

from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.battery_cycle import CycleState
from custom_components.open_hems.battery_rules import BatteryPlan, plan_battery_rules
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
    split_battery_rules,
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


def tariff_step(state, settings, now, soc, pv, level, blocked=None):
    config = split_battery_rules({"battery_cycle": settings})
    config["current_tariff_level"] = level
    plan = plan_battery_rules(
        None,
        config,
        NOW,
        price=None,
        window=False,
        block_priority=-10002,
        grid_block=blocked,
    )
    state.observe_soc(settings, soc)
    return state.step(
        settings,
        now,
        soc=soc,
        pv=pv,
        surplus=None,
        blocked=plan.block,
        direction=plan.direction(config, state.phase),
    )


class DispatchTest(TestCase):
    def test_tariffs_change_direction_without_losing_pv_priority(self):
        cycle = CycleState()
        settings = {
            **CYCLE,
            "lower_soc": 40,
            "tariff_modes": {"high": "automatic", "low": "charge_only"},
        }
        for level, soc, mode, phase in (
            ("low", 60, "charge_only", "charge"),
            ("high", 60, "automatic", "charge"),
            ("high", 80, "automatic", "discharge"),
            ("low", 100, "charge_only", "discharge"),
            ("low", 70, "charge_only", "discharge"),
            (None, 70, "charge_only", "discharge"),
            ("high", 70, "automatic", "discharge"),
            ("high", 40, "charge_only", "charge"),
            ("high", None, "hold", "charge"),
        ):
            with self.subTest(level=level, soc=soc):
                result = tariff_step(cycle, settings, 0, soc, None, level)
                self.assertEqual((result[0], cycle.phase), (mode, phase))

    def test_tariffs_respect_pv_release_and_protection(self):
        cycle = CycleState()
        settings = {
            **CYCLE,
            "tariff_modes": {"high": "automatic", "low": "charge_only"},
            "pv_release": "thresholds",
            "min_pv_w": 500,
            "combination": "all",
            "stability_seconds": 5,
        }

        def step(now, pv, level="high", blocked=None):
            return tariff_step(cycle, settings, now, 79, pv, level, blocked)[0]

        self.assertEqual(step(0, None), "hold")
        self.assertEqual(step(5, 0), "discharge_only")
        self.assertEqual(step(10, 0, "low"), "hold")
        self.assertEqual(step(15, 1000, "low"), "hold")
        self.assertEqual(step(20, 1000, "low"), "charge_only")
        self.assertEqual(step(25, 1000), "automatic")
        self.assertEqual(step(30, 1000, blocked="input_permission"), "hold")
        settings["tariff_modes"]["low"] = "hold"
        self.assertEqual(step(35, 1000, None), "hold")
        self.assertEqual(step(40, 1000, "low"), "hold")

    def test_tariff_settings_are_optional_and_validate_both_directions(self):
        raw = {"loads": [HEAT, EV], "battery_cycle": deepcopy(CYCLE)}
        self.assertNotIn("tariff_modes", validate_workspace(raw, GRID)["battery_cycle"])
        for invalid in (
            {},
            {"low": "charge_only"},
            {"high": "automatic", "low": "grid_charge"},
            True,
        ):
            raw["battery_cycle"]["tariff_modes"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(vol.Invalid):
                validate_workspace(raw, GRID)
        raw["battery_cycle"].update(
            after_upper_soc_mode="hold",
            tariff_modes={"high": "automatic", "low": "charge_only"},
        )
        saved = validate_workspace(raw, GRID)
        self.assertEqual(validate_workspace(saved, GRID), saved)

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
        for rule in raw["battery_rules"]:
            rule["enabled"] = False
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
        self.rules = {r["action"]: r for r in self.config["battery_rules"]}
        self.control = SimpleNamespace(
            workspace=self.config,
            hass=SimpleNamespace(states=self.states),
            battery_cycle=SimpleNamespace(
                mode="select.mode",
                state=CycleState(),
                plan=BatteryPlan(selected=self.rules),
                mode_rule=None,
                requested_mode="charge_only",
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
        battery = self.control.battery_cycle
        battery.state.observe_soc(CYCLE, float(self.states["sensor.soc"].state))
        battery.plan.mode = battery.requested_mode
        battery.plan.phase = battery.state.phase
        return self.controller.plan(
            self.config,
            GRID["grid_limits"],
            self.core,
            NOW,
            {"l1": amps},
            block=block,
            can_increase=True,
        )

    def test_ac_dispatch_requires_coherent_ac_but_no_dc_total(self):
        self.config["energy_flow"] = {
            "method": "ac",
            "inverter_ac": "sensor.ac",
            "inverter_dc": "sensor.dc",
        }
        self.assertEqual(self.evaluate().reason, "missing_measurement")
        self.publish("sensor.ac", 525, "W")
        self.assertEqual(self.evaluate().reason, "pv_charging")
        self.states["sensor.ac"].last_reported -= timedelta(seconds=6)
        self.assertEqual(self.evaluate().reason, "missing_measurement")

    def test_low_tariff_keeps_pv_loads_available_after_reaching_target(self):
        settings = {
            **CYCLE,
            "tariff_modes": {"high": "automatic", "low": "charge_only"},
        }
        battery = self.control.battery_cycle
        self.publish("sensor.soc", 90, "%")
        self.publish("sensor.battery", 0, "W")
        self.publish("sensor.grid", -1600, "W")

        def select(level):
            battery.requested_mode, _ = tariff_step(
                battery.state, settings, NOW.timestamp(), 90, 2600, level
            )
            return self.evaluate()

        self.assertEqual(select("low").selected.signal, -1600)
        self.assertEqual(battery.requested_mode, "charge_only")
        self.assertEqual(battery.state.phase, "discharge")
        self.assertEqual(select("high").reason, "pv_waiting_mode")
        self.publish("select.mode", "automatic", None)
        self.assertEqual(select("high").selected.signal, -1600)
        self.assertEqual(select("low").reason, "pv_waiting_mode")
        self.publish("select.mode", "charge_only", None)
        self.assertEqual(select("low").reason, "pv_selected")

    def test_automatic_override_needs_feedback_and_keeps_pv_charge_priority(self):
        cycle = self.control.battery_cycle
        cycle.mode_rule = "Gute Prognose"
        cycle.requested_mode = "automatic"
        self.publish("sensor.grid", -1600, "W")
        self.assertEqual(self.evaluate().reason, "pv_waiting_mode")
        self.publish("select.mode", "automatic", None)
        self.publish("switch.grid", "on", None)
        self.assertEqual(self.evaluate().reason, "pv_waiting_mode")
        self.publish("switch.grid", "off", None)
        cycle.command_status = "battery_applying"
        self.assertEqual(self.evaluate().reason, "pv_waiting_mode")
        cycle.command_status = None
        self.assertEqual(self.evaluate().selected.signal, -1600)
        self.rules["dispatch"]["loads"][1]["priority"] = 5
        self.assertEqual(self.evaluate().selected.signal, 6)
        self.publish("sensor.grid", 0, "W")
        self.assertEqual(self.evaluate().reason, "pv_charging")
        self.publish("sensor.battery", 500, "W")
        self.assertEqual(self.evaluate().reason, "pv_import")
        for target in ("hold", "discharge_only"):
            cycle.requested_mode = target
            self.assertEqual(self.evaluate().reason, "pv_mode_blocked")

    def test_optimized_hourly_profile_withdraws_early_step_when_clouds_arrive(self):
        self.rules["pv_priority"].update(deadline="16:00", strategy="optimized")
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
        self.control.battery_cycle.requested_mode = "automatic"
        self.assertEqual(self.evaluate().reason, "pv_waiting_mode")
        self.publish("select.mode", "automatic", None)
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
        self.control.battery_cycle.requested_mode = "automatic"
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
