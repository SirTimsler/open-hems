"""Counterfactual bills with measured grid, house, solar and battery data."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from homeassistant.util import dt as dt_util

from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.energy_costs import COST_HISTORY_SCHEMA, EnergyCosts
from custom_components.open_hems.load_management import PriceSlot
from custom_components.open_hems.settings import _snapshot, _validated
from tests.test_open_hems import HomeAssistantTestCase


class EconomicComparison(TestCase):
    def setUp(self):
        self.start = datetime(2027, 1, 1, 23, tzinfo=UTC)
        self.states = {}
        self.hass = SimpleNamespace(states=self.states)
        self.entry = SimpleNamespace(entry_id="test")
        self.config = {
            "enabled": True,
            "import_energy": "sensor.buy",
            "export_energy": "sensor.sell",
            "house_energy": "sensor.use",
            "feed_price": 0.05,
        }
        self.load = SimpleNamespace(
            workspace={
                "energy_costs": self.config,
                "island": {"capacity_kwh": 10, "reserve_soc": 10},
            },
            managed=SimpleNamespace(active=[], status={}),
            battery_cycle=SimpleNamespace(active=True),
            vse=None,
            commands={},
            accounting_prices=Mock(),
        )
        self.enterContext(
            patch(
                "custom_components.open_hems.energy_costs.costs_store",
                return_value=Mock(),
            )
        )
        self.tariffs(0.20, 0.30)
        self.costs = EnergyCosts(self.hass, self.entry, self.load)

    def tariffs(self, first, second):
        change = self.start + timedelta(hours=1)
        self.load.accounting_prices.return_value = [
            PriceSlot(self.start, change, first),
            PriceSlot(change, change + timedelta(hours=2), second),
        ]

    def tick(self, minute, *, house=0, buy=0, sell=0, soc=20, pv=0, **kwargs):
        self.now = self.start + timedelta(minutes=minute)
        for name, kwh in (("buy", buy), ("sell", sell), ("use", house)):
            self.states["sensor." + name] = SimpleNamespace(
                state=str(kwh),
                attributes={"unit_of_measurement": "kWh"},
                last_reported=self.now,
            )
        self.costs.update(self.now, None, UTC, soc=soc, pv_power=pv, **kwargs)

    def discharge_later(self):
        for m in range(121):
            self.tick(m, house=m / 60, buy=min(m, 60) / 60, soc=20 - max(0, m - 60) / 6)
            if m == 60:
                self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 1)
                self.assertAlmostEqual(
                    self.costs.lifetime_values()["lifetime_hems_saving"], 0
                )

    def test_shift_discharge_to_high_rate_across_midnight(self):
        self.discharge_later()
        values = self.costs.lifetime_values()
        self.assertAlmostEqual(values["lifetime_cost"], 0.2)
        self.assertAlmostEqual(values["lifetime_total_saving"], 0.30)
        self.assertAlmostEqual(values["lifetime_hems_saving"], 0.10)
        self.assertIsNone(values["lifetime_shift_saving"])
        periods = self.costs.snapshot(self.now, UTC)["periods"]
        self.assertAlmostEqual(periods["today"]["hems_saving"], 0.1)
        self.assertAlmostEqual(periods["month"]["hems_saving"], 0.1)
        row = self.costs.savings_details(self.now, UTC)["months"][0]
        self.assertAlmostEqual(row["hems_saving"], 0.1)
        self.assertAlmostEqual(row["stock"], 0)
        self.assertEqual(row["starts"]["comparison"], "2027-01-01T23:00:00")

    def test_same_measured_pv_and_storage_earn_no_control_credit(self):
        # Both systems use the same solar power and charge their battery.
        self.tick(0, pv=1800)
        for m in range(1, 61):
            self.tick(m, house=0.8 * m / 60, soc=20 + m / 6, pv=1800)
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 3)
        self.assertAlmostEqual(
            self.costs.lifetime_values()["lifetime_total_saving"], 0.16
        )
        self.assertEqual(self.costs.lifetime_values()["lifetime_hems_saving"], 0)

    def test_more_expensive_operation_and_missing_soc(self):
        self.tariffs(0.3, 0.2)
        self.discharge_later()
        self.assertAlmostEqual(
            self.costs.lifetime_values()["lifetime_hems_saving"], -0.10
        )
        self.tick(121, house=2.1, buy=1.1, soc=None)
        self.assertEqual(self.costs.comparison.status, "missing")
        self.assertNotIn("comparison", self.costs.data)
        self.assertAlmostEqual(
            self.costs.lifetime_values()["lifetime_hems_saving"], -0.10
        )
        self.assertAlmostEqual(self.costs.lifetime_values()["lifetime_cost"], 0.32)

    def test_charge_and_discharge_limits_dc_conversion_and_export(self):
        self.config.update(
            comparison_charge_w=600,
            comparison_discharge_w=300,
            comparison_min_soc=20,
            comparison_value=0.15,
        )
        self.costs = EnergyCosts(self.hass, self.entry, self.load)
        for m in range(2):
            self.tick(
                m,
                house=m * 0.008,
                sell=m * 0.008,
                pv=1800,
                battery_efficiency=0.9,
                inverter_efficiency=0.8,
            )
        # 30 Wh DC - 10 Wh DC house - 10 Wh charging = 8 Wh exported AC.
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 2.009)
        row = self.costs.savings_details(self.now, UTC)["months"][0]
        self.assertAlmostEqual(row["virtual_cost"], -0.008 * 0.05)
        self.assertAlmostEqual(row["stock"], -0.009 * 0.15)
        for m in (2, 3):
            self.tick(
                m,
                house=0.008 + 0.02 * (m - 1),
                sell=0.008,
                buy=0.02 * (m - 1),
                pv=0,
                battery_efficiency=0.9,
                inverter_efficiency=0.8,
            )
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 2)
        self.assertAlmostEqual(
            self.costs.savings_details(self.now, UTC)["months"][0]["stock"], 0
        )

    def test_delayed_load_start_replays_battery_without_double_credit(self):
        self.start = self.start.replace(hour=0)
        # A shift alone would save 10 Rp. The virtual battery already covers
        # the earlier start, so both systems ultimately buy the same kWh.
        self.load.managed.active = [
            {
                "id": "ev",
                "name": "EV",
                "cost_reference_time": "00:00",
                "switch": "switch.ev",
                "cost_energy": "sensor.ev",
            }
        ]
        self.costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tariffs(0.30, 0.20)
        for m in range(121):
            at = self.start + timedelta(minutes=m)
            self.states["sensor.ev"] = SimpleNamespace(
                state=str(max(0, m - 60) / 60),
                attributes={"unit_of_measurement": "kWh"},
                last_reported=at,
            )
            self.states["switch.ev"] = SimpleNamespace(
                state="on" if 60 < m < 120 else "off", last_changed=at
            )
            if m == 61:
                self.load.commands["switch.ev"] = SimpleNamespace(
                    target="on", confirmed=True, sent_at=at - timedelta(minutes=1)
                )
                self.load.managed.status["ev"] = {"rule_id": "charge", "action": "on"}
            # 1 kWh base load in the second hour, plus the actual EV run.
            kwh = max(0, m - 60) / 60
            self.tick(m, house=2 * kwh, buy=kwh, soc=20 - 10 * kwh)
        self.assertEqual(len(self.costs.data["events"]), 1)
        row = self.costs.savings_details(self.now, UTC)["months"][0]
        self.assertAlmostEqual(row["shift_saving"], 0.10)
        self.assertAlmostEqual(row["hems_saving"], 0)
        self.assertAlmostEqual(row["total_saving"], 0.30)
        self.assertAlmostEqual(row["virtual_cost"], 0.20)
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 1)

    def test_restore_checkpoint_and_reject_impossible_or_stale_values(self):
        import voluptuous as vol

        self.tick(0)
        self.tick(1, house=0.2, buy=0.2)
        history = json.loads(json.dumps(self.costs.export_history()))
        self.costs = EnergyCosts(self.hass, self.entry, self.load)
        self.costs.data.update(COST_HISTORY_SCHEMA(history))
        self.tick(1, house=0.2, buy=0.2)
        self.tick(2, house=0.3, buy=0.3)
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 1.7)
        for bad in (11, -1, True, float("nan")):
            history["comparison"]["energy"] = bad
            with self.assertRaises(vol.Invalid):
                COST_HISTORY_SCHEMA(history)
        self.tick(8, house=0.3, buy=0.3)
        self.assertNotIn("comparison", self.costs.data)
        self.assertEqual(self.costs.comparison.status, "waiting")
        self.tick(9, house=0.4, buy=0.4)
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 1.9)

    def test_tariff_gap_then_automatic_control_off_keeps_cost_meter_running(self):
        self.load.accounting_prices.return_value = ()
        self.tick(0)
        self.tick(1, buy=0.1, house=0.1)
        self.assertEqual(self.costs.comparison.status, "tariff")
        self.assertIsNone(self.costs.lifetime_values()["lifetime_hems_saving"])
        self.tariffs(0.2, 0.3)
        self.tick(2, buy=0.2, house=0.2)
        self.load.battery_cycle.active = False
        self.tick(3, buy=0.3, house=0.3)
        self.assertAlmostEqual(self.costs.lifetime_values()["lifetime_cost"], 0.04)
        self.assertAlmostEqual(self.costs.lifetime_values()["lifetime_hems_saving"], 0)
        self.assertNotIn("comparison", self.costs.data)
        self.assertEqual(
            self.costs.snapshot(self.now, UTC)["periods"]["today"]["model_coverage"], 50
        )

    def test_month_boundary_keeps_opening_energy_and_archive(self):
        self.start = self.start.replace(day=31)
        self.tariffs(0.20, 0.30)
        self.discharge_later()
        rows = self.costs.savings_details(self.now, UTC)["months"]
        self.assertEqual([r["month"] for r in rows], ["2027-02", "2027-01"])
        self.assertAlmostEqual(rows[1]["stock"], 0.2)
        self.assertAlmostEqual(rows[0]["stock"], -0.2)
        self.assertAlmostEqual(rows[1]["hems_saving"], 0)
        self.assertAlmostEqual(rows[0]["hems_saving"], 0.1)
        later = self.now + timedelta(days=405)
        self.costs._today = later.date()
        self.costs._prune(later.timestamp())
        history = self.costs.export_history()
        self.assertEqual(history["days"], {})
        self.assertEqual(
            history["starts"]["2027-02"]["comparison"], "2027-02-01T00:00:00"
        )
        self.assertAlmostEqual(
            self.costs.lifetime_values()["lifetime_hems_saving"], 0.1
        )

    def test_staggered_meter_prices_previous_efficiency_at_its_own_time(self):
        self.tick(0)
        self.tick(1, house=0.1, buy=0.1)
        # The house counter reports only at minute 3. The factors in the two
        # intervening minutes must remain distinct.
        self.states["sensor.buy"].last_reported = self.start + timedelta(minutes=2)
        self.states["sensor.buy"].state = ".2"
        self.costs.update(
            self.start + timedelta(minutes=2),
            None,
            UTC,
            soc=20,
            pv_power=0,
            battery_efficiency=0.5,
        )
        self.tick(3, house=0.3, buy=0.3)
        self.assertAlmostEqual(self.costs.data["comparison"]["energy"], 1.6)

    def test_no_credit_for_island_or_unknown_pv(self):
        self.tick(0, pv=None)
        self.tick(1, pv=None, house=0.1)
        self.assertIsNone(self.costs.lifetime_values()["lifetime_hems_saving"])
        self.tick(2, island=True, house=0.1)
        self.tick(3, island=True, house=0.2)
        self.assertIsNone(self.costs.lifetime_values()["lifetime_hems_saving"])
        self.assertAlmostEqual(
            self.costs.lifetime_values()["lifetime_total_saving"], 0.04
        )
        self.assertNotIn("comparison", self.costs.data)


class ComparisonIntegration(HomeAssistantTestCase):
    async def test_signed_power_and_persistent_comparison_after_reload(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "energy_costs": {
                "enabled": True,
                "comparison_mode": "on",
                "feed_price": 0.05,
                "fixed_buy_price": 0.3,
                "comparison_value": 0.2,
            },
            "island": {"capacity_kwh": 10, "reserve_soc": 10, "efficiency": 100},
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        start = dt_util.utcnow() + timedelta(minutes=5)
        for m in range(3):
            at = start + timedelta(minutes=m)
            with patch.object(dt_util, "utcnow", return_value=at):
                for name, value, unit in (
                    ("test_grid", -6000, "W"),
                    ("test_pv", 0, "W"),
                    ("test_battery", 0, "W"),
                    ("soc", 20, "%"),
                ):
                    self.hass.states.async_set(
                        "sensor." + name,
                        value,
                        {"unit_of_measurement": unit},
                        timestamp=at.timestamp(),
                    )
                c = self.hass.data[DOMAIN][entry.entry_id]
                await c.async_refresh()
                self.assertTrue(c.last_update_success)
                if m == 1:
                    self.assertTrue(
                        await self.hass.config_entries.async_reload(entry.entry_id)
                    )
        self.assertAlmostEqual(c.data["lifetime_hems_saving"], -0.02)
        self.assertAlmostEqual(c.energy_costs.data["comparison"]["energy"], 1.8)
        self.assertAlmostEqual(c.data["lifetime_total_saving"], 0)
