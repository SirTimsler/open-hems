"""Short-lived, admin-bound ZIP transfers for the existing settings workflow."""

from __future__ import annotations

import base64
import sqlite3
from asyncio import TimerHandle
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import archive, cost_database
from .archive import require
from .const import DOMAIN
from .cost_diagnostics import CostDiagnostics
from .decision_log import RETENTION

if TYPE_CHECKING:
    from .coordinator import OpenHemsCoordinator

_KEY = f"{DOMAIN}_archives"


@dataclass
class Transfer:
    directory: TemporaryDirectory
    owner: tuple[str, str]
    revision: str
    token: str
    mode: str
    offset: int = 0
    size: int = 0
    selected: set[str] = field(default_factory=set)
    model: dict | None = None
    timer: TimerHandle | None = None

    @property
    def path(self) -> Path:
        return Path(self.directory.name) / "backup.zip"

    @property
    def stage(self) -> Path:
        return self.path.with_suffix(".sqlite")

    def discard(self, hass: HomeAssistant) -> None:
        if self.timer:
            self.timer.cancel()
        if hass.data[_KEY].pop(self.token, None):
            hass.async_add_executor_job(self.directory.cleanup)

    def renew(self, hass: HomeAssistant) -> None:
        if self.timer:
            self.timer.cancel()
        self.timer = hass.loop.call_later(1800, self.discard, hass)

    def chunk(self, payload: str | None) -> dict:
        if self.mode == "upload":
            data = base64.b64decode(payload, validate=True)
            require(
                0 < len(data) <= archive.CHUNK
                and self.offset + len(data) <= archive.MAX_SIZE
            )
            with self.path.open("ab") as file:
                file.write(data)
            self.offset += len(data)
            return {"offset": self.offset}
        require(self.mode == "download" and self.offset < self.size)
        with self.path.open("rb") as file:
            file.seek(self.offset)
            data = file.read(archive.CHUNK)
        require(data)
        self.offset += len(data)
        return {"data": base64.b64encode(data).decode(), "offset": self.offset}


def lookup(
    hass: HomeAssistant, owner: tuple[str, str], revision: str, token: str
) -> Transfer:
    transfer = hass.data[_KEY][token]
    require(transfer.owner == owner and transfer.revision == revision)
    transfer.renew(hass)
    return transfer


async def begin(
    hass: HomeAssistant, owner: tuple[str, str], revision: str, mode: str
) -> Transfer:
    transfers = hass.data.setdefault(_KEY, {})
    for old in list(transfers.values()):
        if old.owner == owner and old.mode == mode:
            old.discard(hass)
    require(len(transfers) < 8)
    directory = await hass.async_add_executor_job(TemporaryDirectory)
    transfer = Transfer(directory, owner, revision, token_hex(24), mode)
    transfers[transfer.token] = transfer
    transfer.renew(hass)
    return transfer


async def export(
    hass: HomeAssistant,
    coordinator: OpenHemsCoordinator,
    transfer: Transfer,
    msg: dict,
    snapshot: Callable[[OpenHemsCoordinator, dict], dict],
) -> None:
    ledger = coordinator.energy_costs
    store = ledger.store
    log = coordinator.load.log
    async with store._lock, log._lock:
        require(not store._closed and not log._closed)
        # No await between the settings/learning snapshot, ledger delta and log tail.
        settings = deepcopy(snapshot(coordinator, msg))
        analysis = events = None
        if msg.get("analysis"):
            changes = deepcopy(store.changes)
            analysis = (store.path, deepcopy(changes.snapshot(ledger.data)), changes)
        if msg.get("log"):
            events = (
                log.path,
                deepcopy(list(log._pending)),
                (dt_util.utcnow() - RETENTION).timestamp(),
            )
        transfer.size = await hass.async_add_executor_job(
            archive.create, transfer.path, settings, analysis, events
        )


async def restore(
    hass: HomeAssistant, coordinator: OpenHemsCoordinator, transfer: Transfer
) -> bool:
    selected = transfer.selected
    ledger = coordinator.energy_costs
    store = ledger.store
    log = coordinator.load.log
    history = "cost_history" in selected
    logging = "log" in selected
    if not history and not logging:
        return True
    async with store._lock, log._lock:
        if store._closed or log._closed or (history and not store.available):
            return False
        ledger._restoring = history
        # Keep events produced during the transaction, and keep the old queue
        # too if the transaction fails.
        tail = log._pending[-1] if log._pending else None
        try:
            replacement = await hass.async_add_executor_job(
                archive.install,
                transfer.stage,
                store.path if history else None,
                log.path if logging else None,
                dt_util.utcnow().timestamp(),
            )
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            return False
        finally:
            ledger._restoring = False
        if history:
            store._cancel()
            store.changes = cost_database.Changes()
            store._last_minute_floor = 0
            store.failed = False
            ledger.data.clear()
            ledger.data.update(replacement)
            ledger._last_prune = None
            ledger.diagnostics = CostDiagnostics(ledger)
            ledger.pause()
            ledger.comparison.status = "waiting"
            ledger.dirty = False
        if logging:
            if tail is not None and any(item is tail for item in log._pending):
                while log._pending.popleft() is not tail:
                    pass
            log._last.clear()
        return True
