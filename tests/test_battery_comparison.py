"""Counterfactual bills with measured grid, house, solar and battery data."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util

from custom_components.open_hems.battery_rules import BatteryPlan
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.energy_costs import COST_HISTORY_SCHEMA, EnergyCosts
from custom_components.open_hems.load_management import PriceSlot
from custom_components.open_hems.rule_replay import simulate, snapshot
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

    def test_replay_uses_original_tariff_and_rule_after_reload(self):
        self.load.workspace["battery_rules"] = [
            {
                "id": "night",
                "enabled": True,
                "priority": 90,
                "name": "Private rule",
                "action": "mode",
                "target": "hold",
                "conditions": [],
            },
            {
                "id": "fallback",
                "enabled": True,
                "priority": 50,
                "name": "Alternative",
                "action": "mode",
                "target": "automatic",
                "conditions": [],
            },
        ]
        plan = BatteryPlan(reasons={"night": None, "fallback": "device_rule_priority"})
        self.load.battery_cycle.plan = plan
        self.load.battery_cycle.command_status = None
        self.costs = EnergyCosts(self.hass, self.entry, self.load)
        token = self.costs.replay.battery["night"]["id"]
        for minute in range(121):
            if minute == 60:
                plan.reasons = {"night": "battery_rule_outside_time", "fallback": None}
            self.tick(
                minute,
                house=minute / 60,
                buy=min(60, minute) / 60,
                soc=20 - max(0, minute - 60) / 6,
            )
        saved = json.loads(json.dumps(self.costs.data))
        self.assertNotIn("Private rule", json.dumps(saved))
        self.assertNotIn(
            "_frames", json.dumps(self.costs.savings_details(self.now, UTC))
        )
        self.assertFalse(self.load.commands)
        self.load.workspace["battery_rules"].clear()
        self.tariffs(0.90, 0.05)
        restored = EnergyCosts(self.hass, self.entry, self.load)
        restored.data.update(saved)
        frames, moves = snapshot(
            restored.diagnostics.rows, self.start.date(), self.now.date(), self.now, UTC
        )
        self.assertEqual(len(frames), 24)
        result = simulate(frames, moves, token, UTC)
        self.assertAlmostEqual(result["saving"], 0.10)
        self.assertAlmostEqual(result["actual"], 0.20)
        self.assertAlmostEqual(result["changed"], 3600)
        self.assertEqual(restored.data, self.costs.data)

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
        self.load.workspace["rules"] = [
            {
                "id": "charge",
                "priority": 17,
                "name": "Start EV",
                "enabled": True,
                "action": "on",
            }
        ]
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

        intervals = self.costs.diagnostics.details("2027-01-01", self.now, UTC)
        self.assertAlmostEqual(sum(item["saving"] for item in intervals), 0)
        self.assertAlmostEqual(sum(item["load_delta"] for item in intervals), 0)
        self.assertAlmostEqual(
            sum(item.get("outside_shift", 0) for item in intervals), 0
        )
        self.assertEqual(len(intervals), 8)
        self.assertNotIn("switch.ev", json.dumps(intervals))
        self.assertEqual(intervals[0]["load_priorities"], [17])
        self.assertNotIn("_frames", json.dumps(intervals))
        self.assertNotIn("_shifts", json.dumps(intervals))
        frames, shifts = snapshot(
            self.costs.diagnostics.rows, self.now.date(), self.now.date(), self.now, UTC
        )
        result = simulate(frames, shifts, self.costs.replay.loads["charge"]["id"], UTC)
        self.assertAlmostEqual(result["saving"], 0)
        self.assertAlmostEqual(result["with_rule"], 0.2)
        self.assertIn("usual", result["warnings"])

    def test_small_differences_are_grouped_without_changing_the_balance(self):
        diag = self.costs.diagnostics
        at = int(self.start.timestamp())
        values = [-0.003, 0.002, -0.01, 0.01, 0, -0.0099, 0.0099]
        rows = {
            str(at + i * 900): {
                "start": at + i * 900,
                "end": at + (i + 1) * 900,
                "outside_shift": value,
            }
            for i, value in enumerate(values)
        }
        now = self.start + timedelta(hours=2)
        days = diag.days(now, UTC, rows)
        self.assertEqual(days["2027-01-01"]["negative"], 1)
        self.assertEqual(days["2027-01-02"]["negative"], 0)
        self.assertAlmostEqual(sum(day["saving"] for day in days.values()), -0.001)
        detail = diag.details("2027-01-01", now, UTC, rows)
        self.assertEqual([r["saving"] for r in detail if not r["minor"]], [-0.01, 0.01])
        self.assertAlmostEqual(sum(r["saving"] for r in detail if r["minor"]), -0.001)
        self.assertTrue(all("minor" not in row for row in rows.values()))

    def test_quarters_sum_to_ledger_and_expire_separately(self):
        self.load.log = SimpleNamespace(cost_decision={}, add=Mock())
        self.tariffs(0.3, 0.2)
        self.discharge_later()
        diag = self.costs.diagnostics
        days = diag.days(self.now, UTC)
        self.assertEqual(days["2027-01-02"]["negative"], 4)
        self.assertAlmostEqual(sum(d["saving"] for d in days.values()), -0.10)
        rows = diag.details("2027-01-02", self.now, UTC)
        self.assertEqual(rows[0]["driver"], "stock")
        for row in rows:
            self.assertAlmostEqual(row["saving"], -0.025)
            self.assertAlmostEqual(row["virtual_cost"], 0.05)
            self.assertAlmostEqual(row["actual"], 0)
            self.assertAlmostEqual(row["import_delta"], 0.05)
            self.assertAlmostEqual(row["stock"], -0.075)
        calls = self.load.log.add.call_args_list
        self.assertEqual(len(calls), 8)
        self.assertEqual(calls[-1].args[1], "cost_interval")
        self.assertAlmostEqual(calls[-1].kwargs["saving"], -0.025)
        self.assertNotIn("cost_intervals", self.costs.export_history())
        restored = EnergyCosts(self.hass, self.entry, self.load)
        restored.data.update(json.loads(json.dumps(self.costs.data)))
        self.assertEqual(restored.diagnostics.days(self.now, UTC), days)
        later = self.now + timedelta(days=15)
        self.assertEqual(diag.details("2027-01-02", later, UTC), [])
        diag.flush(later.timestamp())
        self.assertFalse(diag.rows)
        self.assertAlmostEqual(
            self.costs.lifetime_values()["lifetime_hems_saving"], -0.1
        )

    def test_only_contemporaneous_forecast_and_decision_count(self):
        initial = {
            "requested": "hold",
            "reported": "automatic",
            "command": "battery_unconfirmed",
        }
        self.load.log = SimpleNamespace(cost_decision=initial, add=Mock())
        self.tick(0, pv=1000, forecast_w=1500)
        self.load.log.cost_decision = {"requested": "automatic"}
        self.tick(1, pv=1000, forecast_w=None)
        self.tick(2, pv=1000, forecast_w=4500)
        (row,) = self.costs.diagnostics.details("2027-01-01", self.now, UTC)
        self.assertEqual(row["decision"], initial)
        self.assertTrue(row["decision_changed"])
        self.assertTrue(row["unconfirmed"])
        self.assertEqual(row["seconds"], 120)
        self.assertEqual(row["forecast_seconds"], 60)
        self.assertAlmostEqual(row["pv_delta"], -0.5 / 60)
        self.assertAlmostEqual(row["matched_pv"], 1 / 60)
        self.assertAlmostEqual(row["pv"], 2 / 60)
        self.assertAlmostEqual(
            row["saving"], self.costs.lifetime_values()["lifetime_hems_saving"]
        )

    def test_next_day_forecast_requires_full_day_even_at_dst(self):
        zone = ZoneInfo("Europe/Zurich")
        now = datetime(2027, 3, 29, 1, tzinfo=UTC)
        start = datetime(2027, 3, 28, tzinfo=zone).timestamp()
        self.start = datetime.fromtimestamp(start - 60, UTC)
        self.tariffs(0.2, 0.3)
        self.tick(0, forecast_tomorrow=12, forecast_day=datetime(2027, 3, 28).date())
        self.tick(1)
        diag = self.costs.diagnostics
        self.assertNotIn("target_delta", diag.details("2027-03-27", now, zone)[0])
        for i in range(23 * 4):
            at = start + i * 900
            diag.rows[str(int(at))] = {
                "start": at,
                "end": at + 900,
                "seconds": 900,
                "pv": 0.1,
            }
        (row,) = diag.details("2027-03-27", now, zone)
        self.assertAlmostEqual(row["target_delta"], -2.8)
        self.assertAlmostEqual(row["target_pv"], 9.2)
        diag.rows[str(int(start))]["seconds"] -= 60
        self.assertNotIn("target_delta", diag.details("2027-03-27", now, zone)[0])

    def test_only_load_shift_and_no_credit_when_data_missing(self):
        self.load.battery_cycle.active = False
        self.tick(0)
        self.tick(1, buy=1, house=1)
        self.tick(2, buy=1, house=1)
        self.assertFalse(self.costs.diagnostics.days(self.now, UTC))
        at = self.start.timestamp()
        self.costs.data["flows"][str(int(at // 60) + 1)][2] = 0.10 * 60
        self.costs._compare(
            {
                "name": "Private",
                "profile": {str(int(at // 60)): 1},
                "start": at,
                "offset": 1,
                "reference": at + 60,
            }
        )
        rows = self.costs.diagnostics.details("2027-01-01", self.now, UTC)
        self.assertEqual(rows[0]["driver"], "outside_shift")
        self.assertAlmostEqual(rows[0]["saving"], -0.10)
        self.assertNotIn("Private", json.dumps(rows))
        self.assertNotIn("decision", rows[0])

    def test_minute_merge_and_export_driver(self):
        self.load.managed.active = [
            {
                "id": "ev",
                "switch": "switch.ev",
                "cost_energy": "sensor.ev",
                "cost_reference_time": "00:00",
            }
        ]
        self.costs = EnergyCosts(self.hass, self.entry, self.load)
        self.tick(0, pv=600)
        self.tick(0.5, pv=600)
        self.tick(1, pv=600)
        self.assertAlmostEqual(
            self.costs.diagnostics.details("2027-01-01", self.now, UTC)[0]["saving"],
            -0.002,
        )
        self.tick(16, pv=600, soc=100)
        self.tick(17, pv=600, soc=100, sell=0)
        rows = self.costs.diagnostics.details("2027-01-01", self.now, UTC)
        self.assertEqual(rows[1]["driver"], "credit_delta")
        self.assertAlmostEqual(
            sum(item["saving"] for item in rows),
            self.costs.lifetime_values()["lifetime_hems_saving"],
        )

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
        with patch.object(dt_util, "utcnow", return_value=at):
            await c.energy_costs.async_close()
            events = (await c.load.log.page("", "", 0))["events"]
            windows = [row for row in events if row["event"] == "cost_interval"]
            latest = {row["time"]: row for row in windows}
            self.assertAlmostEqual(sum(row["saving"] for row in latest.values()), -0.02)
            self.assertNotIn("sensor.", json.dumps(windows))
        self.assertAlmostEqual(c.data["lifetime_hems_saving"], -0.02)
        self.assertAlmostEqual(c.energy_costs.data["comparison"]["energy"], 1.8)
        self.assertAlmostEqual(c.data["lifetime_total_saving"], 0)
