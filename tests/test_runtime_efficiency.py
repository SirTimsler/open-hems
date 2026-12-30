"""Separate battery-cycle and DC-to-AC losses in runtime estimates."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.open_hems.autonomy import autonomy, solar_intervals
from custom_components.open_hems.backup import portable_configuration, resolve_portable
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.runtime_efficiency import resolve_efficiency
from custom_components.open_hems.settings import _snapshot, _validated
from custom_components.open_hems.workspace import validate_workspace, vol
from tests.test_formula_measurements import battery_formula
from tests.test_open_hems import HomeAssistantTestCase

NOW = datetime(2026, 6, 1, 12, tzinfo=UTC)
CONFIG = {
    "capacity_kwh": 10,
    "reserve_soc": 10,
    "efficiency": 85,
    "inverter_efficiency": 92,
}
FLOW = {"method": "ac", "inverter_ac": "sensor.ac", "inverter_dc": "sensor.dc"}


class EfficiencyTest(unittest.TestCase):
    def resolve(
        self, config, *, flow=FLOW, island=False, values=None, reports=None, windows=()
    ):
        return resolve_efficiency(
            SimpleNamespace(states=getattr(self, "states", {})),
            NOW,
            config,
            flow,
            island=island,
            values=values or {},
            reports=reports or {},
            windows=set(windows),
        )

    def test_cycle_is_split_once_and_direct_values_are_not(self):
        cfg = {
            **CONFIG,
            "battery_efficiency_mode": "cycle",
            "battery_efficiency_formula": "b",
            "inverter_efficiency_mode": "formula",
            "inverter_efficiency_formula": "i",
        }
        data = {
            "values": {"formula_b": 81, "formula_i": 93.45},
            "reports": {"formula_b": NOW - timedelta(days=4), "formula_i": NOW},
            "windows": ["b"],
        }
        result = self.resolve(cfg, **data)
        self.assertAlmostEqual(result.battery.factor, 0.90)
        self.assertAlmostEqual(result.inverter.factor, 0.9345)
        self.assertAlmostEqual(
            self.resolve(
                {**cfg, "battery_efficiency_mode": "direction"}, **data
            ).battery.factor,
            0.81,
        )
        data["reports"]["formula_b"] = NOW - timedelta(days=31)
        data["reports"]["formula_i"] = NOW - timedelta(seconds=121)
        stale = self.resolve(cfg, **data)
        self.assertEqual(stale.battery.source, "stale")
        self.assertEqual(stale.battery.factor, 0.85)
        self.assertEqual(stale.inverter.source, "stale")
        self.assertEqual(stale.inverter.factor, 0.92)

    def test_missing_invalid_or_future_does_not_replace_valid_static_fallback(self):
        cfg = {
            **CONFIG,
            "battery_efficiency_mode": "cycle",
            "battery_efficiency_formula": "b",
        }
        for result in [None, 0, -1, 101, float("nan"), float("inf")]:
            resolved = self.resolve(
                cfg, values={"formula_b": result}, reports={"formula_b": NOW}
            )
            self.assertEqual(resolved.battery.factor, 0.85)
            self.assertEqual(resolved.inverter.source, "static")
        future = self.resolve(
            cfg,
            values={"formula_b": 90},
            reports={"formula_b": NOW + timedelta(seconds=1)},
        )
        self.assertEqual(future.battery.source, "stale")

    def test_ac_dc_pair_and_legacy_balance(self):
        def meter(value, unit):
            return SimpleNamespace(
                state=str(value),
                attributes={"unit_of_measurement": unit},
                last_reported=NOW,
            )

        self.states = {"sensor.ac": meter(-860, "W"), "sensor.dc": meter(1, "kW")}
        cfg = {**CONFIG, "inverter_efficiency_mode": "ac_dc"}
        flow = {**FLOW, "invert_inverter_ac": True}
        self.assertEqual(self.resolve(cfg, flow=flow).inverter.factor, 0.86)
        legacy = {**flow, "method": "dc"}
        self.assertEqual(self.resolve(cfg, flow=legacy).inverter.factor, 1)
        self.assertEqual(
            self.resolve(cfg, flow=legacy, island=True).inverter.factor, 0.86
        )
        self.states["sensor.dc"].last_reported -= timedelta(seconds=6)
        self.assertEqual(self.resolve(cfg, flow=flow).inverter.source, "skew")
        for dc in [0, -1, 0.05, 0.6, "unavailable"]:
            self.states["sensor.dc"] = meter(dc, "kW")
            self.assertEqual(self.resolve(cfg, flow=flow).inverter.factor, 0.92)

    def test_dc_charge_bypasses_inverter_and_ac_demand_includes_it_once(self):
        cfg = {**CONFIG, "charge_w": 500}

        # 1 kWh stored, 800 W AC require 1 kW DC. A 500 W DC surplus
        # adds 450 Wh to storage during the first hour.
        def duration(rows):
            return autonomy(800, 20, cfg, rows, battery=0.9, inverter=0.8)

        self.assertAlmostEqual(duration([]), 0.9)
        self.assertAlmostEqual(duration([(1, 1000)]), 1.9)
        self.assertAlmostEqual(duration([(1, 1500)]), 1 + 1.45 * 0.9)
        self.assertAlmostEqual(duration([(1, 2000)]), 1 + 1.45 * 0.9)
        self.assertAlmostEqual(duration([(2, 0), (1, 2000)]), 0.9)
        self.assertAlmostEqual(autonomy(800, 20, cfg, []), 0.85 / 0.8)

    def test_forecast_and_live_energy_share_a_single_basis(self):
        for live, live_divisor in [(1000, 1), (800, 0.8)]:
            for forecast, divisor in [(1000, 1), (800, 0.8)]:
                rows, _ = solar_intervals(
                    None,
                    NOW,
                    live,
                    {"remaining": forecast / 2000},
                    {NOW: forecast},
                    NOW,
                    live_divisor=live_divisor,
                    forecast_divisor=divisor,
                )
                self.assertEqual(rows[0], (5 / 60, 1000))
                self.assertAlmostEqual(sum(h * w for h, w in rows), 500)

    def test_validation_and_discarded_portable_references(self):
        cycle = {**battery_formula(5), "unit": "%"}
        cfg = {
            **CONFIG,
            "battery_efficiency_mode": "cycle",
            "battery_efficiency_formula": "eff",
            "inverter_efficiency_mode": "ac_dc",
        }
        workspace = {
            "island": cfg,
            "formulas": [cycle],
            "energy_flow": {**FLOW, "method": "dc"},
        }
        validate_workspace(workspace, {})
        for update in [
            {"formulas": []},
            {"formulas": [{**cycle, "unit": "W"}]},
            {"energy_flow": {}},
            {"island": {**cfg, "inverter_efficiency": 101}},
            {
                "island": {
                    **cfg,
                    "inverter_efficiency_mode": "formula",
                    "inverter_efficiency_formula": "eff",
                }
            },
        ]:
            with self.subTest(update=update), self.assertRaises(vol.Invalid):
                validate_workspace({**workspace, **update}, {})
        portable = portable_configuration(
            {"data": {}, "options": {"workspace": workspace}}
        )
        restored, omitted = resolve_portable(
            portable,
            {},
            ["options/workspace/formulas/0", "options/workspace/energy_flow"],
            set(),
        )
        result = validate_workspace(restored["options"]["workspace"], {})["island"]
        for key in ("battery_efficiency_mode", "inverter_efficiency_mode"):
            self.assertEqual(result[key], "static")
            self.assertIn(key, [row["kind"] for row in omitted])


class RuntimeIntegrationTest(HomeAssistantTestCase):
    async def test_completed_cycle_applies_immediately_to_both_estimates(self):
        entry = await self.add_open_hems()

        def set_values(soc, power):
            self.hass.states.async_set("sensor.soc", soc, {"unit_of_measurement": "%"})
            self.hass.states.async_set(
                "sensor.value", power, {"unit_of_measurement": "W"}
            )

        set_values(40, 1000)
        self.hass.states.async_set("sensor.home", 800, {"unit_of_measurement": "W"})
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "formulas": [{**battery_formula(5, False), "unit": "%"}],
            "energy_flow": {"method": "direct", "house_power": "sensor.home"},
            "island": {
                **CONFIG,
                "battery_efficiency_mode": "cycle",
                "battery_efficiency_formula": "eff",
                "inverter_efficiency": 80,
            },
        }
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.assertAlmostEqual(coordinator.data["runtime_base"], 2.55)
        self.assertEqual(coordinator.runtime_efficiency["battery"]["source"], "missing")
        start = datetime.fromtimestamp(
            coordinator.measurements.windows["eff"].previous.time, UTC
        )
        for seconds, soc, power in [(5, 45, -810), (10, 40, 0)]:
            set_values(soc, power)
            with patch(
                "homeassistant.util.dt.utcnow",
                return_value=start + timedelta(seconds=seconds),
            ):
                await coordinator.async_refresh()
        self.assertAlmostEqual(coordinator.data["runtime_base"], 2.7, places=2)
        self.assertAlmostEqual(coordinator.data["runtime_now"], 2.7, places=2)
        summary = overview_snapshot(coordinator, start + timedelta(seconds=10))[
            "supply"
        ]
        self.assertEqual(summary["runtime_efficiency"]["battery"]["source"], "cycle")
        self.assertEqual(summary["runtime_efficiency"]["inverter"]["percent"], 80)
