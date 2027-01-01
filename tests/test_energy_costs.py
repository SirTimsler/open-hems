"""Verify cost accounting with metered energy and explicit load comparisons."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from custom_components.open_hems.energy_costs import EnergyCosts
from custom_components.open_hems.load_management import PriceSlot


class EnergyCostsTest(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 12, tzinfo=UTC)
        self.hass = SimpleNamespace(states={})
        self.load = SimpleNamespace(
            managed=SimpleNamespace(active=[], status={}),
            vse=None,
            commands={},
            accounting_prices=Mock(return_value=()),
            workspace={
                "energy_costs": {
                    "enabled": True,
                    "import_energy": "sensor.import",
                    "export_energy": "sensor.export",
                    "house_energy": "sensor.house",
                    "feed_price": 0.05,
                }
            },
        )
        self.entry = SimpleNamespace(entry_id="test")
        store = patch(
            "custom_components.open_hems.energy_costs.costs_store", return_value=Mock()
        )
        store.start()
        self.addCleanup(store.stop)

    def state(self, entity, value, unit=None):
        attrs = {"unit_of_measurement": unit} if unit else {}
        self.hass.states[entity] = SimpleNamespace(state=str(value), attributes=attrs)

    def tick(self, costs, seconds, *, imported=0, exported=0, house=0, energy=0):
        self.state("sensor.import", imported * 1000, "Wh")
        self.state("sensor.export", exported, "kWh")
        self.state("sensor.house", house, "kWh")
        self.state("sensor.ev", energy, "kWh")
        now = self.start + timedelta(seconds=seconds)
        for entity, state in self.hass.states.items():
            if entity.startswith("sensor."):
                state.last_reported = now
            elif not hasattr(state, "last_changed"):
                state.last_changed = now
        costs.update(now, None, UTC)
        return costs.snapshot(now, UTC)["periods"]["today"]

    def price(self, start, end, value):
        return PriceSlot(
            self.start + timedelta(seconds=start),
            self.start + timedelta(seconds=end),
            value,
        )

    def test_savings_start_at_first_valid_comparison_in_local_time(self):
        from custom_components.open_hems.energy_costs import COST_HISTORY_SCHEMA

        zone = ZoneInfo("Europe/Zurich")
        self.start = datetime(2026, 12, 14, 23, 7, 12, tzinfo=UTC)
        self.load.workspace["energy_costs"] = {"enabled": True, "feed_price": 0.05}
        self.load.accounting_prices.return_value = (self.price(73, 180, 0.30),)
        costs = EnergyCosts(self.hass, self.entry, self.load)
        costs.update(self.start, 1000, zone, grid_power=1000)
        self.assertEqual(costs.snapshot(self.start, zone)["starts"], {})
        early = self.start + timedelta(seconds=60)
        costs.update(early, 1000, zone, grid_power=1000)
        self.assertEqual(
            costs.snapshot(early, zone)["starts"],
            {"measurement": "2026-12-15T00:07:12"},
        )
        now = self.start + timedelta(seconds=120)
        costs.update(now, 1000, zone, grid_power=1000)
        expected = {
            "measurement": "2026-12-15T00:07:12",
            "savings": "2026-12-15T00:08:25",
        }
        report = costs.snapshot(now, zone)
        self.assertEqual(report["starts"], expected)
        for period in report["periods"].values():
            self.assertEqual(period["starts"], expected)
            self.assertEqual(period["total_saving"], 0)
        details = costs.savings_details(now, zone)
        self.assertEqual(details["months"][0]["starts"], expected)
        later = now + timedelta(days=410)
        costs._today = later.astimezone(zone).date()
        costs._prune(later.timestamp())
        backup = costs.export_history()
        self.assertEqual(backup["starts"], {"2026-12": expected})
        restored = EnergyCosts(self.hass, self.entry, self.load)
        restored.data.update(COST_HISTORY_SCHEMA(backup))
        self.assertEqual(restored.savings_details(now, zone), details)
        self.assertEqual(restored.snapshot(later, zone)["starts"], expected)
        self.assertEqual(
            restored.snapshot(later, zone)["periods"]["month"]["starts"], {}
        )

    def test_existing_days_do_not_gain_a_fictitious_time_after_upgrade(self):
        self.load.workspace["energy_costs"]["fixed_buy_price"] = 0.30
        costs = EnergyCosts(self.hass, self.entry, self.load)
        costs.data["days"] = {
            "2026-12-01": {"missing_comparisons": 1},
            "2026-12-09": {"sampled": 60},
            "2026-12-12": {"priced": 60, "reference_seconds": 60},
        }
        self.tick(costs, 36000)
        day = self.tick(costs, 36060, imported=1, house=2)
        self.assertEqual(day["starts"]["savings"], "2026-12-12")
        now = self.start + timedelta(hours=11)
        expected = {"measurement": "2026-12-09", "savings": "2026-12-12"}
        self.assertEqual(
            costs.snapshot(now, UTC)["periods"]["month"]["starts"], expected
        )
        self.assertEqual(costs.savings_details(now, UTC)["starts"], expected)

    def test_partial_month_preserves_unknown_day_in_old_archive(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        old = {"priced": 60, "reference_seconds": 60}
        costs.data.update(
            archived=dict(old),
            archived_months={"2025-02": old},
            first_archived_day="2025-02-16",
            days={"2025-02-27": {"priced": 60, "reference_seconds": 60}},
        )
        expected = {"measurement": "2025-02-16", "savings": "2025-02"}
        self.assertEqual(costs.savings_details(self.start, UTC)["starts"], expected)
        costs._today = self.start.date()
        costs._prune(self.start.timestamp())
        self.assertEqual(costs.export_history()["starts"]["2025-02"], expected)

    def test_savings_archive_combines_split_month_once_and_preserves_first_day(self):
        from custom_components.open_hems.energy_costs import COST_HISTORY_SCHEMA

        costs = EnergyCosts(self.hass, self.entry, self.load)
        costs.data["days"] = {
            "2025-03-01": {"missing_comparisons": 1},
            "2025-03-02": {
                "sampled": 60,
                "priced": 60,
                "reference_seconds": 60,
                "reference": 8,
                "reference_net": 3,
                "pv_shift": -1,
                "shift": 2,
                "comparisons": 1,
            },
            "2025-03-29": {
                "priced": 60,
                "reference_seconds": 60,
                "reference": 3,
                "reference_net": 4,
            },
            "2026-01-01": {"priced": 60, "reference_seconds": 60},
        }
        before = costs.lifetime_values()
        zone = ZoneInfo("Europe/Zurich")
        now = datetime(2026, 4, 24, tzinfo=zone)
        expected = costs.savings_details(now, zone)
        self.assertEqual(expected["first_day"], "2025-03-02")
        self.assertEqual(expected["starts"]["savings"], "2025-03-02")
        self.assertFalse(expected["legacy_archive"])
        january, march = expected["months"]
        self.assertEqual(january["total_saving"], 0)
        self.assertIsNone(january["shift_saving"])
        self.assertEqual(march["month"], "2025-03")
        self.assertEqual(march["reference"], 11)
        self.assertEqual(march["reference_net"], 7)
        self.assertEqual(march["pv_shift"], -1)
        self.assertEqual(march["pv_saving"], 3)
        self.assertEqual(march["shift_saving"], 2)
        self.assertEqual(march["total_saving"], 5)
        self.assertAlmostEqual(march["coverage"], 100 * 120 / ((31 * 24 - 1) * 3600))

        for delta in (0, 31):
            at = now + timedelta(days=delta)
            costs._today = at.date()
            costs._prune(at.timestamp())
            self.assertEqual("2025-03-29" in costs.data["days"], delta == 0)
            self.assertNotIn("2025-03-02", costs.data["days"])
            self.assertEqual(costs.savings_details(now, zone), expected)
            self.assertEqual(costs.lifetime_values(), before)
            backup = costs.export_history()
            costs = EnergyCosts(self.hass, self.entry, self.load)
            costs.data.update(COST_HISTORY_SCHEMA(backup))
            self.assertEqual(costs.savings_details(now, zone), expected)

    def test_savings_gaps_legacy_archive_and_negative_values(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.assertIsNone(costs.savings_details(self.start, UTC)["first_day"])
        costs.data["archived"] = {"reference": 500, "priced": 60}
        costs.data["days"] = {
            "2026-09-01": {"sampled": 60},
            "2026-10-05": {"priced": 60, "reference_seconds": 60, "reference_net": 2},
            "2026-12-11": {
                "priced": 120,
                "reference_seconds": 60,
                "reference": 7,
                "reference_net": 2,
                "shift": 2,
                "reference_shift": 1,
                "comparisons": 1,
            },
            "2026-12-15": {"sampled": 60, "priced": 60, "reference": 500},
        }
        result = costs.savings_details(self.start, UTC)
        self.assertTrue(result["legacy_archive"])
        self.assertEqual(result["first_day"], "2026-09-01")
        self.assertEqual(result["starts"]["savings"], "2026-10-05")
        december, october, september = result["months"]
        self.assertIsNone(december["import_cost"])
        self.assertIsNone(december["feed_credit"])
        self.assertEqual(december["reference_coverage"], 50)
        self.assertIsNone(december["total_saving"])
        self.assertEqual(december["comparable_saving"], 6)
        self.assertEqual(december["missing_reference_seconds"], 60)
        self.assertEqual(october["missing_reference_seconds"], 0)
        self.assertEqual(october["total_saving"], -2)
        self.assertIsNone(september["pv_saving"])
        self.assertIsNone(september["total_saving"])
        costs._today = datetime(2029, 1, 1, tzinfo=UTC).date()
        costs._prune(self.start.timestamp())
        self.assertTrue(costs.savings_details(self.start, UTC)["legacy_archive"])

    def test_monthly_net_costs_use_the_same_intervals_as_the_overview(self):
        self.load.workspace["energy_costs"]["fixed_buy_price"] = 0.3
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(costs, 0)
        self.tick(costs, 60, imported=1, exported=2, house=3)
        end = self.start + timedelta(seconds=60)
        row = costs.savings_details(end, UTC)["months"][0]
        self.assertAlmostEqual(row["reference"], 0.90)
        self.assertAlmostEqual(row["reference_net"], 0.20)
        self.assertAlmostEqual(row["import_cost"], 0.30)
        self.assertAlmostEqual(row["feed_credit"], 0.10)
        self.assertAlmostEqual(row["total_saving"], 0.70)
        month = costs.snapshot(end, UTC)["periods"]["month"]
        for key in ("total_saving", "pv_saving", "shift_saving", "coverage"):
            self.assertEqual(row[key], month[key])

    def test_savings_history_rejects_invalid_months_and_inconsistent_dates(self):
        import voluptuous as vol

        from custom_components.open_hems.energy_costs import COST_HISTORY_SCHEMA

        base = {"version": 1, "days": {}, "archived": {}, "events": []}
        for value in ("2026-12-14", "2026-12-15T24:61:00", "2026-12", "invalid"):
            with self.subTest(value=value), self.assertRaises(vol.Invalid):
                COST_HISTORY_SCHEMA(
                    {
                        **base,
                        "days": {"2026-12-15": {"sampled": 60}},
                        "starts": {"2026-12-15": {"measurement": value}},
                    }
                )
        for month, day in (
            ("2026-13", "2026-12-01"),
            ("2026-12", "2026-11-30"),
            ("2026-12", "2026-12-33"),
            ("2026-12", None),
        ):
            with self.subTest(month=month, day=day), self.assertRaises(vol.Invalid):
                COST_HISTORY_SCHEMA(
                    {
                        **base,
                        "archived_months": {month: {"priced": 60}},
                        "first_archived_day": day,
                    }
                )

    def test_island_uses_supplied_power_including_peaks_at_the_applicable_price(self):
        self.load.vse = SimpleNamespace(accounting=Mock())
        self.load.workspace["energy_costs"].update(
            use_imported_feed=True, fixed_buy_price=0.99
        )
        self.load.accounting_prices.return_value = (
            self.price(0, 30, 0.20),
            self.price(30, 60, 0.40),
        )
        costs = EnergyCosts(self.hass, self.entry, self.load)
        # No grid or house counters are available. The backup sensor sees
        # a ramp from 600 W to 3000 W, crossing the tariff boundary at 1800 W.
        costs.update(self.start, 600, UTC, island=True)
        end = self.start + timedelta(seconds=60)
        costs.update(end, 3000, UTC, island=True)
        expected = (1.2 * 0.20 + 2.4 * 0.40) / 120
        self.load.vse.accounting.assert_not_called()
        self.assertEqual(costs.island_status, "active")
        details = costs.savings_details(end, UTC)
        self.assertEqual(details["first_day"], "2026-12-12")
        self.assertAlmostEqual(details["months"][0]["total_saving"], expected)
        self.assertEqual(details["months"][0]["reference_net"], 0)
        self.assertEqual(details["months"][0]["import_cost"], 0)
        self.assertEqual(details["months"][0]["feed_credit"], 0)
        for row in costs.snapshot(end, UTC)["periods"].values():
            self.assertAlmostEqual(row["pv_saving"], expected)
            self.assertAlmostEqual(row["total_saving"], expected)
            self.assertEqual(row["imported"], 0)
            self.assertEqual(row["exported"], 0)
            self.assertEqual(row["cost"], 0)
            self.assertIsNone(row["shift_saving"])
            self.assertTrue(row["estimated_house"])
            self.assertFalse(row["estimated_grid"])
        self.assertFalse(costs.data["flows"])
        self.assertFalse(costs.runs)
        self.assertAlmostEqual(
            costs.lifetime_values()["lifetime_comparable_saving"], expected
        )
        self.assertAlmostEqual(
            costs.lifetime_values()["lifetime_total_saving"], expected
        )
        self.assertAlmostEqual(
            costs.export_history()["days"]["2026-12-12"]["reference"], expected
        )
        costs.store.async_delay_save.assert_called()

    def test_island_repeated_reading_missing_power_and_missing_price(self):
        self.load.workspace["energy_costs"] = {"enabled": True, "grid_source": "power"}
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 60, 0.30),
            self.price(180, 240, 0),
        )

        def feed(t, power, report=None):
            now = self.start + timedelta(seconds=t)
            costs.update(
                now, power, UTC, grid_power=2000, island=True, house_reported=report
            )
            return costs.snapshot(now, UTC)["periods"]["today"]

        feed(-1, 1200, self.start - timedelta(seconds=8))
        self.assertEqual(costs.island_status, "waiting")
        feed(0, 1200)
        self.assertIsNone(feed(30, 1200, self.start)["pv_saving"])
        self.assertAlmostEqual(feed(60, 1200)["pv_saving"], 0.006)
        self.assertAlmostEqual(feed(120, 1200)["total_saving"], 0.006)
        self.assertEqual(costs.island_status, "missing_price")
        feed(150, None)
        self.assertEqual(costs.island_status, "missing_house")
        feed(180, 1200)
        day = feed(240, 1200)
        self.assertEqual(costs.island_status, "active")
        self.assertAlmostEqual(day["pv_saving"], 0.006)
        self.assertAlmostEqual(day["coverage"], 50)
        self.assertFalse(day["estimated_grid"])
        self.assertEqual(day["cost"], 0)

    def test_island_fallback_house_counter_and_return_do_not_bridge_supply_modes(self):
        self.load.workspace["energy_costs"]["fixed_buy_price"] = 0.25
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(costs, 0, imported=10, house=19)
        self.tick(costs, 60, imported=11, house=21)
        costs.pause()

        def sample(t, kwh, power=None):
            now = self.start + timedelta(seconds=t)
            self.state("sensor.house", kwh, "kWh")
            self.hass.states["sensor.house"].last_reported = now
            costs.update(now, power, UTC, island=True)
            return costs.snapshot(now, UTC)["periods"]["today"]

        sample(90, 23)
        day = sample(150, 23.5)
        self.assertAlmostEqual(day["pv_saving"], 0.375)
        self.assertFalse(day["estimated_house"])
        sample(160, 24, 600)
        day = sample(220, 25, 600)
        self.assertAlmostEqual(day["pv_saving"], 0.3775)
        costs.pause()
        # Grid meters may have come back while the house was still islanded.
        self.state("sensor.import", 50, "kWh")
        self.state("sensor.export", 7, "kWh")
        for state in self.hass.states.values():
            state.last_reported = self.start + timedelta(seconds=210)
        costs.update(self.start + timedelta(seconds=230), None, UTC)
        self.tick(costs, 240, imported=51, exported=8, house=26)
        day = self.tick(costs, 300, imported=52, exported=8, house=27)
        self.assertAlmostEqual(day["total_saving"], 0.3775)
        self.assertAlmostEqual(day["imported"], 2)
        self.assertAlmostEqual(day["exported"], 0)
        self.assertAlmostEqual(day["cost"], 0.5)
        self.assertIsNone(costs.island_status)

    def test_island_savings_split_at_midnight_and_restart_after_gap(self):
        self.start = self.start.replace(hour=23, minute=59, second=30)
        self.load.workspace["energy_costs"]["fixed_buy_price"] = 0.30
        costs = EnergyCosts(self.hass, self.entry, self.load)
        for t in (0, 60, 181, 241):
            now = self.start + timedelta(seconds=t)
            costs.update(now, 1200, UTC, island=True)
        self.assertAlmostEqual(
            costs.snapshot(now, UTC)["periods"]["today"]["pv_saving"], 0.009
        )
        self.assertAlmostEqual(costs.lifetime_values()["lifetime_pv_saving"], 0.012)
        self.assertAlmostEqual(costs.lifetime_values()["lifetime_cost"], 0)

    def test_aging_out_daily_details_preserves_cumulative_values(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        costs.data["days"]["2025-01-01"] = {
            "priced": 60, "reference_seconds": 60, "import_cost": 1,
            "reference_net": 1, "reference": 3, "shift": -1, "comparisons": 1,
        }
        before = costs.lifetime_values()
        costs._today = self.start.date()
        costs._prune(self.start.timestamp())
        self.assertFalse(costs.data["days"])
        self.assertEqual(costs.lifetime_values(), before)
        self.assertEqual(before["lifetime_total_saving"], 1)
        self.assertEqual(before["lifetime_shift_saving"], -1)

    def test_tariff_boundary_and_missing_tariff_are_treated_separately(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 60, 0.10),
            self.price(60, 90, 0.30),
        )
        self.tick(costs, 30)
        day = self.tick(costs, 90, imported=1.2, exported=0.6, house=1.8)
        self.assertAlmostEqual(day["import_cost"], 0.24)
        self.assertAlmostEqual(day["feed_credit"], 0.03)
        self.assertAlmostEqual(day["cost"], 0.21)
        self.assertAlmostEqual(day["pv_saving"], 0.15)
        self.assertIsNone(day["shift_saving"])

        day = self.tick(costs, 120, imported=2, exported=0.6, house=2.6)
        self.assertAlmostEqual(day["imported"], 2)
        self.assertAlmostEqual(day["cost"], 0.21)
        self.assertEqual(day["coverage"], 50)
        self.assertAlmostEqual(day["total_saving"], 0.15)

    def test_delayed_load_comparison_uses_earliest_booked_interval(self):
        self.load.workspace["energy_costs"] = {
            "enabled": True,
            "feed_price": 0.05,
            "fixed_buy_price": 0.30,
        }
        costs = EnergyCosts(self.hass, self.entry, self.load)
        for seconds in (0, 60, 120):
            now = self.start + timedelta(seconds=seconds)
            costs.update(now, None, UTC, grid_power=1000)
        self.assertNotIn("savings", costs.snapshot(now, UTC)["starts"])
        actual = self.start.timestamp() + 60
        costs._compare(
            {
                "name": "Boiler",
                "start": actual,
                "reference": self.start.timestamp(),
                "offset": -1,
                "profile": {str(int(actual // 60)): 0.01},
            }
        )
        self.assertEqual(
            costs.snapshot(now, UTC)["starts"]["savings"], "2026-12-12T00:00:00"
        )

    def test_load_comparison_accounts_for_lost_export_and_never_counts_it_twice(self):
        self.load.managed.active = [
            {
                "id": "ev",
                "name": "Wallbox",
                "switch": "switch.ev",
                "cost_energy": "sensor.ev",
                "cost_reference_time": "00:00",
            }
        ]
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 60, 0.30),
            self.price(60, 120, 0.10),
        )
        self.state("switch.ev", "off")
        self.tick(costs, 0)
        self.tick(costs, 60, exported=1)

        self.state("switch.ev", "on")
        self.load.commands["switch.ev"] = SimpleNamespace(
            target="on", confirmed=True, sent_at=self.start + timedelta(seconds=60)
        )
        self.load.managed.status["ev"] = {"rule_id": "go", "action": "on"}
        self.tick(costs, 65, exported=1)

        self.state("switch.ev", "off")
        day = self.tick(costs, 120, imported=1, exported=1, house=1, energy=1)
        self.assertAlmostEqual(day["cost"], 0.05)
        self.assertAlmostEqual(day["pv_saving"], 0.30)
        self.assertAlmostEqual(day["shift_saving"], -0.05)
        self.assertAlmostEqual(day["total_saving"], 0.25)
        self.assertAlmostEqual(day["events"][0]["saved"], -0.05)

    def test_vse_uses_historical_import_and_feed_rates_in_same_meter_sample(self):
        self.load.vse = SimpleNamespace(accounting=Mock(return_value=(
            self.price(0, 30, 0.03), self.price(30, 60, 0.09),
        )))
        self.load.workspace["energy_costs"].update(use_imported_feed=True, fixed_buy_price=0.99)
        self.load.accounting_prices.return_value = (self.price(0, 60, 0.30),)
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(costs, 0)
        day = self.tick(costs, 60, imported=1, exported=1, house=2)
        self.assertAlmostEqual(day["import_cost"], 0.30)
        self.assertAlmostEqual(day["feed_credit"], 0.06)
        self.assertTrue(day["estimated_tariff"])
        self.load.vse.accounting.return_value = ()
        self.load.accounting_prices.return_value = (self.price(60, 120, 0.40),)
        day = self.tick(costs, 120, imported=2, exported=2, house=4)
        self.assertAlmostEqual(day["import_cost"], 0.70)
        self.assertAlmostEqual(day["feed_credit"], 0.11)

    def test_reset_and_gap_do_not_charge_an_unknown_delta(self):
        self.load.workspace["energy_costs"]["fixed_buy_price"] = 0.20
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(costs, 0, imported=99)
        self.assertIsNone(self.tick(costs, 20, imported=0.1)["cost"])
        day = self.tick(costs, 40, imported=1.1, house=1)
        self.assertAlmostEqual(day["cost"], 0.2)
        day = self.tick(costs, 190, imported=5.1, house=5)
        self.assertAlmostEqual(day["cost"], 0.2)
        self.assertAlmostEqual(day["coverage"], 20 / 190 * 100)
        costs.store.async_delay_save.assert_called()

    def test_power_crossing_prices_each_direction_at_its_own_tariff(self):
        self.load.workspace["energy_costs"]["grid_source"] = "power"
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 30, 0.40), self.price(30, 60, 0.90),
        )
        costs.update(self.start, None, UTC, grid_power=1000)
        end = self.start + timedelta(minutes=1)
        costs.update(end, None, UTC, grid_power=-1000)
        day = costs.snapshot(end, UTC)["periods"]["today"]
        unit = 1 / 240
        self.assertAlmostEqual(day["imported"], unit)
        self.assertAlmostEqual(day["exported"], unit)
        self.assertAlmostEqual(day["import_cost"], unit * 0.40)
        self.assertAlmostEqual(day["feed_credit"], unit * 0.05)
        self.assertTrue(day["estimated_grid"])

    def test_power_gaps_are_left_unpriced(self):
        self.load.workspace["energy_costs"] = {"enabled": True, "fixed_buy_price": 0.20, "feed_price": 0.05}
        costs = EnergyCosts(self.hass, self.entry, self.load)
        for seconds, power in ((0, 1000), (5, None), (10, 1000), (150, 1000), (160, 1000)):
            end = self.start + timedelta(seconds=seconds)
            costs.update(end, None, UTC, grid_power=power)
        day = costs.snapshot(end, UTC)["periods"]["today"]
        self.assertAlmostEqual(day["imported"], 10 / 3600)
        self.assertAlmostEqual(day["import_cost"], 0.20 * 10 / 3600)
        self.assertEqual(day["exported"], 0.0)
        self.assertEqual(day["coverage"], 100 * 10 / 160)

    def test_costs_are_split_at_midnight(self):
        self.start = datetime(2026, 12, 12, 23, 59, 30, tzinfo=UTC)
        self.load.workspace["energy_costs"]["fixed_buy_price"] = 0.20
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(costs, 0)
        self.tick(costs, 60, imported=2, house=2)
        report = costs.snapshot(self.start + timedelta(seconds=60), UTC)["periods"]
        self.assertAlmostEqual(report["today"]["cost"], 0.2)
        self.assertAlmostEqual(report["month"]["cost"], 0.4)
        self.assertEqual(report["today"]["starts"]["savings"], "2026-12-13T00:00:00")
        self.assertEqual(report["month"]["starts"]["savings"], "2026-12-12T23:59:30")

    def test_repeated_poll_does_not_fill_a_ten_minute_counter_gap(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 300, 0.1),
            self.price(300, 900, 0.4),
        )
        self.tick(costs, 0)
        for second in range(5, 600, 5):
            costs.update(self.start + timedelta(seconds=second), None, UTC)
        day = self.tick(costs, 600, imported=1, house=1)
        self.assertEqual(day["coverage"], 0)
        self.assertIsNone(day["cost"])
        day = self.tick(costs, 660, imported=1.1, house=1.1)
        self.assertAlmostEqual(day["cost"], 0.04)
        self.assertAlmostEqual(day["coverage"], 100 / 11)

    def test_meter_report_time_not_poll_time_controls_tariff_split(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 30, 0.1),
            self.price(30, 120, 0.4),
        )
        self.tick(costs, 0)
        for second in range(5, 60, 5):
            costs.update(self.start + timedelta(seconds=second), None, UTC)
        # Same value with a fresh timestamp is a valid export report.
        day = self.tick(costs, 60, imported=0.1, house=0.1)
        self.assertAlmostEqual(day["cost"], 0.025)
        self.assertTrue(day["estimated_tariff"])
        self.assertEqual(day["coverage"], 100)
        self.assertEqual(day["price_coverage"], 100)

    def test_staggered_meters_keep_each_delta_on_its_own_timeline(self):
        self.load.workspace["energy_costs"].pop("house_energy")
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.load.accounting_prices.return_value = (
            self.price(0, 30, 0.1),
            self.price(30, 120, 0.4),
        )
        self.tick(costs, 0)
        for second, entity, value in [
            (30, "sensor.import", 100),
            (45, "sensor.export", 0),
            (60, "sensor.import", 300),
            (90, "sensor.export", 0.3),
        ]:
            now = self.start + timedelta(seconds=second)
            self.hass.states[entity].state = str(value)
            self.hass.states[entity].last_reported = now
            costs.update(now, None, UTC)
        day = costs.snapshot(now, UTC)["periods"]["today"]
        self.assertAlmostEqual(day["imported"], 0.3)
        self.assertAlmostEqual(day["exported"], 0.1)
        self.assertAlmostEqual(day["cost"], 0.085)
        self.assertAlmostEqual(day["coverage"], 100 * 60 / 90)

    def test_only_a_used_direction_requires_its_tariff(self):
        for watts, buy, sell, expected in (
            (60000, None, 0.1, None),
            (60000, 0, None, 0),
            (60000, 0.30, None, 0.30),
            (-60000, 0.3, None, None),
            (-60000, None, 0, 0),
            (-60000, None, 0.15, -0.15),
        ):
            with self.subTest(watts=watts, buy=buy, sell=sell):
                self.load.workspace["energy_costs"] = {
                    "enabled": True,
                    "feed_price": sell,
                    "fixed_buy_price": buy,
                }
                costs = EnergyCosts(self.hass, self.entry, self.load)
                costs.update(self.start, None, UTC, grid_power=watts)
                end = self.start + timedelta(seconds=60)
                costs.update(end, None, UTC, grid_power=watts)
                day = costs.snapshot(end, UTC)["periods"]["today"]
                self.assertEqual(day["cost"], expected)
                self.assertEqual(costs.lifetime_values()["lifetime_cost"], expected)
                self.assertEqual(day["price_coverage"], 0 if expected is None else 100)
                self.assertEqual(day["missing_buy"], watts > 0 and buy is None)
                self.assertEqual(day["missing_sell"], watts < 0 and sell is None)

    def test_partial_amount_counts_only_the_energy_with_a_price(self):
        costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(costs, 0)
        day = self.tick(costs, 60, imported=3, exported=1)
        self.assertAlmostEqual(day["cost"], -0.05)
        self.assertEqual(day["price_coverage"], 25)
        self.assertTrue(day["missing_buy"])
        self.assertEqual(costs.lifetime_values()["lifetime_price_coverage"], 25)

    def test_comparable_saving_survives_a_gap_and_archiving(self):
        self.load.workspace["energy_costs"] = {
            "enabled": True,
            "feed_price": 0.05,
            "fixed_buy_price": 0.30,
        }
        costs = EnergyCosts(self.hass, self.entry, self.load)
        for seconds, house in ((0, None), (60, 60000), (120, 60000)):
            costs.update(
                self.start + timedelta(seconds=seconds), house, UTC, grid_power=30000
            )
        before = costs.lifetime_values()
        self.assertIsNone(before["lifetime_total_saving"])
        self.assertAlmostEqual(before["lifetime_comparable_saving"], 0.15)
        self.assertEqual(before["lifetime_reference_coverage"], 50)
        costs._today = (self.start + timedelta(days=402)).date()
        costs._prune(self.start.timestamp())
        self.assertEqual(before, costs.lifetime_values())

    def test_export_compacts_old_402_day_backup_without_changing_totals(self):
        import voluptuous as vol

        from custom_components.open_hems.energy_costs import COST_HISTORY_SCHEMA

        costs = EnergyCosts(self.hass, self.entry, self.load)
        costs.data["days"] = {
            (self.start.date() - timedelta(days=n)).isoformat(): {
                "priced": 60,
                "import_cost": 10,
                "reference_seconds": 60,
                "reference_net": 10,
                "reference": 15,
                "shift": 1,
                "comparisons": 1,
            }
            for n in range(402)
        }
        before = costs.lifetime_values()
        legacy = {
            "version": 1,
            "days": costs.data["days"],
            "events": [],
            "archived": {},
        }
        exported = costs.export_history()
        self.assertEqual(len(exported["days"]), 401)
        self.assertEqual(len(costs.data["days"]), 402)
        self.assertEqual(COST_HISTORY_SCHEMA(legacy), exported)
        self.assertEqual(COST_HISTORY_SCHEMA(exported), exported)
        costs.data.update(exported)
        self.assertEqual(costs.lifetime_values(), before)
        with self.assertRaises(vol.Invalid):
            COST_HISTORY_SCHEMA(
                {**legacy, "days": {**legacy["days"], "2020-01-01": {}}}
            )
