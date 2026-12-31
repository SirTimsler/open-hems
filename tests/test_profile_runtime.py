"""Battery duration with changing, locally timed household demand."""

import unittest
from datetime import UTC, datetime, timedelta
from itertools import product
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

    def test_against_minute_balance_across_seasons(self):
        """Independent check with a DC balance per elapsed minute, including DST."""
        demand = (300, 200, 250, 700, 500, 350, 1100, 400, 600, 1350, 650, 400)
        dates = ((3, 29), (10, 25), (12, 30))
        for month, day in dates:
            start = datetime(2026, month, day, 1, 30, tzinfo=ZONE).astimezone(UTC)
            week = Week()
            week.days[start.date()] = [Block(w * 300, 300) for w in demand]
            # Map actual minutes to local demand independently of block boundaries.
            loads = [
                demand[(start + timedelta(minutes=i)).astimezone(ZONE).hour // 2]
                for i in range(72 * 60)
            ]
            for soc, charge, losses, sunny in product(
                (10, 20, 60, 99), (0, 500, 4000), ((1, 1), (0.9, 0.95)), (False, True)
            ):
                with self.subTest(
                    start=start, soc=soc, charge=charge, losses=losses, sunny=sunny
                ):
                    battery, inverter = losses
                    solar = (
                        [(330, 0), (120, 350), (240, 3800), (180, 650)] if sunny else []
                    )
                    cfg = {"capacity_kwh": 15.8, "reserve_soc": 10, "charge_w": charge}
                    result = profile_autonomy(
                        start,
                        ZONE,
                        week,
                        0,
                        soc,
                        cfg,
                        [(minutes / 60, w) for minutes, w in solar],
                        inverter=inverter,
                        battery=battery,
                    )
                    # Start with the whole battery and stop at the 10% floor.
                    wh = 15800 * soc / 100
                    pv = [w for minutes, w in solar for _ in range(minutes)]
                    for i, load in enumerate(loads):
                        if wh <= 1580:
                            expected = i / 60
                            break
                        spare = (pv[i] if i < len(pv) else 0) - load / inverter
                        if spare >= 0:
                            wh = min(15800, wh + min(charge, spare) * battery / 60)
                            continue
                        used = -spare / battery / 60
                        if wh - used <= 1580 + 1e-7:
                            expected = (i + (wh - 1580) / used) / 60
                            break
                        wh -= used
                    else:
                        self.fail("Reference battery did not reach reserve within 72 h")
                    self.assertEqual(result.status, "profile")
                    self.assertAlmostEqual(result.hours, expected, places=7)
