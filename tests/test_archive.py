"""Exercise cold and dirty data, invalid archives and atomic replacement."""

import sqlite3
from contextlib import closing
from copy import deepcopy
from inspect import unwrap
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, patch
from zipfile import ZIP_DEFLATED, ZipFile

from homeassistant.exceptions import Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.open_hems import archive, cost_database
from custom_components.open_hems.decision_log import _transaction
from custom_components.open_hems.settings import (
    _snapshot,
    websocket_archive,
    websocket_import,
    websocket_save,
)
from tests import test_cost_storage
from tests.test_open_hems import HomeAssistantTestCase


class RoundTrip(IsolatedAsyncioTestCase):
    asyncSetUp = test_cost_storage.Storage.asyncSetUp
    create = test_cost_storage.Storage.create
    tick = test_cost_storage.Storage.tick

    async def test_archive_to_new_store_and_restart(self):
        ledger = self.ledger
        for i in range(61):
            self.tick(i)
        await ledger.store.async_flush(ledger.data)
        for i in range(61, 77):
            now = self.tick(i)
        ledger.data["pending"].append(
            {
                "name": "EV",
                "profile": {"29980000": 0.5},
                "start": now.timestamp(),
                "offset": 90,
                "reference": now.timestamp() + 5400,
            }
        )
        day = now.date()
        expected = await ledger.async_replay_inputs(day, day, now, self.at.tzinfo)
        path = ledger.store.path
        backup = path.with_suffix(".zip")
        target = path.with_name("other.sqlite")
        log = target.with_suffix(".log")
        stage = target.with_suffix(".stage")
        settings = {
            "format": "open_hems",
            "version": 1,
            "configuration": {"data": {}, "options": {}},
            "cost_history": ledger.export_history(),
        }
        changes = deepcopy(ledger.store.changes)
        event = {"time": now.isoformat(), "event": "start"}
        archive.create(
            backup,
            settings,
            (path, changes.snapshot(ledger.data), changes),
            (log, [(now.timestamp(), event)], 0),
        )
        self.assertEqual(changes, ledger.store.changes)
        archive.prepare(backup, stage, {"analysis", "cost_history", "log"})
        cost_database.initialize(target, test_cost_storage.empty())
        _transaction(log, [(now.timestamp(), {"event": "old"})], 0, None)
        with (
            patch.object(cost_database, "_read", side_effect=ValueError),
            self.assertRaises(ValueError),
        ):
            archive.install(stage, target, log, now.timestamp())
        self.assertEqual(cost_database.initialize(target, {})["days"], {})
        with closing(sqlite3.connect(log)) as db:
            self.assertIn("old", db.execute("SELECT data FROM log").fetchone()[0])
        archive.install(stage, target, log, now.timestamp())
        restored = cost_database.initialize(target, {})
        for key in (
            "days",
            "flows",
            "pending",
            "simulation",
            "comparison",
            "simulation_model",
        ):
            self.assertEqual(restored[key], ledger.data[key])
        rows = cost_database.read_range(target, 0, int(now.timestamp()) + 1, True)
        self.assertEqual(
            test_cost_storage.snapshot(rows, day, day, now, self.at.tzinfo), expected
        )
        with closing(sqlite3.connect(log)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM log").fetchone(), (1,))
            self.assertIn("start", db.execute("SELECT data FROM log").fetchone()[0])


class InvalidArchive(TestCase):
    def test_incomplete_and_corrupt(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.zip"
            stage = path.with_suffix(".stage")
            settings = {
                "format": "open_hems",
                "version": 1,
                "configuration": {"data": {}, "options": {}},
            }
            archive.create(path, settings, None, None)
            with self.assertRaises(ValueError):
                archive.prepare(path, stage, {"log"})
            with ZipFile(path) as src:
                manifest = src.read("manifest.json")
            for name in ("../settings.json", "settings.json"):
                with ZipFile(path, "w", ZIP_DEFLATED) as bad:
                    bad.writestr("manifest.json", manifest)
                    bad.writestr(name, b"{}")
                with self.assertRaises((ValueError, KeyError)):
                    archive.prepare(path, stage, set())
            path.write_bytes(path.read_bytes()[:-10])
            with self.assertRaises(ValueError):
                archive.prepare(path, stage, set())

    def test_private_urls_and_credentials(self):
        for item in (
            {"price_url": "https://example.org/?key=secret"},
            {"password": "secret"},
        ):
            with self.assertRaises(ValueError):
                archive.check_public(item)


class ArchivePanel(HomeAssistantTestCase):
    async def test_admin_new_entry_and_log_only(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        connection = MagicMock()
        connection.user.id = "operator"
        connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            websocket_archive(self.hass, connection, {"id": 1})
        connection.user.is_admin = True

        async def request(action, **fields):
            connection.reset_mock()
            await unwrap(websocket_archive)(
                self.hass,
                connection,
                {
                    "id": 1,
                    "entry": entry.entry_id,
                    "revision": _snapshot(entry)["revision"],
                    "action": action,
                    **fields,
                },
            )
            connection.send_error.assert_not_called()
            return connection.send_result.call_args.args[1]

        src = self.hass.data["open_hems"][entry.entry_id]
        src.load.log.add(dt_util.utcnow(), "system", test_value=42)
        await src.load.log.flush(dt_util.utcnow())
        random = Random(15)
        for _ in range(400):
            src.load.log.add(
                dt_util.utcnow(), "system", samples=[random.random() for _ in range(64)]
            )
        src.load.log.add(dt_util.utcnow(), "system", test_value=43)
        day = dt_util.now().date().isoformat()
        src.energy_costs.data["days"][day] = {"priced": 60, "import_cost": 7}
        start = await request(
            "download",
            include_entities=True,
            analysis=True,
            log=True,
            include_learning=True,
        )
        chunks = []
        offset = 0
        while offset < start["size"]:
            chunk = await request("chunk", token=start["token"], offset=offset)
            chunks.append(chunk["data"])
            offset = chunk["offset"]
        self.assertGreater(len(chunks), 1)
        self.assertEqual(offset, start["size"])
        await self.hass.config_entries.async_remove(entry.entry_id)
        entry = await self.add_open_hems()
        for full in (False, True):
            start = await request("upload")
            token = start["token"]
            offset = 0
            for payload in chunks:
                result = await request(
                    "chunk", token=token, offset=offset, data=payload
                )
                offset = result["offset"]
            ready = await request(
                "prepare",
                token=token,
                offset=offset,
                analysis=full,
                log=True,
                include_learning=full,
            )
            base = {
                "id": 2,
                "revision": _snapshot(entry)["revision"],
                "entry": entry.entry_id,
            }
            unwrap(websocket_import)(
                self.hass, connection, {**base, "backup": ready["backup"]}
            )
            connection.send_error.assert_not_called()
            draft = connection.send_result.call_args.args[1]
            self.assertFalse(
                self.hass.data["open_hems"][entry.entry_id].energy_costs.data["days"]
            )
            msg = {
                **base,
                "configuration": {k: draft[k] for k in ("data", "options")},
                "confirmations": [],
                "archive": token,
            }
            if full:
                msg["learning"] = draft["learning"]
            connection.user.id = "other"
            await unwrap(websocket_save)(self.hass, connection, msg)
            connection.send_error.assert_called_once()
            connection.user.id = "operator"
            connection.reset_mock()
            await unwrap(websocket_save)(self.hass, connection, msg)
            connection.send_error.assert_not_called()
            self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
            active = self.hass.data["open_hems"][entry.entry_id]
            self.assertEqual(
                active.energy_costs.data["days"],
                src.energy_costs.data["days"] if full else {},
            )
            page = await active.load.log.page("", "", 0)
            values = {e.get("test_value") for e in page["events"]}
            while page["next"]:
                page = await active.load.log.page("", "", page["next"], page["through"])
                values.update(e.get("test_value") for e in page["events"])
            self.assertTrue({42, 43} <= values)
