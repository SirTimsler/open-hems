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

    def test_delta_tracks_peak_and_clips_both_crossings(self):
        config = formula(
            SOC_DELTA,
            entity("positive"),
            {"kind": "operator", "value": "/"},
            entity("negative"),
            {"kind": "operator", "value": "*"},
            {"kind": "number", "value": 100},
        )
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
        ratio = evaluate_formula(
            compile_formula(config["tokens"]), {}, measurements=last.values
        )
        self.assertAlmostEqual(ratio, 90)
        self.assertIsNone(calc.active)
        self.assertFalse(calc.charge)

    def test_delta_can_follow_different_peaks_with_two_counters(self):
        calc = FormulaMeasurement(
            formula(
                {**SOC_DELTA, "delta": 12.5},
                entity("counter", "out"),
                entity("counter", "in"),
            )
        )
        for t, (soc, charged, discharged) in enumerate(
            [
                (40, 0, 0),
                (60, 10, 0),
                (70, 12, 0),
                (65, 12, 1),
                (55, 12, 3),
                (67.5, 17, 3),
                (80, 20, 3),
                (67.5, 20, 5.7),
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
            if t == 4:
                self.assertEqual((calc.last.lower_soc, calc.last.upper_soc), (57.5, 70))
                self.assertAlmostEqual(calc.last.values[0], 2.5)
                self.assertAlmostEqual(calc.last.values[1], 3.25)
        self.assertEqual((calc.last.lower_soc, calc.last.upper_soc), (67.5, 80))
        self.assertAlmostEqual(calc.last.values[0], 2.7)
        self.assertAlmostEqual(calc.last.values[1], 3.0)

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
