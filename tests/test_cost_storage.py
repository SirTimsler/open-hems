"""Crash recovery and equivalence at the cost storage boundary."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import HomeAssistant

from custom_components.open_hems import cost_database as db
from custom_components.open_hems.energy_costs import EnergyCosts
from custom_components.open_hems.rule_replay import simulate, snapshot
from tests.benchmark_costs import plant


def empty():
    return {"days": {}, "archived": {}, "events": [], "pending": [], "flows": {}}


def legacy(path, data):
    source = path.with_suffix("")
    source.write_text(json.dumps({"key": source.name, "version": 1, "data": data}))
    return source


class Migration(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "open_hems.example.energy_costs.sqlite"
        self.data = empty()
        rule = {"id": "old", "action": "mode", "target": "hold"}
        self.data.update(
            days={"2027-01-01": {"priced": 60}},
            cost_intervals={
                str(t): {
                    "start": t,
                    "end": t + 60,
                    "_frames": [{"control": {"rules": [rule]}}],
                    "_shifts": [{"rule": rule}],
                }
                for t in range(900, 3601, 900)
            },
        )
        self.source = legacy(self.path, self.data)

    def test_atomic_migration_restart_and_offline_downgrade(self):
        original = self.source.read_bytes()
        with (
            patch.object(db.os, "replace", side_effect=OSError("interrupted")),
            self.assertRaises(OSError),
        ):
            db.initialize(self.path, empty())
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.path.exists())
        restored = db.initialize(self.path, empty())
        self.assertEqual(self.path.with_suffix(".previous").read_bytes(), original)
        self.assertEqual(list(restored["cost_intervals"]), ["3600"])
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(
                conn.execute("SELECT count(*) FROM rules").fetchone(), (1,)
            )
        increment = db.Changes(days={"2027-01-01"})
        self.data["days"]["2027-01-01"]["priced"] += 10
        db.write(self.path, increment.snapshot(self.data), increment)
        self.assertEqual(db.initialize(self.path, empty())["days"], self.data["days"])
        target = db.export_legacy(self.path, self.path.parent)
        self.assertEqual(json.loads(target.read_bytes())["data"], self.data)
        with self.assertRaises(FileExistsError):
            db.export_legacy(self.path, self.path.parent)
        # A stale copy must never overwrite the post-migration bookings.
        self.path.unlink()
        with self.assertRaisesRegex(ValueError, "Missing active"):
            db.initialize(self.path, empty())

    def test_expire_rules_only_after_last_use_and_remove_one_entry(self):
        db.initialize(self.path, empty())
        for floor, count in ((3600, 1), (4500, 0)):
            ch = db.Changes(quarter_floor=floor)
            db.write(self.path, ch.snapshot(self.data), ch)
            with closing(sqlite3.connect(self.path)) as conn:
                self.assertEqual(
                    conn.execute("SELECT count(*) FROM rules").fetchone(), (count,)
                )
        other = self.path.with_name("open_hems.another.energy_costs.sqlite")
        other.touch()
        db.remove(self.path)
        self.assertEqual(list(self.path.parent.iterdir()), [other])

    def test_bad_legacy_and_corrupt_active_file_do_not_reset_costs(self):
        self.source.write_bytes(b'{"version":1')
        with self.assertRaises(ValueError):
            db.initialize(self.path, empty())
        self.assertFalse(self.path.exists())
        legacy(self.path, self.data)
        db.initialize(self.path, empty())
        self.path.write_bytes(b"not a database")
        with self.assertRaises(sqlite3.DatabaseError):
            db.initialize(self.path, empty())
        self.assertEqual(self.path.read_bytes(), b"not a database")

    def test_process_exit_during_uncommitted_import(self):
        db.initialize(self.path, empty())
        # Force SQLite to spill dirty pages before cutting the writer off.
        code = """
import os, sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
connection.execute('PRAGMA cache_size=1')
connection.execute('BEGIN IMMEDIATE')
connection.execute('DELETE FROM days')
connection.execute('DELETE FROM quarters')
connection.execute("INSERT INTO state VALUES('interrupted',zeroblob(262144))")
os._exit(23)
"""
        result = subprocess.run(
            [sys.executable, "-c", code, str(self.path)], timeout=15, check=False
        )
        self.assertEqual(result.returncode, 23)
        current = db.initialize(self.path, empty())
        self.assertNotIn("interrupted", current)
        self.assertEqual(current["days"], self.data["days"])
        self.assertEqual(
            db.read_range(self.path, 0, 9999, True), self.data["cost_intervals"]
        )

    def test_failed_restore_rolls_back_the_whole_transaction(self):
        db.initialize(self.path, empty())
        with (
            patch.object(db, "_read", return_value={"wrong": True}),
            self.assertRaisesRegex(ValueError, "verification"),
        ):
            db.write(self.path, empty(), None)
        self.assertEqual(
            db.read_range(self.path, 0, 9999, True), self.data["cost_intervals"]
        )


class Storage(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.hass = HomeAssistant(tmp.name)
        self.at = datetime(2027, 1, 1, tzinfo=UTC)
        self.load = plant(True)
        self.ledger = await self.create()

    async def create(self):
        ledger = EnergyCosts(self.hass, SimpleNamespace(entry_id="example"), self.load)
        await ledger.async_setup()
        self.addAsyncCleanup(ledger.async_close)
        self.assertTrue(ledger.store.available)
        return ledger

    def tick(self, m):
        now = self.at + timedelta(minutes=m)
        self.ledger.update(now, 800, UTC, grid_power=800, pv_power=0, soc=45)
        return now

    async def test_hot_and_cold_results_match_and_reads_include_unsaved_changes(self):
        e = self.ledger
        for i in range(61):
            now = self.tick(i)
        expected = deepcopy(e.data)
        day = now.date()
        reports = e.diagnostics.details(day.isoformat(), now, UTC)
        totals = e.savings_details(now, UTC)
        frames, moves = snapshot(expected["cost_intervals"], day, day, now, UTC)
        key = e.replay.battery["Reserve"]["id"]
        original = simulate(frames, moves, key, UTC)
        self.assertTrue(await e.store.async_flush(e.data))
        self.assertEqual(
            sum("_frames" in row for row in e.diagnostics.rows.values()), 1
        )
        self.assertEqual(await e.async_savings(now, UTC), totals)
        await e.async_close()
        restored = self.ledger = await self.create()
        self.assertEqual(await restored.async_savings(now, UTC, day), reports)
        self.assertEqual(await restored.async_savings(now, UTC), totals)
        read = await restored.async_replay_inputs(day, day, now, UTC)
        self.assertEqual(simulate(*read, key, UTC), original)
        later = self.tick(61)
        later = self.tick(62)
        rows, _ = await restored.async_replay_inputs(day, day, later, UTC)
        self.assertEqual(rows[-1]["end"], later.timestamp())
        self.assertEqual(len(rows), len(frames) + 1)

    async def test_retry_full_disk_and_edit_during_write(self):
        e = self.ledger
        self.tick(0)
        self.tick(1)
        original = db.write
        started = Event()
        release = Event()

        def slow(*args):
            started.set()
            if not release.wait(10):
                raise TimeoutError
            original(*args)

        with patch.object(db, "write", side_effect=slow):
            task = asyncio.create_task(e.store.async_flush(e.data))
            self.assertTrue(await asyncio.to_thread(started.wait, 5))
            self.tick(2)
            release.set()
            self.assertTrue(await task)
        with (
            patch.object(db, "write", side_effect=sqlite3.OperationalError("full")),
            patch(
                "custom_components.open_hems.cost_storage.persistent_notification.async_create"
            ) as notify,
        ):
            self.assertFalse(await e.store.async_flush(e.data))
            notify.assert_called_once()
        self.tick(3)
        with patch(
            "custom_components.open_hems.cost_storage.persistent_notification.async_dismiss"
        ):
            self.assertTrue(await e.store.async_flush(e.data))
        with patch.object(db, "write") as unchanged:
            await e.store.async_flush(e.data)
            unchanged.assert_not_called()
        await e.async_close()
        saved = await self.create()
        self.assertEqual(saved.data["days"], e.data["days"])
        self.assertEqual(saved.data["flows"], e.data["flows"])
        self.assertEqual(saved.data["simulation"], e.data["simulation"])

    async def test_delayed_load_reprices_closed_quarters_after_restart(self):
        # Shift the measured first minute into a later window, which becomes
        # complete only after a reboot. All other consumption stays unchanged.
        e = self.ledger
        for i in range(31):
            self.tick(i)
        start = self.at.timestamp()
        first = int(start // 60)
        e.data["pending"] = [
            {
                "name": "EV",
                "profile": {str(first): 0.01},
                "start": start,
                "offset": 35,
                "reference": start + 2100,
                "trigger": {"id": "ev", "position": 1, "priority": 1, "action": "load"},
            }
        ]
        await e.async_close()
        self.ledger = await self.create()
        for i in range(30, 39):
            now = self.tick(i)
        e = self.ledger
        self.assertEqual(len(e.data["events"]), 1)
        self.assertFalse(e.data["pending"])
        expected = e.lifetime_values()
        await e.async_close()
        restored = await self.create()
        frames, moves = await restored.async_replay_inputs(
            now.date(), now.date(), now, UTC
        )
        self.assertEqual(len(moves), 2)
        self.assertEqual(frames[0]["start"], start)
        self.assertEqual(restored.lifetime_values(), expected)
        self.assertEqual(restored.data["simulation"], e.data["simulation"])
        self.assertEqual(len(restored.data["events"]), 1)
        self.assertEqual(restored.data["flows"][str(first)][4], -0.01)

    async def test_shutdown_flushes_once_before_timer_and_keeps_new_checkpoint(self):
        e = self.ledger
        self.tick(0)
        self.tick(1)
        first_timer = e.store._timer
        self.assertIsNotNone(first_timer)
        self.tick(2)
        self.assertIs(e.store._timer, first_timer)
        self.hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
        await self.hass.async_block_till_done()
        self.assertTrue(first_timer.cancelled())
        second = await self.create()
        self.assertEqual(second.export_history(), e.export_history())
        self.assertEqual(second.data["flows"], e.data["flows"])
        await e.async_close()

    async def test_unreadable_history_disables_accounting_without_replacing_file(self):
        await self.ledger.async_close()
        path = self.ledger.store.path
        await asyncio.to_thread(path.write_bytes, b"broken")
        other = EnergyCosts(self.hass, SimpleNamespace(entry_id="example"), self.load)
        with patch(
            "custom_components.open_hems.cost_storage.persistent_notification.async_create"
        ) as notify:
            await other.async_setup()
            notify.assert_called_once()
        other.update(self.at, 100, UTC, grid_power=100, pv_power=0, soc=45)
        self.assertIsNone(other.snapshot(self.at, UTC))
        self.assertEqual(other.lifetime_values(), {})
        await other.async_close()
        self.assertEqual(await asyncio.to_thread(path.read_bytes), b"broken")

    async def test_restore_drops_old_frames_and_queued_writes(self):
        e = self.ledger
        self.tick(0)
        now = self.tick(1)
        await e.store.async_flush(e.data)
        self.tick(2)
        backup = e.export_history()
        self.assertTrue(await e.async_restore_history(backup))
        self.assertEqual(
            await e.async_replay_inputs(now.date(), now.date(), now, UTC), ([], [])
        )
        await e.async_close()
        reopened = await self.create()
        self.assertEqual(reopened.export_history(), backup)
        self.assertEqual(reopened.data["flows"], {})
