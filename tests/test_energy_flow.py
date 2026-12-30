"""Grid-connected home power sources and their settings."""

import unittest
from datetime import timedelta

import homeassistant  # noqa: F401 - load the Core validation backend first
import voluptuous as vol
from homeassistant.util import dt as dt_util

from custom_components.open_hems.backup import (
    portable_configuration,
    resolve_portable,
)
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.energy import HouseMeasurement, energy_balance
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.settings import _snapshot, _validated
from tests.test_open_hems import HomeAssistantTestCase


class EnergyFlowTest(unittest.TestCase):
    def test_surplus_is_independent_of_house_method(self):
        for house, expected in (
            (HouseMeasurement(), 3000),
            (HouseMeasurement("ac", 3600), 2600),
            (HouseMeasurement("direct", 2300), 2300),
            (HouseMeasurement("ac"), None),
        ):
            result = energy_balance(
                house=house,
                pv=3500,
                battery=500,
                grid=-1000,
                has_battery=True,
                forecast=None,
                export_limit=2000,
            )
            self.assertEqual(result["house_load"], expected)
            self.assertEqual(result["measured_pv_surplus"], 500)
            self.assertEqual(result["grid_export"], 1000)

    def test_portable_remapping_and_discarded_grid(self):
        flow = {
            "method": "ac",
            "inverter_ac": "sensor.ac",
            "inverter_dc": "sensor.dc",
            "house_power": "sensor.home",
            "invert_inverter_ac": True,
        }
        portable = portable_configuration(
            {
                "data": {"grid_power_entity": "sensor.grid"},
                "options": {"workspace": {"energy_flow": flow}},
            }
        )
        self.assertNotIn("sensor.", str(portable))
        refs = portable["options"]["workspace"]["energy_flow"]
        assignments = {
            refs[key]["$reference"]: "sensor.new_" + key
            for key in ("house_power", "inverter_ac", "inverter_dc")
        }
        assignments[portable["data"]["grid_power_entity"]["$reference"]] = (
            "sensor.meter"
        )
        restored, omitted = resolve_portable(portable, assignments, [], set())
        self.assertFalse(omitted)
        mapped = restored["options"]["workspace"]["energy_flow"]
        self.assertTrue(mapped["invert_inverter_ac"])
        self.assertEqual(mapped["inverter_ac"], "sensor.new_inverter_ac")
        stripped, omitted = resolve_portable(
            portable, assignments, ["data/grid_power_entity"], set()
        )
        self.assertNotIn("energy_flow", stripped["options"]["workspace"])
        self.assertIn("energy_flow", [row["kind"] for row in omitted])


class HouseMeterTest(HomeAssistantTestCase):
    async def configure_meter(self, entry, flow, **workspace):
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {"energy_flow": flow, **workspace}
        core, options = _validated(entry, draft, [], self.hass)
        entries = self.hass.config_entries
        entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await entries.async_reload(entry.entry_id))
        return self.hass.data[DOMAIN][entry.entry_id]

    async def test_ac_balance_export_import_missing_and_stale(self):
        self.set_measurements(grid=-0.1)
        entry = await self.add_open_hems()
        states = self.hass.states
        states.async_set("sensor.ac", -0.85, {"unit_of_measurement": "kW"})
        states.async_set("sensor.dc", 920, {"unit_of_measurement": "W"})
        coordinator = await self.configure_meter(
            entry,
            {
                "method": "ac",
                "inverter_ac": "sensor.ac",
                "invert_inverter_ac": True,
                "inverter_dc": "sensor.dc",
            },
        )
        self.assertEqual(coordinator.data["house_load"], 950)
        self.assertEqual(coordinator.data["base_load"], 950)
        snapshot = overview_snapshot(coordinator, dt_util.utcnow())
        self.assertEqual(snapshot["summary"]["house_method"], "ac")
        self.assertEqual(snapshot["summary"]["house_load"], 950)
        self.assertEqual(snapshot["summary"]["pv_power"], 4000)
        self.assertIn(
            "inverter_dc", [row["role"] for row in snapshot["groups"]["energy"]]
        )
        for source in ("test_pv", "test_battery", "dc"):
            states.async_set("sensor." + source, "unavailable")
        states.async_set("sensor.test_grid", 200, {"unit_of_measurement": "W"})
        await coordinator.async_refresh()
        self.assertEqual(coordinator.data["house_load"], 650)
        self.assertIsNone(coordinator.data["measured_pv_surplus"])
        stale = overview_snapshot(
            coordinator, dt_util.utcnow() + timedelta(seconds=121)
        )
        self.assertIsNone(stale["summary"]["house_load"])
        self.set_measurements(grid=-0.1)
        for power, unit, expected in (
            (100, "W", 0),
            (101, "W", None),
            ("unavailable", "W", None),
            (20, "Wh", None),
        ):
            states.async_set("sensor.ac", power, {"unit_of_measurement": unit})
            await coordinator.async_refresh()
            self.assertEqual(coordinator.data["house_load"], expected)
            self.assertEqual(
                overview_snapshot(coordinator, dt_util.utcnow())["summary"][
                    "house_load"
                ],
                expected,
            )

    async def test_direct_reading_and_island_override(self):
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.home", -550)
        flow = {
            "method": "direct",
            "house_power": "sensor.home",
            "invert_house_power": True,
        }
        coordinator = await self.configure_meter(entry, flow)
        self.assertEqual(coordinator.data["house_load"], 550)
        self.hass.states.async_set("sensor.backup", 320)
        coordinator = await self.configure_meter(
            entry,
            flow,
            island={
                "mode": "active",
                "frequency": "sensor.frequency",
                "house_power": "sensor.backup",
            },
        )
        self.assertIsNone(coordinator.data["house_load"])
        coordinator.load.supply.state = "island"
        summary = overview_snapshot(coordinator, dt_util.utcnow())["summary"]
        self.assertEqual(summary["house_load"], 320)
        self.assertIsNone(summary["house_method"])

    async def test_required_distinct_power_sources(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.invalid", 22, {"unit_of_measurement": "kWh"})
        draft = _snapshot(entry)
        for flow in (
            {"method": "unknown"},
            {"method": "ac"},
            {"method": "direct"},
            {"method": "ac", "inverter_ac": "sensor.test_grid"},
            {"method": "direct", "house_power": "sensor.invalid"},
            {"inverter_dc": "sensor.test_pv"},
            {"inverter_ac": "sensor.same", "inverter_dc": "sensor.same"},
        ):
            draft["options"]["workspace"] = {"energy_flow": flow}
            with self.subTest(flow=flow), self.assertRaises(vol.Invalid):
                _validated(entry, draft, [], self.hass)
        del draft["data"]["grid_power_entity"]
        draft["options"]["workspace"] = {
            "energy_flow": {"method": "ac", "inverter_ac": "sensor.ac"}
        }
        with self.assertRaises(vol.Invalid):
            _validated(entry, draft, [], self.hass)
