"""SQLite persistence for the cost ledger. All functions run outside the HA loop."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

_VERSION = 1
_MAPS = ("days", "flows", "simulation", "cost_intervals")
_SCHEMA = (
    "CREATE TABLE state (name TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    "CREATE TABLE days (day TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    "CREATE TABLE minutes (slot INTEGER PRIMARY KEY, flow TEXT, model TEXT)",
    "CREATE TABLE quarters (at INTEGER PRIMARY KEY, summary TEXT NOT NULL, frames TEXT)",
    "CREATE TABLE rules (id TEXT PRIMARY KEY, payload TEXT NOT NULL, last_use INTEGER NOT NULL)",
)


@dataclass
class Changes:
    """Keys touched since the previous snapshot. Values are absolute, never deltas."""

    days: set[str] = field(default_factory=set)
    minutes: set[str] = field(default_factory=set)
    quarters: set[str] = field(default_factory=set)
    minute_floor: int = 0
    quarter_floor: int = 0
    reset_minutes: bool = False
    metadata: bool = False

    def retry(self, failed: Changes) -> None:
        self.days.update(failed.days)
        self.minutes.update(failed.minutes)
        self.quarters.update(failed.quarters)
        self.minute_floor = max(self.minute_floor, failed.minute_floor)
        self.quarter_floor = max(self.quarter_floor, failed.quarter_floor)
        self.reset_minutes |= failed.reset_minutes
        self.metadata |= failed.metadata
        self.minutes = {k for k in self.minutes if int(k) >= self.minute_floor}
        self.quarters = {k for k in self.quarters if int(k) >= self.quarter_floor}

    def snapshot(self, data: dict) -> dict:
        """Only freeze mutable records involved in this transaction."""
        result = {k: v for k, v in data.items() if k not in _MAPS}
        for name, keys in zip(
            _MAPS, (self.days, self.minutes, self.minutes, self.quarters), strict=True
        ):
            if name in data:
                source = data[name]
                result[name] = {k: source[k] for k in keys if k in source}
        return result


def _encode(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), allow_nan=False)


def _open(path: Path) -> sqlite3.Connection:
    # Never silently create an empty replacement for a missing/corrupt database.
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5)
    try:
        if db.execute("PRAGMA user_version").fetchone()[0] != _VERSION:
            raise ValueError("Unknown cost database version")
    except (sqlite3.Error, ValueError):
        db.close()
        raise
    return db


def _pack(db: sqlite3.Connection, at: int, row: dict) -> tuple[str, str | None]:
    def reference(rule: dict) -> str:
        # The same rule may have had another position or hardware power profile.
        payload = json.dumps(
            rule, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        key = sha256(payload.encode()).hexdigest()
        db.execute(
            "INSERT INTO rules VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "last_use=excluded.last_use WHERE last_use<excluded.last_use",
            (key, payload, at),
        )
        return key

    summary = dict(row)
    frames = summary.pop("_frames", None)
    if "_shifts" in summary:
        summary["_shifts"] = [
            dict(item, rule=reference(item["rule"])) for item in summary["_shifts"]
        ]
    if frames is None:
        return _encode(summary), None
    packed = []
    for frame in frames:
        control = dict(frame["control"])
        if "rules" in control:
            control["rules"] = [reference(r) for r in control["rules"]]
        packed.append(dict(frame, control=control))
    return _encode(summary), _encode(packed)


def _write(db: sqlite3.Connection, data: dict, changes: Changes) -> None:
    # Retain the exact set of optional fields, even empty maps and cleared checkpoints.
    names = set(data).difference(_MAPS)
    db.executemany(
        "DELETE FROM state WHERE name=?",
        [
            (n,)
            for (n,) in db.execute("SELECT name FROM state")
            if n not in names and n != "_maps"
        ],
    )
    state = [(n, _encode(data[n])) for n in names]
    state.append(("_maps", _encode([k for k in _MAPS if k in data])))
    db.executemany(
        "INSERT INTO state VALUES(?,?) ON CONFLICT(name) DO UPDATE SET "
        "payload=excluded.payload WHERE payload!=excluded.payload",
        state,
    )
    days = data.get("days", {})
    db.executemany(
        "DELETE FROM days WHERE day=?", [(k,) for k in changes.days - days.keys()]
    )
    db.executemany(
        "INSERT INTO days VALUES(?,?) ON CONFLICT(day) DO UPDATE SET payload=excluded.payload",
        [(k, _encode(v)) for k, v in days.items()],
    )
    if changes.reset_minutes:
        db.execute("DELETE FROM minutes")
    if changes.minute_floor:
        db.execute("DELETE FROM minutes WHERE slot<?", (changes.minute_floor,))
    flows, model = data.get("flows", {}), data.get("simulation", {})
    db.executemany(
        "INSERT OR REPLACE INTO minutes VALUES(?,?,?)",
        (
            (
                int(k),
                _encode(flows[k]) if k in flows else None,
                _encode(model[k]) if k in model else None,
            )
            for k in sorted(flows.keys() | model.keys())
            if int(k) >= changes.minute_floor
        ),
    )
    if changes.quarter_floor:
        db.execute("DELETE FROM quarters WHERE at<?", (changes.quarter_floor,))
        db.execute("DELETE FROM rules WHERE last_use<?", (changes.quarter_floor,))
    for k, row in data.get("cost_intervals", {}).items():
        at = int(k)
        if at < changes.quarter_floor:
            continue
        summary, frames = _pack(db, at, row)
        # An older quarter can be repriced by a delayed load with its frames on disk.
        if row.get("_overflow"):
            db.execute(
                "INSERT OR REPLACE INTO quarters VALUES(?,?,NULL)", (at, summary)
            )
        else:
            db.execute(
                "INSERT INTO quarters VALUES(?,?,?) ON CONFLICT(at) DO UPDATE SET "
                "summary=excluded.summary, frames=coalesce(excluded.frames,frames)",
                (at, summary, frames),
            )


def _quarters(db: sqlite3.Connection, left: int, right: int, frames_from: int) -> dict:
    rules = {}

    def rule(key: str) -> dict:
        if key not in rules:
            row = db.execute("SELECT payload FROM rules WHERE id=?", (key,)).fetchone()
            if row is None:
                raise ValueError("Missing cost rule")
            rules[key] = json.loads(row[0])
        return rules[key]

    rows = {}
    for at, summary, frames in db.execute(
        "SELECT at,summary,CASE WHEN at>=? THEN frames END FROM quarters "
        "WHERE at>=? AND at<? ORDER BY at",
        (frames_from, left, right),
    ):
        row = rows[str(at)] = json.loads(summary)
        for item in row.get("_shifts", ()):
            item["rule"] = rule(item["rule"])
        if frames is not None:
            row["_frames"] = json.loads(frames)
            for frame in row["_frames"]:
                control = frame["control"]
                if "rules" in control:
                    control["rules"] = [rule(key) for key in control["rules"]]
    return rows


def read_range(path: Path, left: int, right: int, replay: bool) -> dict:
    with closing(_open(path)) as db:
        return _quarters(db, left, right, left if replay else right)


def _read(db: sqlite3.Connection, full: bool) -> dict:
    data = {k: json.loads(v) for k, v in db.execute("SELECT name,payload FROM state")}
    for name in data.pop("_maps"):
        data[name] = {}
    for day, payload in db.execute("SELECT day,payload FROM days ORDER BY rowid"):
        data["days"][day] = json.loads(payload)
    for slot, flow, model in db.execute(
        "SELECT slot,flow,model FROM minutes ORDER BY slot"
    ):
        if flow is not None:
            data["flows"][str(slot)] = json.loads(flow)
        if model is not None:
            data["simulation"][str(slot)] = json.loads(model)
    if "cost_intervals" in data:
        last = db.execute("SELECT coalesce(max(at),0) FROM quarters").fetchone()[0]
        # Keep financial rows for the correction buffer. Only the latest
        # measurement window can still accumulate new battery samples.
        first = min((int(k) * 60 for k in data.get("flows", {})), default=last)
        data["cost_intervals"] = _quarters(
            db,
            0 if full else min(first // 900 * 900, last),
            last + 1,
            0 if full else last,
        )
    return data


def _replace(db: sqlite3.Connection, data: dict) -> None:
    for table in ("days", "minutes", "quarters", "state", "rules"):
        db.execute(f"DELETE FROM {table}")
    _write(db, data, Changes())
    if _read(db, True) != data:
        raise ValueError("Cost history verification failed")


def write(path: Path, data: dict, changes: Changes | None) -> None:
    with closing(_open(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if changes is None:
            _replace(db, data)
        else:
            _write(db, data, changes)


def _cleanup(path: Path) -> None:
    for suffix in ("", "-journal", "-wal", "-shm"):
        Path(str(path) + suffix).unlink(missing_ok=True)


def remove(path: Path) -> None:
    _cleanup(path)
    _cleanup(path.with_suffix(".building"))
    path.with_suffix(".previous").unlink(missing_ok=True)
    path.with_suffix(".active").unlink(missing_ok=True)
    path.with_suffix("").unlink(missing_ok=True)


def _validate(data: dict) -> None:
    for name in (*_MAPS, "archived", "starts", "archived_months"):
        if not isinstance(data.get(name, {}), dict):
            raise TypeError("Invalid cost records")
    for name in ("events", "pending"):
        if not isinstance(data.get(name), list):
            raise TypeError("Invalid cost events")
    if any(
        not isinstance(row, dict)
        or not all(type(n) in (float, int) for n in row.values())
        for row in data["days"].values()
    ):
        raise ValueError("Invalid daily totals")
    if any(
        not isinstance(row, list) or len(row) != 6 for row in data["flows"].values()
    ):
        raise ValueError("Invalid minute totals")


def initialize(path: Path, empty: dict) -> dict:
    """Verify the complete internal store before publishing the SQLite file."""
    legacy = path.with_suffix("")
    previous = path.with_suffix(".previous")
    marker = path.with_suffix(".active")
    tmp = path.with_suffix(".building")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and marker.exists() and legacy.exists():
        raise ValueError("Conflicting legacy and active cost histories")
    if not path.exists():
        if marker.exists() or previous.exists():
            raise ValueError("Missing active cost database")
        data = empty.copy()
        if legacy.exists():
            envelope = json.loads(legacy.read_bytes())
            if envelope["version"] != 1 or envelope["key"] != legacy.name:
                raise ValueError("Unexpected cost history")
            if envelope.get("minor_version", 1) != 1 or not isinstance(
                envelope["data"], dict
            ):
                raise ValueError("Unsupported cost history")
            data.update(envelope["data"])
            _validate(data)
        _cleanup(tmp)
        tmp.touch(mode=0o600, exist_ok=False)
        try:
            with closing(sqlite3.connect(tmp)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                for sql in _SCHEMA:
                    db.execute(sql)
                db.execute(f"PRAGMA user_version={_VERSION}")
                _replace(db, data)
            with closing(_open(tmp)) as db:
                if _read(db, True) != data:
                    raise ValueError("Cost migration mismatch")
            os.replace(tmp, path)
        finally:
            _cleanup(tmp)
    with closing(_open(path)) as db:
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Invalid cost database")
        result = _read(db, False)
    _validate(result)
    if not marker.exists():
        if legacy.exists():
            os.replace(legacy, previous)
        marker.touch(mode=0o600)
    if previous.exists() and time.time() - marker.stat().st_mtime > 14 * 86400:
        previous.unlink()
    return result


def export_legacy(path: Path, directory: Path) -> Path:
    """Produce a verified v1 store for an offline downgrade. Never replace a backup."""
    with closing(_open(path)) as db, db:
        db.execute("BEGIN")
        data = _read(db, True)
    _validate(data)
    name = path.with_suffix("").name
    target = directory / name
    envelope = {"version": 1, "minor_version": 1, "key": name, "data": data}
    encoded = _encode(envelope).encode()
    target.touch(mode=0o600, exist_ok=False)
    try:
        with target.open("wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        if json.loads(target.read_bytes()) != envelope:
            raise ValueError("Legacy cost export verification failed")
    except (ValueError, OSError):
        target.unlink(missing_ok=True)
        raise
    return target


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Export Open HEMS SQLite costs for an offline downgrade"
    )
    parser.add_argument("database", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(export_legacy(args.database.resolve(), args.destination))
