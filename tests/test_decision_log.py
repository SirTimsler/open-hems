"""Decision log retention, export boundaries, isolation and command feedback."""

import json
from datetime import UTC, datetime, timedelta
from inspect import unwrap
from unittest import TestCase
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from homeassistant.exceptions import Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.decision_log import DecisionLog, period
from custom_components.open_hems.settings import websocket_log
from tests.test_open_hems import HomeAssistantTestCase


class PeriodTest(TestCase):
    def test_wall_clock_boundaries(self):
        with patch.object(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("Europe/Zurich")):
            now = datetime(2026, 10, 26, tzinfo=UTC)
            first, end = period("2026-10-25T02:00", "2026-10-25T02:59", now)
            self.assertEqual(end - first, 7200)
            with self.assertRaises(ValueError):
                period("2026-03-29T02:30", "", now)
            with self.assertRaises(ValueError):
                period("2026-10-24T22:00", "2026-10-24T21:59", now)
            with self.assertRaises(ValueError):
                period("not-a-date", "", now)


class LogTest(HomeAssistantTestCase):
    async def test_retention_restart_and_pages(self):
        now = dt_util.utcnow()
        log = DecisionLog(self.hass, "test")
        log.add(now - timedelta(days=14, seconds=1), "expired")
        log.add(now - timedelta(days=14), "boundary")
        for i in range(130):
            log.add(now, "sample", index=i)
        await log.flush(now)
        with patch.object(dt_util, "utcnow", return_value=now):
            restored = DecisionLog(self.hass, "test")
            page = await restored.page("", "", 0)
            self.assertEqual(page["events"][0]["event"], "boundary")
            self.assertIsNotNone(page["next"])
            restored.add(now, "newer")
            tail = await restored.page("", "", page["next"], page["through"])
            self.assertIsNone(tail["next"])
            self.assertEqual(
                [e["index"] for e in page["events"][1:] + tail["events"]],
                list(range(130)),
            )
            other = DecisionLog(self.hass, "other")
            self.assertEqual((await other.page("", "", 0))["events"], [])
        with patch.object(dt_util, "utcnow", return_value=now + timedelta(days=15)):
            self.assertEqual((await restored.page("", "", 0))["events"], [])

    async def test_failure_preserves_buffer_and_control(self):
        log = DecisionLog(self.hass, "retry")
        log.add(dt_util.utcnow(), "first")
        with (
            patch(
                "custom_components.open_hems.decision_log._transaction",
                side_effect=OSError,
            ),
            self.assertLogs(
                "custom_components.open_hems.decision_log", level="WARNING"
            ),
        ):
            await log.flush(dt_util.utcnow())
        log.add(dt_util.utcnow(), "second")
        self.assertEqual(
            [row["event"] for row in (await log.page("", "", 0))["events"]],
            ["first", "second"],
        )

    async def test_admin_export_and_removal(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        load = self.hass.data[DOMAIN][entry.entry_id].load
        log = load.log
        connection = MagicMock()
        msg = {"id": 1, "entry": entry.entry_id, "start": "", "end": "", "after": 0}
        connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            websocket_log(self.hass, connection, msg)
        await unwrap(websocket_log)(self.hass, connection, msg | {"start": "bad"})
        self.assertEqual(connection.send_error.call_args.args[1], "invalid_period")
        load.record_command("select.private", "secret", result="failed")
        self.hass.states.async_set("switch.private", "off")
        load.record_command("switch.private", "on", result="accepted")
        self.hass.states.async_set("switch.private", "on")
        await load.async_update(dt_util.utcnow())
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        await unwrap(websocket_log)(self.hass, connection, msg)
        events = connection.send_result.call_args.args[1]["events"]
        self.assertIn("unload", [e["event"] for e in events])
        self.assertEqual(
            next(e["battery_w"] for e in events if e["event"] == "system"), 200
        )
        commands = [e for e in events if e["event"] == "command"]
        self.assertEqual([e["confirmed"] for e in commands], [False, False, True])
        for private in ["secret", "private", "sensor.test", entry.entry_id]:
            self.assertNotIn(private, json.dumps(events))
        self.assertTrue(log.path.exists())
        await self.hass.config_entries.async_remove(entry.entry_id)
        self.assertFalse(log.path.exists())
