"""Exercise the week profile with synthetic, irregularly timed measurements."""

import unittest
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import homeassistant  # noqa: F401 - initialise the Core validation backend first
import voluptuous as vol
from homeassistant.util import dt as dt_util

from custom_components.open_hems.backup import portable_configuration, resolve_portable
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.load_profile import LoadProfile, Week, profile_store
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.settings import _snapshot, _validated
from tests.test_open_hems import HomeAssistantTestCase

START = datetime(2026, 2, 10, 8, tzinfo=UTC)
ZURICH = ZoneInfo("Europe/Zurich")


class WeekTest(unittest.TestCase):
    def test_weighted_by_time_including_zero_and_irregular_samples(self):
        week = Week()
        for second in range(0, 101, 5):
            week.sample(
                START + timedelta(seconds=second), 900 if second < 100 else 0, UTC
            )
        for second in range(110, 300, 10):
            week.sample(START + timedelta(seconds=second), 0, UTC)
        self.assertIsNone(week.mean(4).watts)
        week.sample(START + timedelta(seconds=300), 0, UTC)
        self.assertEqual(week.mean(4).watts, 300)
        self.assertIsNone(week.mean(5).watts)
        for second in range(0, 601, 10):
            week.sample(START + timedelta(days=1, seconds=second), 600, UTC)
        self.assertEqual(week.mean(4).watts, 500)
        self.assertEqual(week.mean(4).seconds, 900)

    def test_local_blocks_midnight_and_seven_dates(self):
        week = Week()
        for n in range(8):
            day = START.replace(hour=0) + timedelta(days=n)
            for i in range(12):
                start = day + timedelta(hours=2 * i)
                week.sample(start, n * 100 + i, UTC)
                week.sample(start + timedelta(seconds=5), 0, UTC)
        self.assertEqual(len(week.days), 7)
        self.assertNotIn(START.date(), week.days)
        for index in range(12):
            self.assertEqual(week.mean(index).area, 35 * (400 + index))
        week = Week()
        midnight = datetime(2026, 2, 10, 23, tzinfo=UTC)
        week.sample(midnight - timedelta(seconds=3), 200, ZURICH)
        week.sample(midnight + timedelta(seconds=2), 600, ZURICH)
        self.assertEqual(week.mean(11).area, 600)
        self.assertEqual(week.mean(0).area, 400)
        self.assertEqual(len(week.days), 2)

    def test_local_clock_changes_use_real_seconds(self):
        for month, day, hours in ((3, 29, 1), (10, 25, 3)):
            week = Week()
            start = datetime(2026, month, day, 2, tzinfo=ZURICH).astimezone(UTC)
            for second in range(-5, hours * 3600 + 6, 5):
                week.sample(start + timedelta(seconds=second), 300, ZURICH)
            self.assertEqual(week.mean(0).seconds, 5)
            self.assertEqual(week.mean(1).seconds, hours * 3600)
            self.assertEqual(week.mean(1).watts, 300)
            self.assertEqual(week.mean(2).seconds, 5)

    def test_no_bridging_invalid_samples_long_gaps_or_restarts(self):
        week = Week()
        for second, power in (
            (0, 200),
            (5, None),
            (10, 200),
            (15, -1),
            (20, 200),
            (50, 300),
            (55, 0),
        ):
            week.sample(START + timedelta(seconds=second), power, UTC)
        self.assertEqual(week.mean(4).seconds, 5)
        restored = Week()
        restored.restore(
            {**week.dump(), "invalid": [], "2026-02-09": [[1, -1]] * 12}, START.date()
        )
        restored.sample(START + timedelta(seconds=60), 700, UTC)
        self.assertEqual(restored.dump(), week.dump())
        restored.sample(START + timedelta(days=7), None, UTC)
        self.assertEqual(restored.days, {})

    def test_portable_exclusion_references(self):
        portable = portable_configuration(
            {
                "data": {},
                "options": {
                    "workspace": {
                        "profile_exclusions": ["sensor.load_a", "sensor.load_b"]
                    }
                },
            }
        )
        self.assertNotIn("sensor.load", str(portable))
        refs = portable["options"]["workspace"]["profile_exclusions"]
        config, _ = resolve_portable(
            portable,
            {refs[0]["$reference"]: "sensor.one", refs[1]["$reference"]: "sensor.two"},
            [],
            set(),
        )
        self.assertEqual(
            config["options"]["workspace"]["profile_exclusions"],
            ["sensor.one", "sensor.two"],
        )


class ProfileIntegrationTest(HomeAssistantTestCase):
    async def test_missing_exclusions_and_island_are_not_learned(self):
        now = dt_util.utcnow()
        profile = LoadProfile(
            self.hass, "test", {}, {"profile_exclusions": ["sensor.ev"]}
        )
        await profile.async_setup()
        for second, value, grid in (
            (0, 0.4, True),
            (5, 0.4, True),
            (10, 2, True),
            (15, 0.4, True),
            (20, 0.4, False),
            (25, 0.4, True),
            (30, "unavailable", True),
        ):
            stamp = now + timedelta(seconds=second)
            self.hass.states.async_set(
                "sensor.ev",
                value,
                {"unit_of_measurement": "kW"},
                timestamp=stamp.timestamp(),
            )
            profile.update(stamp, 1000, grid=grid)
            if not grid:
                self.assertEqual(profile.status, "paused")
        self.assertEqual(profile.status, "excluded_load_invalid")
        self.assertEqual(sum(profile.week.mean(i).area for i in range(12)), 600 * 5)
        self.assertEqual(sum(profile.week.mean(i).seconds for i in range(12)), 5)
        await profile.async_close()

    async def test_profile_persists_across_reload_but_not_a_source_change(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        entries = self.hass.config_entries
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        now = dt_util.utcnow()
        # Seed the same time block yesterday to avoid crossing a live boundary.
        local = dt_util.as_local(now)
        start = local.replace(hour=local.hour // 2 * 2, minute=10) - timedelta(days=1)
        for second in range(0, 301, 5):
            coordinator.profile.week.sample(
                start.astimezone(UTC) + timedelta(seconds=second), 420, local.tzinfo
            )
        self.assertTrue(await entries.async_reload(entry.entry_id))
        active = self.hass.data[DOMAIN][entry.entry_id]
        self.assertEqual(active.data["load_profile"], 420)
        self.assertEqual(active.data["base_load"], 1800)
        panel = overview_snapshot(active, dt_util.utcnow())["supply"]["profile"]
        self.assertEqual(len(panel["blocks"]), 12)
        self.assertEqual(
            panel["blocks"][panel["current"]], {"watts": 420, "minutes": 5, "days": 1}
        )
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {"profile_exclusions": ["sensor.ev"]}
        core, options = _validated(entry, draft, [], self.hass)
        entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await entries.async_reload(entry.entry_id))
        changed = self.hass.data[DOMAIN][entry.entry_id]
        self.assertIsNone(changed.data["load_profile"])
        self.assertEqual(changed.data["house_load"], 1800)
        await entries.async_remove(entry.entry_id)
        self.assertIsNone(await profile_store(self.hass, entry.entry_id).async_load())

    async def test_invalid_exclusions_are_rejected(self):
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.counter", 12, {"unit_of_measurement": "kWh"})
        draft = _snapshot(entry)
        for values in (
            ["sensor.test_grid"],
            ["sensor.test_pv"],
            ["sensor.counter"],
            ["sensor.ev", "sensor.ev"],
            ["switch.test"],
        ):
            draft["options"]["workspace"] = {"profile_exclusions": values}
            with self.subTest(values=values), self.assertRaises(vol.Invalid):
                _validated(entry, draft, [], self.hass)
