"""Verify cost accounting with metered energy and explicit load comparisons."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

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
