"""Test baseload reconstruction, PV timing and the island guard."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import voluptuous as vol

from custom_components.open_hems.autonomy import BaseLoad, autonomy, solar_intervals
from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.island import Supply
from custom_components.open_hems.island_runtime import IslandDemand, island_budget
from custom_components.open_hems.runtime_efficiency import Efficiency, RuntimeEfficiency
from custom_components.open_hems.workspace import (
    evaluate_conditions,
    validate_workspace,
)

START = datetime(2026, 6, 1, 12, tzinfo=UTC)
CFG = {
    "mode": "active",
    "frequency": "sensor.hz",
    "capacity_kwh": 10,
    "reserve_soc": 10,
    "efficiency": 90,
    "charge_w": 1000,
}
CORE = {"grid_power_entity": "sensor.grid"}


class IslandBudgetTests(unittest.TestCase):
    def setUp(self):
        self.demand = IslandDemand()
        self.demand.average = 400
        self.demand.current = 415
        self.target = START + timedelta(hours=1, minutes=30)

    def budget(self, hourly, *, updated=START, soc=20, side="ac", **options):
        return island_budget(
            START,
            self.demand,
            soc,
            {**CFG, "forecast_pv_side": side, **options},
            RuntimeEfficiency(Efficiency(0.9, "cycle"), Efficiency(0.8, "ac_dc")),
            hourly,
            updated,
            timedelta(hours=2),
        )

    def test_first_sufficient_hour_and_current_demand(self):
        hours = {
            self.target + timedelta(hours=1): 700,
            START - timedelta(hours=1): 800,
            START + timedelta(minutes=30): 399,
            self.target: 400,
        }
        result = self.budget(hours)
        self.assertEqual(result.until, self.target)
        # 1 kWh above reserve, 90% discharge, 80% DC to AC, 1.5 hours.
        self.assertEqual((result.watts, result.margin), (480, 65))
        self.demand.current = 600
        self.assertEqual(self.budget(hours).margin, -120)
        self.demand.current = 0
        self.assertEqual(self.budget(hours).margin, 480)
        self.assertEqual(self.budget(hours, soc=10).watts, 0)
        self.assertEqual(self.budget(hours, soc=5).watts, 0)
        self.demand.average = 401
        self.assertEqual(self.budget(hours).watts, 288)

    def test_nearby_coverage_respects_total_island_limit(self):
        hours = {START + timedelta(seconds=30): 500}
        result = self.budget(hours, limit_w=3500)
        self.assertEqual(result.status, "limited")
        self.assertEqual((result.watts, result.margin), (3500, 3085))
        self.assertEqual(self.budget({self.target: 400}, limit_w=3500).watts, 480)

    def test_forecast_side_and_coverage(self):
        hours = {self.target: 499}
        self.assertEqual(self.budget(hours, side="dc").status, "insufficient")
        hours[self.target] = 500
        self.assertEqual(self.budget(hours, side="dc").watts, 480)
        for start in (START, START - timedelta(minutes=30)):
            result = self.budget({start: 500, **hours})
            self.assertEqual(result.status, "current_hour")
            self.assertIsNone(result.watts)

    def test_no_budget_without_current_profile_and_measurement(self):
        for hours in ({}, {START - timedelta(hours=1): 700}, {START: float("nan")}):
            self.assertEqual(self.budget(hours).status, "no_forecast")
        hours = {self.target: 500}
        for stamp in (None, START + timedelta(seconds=1), START - timedelta(hours=3)):
            self.assertEqual(self.budget(hours, updated=stamp).status, "no_forecast")
        for average, current in ((None, 410), (0, 0), (400, None)):
            self.demand.average, self.demand.current = average, current
            result = self.budget(hours)
            self.assertIsNone(result.watts)
            self.assertIsNone(result.margin)


class BaselineTests(unittest.TestCase):
    def test_interpolates_and_keeps_estimate_while_unfinished(self):
        base = BaseLoad({})
        for t in (0, 5, 10):
            base.sample(START + timedelta(seconds=t), 300)
        for t in (15, 40, 70):
            self.assertEqual(base.sample(START + timedelta(seconds=t), 2750), 300)
        for t in (80, 85, 90):
            base.sample(START + timedelta(seconds=t), 400)
        self.assertIsNone(base.peak)
        self.assertAlmostEqual(base.value, 350)
        self.assertIsNone(base.sample(START + timedelta(seconds=290), None))

    def test_persistent_change(self):
        base = BaseLoad({"peak_minutes": 1})
        for t in range(0, 100, 5):
            base.sample(START + timedelta(seconds=t), 200 if t < 15 else 2200)
        self.assertEqual(base.value, 2200)
        self.assertIsNone(base.peak)

    def test_late_sun_cannot_bridge_an_empty_battery(self):
        self.assertAlmostEqual(autonomy(900, 20, CFG, [(2, 0), (4, 7000)]), 1)
        self.assertAlmostEqual(autonomy(900, 20, CFG, [(1, 1900), (1, 0)]), 2.9)
        self.assertAlmostEqual(autonomy(900, 100, CFG, [(1, 7000)]), 10)
        self.assertAlmostEqual(autonomy(900, 20, CFG, [(1, 450)]), 1.5)
        self.assertEqual(autonomy(900, 10, CFG, [(1, 1000)]), 0)
        self.assertIsNone(autonomy(0, 40, CFG, []))
        self.assertIsNone(autonomy(900, None, CFG, []))
        self.assertIsNone(autonomy(900, 50, {}, []))

    def test_profile_live_and_remaining_not_counted_twice(self):
        now = START + timedelta(minutes=30)
        daily = {"remaining": 0.5, "tomorrow": None}
        profile = {START: 1000, START + timedelta(hours=1): 1200}
        segments, method = solar_intervals(None, now, 600, daily, profile, now)
        self.assertEqual(method, "hourly")
        self.assertEqual(segments[0], (5 / 60, 600))
        self.assertAlmostEqual(sum(t * p for t, p in segments), 500)
        stale, method = solar_intervals(
            None, now, 600, {}, profile, now - timedelta(hours=3)
        )
        self.assertEqual(method, "live")
        self.assertAlmostEqual(sum(t * p for t, p in stale), 50)

    def test_daily_estimate_only_between_sunrise_and_sunset(self):
        now = START - timedelta(hours=11)
        with patch(
            "custom_components.open_hems.autonomy.get_astral_event_date",
            side_effect=[START - timedelta(hours=5), START + timedelta(hours=6)],
        ):
            segments, method = solar_intervals(
                None, now, None, {"remaining": 5}, {}, None
            )
        self.assertEqual(method, "daylight")
        self.assertAlmostEqual(sum(t * p for t, p in segments), 5000)
        self.assertAlmostEqual(autonomy(900, 20, CFG, segments), 1)

    def test_today_total_counts_only_energy_still_to_come(self):
        events = [START - timedelta(hours=6), START + timedelta(hours=6)]
        with patch(
            "custom_components.open_hems.autonomy.get_astral_event_date",
            side_effect=events,
        ):
            segments, method = solar_intervals(
                None, START, None, {"today": 6}, {}, None
            )
        self.assertEqual(method, "daylight")
        self.assertAlmostEqual(sum(t * p for t, p in segments), 3000)
        segments, _ = solar_intervals(
            None, START, None, {"today": 6, "remaining": 0}, {}, None
        )
        self.assertAlmostEqual(sum(t * p for t, p in segments), 0)

    def test_rules_fail_closed_even_with_or_and_nor(self):
        for logic in ("any", "nor", "nand", "one"):
            rule = {
                "logic": logic,
                "conditions": [
                    {"source": "supply", "op": "eq", "value": "island"},
                    {
                        "source": "group",
                        "conditions": [
                            {"source": "window", "op": "ne", "value": "off"}
                        ],
                    },
                ],
            }
            cfg = {"supply": "island", "tariff_paused": True}
            self.assertIsNone(
                evaluate_conditions(None, cfg, rule, START, START, 2, True)
            )
            rule = {"conditions": rule["conditions"][:1]}
            self.assertTrue(
                evaluate_conditions(None, cfg, rule, START, START, None, None)
            )

    def test_portable_mapping_and_validation(self):
        island = {
            **CFG,
            "house_power": "sensor.ac",
            "pv_power_entity": ["sensor.one", "sensor.two"],
            "currents": {"l1": "sensor.i"},
            "available_power": ["sensor.one", "sensor.two", "sensor.bms"],
            "source_percent": 90,
        }
        notifications = {"recipients": ["notify.mobile_app_demo"]}
        cfg = validate_workspace(
            {"island": island, "notifications": notifications}, {}, core=CORE
        )
        exported = portable_configuration({"options": {"workspace": cfg}, "data": CORE})
        self.assertNotIn("sensor.", str(exported))
        self.assertNotIn("notify.", str(exported))
        selection = {
            f["slot"]: f["domain"] + "." + f["slot"].replace("-", "_")
            for row in portable_settings(exported)
            for f in row["fields"]
        }
        result, _ = resolve_portable(exported, selection, [], set())
        validate_workspace(result["options"]["workspace"], {}, core=result["data"])
        for patch_cfg in (
            {"available_power": ["sensor.pv"]},
            {"available_power": ["sensor.grid"], "source_percent": 100},
            {"available_power": ["sensor.one", "sensor.one"], "source_percent": 90},
            {"available_power": ["sensor.one"], "source_percent": 101},
            {"available_power": ["sensor.one"], "source_percent": float("nan")},
            {
                "available_power": ["sensor.one"],
                "house_power": "sensor.one",
                "source_percent": 100,
            },
            {"frequency": "sensor.grid"},
            {"frequency": "switch.abc"},
            {"house_power": "sensor.grid"},
            {"capacity_kwh": float("nan")},
            {"reserve_soc": 100},
            {"hz": 50},
        ):
            with self.assertRaises(vol.Invalid):
                validate_workspace({"island": {**CFG, **patch_cfg}}, {}, core=CORE)
        with self.assertRaises(vol.Invalid):
            validate_workspace({"notifications": {"recipients": ["switch.heat"]}}, {})


class IslandDemandTests(unittest.TestCase):
    def setUp(self):
        self.demand = IslandDemand()

    def step(self, second, watts, reported=None):
        now = START + timedelta(seconds=second)
        stamp = now if reported is None else START + timedelta(seconds=reported)
        point = None if watts is None else (stamp, watts)
        self.demand.sample(now, point, timedelta(seconds=15))

    def test_only_confirmed_report_intervals_count(self):
        self.step(0, 500, -5)
        self.assertIsNone(self.demand.current)
        self.step(5, 500)
        self.step(7, 500, 5)
        self.assertEqual(self.demand.remaining, 300)
        self.step(10, 500)
        self.step(15, 500)
        self.step(17, None)
        self.step(20, 500)
        self.step(40, 500)
        self.assertEqual(self.demand.remaining, 290)
        for second in range(50, 330, 10):
            self.step(second, 500)
        self.step(329, 500)
        self.assertEqual(self.demand.remaining, 1)
        self.assertIsNone(self.demand.average)
        self.step(330, 500)
        self.assertEqual(self.demand.average, 500)
        self.step(331, None)
        self.assertIsNone(self.demand.average)
        self.step(4000, 100)
        self.assertEqual(self.demand.remaining, 300)

    def test_delayed_report_cannot_count_the_same_seconds_twice(self):
        self.step(0, 500)
        self.step(10, 500)
        self.step(11, 500, 2)
        self.step(15, 500)
        self.assertEqual(self.demand.remaining, 285)

    def test_peaks_zero_and_partial_interval_at_rolling_boundary(self):
        for second in range(0, 301, 10):
            self.step(second, 3000 if second < 30 else 0)
        self.assertEqual(self.demand.average, 300)
        for second in range(310, 3601, 10):
            self.step(second, 0)
        self.assertTrue(self.demand.rolling)
        self.assertEqual(self.demand.average, 25)
        self.step(3605, 0)
        self.assertAlmostEqual(self.demand.average, 3000 * 25 / 3600)
        for second in (3615, 3625, 3630):
            self.step(second, 0)
        self.assertEqual(self.demand.average, 0)

    def test_house_priority_and_republished_ac_reading(self):
        def meter(value):
            return SimpleNamespace(
                state=str(value),
                attributes={"unit_of_measurement": "W"},
                last_reported=START,
            )

        states = {"sensor.ac": meter(550), "sensor.home": meter(0)}
        supply = Supply(
            SimpleNamespace(states=states),
            {**CFG, "house_power": "sensor.home"},
            CORE,
            {},
        )
        supply.state = "island"
        flow = {"inverter_ac": "sensor.ac"}
        self.demand.update(START, supply, flow)
        self.assertEqual(self.demand.current, 0)
        self.assertFalse(self.demand.estimated)
        states["sensor.home"] = meter("unavailable")
        self.demand.update(START, supply, flow)
        self.assertEqual(self.demand.current, 550)
        self.assertTrue(self.demand.estimated)
        self.assertIsNone(supply.house(START))
        ac = states["sensor.ac"]
        ac.attributes["open_hems_oldest_source"] = START.isoformat()
        for second in (10, 20):
            ac.last_reported = START + timedelta(seconds=second)
            self.demand.update(ac.last_reported, supply, flow)
            self.assertEqual(self.demand.remaining, 300)
        self.assertIsNone(self.demand.current)


class SupplyTests(unittest.TestCase):
    def setUp(self):
        self.states = {}
        self.s = Supply(SimpleNamespace(states=self.states), CFG.copy(), CORE, {})

    def update(self, t, hz=51, grid=False, stamp=None, unit="Hz"):
        now = START + timedelta(seconds=t)
        attr = {"unit_of_measurement": unit}
        self.states["sensor.hz"] = SimpleNamespace(
            state=str(hz),
            attributes=attr,
            last_reported=now if stamp is None else START + timedelta(seconds=stamp),
        )
        self.states["sensor.grid"] = SimpleNamespace(
            state="0" if grid else "unavailable",
            attributes={"unit_of_measurement": "W"},
            last_reported=now,
        )
        self.s.update(now)
        return self.s.state

    def test_early_grid_meter_return_and_bounce(self):
        for t in (0, 5, 10):
            self.update(t)
        self.assertTrue(self.s.island)
        self.assertEqual(self.update(15, hz=51.3, grid=True), "island")
        self.assertEqual(self.update(20, hz=50, grid=False), "uncertain")
        for t in range(25, 80, 5):
            self.assertEqual(self.update(t, hz=50, grid=True), "returning")
        self.assertEqual(self.update(80), "confirming")
        for t in range(85, 145, 5):
            self.assertEqual(self.update(t, 50, True), "returning")
        self.assertEqual(self.update(145, 50, True), "grid")
        self.assertFalse(self.s.paused)

    def test_stale_conflict_and_units(self):
        for t in (0, 5, 10, 15):
            self.assertEqual(self.update(t, stamp=0), "confirming")
        self.assertEqual(self.update(20, stamp=0), "uncertain")
        self.assertEqual(self.update(25, unit="V"), "uncertain")
        self.s.cfg["contact"] = "binary_sensor.island"
        self.states["binary_sensor.island"] = SimpleNamespace(state="off")
        self.assertEqual(self.update(30), "uncertain")
        self.assertTrue(self.s.conflict)

    def test_meter_failure_is_not_an_island(self):
        for t in range(0, 100, 5):
            self.assertEqual(self.update(t, hz=50), "uncertain")
        self.assertTrue(self.s.paused)

    def test_empty_backup_pv_selection_keeps_existing_sources(self):
        self.s.core = {**CORE, "pv_power_entity": ["sensor.east", "sensor.west"]}
        self.s.cfg["pv_power_entity"] = []
        for t in (0, 5, 10):
            self.update(t)
        for key, power in (("east", 200), ("west", 500)):
            self.states["sensor." + key] = SimpleNamespace(
                state=str(power),
                attributes={"unit_of_measurement": "W"},
                last_reported=START,
            )
        self.assertEqual(self.s.readings(START + timedelta(seconds=10)).pv, 700)
        self.assertIsNone(self.s.readings(START + timedelta(seconds=121)).pv)

    def test_observing_does_not_pause(self):
        self.s = Supply(
            SimpleNamespace(states=self.states), {**CFG, "mode": "observe"}, CORE, {}
        )
        for t in (0, 5, 10):
            self.update(t)
        self.assertEqual(self.s.state, "island")
        self.assertFalse(self.s.paused)
        self.assertFalse(self.s.island)
