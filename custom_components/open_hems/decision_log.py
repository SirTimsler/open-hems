"""Local, per-entry decision history. Never persist arbitrary entity data."""

from __future__ import annotations

import json
import logging
import sqlite3
from asyncio import Lock
from collections import deque
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOG_RETENTION
from .runtime_metrics import RULE_KEYS

if TYPE_CHECKING:
    from .battery_cycle import BatteryCycle
    from .coordinator import OpenHemsCoordinator
    from .load_controller import LoadCommand, LoadController

_LOGGER = logging.getLogger(__name__)
RETENTION = LOG_RETENTION
_PAGE = 128
_MODES = {"hold", "charge_only", "discharge_only", "automatic", "custom_limits"}
_ERRORS = (sqlite3.Error, OSError, ValueError, TypeError)
Record = tuple[float, dict[str, Any]]


def log_path(hass: HomeAssistant, entry_id: str) -> Path:
    return Path(hass.config.path(".storage", f"{DOMAIN}.{entry_id}.log.sqlite"))


def remove_log(path: Path) -> None:
    for suffix in ("", "-journal", "-wal", "-shm"):
        Path(str(path) + suffix).unlink(missing_ok=True)


def period(start: str, end: str, now: datetime) -> tuple[float, float]:
    """Use HA wall time and include the entire last minute, including DST folds."""

    def boundary(value: str, last: bool) -> datetime:
        wall = datetime.strptime(value, "%Y-%m-%dT%H:%M")
        at = wall.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE, fold=int(last)).astimezone(
            UTC
        )
        if dt_util.as_local(at).replace(tzinfo=None) != wall:
            raise ValueError("Invalid local time")
        return at

    first = boundary(start, False) if start else now - RETENTION
    until = (
        boundary(end, True) + timedelta(minutes=1)
        if end
        else now + timedelta(microseconds=1)
    )
    if first >= until or (start and end and start > end):
        raise ValueError("Invalid interval")
    return max(first, now - RETENTION).timestamp(), min(
        until, now + timedelta(microseconds=1)
    ).timestamp()


def _transaction(
    path: Path,
    records: list[Record],
    cutoff: float,
    query: tuple[float, float, int, int] | None,
) -> dict | None:
    """Batch writes and read one bounded page, all outside the event loop."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, data TEXT)"
        )
        db.execute("CREATE INDEX IF NOT EXISTS log_time ON log(at)")
        db.executemany(
            "INSERT INTO log(at,data) VALUES (?,?)",
            (
                (at, json.dumps(data, separators=(",", ":"), allow_nan=False))
                for at, data in records
            ),
        )
        db.execute("DELETE FROM log WHERE at < ?", (cutoff,))
        if query is None:
            return None
        start, end, after, through = query
        # Freeze the upper bound when the first page is read. New events must
        # not extend an export in progress.
        if not through:
            through = db.execute("SELECT coalesce(max(id), 0) FROM log").fetchone()[0]
        rows = db.execute(
            "SELECT id,data FROM log WHERE at >= ? AND at < ? AND id > ? AND id <= ? ORDER BY id LIMIT ?",
            (start, end, after, through, _PAGE + 1),
        )
        events = []
        size = 0
        for key, data in rows:
            if events and (len(events) == _PAGE or size + len(data) > 512_000):
                return {"events": events, "next": after, "through": through}
            events.append(json.loads(data))
            after = key
            size += len(data)
        return {"events": events, "next": None, "through": through}


class DecisionLog:
    """Collect changes without waiting for disk in the control loop."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.path = log_path(hass, entry_id)
        self._pending: deque[Record] = deque(maxlen=1024)
        self._lock = Lock()
        self._listeners = []
        self._last: dict[str, tuple[datetime, dict]] = {}
        self._failed = False
        self._closed = False
        self.cost_decision: dict[str, Any] = {}

    def start(self) -> None:
        self._listeners = [
            async_track_time_interval(self.hass, self.flush, timedelta(minutes=1)),
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._stop),
        ]
        self.add(dt_util.utcnow(), "start")

    async def _stop(self, event: Event) -> None:
        await self.flush(dt_util.utcnow())

    async def close(self) -> None:
        if not self._listeners:
            return
        for unsubscribe in self._listeners:
            unsubscribe()
        self._listeners.clear()
        self.add(dt_util.utcnow(), "unload")
        await self.flush(dt_util.utcnow())
        self._closed = True

    async def flush(self, now: datetime) -> None:
        await self._run(now, None)

    async def page(
        self, start: str, end: str, after: int, through: int = 0
    ) -> dict | None:
        now = dt_util.utcnow()
        return await self._run(now, (*period(start, end, now), after, through))

    async def _run(
        self, now: datetime, query: tuple[float, float, int, int] | None
    ) -> dict | None:
        async with self._lock:
            if self._closed:
                return None
            batch = list(self._pending)
            self._pending.clear()
            try:
                result = await self.hass.async_add_executor_job(
                    _transaction, self.path, batch, (now - RETENTION).timestamp(), query
                )
            except _ERRORS as err:
                # Keep recent events for the next attempt even on a full disk.
                self._pending = deque(
                    (*batch, *self._pending), maxlen=self._pending.maxlen
                )
                if not self._failed:
                    _LOGGER.warning(
                        "Open HEMS decision log unavailable (%s)", type(err).__name__
                    )
                self._failed = True
                return None
            self._failed = False
            return result

    def add(self, now: datetime, event: str, **values: Any) -> None:
        self._pending.append(
            (
                now.timestamp(),
                {
                    "time": dt_util.as_local(now).isoformat(),
                    "event": event,
                    **values,
                },
            )
        )

    def _sample(self, now: datetime, event: str, state: dict, **values: Any) -> None:
        # Numeric fluctuations alone should not write a full decision every 5 s.
        if event in self._last:
            at, previous = self._last[event]
            if (
                state == previous
                and timedelta() <= now - at < timedelta(minutes=5)
                and dt_util.as_local(at).date() == dt_util.as_local(now).date()
            ):
                return
        self._last[event] = (now, state)
        self.add(now, event, **state, **values)

    def forecast(
        self,
        now: datetime,
        issues: list[dict],
        ages: dict[str, float],
        limit: timedelta,
    ) -> None:
        """Log changes immediately and sample ages without storing entity identifiers."""
        self._sample(
            now,
            "forecast",
            {"issues": issues, "rule_limit_seconds": int(limit.total_seconds())},
            oldest_seconds={key: int(age) for key, age in ages.items()},
        )

    def system(
        self,
        now: datetime,
        load: LoadController,
        data: dict,
        pv: float | None,
        grid: float | None,
        battery: float | None,
        soc: float | None,
    ) -> None:
        direction = (
            None
            if battery is None
            else ("discharge" if battery > 0 else "charge" if battery < 0 else "idle")
        )
        self._sample(
            now,
            "system",
            {
                "supply": load.supply.state,
                "overload": data.get("service_overload"),
                "tariff": load.workspace.get("current_tariff_level"),
                "price": data.get("current_tariff"),
                "source_status": data.get("tariff_source_status"),
                "direction": direction,
                "active_devices": [
                    run.rule["priority"] for run in load.device_rules.active_runs
                ],
                "loads": [
                    {
                        "position": i,
                        "action": status["action"],
                        "reason": "rule" if "rule_id" in status else status["reason"],
                    }
                    for i, item in enumerate(load.managed.loads, 1)
                    if not load.supply.paused
                    and (status := load.managed.status.get(item["id"]))
                ],
            },
            pv_w=pv,
            grid_w=grid,
            battery_w=battery,
            soc=soc,
        )

    def runtime(
        self,
        now: datetime,
        coordinator: OpenHemsCoordinator,
        data: dict,
        pair_status: str,
    ) -> None:
        """Record changes of source and validity without IDs or free text."""
        details = coordinator.runtime_details
        demand = coordinator.island_demand
        sources = coordinator.runtime_efficiency
        source = coordinator.load.workspace.get("energy_flow", {}).get("method", "dc")
        if coordinator.load.supply.paused:
            source = None
            if demand.entity:
                source = "inverter_ac" if demand.estimated else "house"
        learning = []
        for index, window in enumerate(coordinator.measurements.windows.values(), 1):
            if window.counters:
                learning.append(
                    {
                        "position": index,
                        "issue": window.issue or window.counters.interruption,
                        "last": window.capacity[-1][0] if window.capacity else None,
                        "capacity_kwh": window.capacity[-1][1]
                        if window.capacity
                        else None,
                    }
                )
        end = data["runtime_until"]
        updated = coordinator.forecast.hourly_updated_at
        self._sample(
            now,
            "runtime",
            {
                "supply": data["supply_mode"],
                "model": details.get("model"),
                "profile": coordinator.profile.status,
                "profile_estimate": coordinator.profile_runtime.status,
                "profile_fallback": coordinator.profile_runtime.used_baseload,
                "learned_percent": data["profile_progress"],
                "pv_source": coordinator.pv_method,
                "battery_source": sources["battery"]["source"],
                "inverter_source": sources["inverter"]["source"],
                "inverter_pair": pair_status
                if all(coordinator.curve.sources[:2])
                else "not_configured",
                "house_source": source,
                "missing": [
                    key
                    for key in (
                        "battery_soc",
                        "battery_energy",
                        "runtime_dynamic",
                        "runtime_current",
                    )
                    if data[key] is None
                ],
                "budget_status": data["island_budget_status"],
                "reserve_reason": details.get("reserve_reason"),
                "cycles": learning,
            },
            reserve_at=end.isoformat() if end else None,
            hourly_age_s=int((now - updated).total_seconds()) if updated else None,
            **{key: data[key] for key in RULE_KEYS if key != "profile_progress"},
        )

    def battery(self, now: datetime, cycle: BatteryCycle) -> None:
        load, plan = cycle.controller, cycle.plan
        actual = load._state(cycle.mode)
        rules = sorted(
            load.workspace.get("battery_rules", ()), key=lambda r: -r["priority"]
        )
        # Identify rules by their order and function. Names and free-form
        # condition values can contain personal information.
        decisions = [
            {
                "position": i,
                "action": rule["action"],
                "priority": rule["priority"],
                "result": plan.reasons.get(rule["id"]) or "selected",
                "checks": plan.checks.get(rule["id"], []),
                "issues": [item["reason"] for item in plan.issues.get(rule["id"], ())],
                **{
                    key: rule[key]
                    for key in ("tariff_window", "lower_soc", "upper_soc")
                    if key in rule
                },
                **({"target": rule["target"]} if rule["action"] == "mode" else {}),
            }
            for i, rule in enumerate(rules, 1)
            if rule["enabled"]
        ]
        # Retain a sanitised snapshot for the *following* metered interval.
        self.cost_decision = {
            "rules": [
                {
                    k: row[k]
                    for k in (
                        "position",
                        "priority",
                        "action",
                        "lower_soc",
                        "upper_soc",
                    )
                    if k in row
                }
                for row in decisions
                if row["result"] == "selected"
            ],
            "overridden": any(
                row["result"] == "device_rule_priority" for row in decisions
            ),
            "invalid": bool(plan.issues),
            "tariff": load.workspace.get("current_tariff_level"),
            "requested": cycle.requested_mode
            if cycle.requested_mode in _MODES
            else None,
            "reported": actual if actual in _MODES else None,
            "command": cycle.command_status,
            "reason": plan.status,
            "block": plan.block,
            "source": plan.mode_source,
            "reserve": plan.at_reserve,
            "morning_soc": plan.morning.limit_soc if plan.morning else None,
        }
        self._sample(
            now,
            "battery",
            {
                "tariff": load.workspace.get("current_tariff_level"),
                "next_peak": plan.tariff_peak.isoformat() if plan.tariff_peak else None,
                "rules": decisions,
                "block": plan.block,
                "phase": plan.phase,
                "mode_source": plan.mode_source,
                "mode_requested": cycle.requested_mode,
                "mode_reported": actual if actual in _MODES else None,
                "reason": plan.status,
                "control": cycle.status,
                "command_status": cycle.command_status,
                "limits_w": plan.power,
                "confirmed_w": cycle.confirmed_limits,
            },
            soc=plan.soc,
            battery_w=plan.battery_w,
            morning=asdict(plan.morning) if plan.morning else None,
            forecast=plan.morning_values,
        )

    def command(self, load: LoadController, entity: str, command: LoadCommand) -> None:
        cycle = load.battery_cycle
        role = (
            "mode"
            if entity == cycle.mode
            else "grid_charge"
            if entity == cycle.grid_charge
            else "output"
        )
        value = command.target
        command.confirmation_logged = command.confirmed
        self.add(
            dt_util.utcnow(),
            "command",
            output=role,
            position=list(load.commands).index(entity) + 1,
            target=value
            if isinstance(value, float) or value in _MODES | {"on", "off", "press"}
            else None,
            sent_at=dt_util.as_local(command.sent_at).isoformat(),
            result=command.result,
            confirmed=command.confirmed,
        )
