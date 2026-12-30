"""Battery duration with changing, locally timed household demand."""

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import homeassistant  # noqa: F401 - initialise the Core validation backend first

from custom_components.open_hems.autonomy import autonomy, profile_autonomy
from custom_components.open_hems.load_profile import Block, Week

ZONE = ZoneInfo("Europe/Zurich")
START = datetime(2026, 12, 30, 17, 30, tzinfo=ZONE)
CONFIG = {"capacity_kwh": 10, "reserve_soc": 10, "efficiency": 100, "charge_w": 500}


def profile(blocks, *, start=START, soc=22.5, intervals=(), **losses):
    week = Week()
    week.days[start.date()] = [
        Block(blocks[i] * 300, 300) if i in blocks else Block() for i in range(12)
    ]
    return profile_autonomy(
        start, ZONE, week, 400, soc, CONFIG, list(intervals), **losses
    )


class ProfileRuntimeTest(unittest.TestCase):
    def test_partial_block_then_next_demand(self):
        result = profile({8: 500, 9: 1000})
        self.assertEqual(result.learned, 2)
        self.assertFalse(result.used_baseload)
        self.assertEqual(result.hours, 1.5)

    def test_pv_spans_load_change_then_stops(self):
        # 1250 Wh + 250 Wh (charge limit) - 250 Wh, then 1.25 h at 1 kW.
        result = profile({8: 500, 9: 1000}, intervals=[(0.5, 2000), (0.5, 500)])
        self.assertEqual(result.hours, 2.25)
        # The same DC supply spans two different loads.
        result = profile({8: 500, 9: 1000}, intervals=[(1, 750)])
        self.assertEqual(result.hours, 2.25)
        self.assertEqual(
            profile({8: 500}, soc=11, intervals=[(0.5, 0), (1, 2000)]).hours, 0.2
        )

    def test_matches_constant_load_including_both_losses_and_charge_limit(self):
        intervals = [(5 / 60, 2000), (1.6, 400), (1, 1200)]
        losses = {"inverter": 0.9, "battery": 0.85}
        for soc in (10, 20, 99):
            result = profile(
                dict.fromkeys(range(12), 500), soc=soc, intervals=intervals, **losses
            )
            self.assertAlmostEqual(
                result.hours, autonomy(500, soc, CONFIG, intervals, **losses)
            )

    def test_reserve_exactly_at_pv_start_after_fractional_segments(self):
        # Rounding the first six seconds must not carry the battery into sunshine.
        result = profile(
            {8: 500, 9: 500},
            start=START.replace(minute=0),
            soc=15,
            intervals=[(6 / 3600, 0), (3594 / 3600, 0), (1, 2000)],
        )
        self.assertAlmostEqual(result.hours, 1)
        self.assertFalse(result.used_baseload)

    def test_measured_zero_and_fallback_across_midnight(self):
        start = START.replace(hour=23)
        self.assertEqual(profile({11: 0, 0: 1000}, start=start).hours, 1.75)
        result = profile({0: 1000}, start=start)
        self.assertTrue(result.used_baseload)
        self.assertEqual(result.hours, 1.55)
        self.assertEqual(profile({8: 500}, soc=10).hours, 0)

    def test_no_numeric_rule_input_while_learning_or_beyond_horizon(self):
        for blocks in ({}, {4: 500}):
            result = profile(blocks, soc=11)
            self.assertEqual(result.status, "learning")
            self.assertIsNone(result.hours)
        result = profile(dict.fromkeys(range(12), 0))
        self.assertEqual(result.status, "beyond")
        self.assertIsNone(result.hours)

    def test_swiss_daylight_saving_transitions(self):
        for month, day, hours in ((3, 29, 2.5), (10, 25, 4.5)):
            start = datetime(2026, month, day, 1, 30, tzinfo=ZONE)
            result = profile({0: 500, 1: 0, 2: 1000}, start=start)
            self.assertEqual(result.hours, hours)
