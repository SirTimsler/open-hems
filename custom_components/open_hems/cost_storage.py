"""Serialize cost writes, reads and imports without blocking Home Assistant."""

from __future__ import annotations

import logging
import sqlite3
from asyncio import Lock, TimerHandle
from copy import deepcopy
from pathlib import Path

from homeassistant.components import persistent_notification
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import Event, HomeAssistant, callback

from . import cost_database as database
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_ERRORS = (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError)


class CostUnavailableError(Exception):
    """A valid request could not read the cost history."""


class CostStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.key = f"{DOMAIN}.{entry_id}.energy_costs"
        self.path = Path(hass.config.path(".storage", self.key + ".sqlite"))
        self.changes = database.Changes()
        self._lock = Lock()
        self._timer: TimerHandle | None = None
        self._remove_listener = None
        self._closed = False
        self._last_minute_floor = 0
        self.failed = False
        self.available = False

    def _error(self, error: Exception) -> None:
        if not self.failed:
            _LOGGER.error(
                "Cost storage failed (%s). Check disk space and the cost database",
                type(error).__name__,
            )
            persistent_notification.async_create(
                self.hass,
                "Open HEMS konnte die Kostenhistorie nicht lesen oder sichern. "
                "Prüfe Speicherplatz und Sicherung. Bei längerer Störung oder einem Neustart können Messlücken entstehen. "
                "Die Gerätesteuerung läuft unabhängig weiter.",
                title="Open HEMS · Kostenhistorie",
                notification_id=self.key,
            )
        self.failed = True

    async def async_setup(self, data: dict) -> bool:
        try:
            data.update(
                await self.hass.async_add_executor_job(
                    database.initialize, self.path, data.copy()
                )
            )
        except _ERRORS as exc:
            self._error(exc)
            return False
        self.available = True
        persistent_notification.async_dismiss(self.hass, self.key)

        async def final_write(_event: Event) -> None:
            self._remove_listener = None
            await self.async_close(data)

        self._remove_listener = self.hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_FINAL_WRITE, final_write
        )
        return True

    def _cancel(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None

    @callback
    def async_delay_save(self, data: dict, delay: int) -> None:
        if self._closed or self._timer or not self.available:
            return

        @callback
        def start() -> None:
            self._timer = None
            self.hass.async_create_task(self.async_flush(data))

        self._timer = self.hass.loop.call_later(delay, start)

    async def async_flush(self, data: dict) -> bool:
        async with self._lock:
            if self._closed or not self.available:
                return False
            return await self._flush(data)

    async def _flush(self, data: dict) -> bool:
        if self.changes == database.Changes() and not self.failed:
            return True
        pending, self.changes = self.changes, database.Changes()
        batch = pending.snapshot(data)
        # Completed events and queued sessions are immutable. Their lists
        # can change while a write is running, so freeze the membership.
        events = batch.pop("events")
        sessions = batch.pop("pending")
        batch = deepcopy(batch)
        batch.update(events=events.copy(), pending=sessions.copy())
        try:
            await self.hass.async_add_executor_job(
                database.write, self.path, batch, pending
            )
        except _ERRORS as exc:
            if pending.quarter_floor and any(
                int(k) < pending.quarter_floor for k in pending.quarters
            ):
                _LOGGER.error("Cost diagnostics expired before storage recovered")
            self.changes.retry(pending)
            self._error(exc)
            self.async_delay_save(data, 60)
            return False
        if self.failed:
            self.failed = False
            persistent_notification.async_dismiss(self.hass, self.key)
        rows = data.get("cost_intervals", {})
        if rows:
            # The correction buffer may still reprice a closed minute. Its
            # original control frames are immutable and stay on disk.
            last = max(map(int, rows))
            if pending.minute_floor:
                self._last_minute_floor = pending.minute_floor
            oldest = self._last_minute_floor * 60 if data["flows"] else last
            for k in tuple(rows):
                if int(k) >= last or k in self.changes.quarters:
                    continue
                if int(k) + 900 <= oldest:
                    del rows[k]
                else:
                    rows[k].pop("_frames", None)
        return True

    async def async_close(self, data: dict) -> None:
        self._cancel()
        if self._remove_listener:
            self._remove_listener()
            self._remove_listener = None
        async with self._lock:
            if self._closed or not self.available:
                return
            self._closed = True
            if self.changes != database.Changes() or self.failed:
                await self._flush(data)

    async def async_replace(self, data: dict, replacement: dict) -> bool:
        async with self._lock:
            if self._closed or not self.available:
                return False
            try:
                await self.hass.async_add_executor_job(
                    database.write, self.path, replacement, None
                )
            except _ERRORS as exc:
                self._error(exc)
                return False
            self._cancel()
            if self.failed:
                self.failed = False
                persistent_notification.async_dismiss(self.hass, self.key)
            self.changes = database.Changes()
            self._last_minute_floor = 0
            # Keep the same object for the shutdown listener and queued jobs.
            data.clear()
            data.update(replacement)
            return True

    async def async_rows(self, data: dict, left: int, right: int, replay: bool) -> dict:
        async with self._lock:
            try:
                if not self.available:
                    raise ValueError("Cost history unavailable")
                rows = await self.hass.async_add_executor_job(
                    database.read_range, self.path, left, right, replay
                )
            except _ERRORS as exc:
                self._error(exc)
                raise CostUnavailableError from exc
            # Include unsaved changes made even while the database was read.
            for key, row in data.get("cost_intervals", {}).items():
                if left <= int(key) < right:
                    if replay and not row.get("_overflow"):
                        rows[key] = {**rows.get(key, {}), **row}
                    else:
                        rows[key] = row
            return rows

    async def async_remove(self) -> None:
        await self.hass.async_add_executor_job(database.remove, self.path)
        persistent_notification.async_dismiss(self.hass, self.key)
