"""Read-only runtime estimates, energy cutoffs and persisted curve bins."""

import unittest
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.open_hems.autonomy import autonomy, estimate_details
from custom_components.open_hems.inverter_curve import InverterCurve, curve_store
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.runtime_efficiency import InverterSample
from custom_components.open_hems.settings import _snapshot, _validated
from tests.test_open_hems import HomeAssistantTestCase
from tests.test_runtime_efficiency import FLOW, NOW


class EstimateTest(unittest.TestCase):
    def test_pv_stops_partway_through_interval_and_excludes_later_sun(self):
        cfg = {"capacity_kwh": 10, "reserve_soc": 10, "efficiency": 100}
        solar = [(1, 0), (2, 500), (5, 4000)]
        hours = autonomy(1000, 25, cfg, solar)
        details = estimate_details(NOW, hours, autonomy(1000, 25, cfg, []), solar)
        self.assertEqual(details["hours"], 2)
        self.assertEqual(details["without_pv"], 1.5)
        self.assertEqual(details["pv_kwh"], 0.5)
        self.assertEqual(details["until"], (NOW + timedelta(hours=2)).isoformat())
        empty = estimate_details(NOW, 0, 0, [(1, 2000)])
        self.assertEqual(empty["until"], NOW.isoformat())
        self.assertEqual(empty["pv_kwh"], 0)
        self.assertIsNone(estimate_details(NOW, None, None, solar)["pv_kwh"])
        self.assertIsNone(estimate_details(NOW, 1e10, 1e10, [])["until"])

    def test_reserve_time_is_elapsed_even_across_clock_change(self):
        local = datetime(2026, 3, 29, 1, 30, tzinfo=ZoneInfo("Europe/Zurich"))
        details = estimate_details(local, 1, 1, [])
        self.assertEqual(details["until"], "2026-03-29T01:30:00+00:00")


class CurveTest(HomeAssistantTestCase):
    async def test_curve_aggregates_new_pairs_by_mode_and_survives_reload(self):
        curve = InverterCurve(self.hass, "curve", FLOW)
        await curve.async_setup()
        pair = InverterSample(500, 600, 1, 1)
        curve.update(NOW, "disabled", pair)
        curve.update(NOW, "grid", pair)
        curve.update(NOW, "grid", InverterSample(550, 600, 2, 1))
        curve.update(NOW, "grid", InverterSample(850, 900, 2, 2))
        curve.update(NOW, "island", InverterSample(400, 500, 3, 3))
        skip = InverterSample(700, 800, 4, 4)
        curve.update(NOW, "confirming", skip)
        curve.update(NOW, "island", skip)
        await curve.async_close()
        restored = InverterCurve(self.hass, "curve", FLOW)
        await restored.async_setup()
        restored.update(NOW, "grid", skip)
        result = restored.summary()
        self.assertEqual(result["grid"][1], {"percent": 90, "count": 2})
        self.assertEqual(result["island"][0], {"percent": 80, "count": 1})
        self.assertIsNone(result["island"][1]["percent"])
        changed = InverterCurve(
            self.hass, "curve", {**FLOW, "invert_inverter_ac": True}
        )
        await changed.async_setup()
        self.assertIsNone(changed.summary()["grid"][1]["percent"])
        self.assertIsNone(await curve_store(self.hass, "curve").async_load())

    async def test_measured_curve_independent_of_static_estimate_and_missing_inputs(
        self,
    ):
        self.set_measurements(grid=0)
        for name, value, unit in [("ac", 900, "W"), ("dc", 1, "kW"), ("soc", 50, "%")]:
            self.hass.states.async_set(
                "sensor." + name, value, {"unit_of_measurement": unit}
            )
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "energy_flow": FLOW,
            "island": {"capacity_kwh": 10, "efficiency": 100},
        }
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data["open_hems"][entry.entry_id]
        await coordinator.async_refresh()
        supply = overview_snapshot(coordinator, datetime.now(UTC))["supply"]
        self.assertEqual(
            supply["inverter_curve"]["grid"][1], {"percent": 90, "count": 1}
        )
        self.assertEqual(supply["runtime_efficiency"]["inverter"]["percent"], 100)
        self.assertEqual(supply["runtime_details"]["energy_kwh"], 4)
        self.assertAlmostEqual(supply["runtime_details"]["now"]["without_pv"], 4 / 0.9)
        self.hass.states.async_set("sensor.soc", "unknown")
        self.hass.states.async_set("sensor.ac", 1200, {"unit_of_measurement": "W"})
        self.hass.states.async_set("sensor.dc", 1000, {"unit_of_measurement": "W"})
        await coordinator.async_refresh()
        self.assertNotIn("now", coordinator.runtime_details)
        self.assertIsNone(coordinator.runtime_details["energy_kwh"])
        self.assertIsNone(coordinator.curve.summary()["grid"][2]["percent"])
        await self.hass.config_entries.async_remove(entry.entry_id)
        self.assertIsNone(await curve_store(self.hass, entry.entry_id).async_load())
