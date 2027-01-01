"""Bounded, logical backups. Never extract paths or open an uploaded database."""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from struct import unpack
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from . import cost_database as costs
from .cost_diagnostics import _report
from .decision_log import RETENTION, _transaction
from .energy_costs import COST_HISTORY_SCHEMA

MIB = 1024**2
MAX_SIZE = 128 * MIB
CHUNK = 192 * 1024
_SETTINGS = "settings.json"
_ANALYSIS = "analysis.jsonl"
_LOG = "log.jsonl"
_MANIFEST = "manifest.json"
_TABLES = ("state", "days", "minutes", "rules", "quarters")


def require(condition: object) -> None:
    if not condition:
        raise ValueError("Invalid Open HEMS archive")


def check_public(value: object) -> None:
    """Refuse credential fields and private API query strings, including in old settings."""
    if isinstance(value, dict):
        for key, item in value.items():
            require(
                key.lower()
                not in {
                    "password",
                    "token",
                    "access_token",
                    "refresh_token",
                    "api_key",
                    "apikey",
                    "secret",
                    "authorization",
                    "credentials",
                }
            )
            if key.endswith("url") and isinstance(item, str):
                parsed = urlsplit(item)
                require(
                    parsed.username is None and not parsed.query and not parsed.fragment
                )
            check_public(item)
    elif isinstance(value, list):
        for item in value:
            check_public(item)
    elif isinstance(value, float):
        require(math.isfinite(value))


def _encode(value: object) -> bytes:
    return (costs._encode(value) + "\n").encode()


def _analysis(path: Path, batch: dict, changes: costs.Changes) -> Iterator[bytes]:
    # Overlay the frozen delta, including corrections to disk-only frames.
    # Closing without commit leaves both the writer and its dirty keys untouched.
    with closing(costs._open(path)) as db:
        db.execute("BEGIN")
        costs._write(db, batch, changes)
        yield _encode(["buffer", batch["pending"], batch.get("simulation_model")])
        for table in ("minutes", "rules", "quarters"):
            for row in db.execute(f"SELECT * FROM {table}"):
                yield _encode([table, *row])


def _events(path: Path, pending: list, cutoff: float) -> Iterator[bytes]:
    if path.exists():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            for at, data in db.execute(
                "SELECT at,data FROM log WHERE at>=? ORDER BY id", (cutoff,)
            ):
                yield _encode([at, json.loads(data)])
    for at, data in pending:
        if at >= cutoff:
            yield _encode([at, data])


def create(
    path: Path, settings: dict, analysis: tuple | None, log: tuple | None
) -> int:
    check_public(settings)
    parts = {_SETTINGS: iter([_encode(settings)])}
    if analysis:
        parts[_ANALYSIS] = _analysis(*analysis)
    if log:
        parts[_LOG] = _events(*log)
    hashes = {}
    total = 0
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=4) as archive:
        for name, records in parts.items():
            digest = sha256()
            with archive.open(name, "w") as target:
                for line in records:
                    total += len(line)
                    require(len(line) <= 8 * MIB and total <= 512 * MIB)
                    digest.update(line)
                    target.write(line)
            hashes[name] = digest.hexdigest()
        archive.writestr(
            _MANIFEST, _encode({"format": "open_hems", "version": 1, "files": hashes})
        )
    size = path.stat().st_size
    require(size <= MAX_SIZE)
    return size


def _numbers(row: dict, names: str) -> None:
    require(
        isinstance(row, dict)
        and all(
            type(row[k]) in (float, int) and abs(row[k]) < 1e15 for k in names.split()
        )
    )


def _rule(rule: dict) -> None:
    _numbers(rule, "priority position")
    require(isinstance(rule["id"], str) and isinstance(rule["action"], str))
    for key in (
        "lower_soc",
        "upper_soc",
        "watts",
        "min_pv_w",
        "min_surplus_w",
        "stability_seconds",
    ):
        if rule.get(key) is not None:
            _numbers(rule, key)
    if rule["action"] == "charge_limit":
        _numbers(rule, "upper_soc")
    if rule["action"] == "reserve":
        _numbers(rule, "lower_soc")
    if rule["action"] == "mode":
        require(isinstance(rule["target"], str))
    if rule["action"] == "profile":
        require("watts" in rule)


def _buffer(pending: list, model: dict | None) -> dict:
    require(isinstance(pending, list) and len(pending) <= 4096)
    for run in pending:
        _numbers(run, "start reference offset")
        require(
            isinstance(run["name"], str)
            and len(run["name"]) <= 100
            and type(run["offset"]) is int
            and abs(run["offset"]) <= 1500
        )
        require(
            0 <= run["start"] <= 253402214399 and 0 <= run["reference"] <= 253402214399
        )
        require(isinstance(run["profile"], dict) and run["profile"])
        for slot, value in run["profile"].items():
            require(
                slot.isdecimal()
                and int(slot) < 5_000_000_000
                and type(value) in (int, float)
                and 0 <= value < 1e12
            )
        if run.get("trigger"):
            _rule(run["trigger"])
    data = {"pending": pending, "flows": {}, "cost_intervals": {}}
    if model is not None:
        _numbers(model, "capacity reserve")
        require(model["capacity"] > 0 and type(model["pv_ac"]) is bool)
        for key in ("price", "charge_w", "discharge_w"):
            if model[key] is not None:
                _numbers(model, key)
        data.update(simulation_model=model, simulation={})
    return data


def _minute(slot: int, flow: str, model: str | None) -> None:
    require(type(slot) is int and 0 <= slot < 5_000_000_000)
    values = json.loads(flow)
    require(
        isinstance(values, list)
        and len(values) == 6
        and all(type(n) in (int, float) and abs(n) < 1e15 for n in values)
    )
    if model is not None:
        rows = json.loads(model)
        require(isinstance(rows, list) and len(rows) <= 120)
        for row in rows:
            _numbers(
                row,
                "start end house solar eta inverter buy sell price opening virtual_cost stock",
            )
            require(
                slot * 60 <= row["start"] < row["end"] <= (slot + 1) * 60
                and row["eta"] > 0
                and row["inverter"] > 0
                and type(row["continuation"]) is bool
            )
            check_public(row)


def _quarter(db: sqlite3.Connection, at: int, summary: str, frames: str | None) -> None:
    require(type(at) is int and 0 <= at < 253402214399 and at % 900 == 0)
    row = json.loads(summary)
    _numbers(row, "start end")
    require(at <= row["start"] < row["end"] <= at + 900 and "_frames" not in row)
    check_public(row)
    require(isinstance(row.get("decision", {}), dict))
    for key, value in row.items():
        if key not in {
            "_shifts",
            "decision",
            "target_day",
            "starts",
            "load_priorities",
        }:
            require(type(value) in (int, float, bool) and abs(value) < 1e15)
    _report(row, UTC)
    refs = set()
    for shift in row.get("_shifts", []):
        _numbers(shift, "count at start delta net buy sell actual")
        refs.add(shift["rule"])
    if frames is not None:
        parts = json.loads(frames)
        require(isinstance(parts, list) and len(parts) <= 60)
        check_public(parts)
        for part in parts:
            _numbers(part, "start end before after house solar eta inverter actual")
            require(
                isinstance(part["basis"], list)
                and len(part["basis"]) == 7
                and isinstance(part["control"], dict)
            )
            require(
                at <= part["start"] < part["end"] <= at + 900
                and part["eta"] > 0
                and part["inverter"] > 0
            )
            basis = part["basis"]
            require(
                all(
                    type(n) in (float, int) or (n is None and i in (2, 3))
                    for i, n in enumerate(basis)
                )
                and basis[0] > 0
            )
            rules = part["control"].get("rules", [])
            require(isinstance(rules, list) and len(rules) <= 500)
            refs.update(rules)
    for key in refs:
        require(
            db.execute(
                "SELECT 1 FROM rules WHERE id=? AND last_use>=?", (key, at)
            ).fetchone()
        )


def _stage_analysis(db: sqlite3.Connection, records: Iterator, data: dict) -> None:
    kind, pending, model = next(records, ())
    require(kind == "buffer")
    data.update(_buffer(pending, model))
    costs._write(db, data, costs.Changes())
    counts = {"minutes": 10000, "rules": 100000, "quarters": 1600}
    minute_bytes = summary_bytes = 0
    for kind, a, b, c in records:
        counts[kind] -= 1
        require(counts[kind] >= 0)
        if kind == "minutes":
            minute_bytes += len(b) + len(c or "")
            require(minute_bytes <= 16 * MIB and (c is None or model is not None))
            _minute(a, b, c)
        elif kind == "rules":
            require(
                type(c) is int
                and len(b) <= 8192
                and sha256(b.encode()).hexdigest() == a
            )
            rule = json.loads(b)
            _rule(rule)
            check_public(rule)
        else:
            summary_bytes += len(b)
            require(summary_bytes <= 32 * MIB)
            _quarter(db, a, b, c)
        db.execute(f"INSERT INTO {kind} VALUES(?,?,?)", (a, b, c))
    costs._validate(costs._read(db, False))


def _records(archive: ZipFile, name: str, digest: str) -> Iterator:
    checksum = sha256()
    with archive.open(name) as source:
        while line := source.readline(8 * MIB + 1):
            require(len(line) <= 8 * MIB)
            checksum.update(line)
            value = json.loads(line)
            check_public(value)
            yield value
    require(checksum.hexdigest() == digest)


def prepare(path: Path, stage: Path, selected: set[str]) -> tuple[dict, dict | None]:
    """Validate the entire container before offering a draft, even for partial imports."""
    with path.open("rb") as source:
        # Only simple ZIPs written by this exporter. Bound the central directory
        # before ZipFile allocates a ZipInfo for every entry.
        source.seek(-22, 2)
        sig, disk, start, n, count, size, offset, comment = unpack(
            "<4s4H2IH", source.read(22)
        )
        require(
            sig == b"PK\x05\x06"
            and disk == start == comment == 0
            and 2 <= n == count <= 4
            and size < 2048
            and offset + size + 22 == source.tell() <= MAX_SIZE
        )
    with ZipFile(path) as archive, closing(sqlite3.connect(stage)) as db, db:
        names = set(archive.namelist())
        require(
            len(names) == len(archive.infolist()) == n
            and names <= {_SETTINGS, _MANIFEST, _ANALYSIS, _LOG}
        )
        require(
            all(
                i.compress_type == ZIP_DEFLATED
                and i.orig_filename == i.filename
                and not i.flag_bits
                for i in archive.infolist()
            )
        )
        require(
            sum(i.file_size for i in archive.infolist()) <= 513 * MIB
            and archive.getinfo(_MANIFEST).file_size <= 1024
        )
        manifest = json.loads(archive.read(_MANIFEST))
        require(manifest["format"] == "open_hems" and manifest["version"] == 1)
        hashes = manifest["files"]
        require(
            set(hashes) == names - {_MANIFEST}
            and archive.getinfo(_SETTINGS).file_size <= 8 * MIB
        )
        (settings,) = _records(archive, _SETTINGS, hashes[_SETTINGS])
        require(
            settings["format"] == "open_hems"
            and settings["version"] in (1, 2)
            and set(settings)
            <= {"configuration", "learning", "cost_history", "format", "version"}
        )
        require(
            set(settings["configuration"]) == {"data", "options"}
            and all(
                isinstance(section, dict)
                for section in settings["configuration"].values()
            )
        )
        require(
            selected
            <= {k for k in ("learning", "cost_history") if k in settings}
            | ({"analysis"} if _ANALYSIS in names else set())
            | ({"log"} if _LOG in names else set())
        )
        model = None
        db.execute("BEGIN")
        if "cost_history" in settings:
            data = COST_HISTORY_SCHEMA(settings.pop("cost_history"))
            data.pop("version")
            data.update(flows={}, pending=[])
            for sql in costs._SCHEMA:
                db.execute(sql)
            if _ANALYSIS in names:
                _stage_analysis(
                    db, _records(archive, _ANALYSIS, hashes[_ANALYSIS]), data
                )
                if (
                    "analysis" in selected
                    and db.execute(
                        "SELECT 1 FROM minutes WHERE model IS NOT NULL LIMIT 1"
                    ).fetchone()
                ):
                    model = data["simulation_model"]
            if "analysis" not in selected:
                for table in _TABLES:
                    db.execute(f"DELETE FROM {table}")
                costs._write(
                    db,
                    {
                        **data,
                        "flows": {},
                        "pending": [],
                        "simulation": {},
                        "cost_intervals": {},
                    },
                    costs.Changes(),
                )
                db.execute("DELETE FROM state WHERE name='simulation_model'")
        else:
            require(_ANALYSIS not in names)
        if _LOG in names:
            db.execute("CREATE TABLE events(at REAL,data TEXT)")
            for at, event in _records(archive, _LOG, hashes[_LOG]):
                require(
                    type(at) in (float, int)
                    and isinstance(event["event"], str)
                    and 0 <= at <= 253402214399
                    and len(costs._encode(event)) <= 512000
                    and abs(datetime.fromisoformat(event["time"]).timestamp() - at)
                    < 0.001
                )
                db.execute("INSERT INTO events VALUES(?,?)", (at, costs._encode(event)))
        if "learning" not in selected:
            settings.pop("learning", None)
        return settings, model


def install(
    stage: Path, path: Path | None, log: Path | None, now: float
) -> dict | None:
    """One SQLite transaction across both local stores. No uploaded SQL or filenames."""
    if log:
        _transaction(log, [], 0, None)
    with (
        closing(
            costs._open(path) if path else sqlite3.connect(log.as_uri(), uri=True)
        ) as db,
        db,
    ):
        db.execute("ATTACH DATABASE ? AS incoming", (stage.as_uri() + "?mode=ro",))
        if log and path:
            db.execute("ATTACH DATABASE ? AS journal_log", (str(log),))
        db.execute("BEGIN IMMEDIATE")
        if log:
            table = "journal_log.log" if path else "main.log"
            db.execute(f"DELETE FROM {table}")
            db.execute(
                f"INSERT INTO {table}(at,data) SELECT at,data FROM incoming.events WHERE at>=? ORDER BY rowid",
                (now - RETENTION.total_seconds(),),
            )
        if path:
            for table in _TABLES:
                db.execute(f"DELETE FROM main.{table}")
                db.execute(f"INSERT INTO main.{table} SELECT * FROM incoming.{table}")
            return costs._read(db, False)
    return None
