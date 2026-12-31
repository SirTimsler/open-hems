"""Overnight battery permission, dated forecasts and the protected SOC floor."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

import homeassistant  # noqa: F401
import voluptuous as vol
from homeassistant.util import dt as dt_util

from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.load_management import next_peak_start
from custom_components.open_hems.morning_reserve import morning_reserve
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.runtime_efficiency import Efficiency, RuntimeEfficiency
from custom_components.open_hems.runtime_metrics import runtime_metrics
from custom_components.open_hems.settings import _snapshot, _validated
from custom_components.open_hems.workspace import (
    evaluate_draft_condition,
    validate_workspace,
)
from tests.test_battery_rules import HARDWARE, MODES, rule, tariff
from tests.test_open_hems import HomeAssistantTestCase
from tests.test_vse_tariffs import Book, Catalog, selection, tbw_document

ZONE = ZoneInfo("Europe/Zurich")
HOUR = timedelta(hours=1)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=ZONE).astimezone(UTC)


def night_rules() -> dict:
    return {
        "battery_cycle": {**HARDWARE, "capacity_kwh": 10},
        "battery_rules": [
            rule(
                "night",
                "mode",
                8,
                target="automatic",
                start_time="21:00",
                end_time="06:00",
                morning_start="07:00",
                conditions=[{"source": "morning_kwh", "op": "gt", "value": 6}],
            ),
            rule("floor", "reserve", 4, lower_soc=20),
        ],
    }


def local(value: datetime) -> datetime:
    return value.astimezone(ZONE)


def automatic_window(rule: dict) -> None:
    del rule["start_time"], rule["end_time"]
    rule.update(tariff_window="low", morning_start="tariff")


class MorningReserveTest(TestCase):
    def setUp(self):
        self.enterContext(patch.object(dt_util, "as_local", side_effect=local))

    def calculate(self, now=None, **changes):
        now = now or at(27, 21)
        opts = {
            "start": "07:00",
            "base_w": 500,
            "base_updated": now,
            "updated": now,
            "capacity_kwh": 10,
            "minimum_soc": 20,
            "soc": 100,
            "hourly": {at(28, h): w for h, w in enumerate((0, 100, 400, 499, 500), 7)},
        }
        return morning_reserve(now, **(opts | changes))

    def test_full_buffer_on_both_sides_of_midnight(self):
        for now in (at(27, 21), at(27, 23, 59), at(28, 0), at(28, 5, 59)):
            actual = self.calculate(now)
            self.assertEqual(actual.start, "2026-12-28T07:00:00+01:00")
            self.assertEqual(actual.coverage, "2026-12-28T11:00:00+01:00")
            self.assertEqual(actual.energy_kwh, 2)
            self.assertEqual(actual.limit_soc, 40)
            self.assertEqual(actual.available_kwh, 6)
            self.assertFalse(actual.stop)

    def test_partial_hour_immediate_coverage_and_low_soc(self):
        self.assertEqual(self.calculate(start="07:30").energy_kwh, 1.75)
        direct = self.calculate(start="07:30", hourly={at(28, 7): 500})
        self.assertEqual(direct.limit_soc, 20)
        self.assertEqual(direct.available_kwh, 8)
        self.assertTrue(self.calculate(soc=40).stop)
        self.assertTrue(self.calculate(soc=39.99).stop)
        self.assertFalse(self.calculate(soc=40.01).stop)
        impossible = self.calculate(capacity_kwh=1)
        self.assertEqual(impossible.limit_soc, 100)
        self.assertTrue(impossible.stop)

    def test_missing_stale_and_insufficient_data_never_release(self):
        for changes, reason in (
            ({"hourly": {}}, "morning_no_forecast"),
            ({"hourly": {at(29, 7): 1000}}, "morning_no_forecast"),
            ({"updated": at(27, 18)}, "morning_no_forecast"),
            ({"updated": at(27, 22)}, "morning_no_forecast"),
            ({"hourly": {at(28, 11): 499}}, "morning_no_coverage"),
            ({"base_updated": at(27, 20)}, "morning_no_base"),
            ({"base_w": None}, "morning_no_base"),
            ({"minimum_soc": None}, "morning_no_floor"),
            ({"soc": None}, "battery_missing_measurement"),
            ({"capacity_kwh": None}, "morning_no_capacity"),
        ):
            with self.subTest(changes=changes):
                result = self.calculate(**changes)
                self.assertEqual(result.reason, reason)
                self.assertTrue(result.stop)

    def test_summer_and_winter_clock_changes(self):
        for month, day in ((3, 29), (10, 25)):
            peak = datetime(2026, month, day, 7, tzinfo=ZONE).astimezone(UTC)
            tonight = datetime(2026, month, day - 1, 22, tzinfo=ZONE).astimezone(UTC)
            forecast = {peak + 4 * HOUR: 1000}
            self.assertEqual(self.calculate(tonight, hourly=forecast).energy_kwh, 2)
            self.assertEqual(
                self.calculate(peak - 3 * HOUR, hourly=forecast).energy_kwh, 2
            )

    def test_validate_opt_in_only(self):
        original = night_rules()
        for change in (
            {"morning_start": "25:00"},
            {"morning_start": "05:00"},
            {"start_time": "04:00"},
            {"target": "hold"},
            {"target": "charge_only"},
        ):
            draft = deepcopy(original)
            draft["battery_rules"][0].update(change)
            with self.assertRaises(vol.Invalid):
                validate_workspace(draft, {})
        with self.assertRaises(vol.Invalid):
            validate_workspace(original, {}, core={})
        draft = deepcopy(original)
        del draft["battery_cycle"]["capacity_kwh"]
        with self.assertRaises(vol.Invalid):
            validate_workspace(draft, {})
        draft["island"] = {"capacity_kwh": 10}
        self.assertEqual(
            validate_workspace(draft, {})["battery_rules"][0]["morning_start"], "07:00"
        )
        del draft["battery_rules"][0]["morning_start"]
        with self.assertRaises(vol.Invalid):
            validate_workspace(draft, {})
        draft["battery_rules"][0]["conditions"] = []
        self.assertNotIn(
            "morning_start", validate_workspace(draft, {})["battery_rules"][0]
        )

    def test_exclusive_windows(self):
        config = night_rules()
        automatic_window(config["battery_rules"][0])
        saved = validate_workspace(config, {})
        self.assertEqual(validate_workspace(saved, {}), saved)
        for change in (
            {"start_time": "21:00", "end_time": "06:00"},
            {"start_time": "21:00"},
            {"morning_start": "07:00"},
            {"tariff_window": "high"},
            {"tariff_window": "invalid"},
            {"target": "charge_only"},
        ):
            draft = deepcopy(config)
            draft["battery_rules"][0].update(change)
            with self.subTest(change=change), self.assertRaises(vol.Invalid):
                validate_workspace(draft, {})
        del config["battery_rules"][0]["tariff_window"]
        with self.assertRaises(vol.Invalid):
            validate_workspace(config, {})

    def test_vse_uses_tariff_level_across_seasons_and_clock_changes(self):
        catalog = Catalog(tbw_document())
        config = selection(catalog)
        book = Book(catalog.selected(config), config)
        for evening, morning in (
            ("2026-03-31", "2026-04-01"),
            ("2026-03-27", "2026-03-30"),
            ("2026-10-23", "2026-10-26"),
            ("2026-12-31", "2027-01-01"),
        ):
            now = (
                datetime.fromisoformat(evening + "T22:00")
                .replace(tzinfo=ZONE)
                .astimezone(UTC)
            )
            peak = next_peak_start(
                now, book.slots(now, now + 96 * HOUR), book.tariff_level
            )
            with self.subTest(evening=evening):
                self.assertEqual(
                    local(peak).strftime("%Y-%m-%dT%H:%M"), morning + "T07:00"
                )


class NightControllerTest(HomeAssistantTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = night_rules()
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        self.coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.load = self.coordinator.load
        self.cycle = self.load.battery_cycle
        self.night = self.load.workspace["battery_rules"][0]
        self.enterContext(patch.object(dt_util, "as_local", side_effect=local))

    def readings(self, now, soc=100):
        for name, value in (
            ("test_grid", -500),
            ("test_battery", 0),
            ("test_pv", 0),
            ("soc", soc),
        ):
            self.hass.states.async_set(
                f"sensor.{name}",
                value,
                {"unit_of_measurement": "%" if name == "soc" else "W"},
                timestamp=now.timestamp(),
            )
        data = self.load.pv_dispatch
        data.base = 500
        data.updated = data.base_updated = data.forecast_at = now
        data.hourly = {at(28, 10): 490, at(28, 11): 500, at(28, 13): 6100}
        data.forecast = (
            {"today": 1, "tomorrow": 7}
            if local(now).day == 27
            else {"today": 7, "tomorrow": 1}
        )

    def plan(self, now, **overrides):
        return self.cycle.evaluate(
            self.load.workspace,
            self.load._entry.data,
            now,
            **(
                {
                    "price": None,
                    "window": False,
                    "block_priority": -10002,
                    "grid_block": None,
                }
                | overrides
            ),
        )

    async def test_forecast_limit_applies_to_both_peak_and_reserve(self):
        now = at(27, 22)
        self.readings(now)
        dispatch = self.load.pv_dispatch
        dispatch.updated = now - 3 * HOUR
        self.assertEqual(self.plan(now).morning.reason, "morning_no_forecast")
        self.night["conditions"][0]["source"] = "morning_peak_kw"
        self.assertNotIn(
            "morning_peak_kw",
            dispatch.morning_values(now, self.load.workspace)["07:00"],
        )
        self.load.workspace["forecast_rule_hours"] = 4
        self.assertEqual(self.plan(now).morning.available_kwh, 6)
        dispatch.updated = now - 5 * HOUR
        self.assertNotIn(
            "morning_peak_kw",
            dispatch.morning_values(now, self.load.workspace)["07:00"],
        )

    async def test_morning_limit_and_remaining_energy_are_separate_from_estimate(self):
        now = at(27, 22)
        self.readings(now, 62)
        self.cycle.plan = self.plan(now)
        efficiency = RuntimeEfficiency(Efficiency(1), Efficiency(1))
        data = runtime_metrics(self.coordinator, now, efficiency)
        self.assertEqual(data["active_min_soc"], 40)
        self.assertAlmostEqual(data["morning_available"], 2.2)
        self.assertEqual(data["runtime_reserve_soc"], 10)
        self.cycle.pause()
        self.assertIsNone(
            runtime_metrics(self.coordinator, now, efficiency)["active_min_soc"]
        )

    async def test_date_aligned_conditions_and_night_end(self):
        for now in (at(27, 21), at(27, 23, 59), at(28, 0), at(28, 5, 59)):
            self.readings(now)
            for source in ("morning_kwh", "morning_peak_kw"):
                self.night["conditions"][0]["source"] = source
                decision = self.plan(now)
                self.assertEqual(decision.mode, "automatic")
                self.assertEqual(decision.morning.available_kwh, 6)
                config = {
                    "morning_values": self.load.pv_dispatch.morning_values(
                        now, self.load.workspace
                    )
                }
                self.assertTrue(
                    evaluate_draft_condition(
                        self.hass,
                        config,
                        self.night["conditions"][0] | {"morning_start": "07:00"},
                        now,
                        local(now),
                        None,
                        False,
                    )
                )
        self.readings(at(28, 6))
        self.assertEqual(self.plan(at(28, 6)).mode, "charge_only")
        self.assertEqual(self.plan(at(28, 6, 59)).mode, "hold")
        self.readings(at(28, 6, 59))
        self.assertEqual(self.plan(at(28, 6, 59)).mode, "charge_only")
        self.readings(at(28, 7), 40)
        morning = self.plan(at(28, 7))
        self.assertEqual(morning.mode, "automatic")
        self.assertIsNone(morning.morning)
        self.readings(at(28, 7, 1), 20)
        self.assertEqual(self.plan(at(28, 7, 1)).mode, "charge_only")

    async def test_tariff_window_vse_targets_monday_only_and_hands_off_to_peak(self):
        entry = self.load._entry
        draft = _snapshot(entry)
        config = draft["options"]["workspace"]
        catalog = Catalog(tbw_document())
        config.update(tariff_mode="vse", vse=selection(catalog))
        automatic_window(config["battery_rules"][0])
        config["battery_rules"].extend(
            [
                rule("NT", "mode", 6, target="charge_only", tariff_window="low"),
                rule("HT", "mode", 6, target="automatic", tariff_window="high"),
            ]
        )
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        with (
            patch(
                "custom_components.open_hems.vse_source.async_catalog",
                return_value=catalog,
            ),
            patch.object(dt_util, "utcnow", return_value=at(25, 20, 59)) as clock,
        ):
            self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
            self.load = self.hass.data[DOMAIN][entry.entry_id].load
            self.cycle = self.load.battery_cycle
            await self.load.vse.async_refresh(force=True)
            for now, winner, mode in (
                (at(25, 20, 59), "HT", "automatic"),
                (at(25, 21), "NT", "charge_only"),
                (at(26, 10), "NT", "charge_only"),
                (at(27, 22), "night", "automatic"),
                (at(28, 0), "night", "automatic"),
                (at(28, 6, 59), "night", "charge_only"),
                (at(28, 7), "HT", "automatic"),
            ):
                with self.subTest(now=now):
                    clock.return_value = now
                    await self.load.async_update(now)
                    self.readings(now, 40 if now >= at(28, 6, 59) else 100)
                    if now < at(27, 0):
                        # A sunny Saturday or Sunday cannot stand in for Monday.
                        self.load.pv_dispatch.forecast = {"today": 15, "tomorrow": 20}
                        self.load.pv_dispatch.hourly = {now + 10 * HOUR: 8000}
                    result = self.plan(now)
                    self.assertEqual(result.selected["mode"]["id"], winner)
                    self.assertEqual(result.mode, mode)
                    preview = self.load.preview(
                        entry.options["workspace"], entry.options, now
                    )
                    row = next(r for r in preview if r["id"] == winner)
                    self.assertEqual(row["effective_mode"], mode)
                    if at(25, 21) <= now < at(28, 7):
                        self.assertEqual(result.tariff_peak, at(28, 7))
                    if winner == "night":
                        self.assertEqual(result.morning.energy_kwh, 2)
                        self.assertEqual(
                            row["tariff_peak"], local(at(28, 7)).isoformat()
                        )
                    else:
                        self.assertIsNone(result.morning)

    async def test_midnight_log_distinguishes_weekday_from_tariff_change(self):
        automatic_window(self.night)
        self.night["conditions"].append({"source": "weekday", "value": [0]})
        self.night["name"] = "private"
        self.load.workspace.update(
            tariff_mode="weekly",
            current_tariff_level="low",
            weekly=[
                {"day": 6, "start": "21:00", "end": "24:00", "price": 0.22},
                {"day": 0, "start": "00:00", "end": "07:00", "price": 0.22},
                {"day": 0, "start": "07:00", "end": "21:00", "price": 0.35},
            ],
        )
        self.load.workspace["battery_rules"].append(
            rule(
                "NT",
                "mode",
                6,
                target="charge_only",
                tariff_window="low",
                conditions=[],
            )
        )
        with (
            patch.object(dt_util, "DEFAULT_TIME_ZONE", ZONE),
            patch.object(dt_util, "utcnow") as clock,
        ):
            for now in (at(27, 23, 59), at(28, 0, 1)):
                clock.return_value = now
                self.readings(now, 62)
                self.plan(now)  # A preview must never produce a log entry.
                self.cycle.update(now, block_priority=-10002, grid_block=None)
                self.cycle.update(now, block_priority=-10002, grid_block=None)
            clock.return_value = at(28, 0, 2)
            page = await self.load.log.page("2026-12-27T23:59", "2026-12-28T00:01", 0)
            before, after = [e for e in page["events"] if e["event"] == "battery"]
            self.assertEqual([before["tariff"], after["tariff"]], ["low", "low"])
            self.assertEqual([before["soc"], after["soc"]], [62, 62])
            self.assertEqual(before["mode_requested"], "charge_only")
            self.assertFalse(before["rules"][0]["checks"][1]["matched"])
            self.assertTrue(after["rules"][0]["checks"][1]["matched"])
            self.assertEqual(after["mode_requested"], "automatic")
            self.assertEqual(after["rules"][0]["result"], "selected")
            self.assertEqual(after["rules"][1]["result"], "device_rule_priority")
            self.assertEqual(after["next_peak"], "2026-12-28T07:00:00+01:00")
            self.assertEqual(after["morning"]["limit_soc"], 40)
            self.assertEqual(after["forecast"]["tariff"]["morning_kwh"], 7)
            self.assertNotIn("private", str(page))
            minute = await self.load.log.page("2026-12-28T00:01", "2026-12-28T00:01", 0)
            self.assertEqual(minute["events"], [after])

    async def test_weekly_tariff_gaps_unknown_levels_and_changed_boundaries(self):
        automatic_window(self.night)
        now = at(27, 22)
        self.readings(now)
        config = self.load.workspace
        rows = [
            {"day": 6, "start": "21:30", "end": "24:00", "price": 0.22},
            {"day": 0, "start": "00:00", "end": "07:30", "price": 0.22},
            {"day": 0, "start": "07:30", "end": "21:30", "price": 0.35},
        ]
        config.update(weekly=rows, tariff_mode="weekly", current_tariff_level="low")
        self.assertEqual(self.plan(now).morning.energy_kwh, 1.75)
        rows[1]["end"] = rows[2]["start"] = "08:30"
        self.assertEqual(self.plan(now).morning.energy_kwh, 1.25)
        rows[1]["start"] = "00:01"
        self.night["conditions"] = []
        invalid = self.plan(now)
        self.assertEqual(invalid.mode, "charge_only")
        self.assertEqual(invalid.issues["night"], [{"reason": "morning_no_peak"}])
        rows[1]["start"] = "00:00"
        config["current_tariff_level"] = None
        self.assertEqual(self.plan(now).mode, "charge_only")
        config.update(tariff_paused=True, current_tariff_level="low")
        self.assertEqual(self.plan(now).mode, "charge_only")
        config.update(tariff_paused=False, current_tariff_level="high")
        self.assertNotIn("mode", self.plan(now).selected)

    async def test_night_exception_with_explicit_low_and_high_tariff_rules(self):
        self.night["conditions"].append(tariff("low"))
        self.night["conditions"][0]["source"] = "morning_peak_kw"
        self.load.workspace["battery_rules"].extend(
            [
                rule("NT", "mode", 6, target="charge_only", conditions=[tariff("low")]),
                rule("HT", "mode", 6, target="automatic", conditions=[tariff("high")]),
            ]
        )
        for now, level, soc, winner, mode in (
            (at(27, 20, 59), "low", 100, "NT", "charge_only"),
            (at(27, 21), "low", 100, "night", "automatic"),
            (at(28, 0), "low", 40, "night", "charge_only"),
            (at(28, 6), "low", 40, "NT", "charge_only"),
            (at(28, 7), "low", 40, "NT", "charge_only"),
            (at(28, 7), "high", 40, "HT", "automatic"),
            (at(28, 9), "high", 20, "HT", "charge_only"),
        ):
            with self.subTest(now=now, level=level):
                self.readings(now, soc)
                self.load.workspace["current_tariff_level"] = level
                decision = self.plan(now)
                self.assertEqual(decision.selected["mode"]["id"], winner)
                self.assertEqual(decision.mode, mode)
        self.readings(at(27, 22))
        self.load.workspace["current_tariff_level"] = "low"
        self.load.pv_dispatch.hourly[at(28, 13)] = 6000
        self.assertEqual(self.plan(at(27, 22)).mode, "charge_only")

    async def test_invalid_balance_blocks_before_next_baseload_sample(self):
        now = at(27, 22)
        self.readings(now)
        self.hass.states.async_set(
            "sensor.test_grid",
            500,
            {"unit_of_measurement": "W"},
            timestamp=now.timestamp(),
        )
        decision = self.plan(now)
        self.assertEqual(decision.mode, "charge_only")
        self.assertEqual(decision.morning.reason, "morning_no_base")
        self.readings(now)
        self.assertEqual(self.plan(now).mode, "automatic")

    async def test_permission_target_hysteresis_and_failures(self):
        now = at(27, 22)
        self.readings(now, 40)
        self.load.workspace["battery_rules"].append(
            rule(
                "target",
                "charge_limit",
                3,
                upper_soc=35,
                before_upper_soc_mode="unchanged",
                after_upper_soc_mode="unchanged",
                conditions=[],
            )
        )
        limited = self.plan(now)
        self.assertEqual(limited.mode, "charge_only")
        self.assertEqual(limited.status, "morning_reserved")
        self.assertIsNone(limited.block)
        self.assertEqual(limited.phase, "discharge")
        self.assertEqual(self.plan(now, grid_block="service_overload").mode, "hold")
        self.assertEqual(self.plan(now, block_priority=9).mode, "hold")
        self.night["target"] = "discharge_only"
        self.assertEqual(self.plan(now).mode, "hold")
        self.readings(now, 70)
        self.assertEqual(self.plan(now).mode, "discharge_only")
        self.load.pv_dispatch.hourly.clear()
        self.assertEqual(self.plan(now).mode, "hold")
        self.night["target"] = "automatic"
        self.assertEqual(self.plan(now).mode, "charge_only")
        self.load.pv_dispatch.forecast["tomorrow"] = 6
        self.assertEqual(self.plan(now).mode, "charge_only")
        self.readings(now, 70)
        self.load.workspace["battery_rules"].insert(
            0, rule("first", "mode", 9, target="hold", conditions=[])
        )
        winner = self.plan(now)
        self.assertIsNone(winner.morning)
        self.assertEqual(winner.mode, "hold")

    async def test_preview_actual_command_and_overview_agree(self):
        now = at(27, 22)
        self.readings(now, 40)
        self.hass.states.async_set("select.mode", "automatic", {"options": MODES})
        self.hass.states.async_set("switch.grid", "off")
        preview = self.load.preview(
            self.load._entry.options["workspace"], self.load._entry.options, now
        )
        row = next(item for item in preview if item.get("id") == "night")
        self.assertEqual(row["effective_mode"], "charge_only")
        self.assertEqual(row["morning"]["energy_kwh"], 2)
        self.assertIsNone(self.cycle._task)
        with patch.object(self.cycle, "_apply") as apply:
            self.cycle.update(now, block_priority=-10002, grid_block=None)
            await self.cycle._task
            apply.assert_awaited_once_with(
                ("select.mode", "select_option", "charge_only")
            )
        rules = overview_snapshot(self.coordinator, now)["active_rules"]
        item = next(r for r in rules if r["name"] == "night")
        self.assertEqual(item["morning"], row["morning"])
