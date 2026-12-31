"""Optional, portable learning history. Never import live inputs or commands."""

from __future__ import annotations

from datetime import date
from math import isfinite
from typing import TYPE_CHECKING

import voluptuous as vol
from homeassistant.util import dt as dt_util

from .formula_measurements import FormulaMeasurement
from .inverter_curve import LOWER_W, Bucket
from .load_profile import BLOCKS, DAYS, Week

if TYPE_CHECKING:
    from .coordinator import OpenHemsCoordinator

_INVALID = "Ungültige Lerndaten. Prüfe die Sicherung oder importiere ohne Lerndaten."


def _require(condition: bool) -> None:
    if not condition:
        raise vol.Invalid(_INVALID)


def _number(value: object) -> float:
    _require(type(value) in (int, float) and 0 <= value <= 1e100 and isfinite(value))
    return float(value)


def _layout(workspace: dict) -> dict:
    """Describe the measurement basis without exposing sensor IDs."""
    flow = workspace.get("energy_flow", {})
    return {
        "method": flow.get("method", "dc"),
        "exclusions": len(workspace.get("profile_exclusions", [])),
        "invert_ac": flow.get("invert_inverter_ac", False),
        "invert_house": flow.get("invert_house_power", False),
        "inverter": bool(flow.get("inverter_ac") and flow.get("inverter_dc")),
    }


def export_learning(coordinator: OpenHemsCoordinator) -> dict:
    return {
        "version": 1,
        "zone": str(coordinator.profile.zone),
        "layout": _layout(coordinator.load.workspace),
        "days": coordinator.profile.week.dump(),
        "curve": coordinator.curve._snapshot()["buckets"],
        "capacity": {
            key: {"target": w.counters.target, "points": [list(p) for p in w.capacity]}
            for key, w in coordinator.measurements.windows.items()
            if w.counters
        },
    }


def validate_learning(data: dict, workspace: dict) -> dict:
    """Validate both the import draft and the independently submitted save."""
    _require(
        isinstance(data, dict)
        and set(data) == {"version", "zone", "layout", "days", "curve", "capacity"}
    )
    _require(type(data["version"]) is int and data["version"] == 1)
    _require(data["zone"] == str(dt_util.DEFAULT_TIME_ZONE))
    _require(data["layout"] == _layout(workspace))
    days = data["days"]
    today = dt_util.now().date()
    _require(isinstance(days, dict) and len(days) <= DAYS)
    for stamp, blocks in days.items():
        day = date.fromisoformat(stamp)
        _require(day.isoformat() == stamp and day <= today)
        _require(isinstance(blocks, list) and len(blocks) == BLOCKS)
        for block in blocks:
            _require(isinstance(block, list) and len(block) == 2)
            area, seconds = map(_number, block)
            _require(
                seconds <= 10800
                and (area == 0 or seconds > 0 and isfinite(area / seconds))
            )
    curve = data["curve"]
    _require(isinstance(curve, dict) and set(curve) == {"grid", "island"})
    for rows in curve.values():
        _require(isinstance(rows, list) and len(rows) == len(LOWER_W))
        for i, row in enumerate(rows):
            _require(isinstance(row, dict) and set(row) == {"ac", "dc", "count"})
            ac, dc, n = _number(row["ac"]), _number(row["dc"]), row["count"]
            _require(type(n) is int and 0 <= n <= 2**53 - 1)
            if not n:
                _require(ac == dc == 0)
                continue
            _require(
                data["layout"]["inverter"] and dc >= 100 * n and 0.01 <= ac / dc <= 1
            )
            _require(
                ac >= LOWER_W[i] * n
                and (i + 1 == len(LOWER_W) or ac < LOWER_W[i + 1] * n)
            )
    capacity = data["capacity"]
    _require(isinstance(capacity, dict) and len(capacity) <= 40)
    targets = {}
    for formula in workspace.get("formulas", []):
        if "window" in formula and (counters := FormulaMeasurement(formula).counters):
            targets[formula["id"]] = counters.target
    _require(set(capacity) == set(targets))
    now = dt_util.utcnow().timestamp()
    for key, row in capacity.items():
        _require(isinstance(row, dict) and set(row) == {"points", "target"})
        _require(_number(row["target"]) == targets[key])
        _require(isinstance(row["points"], list) and len(row["points"]) <= 30)
        for point in row["points"]:
            _require(isinstance(point, list) and len(point) == 2)
            _require(0 < _number(point[0]) <= now and _number(point[1]) > 0)
    return data


def restore_learning(coordinator: OpenHemsCoordinator, data: dict) -> None:
    """Apply validated aggregates together. The next normal refresh publishes them."""
    profile, curve, measurements = (
        coordinator.profile,
        coordinator.curve,
        coordinator.measurements,
    )
    week = Week()
    week.restore(data["days"], dt_util.now().date())
    profile.week = week
    curve.buckets = {
        mode: [Bucket(**row) for row in rows] for mode, rows in data["curve"].items()
    }
    # Keep the local sample watermark so the same live pair cannot count twice.
    for key, row in data["capacity"].items():
        points = measurements.windows[key].capacity
        points.clear()
        points.extend((end, kwh) for end, kwh in row["points"])
    profile.store.async_delay_save(profile._snapshot, 1)
    curve.mark_dirty()
    if data["capacity"]:
        measurements.store.async_delay_save(measurements._snapshot, 1)
    coordinator.load.log.add(
        dt_util.utcnow(),
        "learning_restored",
        days=len(week.days),
        series=len(data["capacity"]),
    )
