"""Check synchronized formula inputs, threshold crossings and persistence."""

import json
import unittest
from datetime import UTC, datetime, timedelta
from inspect import unwrap
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from homeassistant.helpers import entity_registry
from homeassistant.util import dt as dt_util

from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.formula import compile_formula, evaluate_formula
from custom_components.open_hems.formula_measurements import (
    FormulaMeasurement,
    measurement_store,
)
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.readings import fresh
from custom_components.open_hems.settings import _snapshot, _validated, websocket_save
from custom_components.open_hems.workspace import validate_workspace, vol
from tests.test_open_hems import HomeAssistantTestCase

START = datetime(2026, 1, 1, tzinfo=UTC)
DURATION = {"mode": "duration", "minutes": 1}
SOC_DELTA = {"mode": "soc_delta", "battery_soc_entity": "sensor.soc", "delta": 10}
SOC = {"mode": "soc", "battery_soc_entity": "sensor.soc", "start": 40, "end": 80}


def entity(method, name="value"):
    return {"kind": "entity", "entity": f"sensor.{name}", "measurement": method}


def formula(window, *tokens):
    return {"id": "eff", "name": "Messung", "window": window, "tokens": list(tokens)}


def battery_formula(target, positive_discharge=True):
    return formula(
        {**SOC_DELTA, "delta": target},
        entity("positive" if positive_discharge else "negative"),
        {"kind": "operator", "value": "/"},
        entity("negative" if positive_discharge else "positive"),
        {"kind": "operator", "value": "*"},
        {"kind": "number", "value": 100},
    )


class MeasurementTest(unittest.TestCase):
    def sample(self, calc, seconds, value, unit="W", soc=50, age=0):
        now = START + timedelta(seconds=seconds)

        def state(value, unit):
            return SimpleNamespace(
                state=str(value),
                attributes={"unit_of_measurement": unit},
                last_reported=now - timedelta(seconds=age),
            )

        hass = SimpleNamespace(
            states={"sensor.value": state(value, unit), "sensor.soc": state(soc, "%")}
        )
        calc.update(hass, now)

    def test_fixed_duration_interpolates_boundaries_and_repeats_without_drift(self):
        calc = FormulaMeasurement(
            formula(
                DURATION,
                entity("start"),
                entity("end"),
                entity("delta"),
                entity("counter"),
            )
        )
        for t in range(0, 127, 7):
            self.sample(calc, t, 1000 + 10 * t, "Wh")
            if t < 60:
                self.assertIsNone(calc.last)
            elif t < 120:
                self.assertEqual(calc.last.values[:3], [1000, 1600, 600])
        self.assertEqual(calc.last.start, START.timestamp() + 60)
        self.assertEqual(calc.last.end, START.timestamp() + 120)
        self.assertEqual(calc.last.values[:3], [1600, 2200, 600])
        self.assertAlmostEqual(calc.last.values[3], 0.6)
        self.assertEqual(calc.last.units, ["Wh", "Wh", "Wh", "kWh"])

    def test_weighted_power_and_average_share_the_same_interval(self):
        calc = FormulaMeasurement(
            formula(
                DURATION,
                entity("positive"),
                entity("negative"),
                entity("energy"),
                entity("average"),
            )
        )
        for t in (0, 5, 15, 30, 45, 60):
            self.sample(calc, t, 12 if t < 15 else -2, "kW")
        for actual, expected in zip(
            calc.last.values, [0.05, 0.025, 0.025, 1.5], strict=True
        ):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(calc.last.units, ["kWh", "kWh", "kWh", "kW"])

    def test_soc_single_pass_both_directions_and_incomplete_starts(self):
        for down in (False, True):
            window = {**SOC, "start": 80, "end": 40} if down else SOC
            calc = FormulaMeasurement(formula(window, entity("delta")))
            for t, soc in enumerate([55, 80, 90, 30, 50, 70]):
                self.sample(calc, t * 5, 10 * t, "°C", 120 - soc if down else soc)
            self.assertIsNone(calc.last)
            self.sample(calc, 30, 60, "°C", 30 if down else 90)
            self.assertEqual(calc.last.values, [20])
            self.assertEqual(calc.last.start, START.timestamp() + 17.5)
            self.assertEqual(calc.last.end, START.timestamp() + 27.5)

    def test_cycle_excludes_overshoot_and_separates_signed_power(self):
        config = formula(
            {**SOC, "round_trip": True},
            entity("positive"),
            {"kind": "operator", "value": "/"},
            entity("negative"),
            {"kind": "operator", "value": "*"},
            {"kind": "number", "value": 100},
        )
        calc = FormulaMeasurement(config)
        # Both traversals start and end halfway between samples. A 50 kW
        # pulse above 80% must not contribute to either operand.
        for t, (soc, power) in enumerate(
            [(30, -10), (50, -10), (70, -10), (90, 50), (90, 9), (70, 9), (50, 9)]
        ):
            self.sample(calc, t * 10, power, "kW", soc)
            self.assertIsNone(calc.last)
        self.assertTrue(calc.active.returning)
        self.sample(calc, 70, 0, "kW", 30)
        result = evaluate_formula(
            compile_formula(config["tokens"]), {}, measurements=calc.last.values
        )
        self.assertAlmostEqual(result, 90)
        self.assertEqual(calc.last.start, START.timestamp() + 5)
        self.assertEqual(calc.last.end, START.timestamp() + 65)
        self.assertIsNone(calc.active)

    def test_aborted_soc_or_missing_sample_requires_a_new_start(self):
        calc = FormulaMeasurement(formula(SOC, entity("counter")))
        for t, (soc, n) in enumerate(
            [(40, 0), (60, 2), (39, 3), (50, 4), (55, "unavailable"), (70, 8), (80, 9)]
        ):
            self.sample(calc, 5 * t, n, "kWh", soc)
        self.assertIsNone(calc.last)
        for t, soc in enumerate([40, 60, 80], start=7):
            self.sample(calc, 5 * t, t, "kWh", soc)
        self.assertEqual(calc.last.values, [2])
        self.sample(calc, 50, 10, "kWh", 39)
        self.sample(calc, 55, 11, "kWh", 50)
        self.sample(calc, 90, 12, "kWh", 80)
        self.assertEqual(calc.issue, "gap")
        self.assertEqual(calc.last.values, [2])
        self.assertEqual(calc.last.end, START.timestamp() + 45)

    def test_reset_stale_and_wrong_units_do_not_create_energy(self):
        calc = FormulaMeasurement(formula(DURATION, entity("counter")))
        self.sample(calc, 0, 1, "kWh")
        self.sample(calc, 10, 0, "kWh")
        self.assertEqual(calc.issue, "reset")
        self.assertEqual(calc.active.start, START.timestamp() + 10)
        self.sample(calc, 15, 1, "W")
        self.assertEqual(calc.issue, "counter_unit")
        self.sample(calc, 20, 1, "Wh", age=121)
        self.assertEqual(calc.issue, "missing")
        self.assertIsNone(calc.active)
        self.assertIsNone(calc.last)
        power = FormulaMeasurement(formula(DURATION, entity("energy")))
        for unit in (None, "kWh", "V"):
            self.sample(power, 0, 1, unit)
            self.assertEqual(power.issue, "power_unit")
        for t in range(0, 61, 10):
            self.sample(power, t, 0, "W")
        self.assertEqual(power.last.values, [0])

    def test_capacity_series_counts_discharge_only_and_restores_once(self):
        cfg = battery_formula(1)
        calc = FormulaMeasurement(cfg)
        for i in range(65):
            self.sample(calc, i * 10, 36 if i % 2 else -40, "kW", 50 + i % 2)
        self.assertEqual(len(calc.capacity), 30)
        self.assertAlmostEqual(calc.capacity[-1][1], 10)
        restored = FormulaMeasurement(cfg)
        saved = json.loads(json.dumps(calc.snapshot()))
        restored.restore(saved)
        self.assertEqual(restored.capacity, calc.capacity)
        del saved["capacity"]
        legacy = FormulaMeasurement(cfg)
        legacy.restore(saved)
        self.assertEqual(list(legacy.capacity), [calc.capacity[-1]])
        changed = FormulaMeasurement(battery_formula(2))
        changed.restore(saved)
        self.assertFalse(changed.capacity)

    def test_point_counters_keep_reversals_and_separate_signs(self):
        for positive_discharge in (True, False):
            with self.subTest(positive_discharge=positive_discharge):
                config = battery_formula(20, positive_discharge)
                calc = FormulaMeasurement(config, positive_discharge=positive_discharge)
                sign = 1 if positive_discharge else -1
                for i, (soc, power) in enumerate(
                    [(50, -12), (62, 7.2), (54, -8), (62, 10.8), (50, 0)]
                ):
                    self.sample(calc, i * 10, power * sign, "kW", soc)
                    if i < 4:
                        self.assertIsNone(calc.last)
                    if i == 3:
                        counters = calc.status()["counters"]
                        self.assertEqual(
                            (counters["charge"], counters["discharge"]), (20, 8)
                        )
                self.assertEqual(calc.last.soc_points, 20)
                self.assertIsNone(calc.last.lower_soc)
                self.assertEqual(len(calc.last.charge_steps), 20)
                self.assertEqual(len(calc.last.discharge_steps), 20)
                self.assertAlmostEqual(sum(calc.last.charge_steps), 20 / 360)
                self.assertAlmostEqual(sum(calc.last.discharge_steps), 18 / 360)
                self.assertAlmostEqual(
                    evaluate_formula(
                        compile_formula(config["tokens"]),
                        {},
                        measurements=calc.last.values,
                    ),
                    90,
                )
                self.assertEqual(
                    calc.counters.progress(),
                    {"charge": 0, "discharge": 0, "target": 20},
                )

    def test_energy_meters_match_equal_distances_and_carry_surplus(self):
        # Simulated independent Wh / kWh meters. Charge continues after
        # 16.7 points of discharge, with a different energy per point.
        calc = FormulaMeasurement(
            formula(
                {**SOC_DELTA, "delta": 20},
                entity("counter", "out"),
                entity("counter", "in"),
            )
        )
        for t, (soc, charged, discharged) in enumerate(
            [
                (32, 0, 0),
                (54.3, 3.568, 0),
                (37.6, 3.568, 2.4048),
                (50.8, 5.944, 2.4048),
                (47.5, 5.944, 2.88),
            ]
        ):
            now = START + timedelta(seconds=5 * t)
            readings = {
                f"sensor.{key}": SimpleNamespace(
                    state=str(v),
                    attributes={"unit_of_measurement": unit},
                    last_reported=now,
                )
                for key, v, unit in (
                    ("soc", soc, "%"),
                    ("in", charged * 1000, "Wh"),
                    ("out", discharged, "kWh"),
                )
            }
            calc.update(SimpleNamespace(states=readings), now)
            if t == 3:
                self.assertIsNone(calc.last)
                current = calc.status()["counters"]
                self.assertEqual(current["charge"], 20)
                self.assertEqual(current["charge_extra"], 15.5)
                self.assertEqual(current["discharge"], 16.7)
        self.assertAlmostEqual(calc.last.values[0], 2.88)
        self.assertAlmostEqual(calc.last.values[1], 3.2)
        self.assertEqual(calc.status()["counters"]["charge"], 15.5)
        self.assertAlmostEqual(sum(calc.status()["counters"]["charge_steps"]), 2.744)
        self.assertAlmostEqual(calc.status()["counters"]["charge_steps"][2], 0.174)
        self.assertEqual(calc.status()["counters"]["discharge"], 0)

    def test_discharge_first_fractional_points_plateau_and_persistence(self):
        cfg = battery_formula(1.5)
        calc = FormulaMeasurement(cfg)
        for i, (soc, power) in enumerate(
            [(60, 0.9), (59.5, -1), (60.25, 0.9), (59.25, -1), (59.25, -2), (60, 0)]
        ):
            self.sample(calc, i * 5, power, "kW", soc)
            if i < 5:
                self.assertIsNone(calc.last)
                restored = FormulaMeasurement(cfg)
                restored.restore(json.loads(json.dumps(calc.snapshot())))
                calc = restored
        self.assertAlmostEqual(calc.last.values[0], 1.8 / 720)
        self.assertAlmostEqual(calc.last.values[1], 4 / 720)
        self.assertEqual(len(calc.last.charge_steps), 2)
        self.assertAlmostEqual(calc.last.charge_steps[0], 2 / 720)
        self.assertAlmostEqual(calc.last.charge_steps[1], 2 / 720)
        self.assertEqual(calc.last.start, START.timestamp())
        self.assertEqual(calc.last.end, START.timestamp() + 25)
        self.assertEqual(calc.last.soc_points, 1.5)

    def test_point_counters_pause_across_gaps_without_inventing_power(self):
        cfg = battery_formula(2)
        for missing in ("unavailable", 1):
            calc = FormulaMeasurement(cfg)
            self.sample(calc, 0, -1, "kW", 40)
            self.sample(calc, 5, -30, "kW", 41)
            self.sample(calc, 10, -30, "kW", 41)
            if missing == "unavailable":
                self.sample(calc, 12, missing, "kW", 41)
            resumed = FormulaMeasurement(cfg)
            resumed.restore(json.loads(json.dumps(calc.snapshot())))
            self.sample(resumed, 70, -1, "kW", 50)
            self.assertEqual(resumed.status()["counters"]["charge"], 1)
            self.assertIn(
                resumed.status()["counters"]["interruption"], ("gap", "missing")
            )
            self.sample(resumed, 75, 1.8, "kW", 51)
            self.assertIsNone(resumed.last)
            self.sample(resumed, 80, 0, "kW", 49)
            self.assertAlmostEqual(resumed.last.values[1], 2 / 720)
            self.assertAlmostEqual(resumed.last.values[0], 1.8 / 720)

    def test_skipped_points_repeat_without_double_counting(self):
        calc = FormulaMeasurement(battery_formula(1))
        self.sample(calc, 0, -3, "kW", 10)
        self.sample(calc, 5, 2.25, "kW", 13)
        self.sample(calc, 10, 0.9, "kW", 10.5)
        self.assertAlmostEqual(calc.last.values[1], 1 / 720)
        self.assertAlmostEqual(calc.last.values[0], 0.9 / 720)
        self.assertEqual(calc.last.end, START.timestamp() + 9)
        self.assertEqual([end - START.timestamp() for end, _ in calc.capacity], [7, 9])
        self.assertEqual(calc.status()["counters"]["discharge"], 0.5)
        self.assertEqual(calc.status()["counters"]["charge"], 1)
        self.sample(calc, 15, 0, "kW", 10)
        self.assertAlmostEqual(calc.last.values[0], 1.35 / 720)
        self.assertEqual(calc.last.end, START.timestamp() + 15)
        self.assertEqual(calc.status()["counters"]["discharge"], 0)
        self.assertEqual(calc.status()["counters"]["charge"], 0)

    def test_reversal_on_an_soc_plateau_keeps_both_power_integrals(self):
        calc = FormulaMeasurement(battery_formula(1))
        for i, (soc, power) in enumerate([(20, 0.6), (20, -1), (21, 0.3), (20, 0)]):
            self.sample(calc, i * 5, power, "kW", soc)
        self.assertAlmostEqual(calc.last.values[0], 0.9 / 720)
        self.assertAlmostEqual(calc.last.values[1], 1 / 720)

    def test_no_power_or_noise_alone_cannot_finish_a_pair(self):
        calc = FormulaMeasurement(battery_formula(1))
        self.sample(calc, 0, -1, "kW", 40)
        self.sample(calc, 5, 0, "kW", 41)
        self.sample(calc, 10, 0, "kW", 40)
        self.assertIsNone(calc.last)
        counters = calc.status()["counters"]
        self.assertEqual(counters["charge"], 1)
        self.assertEqual(counters["discharge"], 0)
        self.assertEqual(counters["interruption"], "no_energy")

    def test_old_peak_trace_keeps_only_complete_result(self):
        cfg = battery_formula(10)
        calc = FormulaMeasurement(cfg)
        previous = calc.snapshot()
        previous.pop("counters")
        previous["last"] = {
            "start": 0,
            "end": 1,
            "reported": 1,
            "values": [0.9, 1],
            "units": ["kWh", "kWh"],
            "lower_soc": 40,
            "upper_soc": 50,
        }
        previous["active"] = {"start": 2, "values": [1, 1], "peak": 30}
        calc.restore(previous)
        self.assertEqual(calc.last.values, [0.9, 1])
        self.assertIsNone(calc.active)
        self.assertEqual(calc.status()["counters"]["charge"], 0)
        self.assertEqual(calc.status()["counters"]["discharge"], 0)
        self.sample(calc, 0, -20, "kW", 30)
        self.sample(calc, 5, 0, "kW", 35)
        changed = FormulaMeasurement(battery_formula(20))
        changed.restore(calc.snapshot())
        self.assertIsNone(changed.last)
        self.assertEqual(changed.status()["counters"]["charge"], 0)

    def test_single_input_delta_tracks_peak_and_clips_both_crossings(self):
        config = formula(SOC_DELTA, entity("energy"))
        calc = FormulaMeasurement(config)
        # Only 63 -> 73 -> 63 counts. The large earlier pulse is outside.
        for t, (soc, power) in enumerate(
            [(40, -50), (58, -10), (68, -10), (73, 9), (68, 9)]
        ):
            self.sample(calc, 10 * t, power, "kW", soc)
            self.assertIsNone(calc.last)
            if soc == 73:
                self.assertEqual(calc.status()["lower_soc"], 63)
                self.assertFalse(calc.status()["returning"])
        self.assertTrue(calc.status()["returning"])
        self.sample(calc, 50, 0, "kW", 58)
        last = calc.last
        self.assertEqual((last.lower_soc, last.upper_soc), (63, 73))
        self.assertEqual(
            (last.start, last.end), (START.timestamp() + 15, START.timestamp() + 45)
        )
        self.assertAlmostEqual(last.values[0], -15 / 3600)
        self.assertIsNone(calc.active)
        self.assertFalse(calc.charge)

    def test_delta_does_not_join_partial_passes_or_bridge_missing_data(self):
        for samples in [
            [(0, 65), (5, 73), (10, 60)],
            [(0, 50), (5, 73), (10, 69), (15, 74), (20, 60)],
            [(0, 50), (5, 73), (10, "unavailable"), (15, 62)],
            [(0, 50), (5, 73), (25, 62)],
        ]:
            with self.subTest(samples=samples):
                calc = FormulaMeasurement(formula(SOC_DELTA, entity("delta")))
                for t, soc in samples:
                    self.sample(calc, t, t, "K", soc)
                self.assertIsNone(calc.last)
                self.assertIsNone(calc.active)
                self.assertFalse(calc.charge)
        calc = FormulaMeasurement(formula(SOC_DELTA, entity("counter")))
        for t, (soc, kwh) in enumerate([(30, 7), (50, 10), (45, 0), (40, 1)]):
            self.sample(calc, 5 * t, kwh, "kWh", soc)
        self.assertIsNone(calc.last)

    def test_delta_plateaus_and_saved_partial_charge_and_return(self):
        cfg = formula(
            SOC_DELTA,
            entity("start"),
            entity("end"),
            entity("average"),
            entity("delta"),
        )
        calc = FormulaMeasurement(cfg)
        for t, (soc, temp) in enumerate(
            [(40, 10), (60, 15), (60, 20), (70, 21), (70, 22), (65, 23), (60, 24)]
        ):
            self.sample(calc, 5 * t, temp, "°C", soc)
            if t in (3, 5):
                restored = FormulaMeasurement(cfg)
                restored.restore(json.loads(json.dumps(calc.snapshot())))
                calc = restored
        self.assertEqual(calc.last.values, [20, 24, 21.5, 4])
        self.assertEqual(calc.last.start, START.timestamp() + 10)
        self.assertEqual(calc.last.end, START.timestamp() + 30)

    def test_delta_charge_history_is_bounded_and_omitted_from_panel(self):
        calc = FormulaMeasurement(formula(SOC_DELTA, entity("counter")))
        for t in range(3001):
            self.sample(calc, t, t, "Wh", 40 + t / 100)
        self.assertLessEqual(len(calc.charge), 203)
        self.assertNotIn("charge", calc.status())
        self.sample(calc, 3005, 3000, "Wh", 60)
        self.assertAlmostEqual(calc.last.values[0], 1)
        self.assertEqual(calc.last.lower_soc, 60)
        self.assertFalse(calc.charge)

    def test_unrepresentable_delta_does_not_poison_persistent_state(self):
        calc = FormulaMeasurement(formula(DURATION, entity("delta")))
        self.sample(calc, 0, -1e308)
        self.sample(calc, 5, 1e308)
        self.assertEqual(calc.issue, "overflow")
        self.assertIsNone(calc.active)
        json.dumps(calc.snapshot(), allow_nan=False)

    def test_storage_round_trip_resumes_only_on_matching_inputs(self):
        cfg = formula(SOC, entity("counter"))
        calc = FormulaMeasurement(cfg)
        self.sample(calc, 0, 50, "Wh", 40)
        self.sample(calc, 10, 55, "Wh", 60)
        stored = json.loads(json.dumps(calc.snapshot()))
        resumed = FormulaMeasurement(cfg)
        resumed.restore(stored)
        self.sample(resumed, 15, 60, "Wh", 80)
        self.assertAlmostEqual(resumed.last.values[0], 0.01)
        for other in (
            formula(SOC, entity("delta")),
            formula(DURATION, entity("counter")),
            formula(SOC, entity("counter", "other")),
        ):
            changed = FormulaMeasurement(other)
            changed.restore(resumed.snapshot())
            self.assertIsNone(changed.last)
            self.assertIsNone(changed.previous)

    def test_invalid_window_and_operand_combinations_are_rejected(self):
        for invalid in [
            *[
                formula({**SOC_DELTA, "delta": value}, entity("counter"))
                for value in (0, -1, True, 0.01, 101, float("nan"))
            ],
            formula({**SOC_DELTA, "start": 10}, entity("delta")),
            formula({**SOC_DELTA, "round_trip": False}, entity("delta")),
            formula({"mode": "soc_delta", "delta": 10}, entity("delta")),
            *[
                formula({**DURATION, "minutes": value}, entity("delta"))
                for value in (0, 1.5, True, 525601)
            ],
            *[
                formula({**SOC, "start": value}, entity("start"))
                for value in (-1, 80, 110, False, float("nan"))
            ],
            formula({**SOC, "battery_soc_entity": "switch.soc"}, entity("end")),
            formula({**SOC, "minutes": 1}, entity("end")),
            formula(DURATION, {"kind": "number", "value": 1}),
            formula(SOC, entity("invalid")),
            formula(SOC, {**entity("end"), "reference": True}),
            formula(DURATION, {"kind": "entity", "entity": "sensor.value"}),
            {"id": "eff", "name": "Test", "tokens": [entity("delta")]},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(vol.Invalid):
                validate_workspace({"formulas": [invalid]}, {})

    def test_portable_backup_maps_soc_and_reuses_power_reference(self):
        config = formula(
            SOC,
            entity("positive"),
            {"kind": "operator", "value": "/"},
            entity("negative"),
        )
        backup = portable_configuration(
            {"data": {}, "options": {"workspace": {"formulas": [config]}}}
        )
        self.assertNotIn("sensor.", json.dumps(backup))
        fields = portable_settings(backup)[0]["fields"]
        self.assertEqual(len(fields), 2)
        restored, omitted = resolve_portable(
            backup,
            {f["slot"]: "sensor." + f["uses"][0]["role"] for f in fields},
            [],
            set(),
        )
        self.assertEqual(omitted, [])
        workspace = validate_workspace(restored["options"]["workspace"], {})
        restored_formula = workspace["formulas"][0]
        self.assertEqual(
            restored_formula["window"]["battery_soc_entity"],
            "sensor.battery_soc_entity",
        )
        self.assertEqual(restored_formula["tokens"][2]["entity"], "sensor.entity")


class MeasurementIntegrationTest(HomeAssistantTestCase):
    async def test_soc_progress_and_result_survive_reload(self):
        self.set_measurements()
        entry = await self.add_open_hems()

        def sensors(soc, power):
            self.hass.states.async_set("sensor.soc", soc, {"unit_of_measurement": "%"})
            self.hass.states.async_set(
                "sensor.value", power, {"unit_of_measurement": "kW"}
            )

        sensors(40, 1)
        draft = _snapshot(entry, self.hass)
        draft["options"]["workspace"] = {"formulas": [battery_formula(10, False)]}
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        start = datetime.fromtimestamp(
            coordinator.measurements.windows["eff"].previous.time, UTC
        )
        sensor = entity_registry.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_formula_eff"
        )
        for elapsed, soc, power in [
            (5, 45, -0.9),
            (10, 40, 1),
            (65, 45, -0.9),
            (70, 40, 0),
        ]:
            sensors(soc, power)
            with patch(
                "homeassistant.util.dt.utcnow",
                return_value=start + timedelta(seconds=elapsed),
            ):
                await coordinator.async_refresh()
            if elapsed == 10:
                with patch(
                    "homeassistant.util.dt.utcnow",
                    return_value=start + timedelta(seconds=60),
                ):
                    self.assertTrue(
                        await self.hass.config_entries.async_reload(entry.entry_id)
                    )
                coordinator = self.hass.data[DOMAIN][entry.entry_id]
                info = overview_snapshot(coordinator, dt_util.utcnow())["groups"][
                    "efficiency"
                ][0]
                self.assertEqual(
                    info["soc_progress"], {"charge": 5, "discharge": 5, "target": 10}
                )
                self.assertEqual(self.hass.states.get(sensor).state, "unavailable")
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        state = self.hass.states.get(sensor)
        self.assertAlmostEqual(float(state.state), 90)
        self.assertEqual(state.attributes["measurement_soc_points"], 10)
        self.assertAlmostEqual(state.attributes["measurement_charge_kwh"], 2 / 720)
        self.assertAlmostEqual(state.attributes["measurement_discharge_kwh"], 1.8 / 720)
        self.assertNotIn("measurement_lower_soc", state.attributes)
        self.assertNotIn("measurement_upper_soc", state.attributes)

    async def test_save_measure_reload_edit_and_delete(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 40, {"unit_of_measurement": "%"})
        self.hass.states.async_set("sensor.value", 1, {"unit_of_measurement": "kWh"})
        cfg = formula(SOC, entity("counter"))

        async def save(formulas):
            draft = _snapshot(entry, self.hass)
            draft["options"].setdefault("workspace", {})["formulas"] = formulas
            connection = MagicMock()
            await unwrap(websocket_save)(
                self.hass,
                connection,
                {
                    "id": 1,
                    "entry": entry.entry_id,
                    "revision": draft["revision"],
                    "configuration": draft,
                    "confirmations": [],
                },
            )
            connection.send_error.assert_not_called()
            await self.hass.async_block_till_done()
            return self.hass.data[DOMAIN][entry.entry_id]

        coordinator = await save([cfg])
        sensor = entity_registry.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_formula_eff"
        )
        self.assertEqual(self.hass.states.get(sensor).state, "unavailable")
        self.assertNotIn(
            "formula_readouts", overview_snapshot(coordinator, dt_util.utcnow())
        )
        self.hass.states.async_set("sensor.value", 3, {"unit_of_measurement": "kWh"})
        self.hass.states.async_set("sensor.soc", 80, {"unit_of_measurement": "%"})
        now = dt_util.utcnow() + timedelta(seconds=5)
        with patch("homeassistant.util.dt.utcnow", return_value=now):
            await coordinator.async_refresh()
        state = self.hass.states.get(sensor)
        self.assertEqual(float(state.state), 2)
        self.assertIn("measurement_start", state.attributes)
        self.assertEqual(state.attributes["measurement_end"], now.isoformat())
        self.assertFalse(
            fresh(state, now + timedelta(minutes=5), timedelta(seconds=120))
        )
        details = overview_snapshot(coordinator, now, with_readouts=True)[
            "formula_readouts"
        ]["eff"]
        self.assertEqual(details["last"]["values"], [2])
        self.assertEqual(details["value"], 2)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        self.assertEqual(float(self.hass.states.get(sensor).state), 2)
        self.assertEqual(
            self.hass.states.get(sensor).attributes["open_hems_oldest_source"],
            state.attributes["open_hems_oldest_source"],
        )
        draft = _snapshot(entry, self.hass)
        draft["options"]["workspace"]["formulas"][0]["window"]["battery_soc_entity"] = (
            sensor
        )
        with self.assertRaisesRegex(vol.Invalid, "ursprünglichen Messentitäten"):
            _validated(entry, draft, [], self.hass)
        await save([{**cfg, "window": {**SOC, "end": 85}}])
        self.assertEqual(self.hass.states.get(sensor).state, "unavailable")
        coordinator = await save([formula(SOC_DELTA, entity("counter"))])
        self.assertEqual(self.hass.states.get(sensor).state, "unavailable")
        for offset, soc, energy in [(5, 93, 4.3), (10, 83, 4.4)]:
            self.hass.states.async_set("sensor.soc", soc, {"unit_of_measurement": "%"})
            self.hass.states.async_set(
                "sensor.value", energy, {"unit_of_measurement": "kWh"}
            )
            with patch(
                "homeassistant.util.dt.utcnow",
                return_value=now + timedelta(seconds=offset),
            ):
                await coordinator.async_refresh()
        status = self.hass.states.get(sensor)
        self.assertEqual(status.attributes["measurement_lower_soc"], 83)
        self.assertEqual(status.attributes["measurement_upper_soc"], 93)
        self.assertAlmostEqual(float(status.state), 1.1)
        await save([])
        self.assertIsNone(self.hass.states.get(sensor))
        self.assertFalse(
            await measurement_store(self.hass, entry.entry_id).async_load()
        )
