"""Tests for phase-current calculations and interval tariff planning."""

import unittest
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.open_hems.load_management import (
    PriceSlot,
    cheapest_window,
    price_slots,
    wallbox_budget,
)

_HOUR = timedelta(hours=1)


class LoadManagementTest(unittest.TestCase):
    def test_tightest_phase_limits_charger_and_export_has_no_free_credit(self):
        mains = {"l1": 21, "l2": 12, "l3": -9}
        charging = dict.fromkeys(mains, 6.0)
        self.assertEqual(wallbox_budget(23, mains, charging, 16), 8)
        self.assertEqual(wallbox_budget(23, mains, {"l3": 0}, 25), 23)
        self.assertEqual(wallbox_budget(23, {"l1": 29}, {"l1": 3}, 16), 0)

    def test_cheapest_window_is_continuous_and_checks_each_price(self):
        first = datetime(2026, 12, 5, tzinfo=UTC)
        prices = [0.3] * 24
        prices[3:6] = [0.21, 0.12, 0.13]
        prices[13] = -0.10
        slots = tuple(
            PriceSlot(first + i * _HOUR, first + (i + 1) * _HOUR, price)
            for i, price in enumerate(prices)
        )
        # Negative prices are valid. With a ceiling the expensive neighbour is excluded.
        self.assertEqual(
            cheapest_window(slots, first.date(), UTC, 2 * _HOUR, None),
            (first + 12 * _HOUR, first + 14 * _HOUR),
        )
        self.assertEqual(
            cheapest_window(slots, first.date(), UTC, 2 * _HOUR, 0.2),
            (first + 4 * _HOUR, first + 6 * _HOUR),
        )
        self.assertIsNone(
            cheapest_window(slots[:-1], first.date(), UTC, 2 * _HOUR, None)
        )

    def test_dst_day_uses_actual_elapsed_time(self):
        zone = ZoneInfo("Europe/Zurich")
        day = date(2026, 3, 29)
        start = datetime(2026, 3, 28, 23, tzinfo=UTC)
        slots = tuple(
            PriceSlot(start + i * _HOUR, start + (i + 1) * _HOUR, 0.30)
            for i in range(23)
        )
        self.assertEqual(
            cheapest_window(slots, day, zone, 23 * _HOUR, None),
            (start, start + 23 * _HOUR),
        )
        self.assertIsNone(cheapest_window(slots, day, zone, 24 * _HOUR, None))

    def test_missing_timezone_overlaps_and_nonfinite_prices_are_rejected(self):
        valid = {
            "start": "2026-12-05T00:00:00+01:00",
            "end": "2026-12-05T01:00:00+01:00",
            "price": "0.20",
        }
        self.assertEqual(price_slots([valid])[0].price, 0.20)
        self.assertEqual(price_slots([valid, valid]), ())
        self.assertEqual(price_slots([{**valid, "price": float("nan")}]), ())
        self.assertEqual(price_slots([{**valid, "start": "2026-12-05T00:00:00"}]), ())
