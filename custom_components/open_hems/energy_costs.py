"""Compare metered net costs with grid-only and self-consumption scenarios."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from itertools import pairwise
from math import ceil, isclose, isfinite
from typing import Any, NamedTuple

import voluptuous as vol

from .battery_comparison import PlantComparison, validate_checkpoint
from .const import LOG_RETENTION
from .cost_diagnostics import CostDiagnostics
from .cost_storage import CostStore
from .readings import ENERGY_TO_KWH, number
from .rule_replay import ReplayInputs, replay_bounds
from .rule_replay import snapshot as replay_snapshot

_SAMPLE_GAP = 120
_MINUTE = 60
_WATT_SECONDS_PER_KWH = 3_600_000
_MAX_SESSION = 24 * 3600
_FLOW_RETENTION = 4 * _MAX_SESSION
_DAY_RETENTION = 400
_MAX_ARCHIVED_MONTHS = 1200
_EVENT_RETENTION = 2500
COST_ENERGY_UNITS = {unit: factor for unit, factor in ENERGY_TO_KWH.items() if unit}
LIFETIME_COST_KEYS = (
    "cost",
    "pv_saving",
    "shift_saving",
    "hems_saving",
    "total_saving",
    "comparable_saving",
)
COVERAGE_KEYS = ("price_coverage", "reference_coverage")


def _number(value: Any) -> int | float:
    if type(value) not in (int, float) or not -1e100 <= value <= 1e100:
        raise vol.Invalid("Ungültiger Zahlenwert in der Kostenhistorie")
    return value


def _day_key(value: str) -> str:
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise vol.Invalid("Ungültiges Datum in der Kostenhistorie")


def _month_key(value: str) -> str:
    _day_key(f"{value}-01")
    return value


def _measured(row: dict) -> bool:
    # A missed load comparison alone does not establish a measurement date.
    return bool(row.get("sampled") or row.get("priced") or row.get("reference_seconds"))


def _compared(row: dict) -> bool:
    return bool(row.get("reference_seconds") or row.get("comparisons"))


def _merge_starts(target: dict[str, str], history: dict, key: str, row: dict) -> None:
    """Keep the earliest known local interval, preserving the precision of old data."""
    if not _measured(row):
        return
    stamps = history.get("starts", {}).get(key, {})
    if "comparison" in stamps:
        at = stamps["comparison"]
        target["comparison"] = min(target.get("comparison", at), at)
    # Older daily totals have a date but no clock time. Archived totals may
    # only identify a month, except for the first recorded measurement day.
    first = history.get("first_archived_day") or ""
    fallback = first if first[:7] == key else key
    for name, default in (("measurement", fallback), ("savings", key)):
        if name == "savings" and not _compared(row):
            continue
        value = stamps.get(name, default)
        target[name] = min(target.get(name, value), value)


def _start_value(value: str) -> str:
    """Accept a local accounting month, day or timestamp, never a guessed time."""
    if len(value) == 7:
        return _month_key(value)
    if len(value) == 10:
        return _day_key(value)
    try:
        if len(value) == 19 and datetime.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise vol.Invalid("Ungültiger Messbeginn in der Kostenhistorie")


_DAY_ROW = vol.Schema(
    {
        **{
            vol.Optional(key): _number
            for key in (
                "import_cost",
                "feed_credit",
                "reference",
                "reference_net",
                "shift",
                "pv_shift",
                "reference_shift",
                "model_net",
                "virtual_cost",
                "stock",
                "model_shift",
            )
        },
        **{
            vol.Optional(key): vol.All(_number, vol.Range(min=0))
            for key in (
                "sampled",
                "tracked_import",
                "tracked_export",
                "valued_import",
                "valued_export",
                "imported",
                "exported",
                "import_priced",
                "feed_priced",
                "priced",
                "reference_seconds",
                "model_seconds",
                "estimated_seconds",
                "estimated_grid_seconds",
                "estimated_tariff_seconds",
                "missing_comparisons",
                "comparisons",
            )
        },
    }
)
_EVENT = {
    vol.Required("name"): vol.All(str, vol.Length(max=100)),
    vol.Required("actual"): vol.All(_number, vol.Range(min=0, max=253402214399)),
    vol.Required("reference"): vol.All(_number, vol.Range(min=0, max=253402214399)),
    vol.Required("energy"): vol.All(_number, vol.Range(min=0)),
    vol.Required("saved"): _number,
}
_HISTORY = vol.Schema(
    {
        vol.Required("version"): 1,
        vol.Optional("comparison"): validate_checkpoint,
        vol.Required("days"): vol.All(
            vol.Length(max=_DAY_RETENTION + 2), {vol.All(str, _day_key): _DAY_ROW}
        ),
        vol.Required("archived"): _DAY_ROW,
        vol.Optional("archived_months", default=dict): vol.All(
            vol.Length(max=_MAX_ARCHIVED_MONTHS), {vol.All(str, _month_key): _DAY_ROW}
        ),
        vol.Optional("first_archived_day", default=None): vol.Any(
            None, vol.All(str, _day_key)
        ),
        vol.Optional("starts", default=dict): vol.All(
            vol.Length(max=_DAY_RETENTION + 2 + _MAX_ARCHIVED_MONTHS),
            {
                str: {
                    vol.Optional("comparison"): vol.All(str, _start_value),
                    vol.Optional("measurement"): vol.All(str, _start_value),
                    vol.Optional("savings"): vol.All(str, _start_value),
                }
            },
        ),
        vol.Required("events"): vol.All([_EVENT], vol.Length(max=_EVENT_RETENTION)),
    }
)


def _archive(history: dict, day: str) -> None:
    archived = history["archived"]
    row = history["days"].pop(day)
    # The monthly index is a breakdown of the archive, never an additional
    # amount for the lifetime sensors. A month can straddle the retention cut.
    month = history.setdefault("archived_months", {}).setdefault(day[:7], {})
    if _measured(row):
        starts = history.setdefault("starts", {})
        combined: dict[str, str] = {}
        _merge_starts(combined, history, day[:7], month)
        _merge_starts(combined, history, day, row)
        starts[day[:7]] = combined
        starts.pop(day, None)
        history["first_archived_day"] = min(
            day, history.get("first_archived_day") or day
        )
    for key, value in row.items():
        archived[key] = archived.get(key, 0) + value
        month[key] = month.get(key, 0) + value


def _normalize_history(history: dict) -> dict:
    """Compact the temporary extra day in backups made before the daily cleanup."""
    for key, starts in history["starts"].items():
        rows = history["days"] if len(key) == 10 else history["archived_months"]
        row = rows.get(key, {})
        savings = starts.get("savings", "")
        measurement = starts.get("measurement", "")
        if (
            not _measured(row)
            or any(not value.startswith(key) for value in starts.values())
            or ("comparison" in starts and not row.get("model_seconds"))
            or (savings and not _compared(row))
            or (len(savings) >= 10 and savings[:10] < measurement[:10])
        ):
            raise vol.Invalid("Messbeginn passt nicht zur Kostenhistorie")
    if len(history["days"]) > _DAY_RETENTION + 1:
        oldest = min(history["days"])
        _archive(history, oldest)
        _DAY_ROW(history["archived"])
        _DAY_ROW(history["archived_months"][oldest[:7]])
    months = history["archived_months"]
    first = min((key for key, row in months.items() if _measured(row)), default=None)
    first_day = history.get("first_archived_day")
    if len(months) > _MAX_ARCHIVED_MONTHS or first != (first_day and first_day[:7]):
        raise vol.Invalid("Ungültiger Monatsindex in der Kostenhistorie")
    for row in (*history["days"].values(), *months.values(), history["archived"]):
        if row.get("model_seconds", 0) > row.get("reference_seconds", 0) + 0.01 or (
            not row.get("model_seconds")
            and any(
                row.get(k)
                for k in ("virtual_cost", "model_net", "stock", "model_shift")
            )
        ):
            raise vol.Invalid("Ungültiger Batteriezeitraum in der Kostenhistorie")
    for key in ("sampled", "priced", "reference_seconds", "model_seconds"):
        indexed = sum(row.get(key, 0) for row in months.values())
        total = history["archived"].get(key, 0)
        if indexed > total and not isclose(indexed, total):
            raise vol.Invalid("Monatswerte überschreiten die archivierte Messzeit")
    return history


COST_HISTORY_SCHEMA = vol.All(_HISTORY, _normalize_history)


def costs_grid_source(config):
    """Preserve configured energy counters and default new setups to grid power."""
    return config.get("grid_source") or (
        "counters"
        if config.get("import_energy") or config.get("export_energy")
        else "power"
    )


class CostSample(NamedTuple):
    stamp: float
    loads: dict


class Samples:
    """Keep only the measurement segments not yet reconciled with other meters."""

    def __init__(self) -> None:
        self.points: list[tuple[float, float | None]] = []

    def add(self, stamp: float, value: float | None) -> None:
        if not self.points or stamp > self.points[-1][0]:
            self.points.append((stamp, value))

    def discard_through(self, stamp: float) -> None:
        while len(self.points) > 1 and self.points[1][0] <= stamp:
            self.points.pop(0)

    def level(self, stamp: float) -> float | None:
        """Interpolate the measured SOC over the same time base as the meters."""
        if len(self.points) < 2:
            return None
        (start, before), (end, after) = self.points[:2]
        if (
            before is None
            or after is None
            or not start <= stamp <= end
            or end - start > _SAMPLE_GAP
        ):
            return None
        return before + (after - before) * (stamp - start) / (end - start)

    def energy(
        self, left: float, right: float, *, power: bool
    ) -> tuple[float | None, float | None]:
        self.discard_through(left)
        if len(self.points) < 2:
            return None, None
        (start, before), (end, after) = self.points[:2]
        span = end - start
        if start > left or right > end or span > _SAMPLE_GAP:
            return None, None
        if power:
            return _power_energy(
                before,
                after,
                (left - start) / span,
                (right - start) / span,
                right - left,
            )
        delta = _diff(before, after)
        return (None if delta is None else delta * ((right - left) / span)), None


def costs_store(hass, entry_id):
    return CostStore(hass, entry_id)


def _split(start, end, boundaries=()):
    cuts = sorted({start, end, *(t for t in boundaries if start < t < end)})
    return pairwise(cuts)


def _net_cost(energy, buy, sell):
    return energy * (buy if energy >= 0 else sell)


def _diff(before, after):
    if before is None or after is None or after < before:
        return None
    energy = after - before
    return energy if isfinite(energy) else None


def _known(totals: defaultdict[str, float], direction: str) -> bool:
    """An unused direction with a price cannot turn an unpriced kWh into zero CHF."""
    energy = totals["imported" if direction == "import" else "exported"]
    valued = totals[f"valued_{direction}"]
    if energy == 0:
        return bool(totals["sampled"] or totals["priced"])
    if valued > 0:
        return True
    # Earlier versions only stored seconds, not the priced kWh.
    legacy = energy > totals[f"tracked_{direction}"] + 1e-9
    return legacy and bool(
        totals["import_priced" if direction == "import" else "feed_priced"]
        or totals["priced"]
    )


def _amounts(totals: defaultdict[str, float]) -> dict[str, float | None]:
    priced = totals["priced"]
    energy = totals["imported"] + totals["exported"]
    tracked = totals["tracked_import"] + totals["tracked_export"]
    valued = totals["valued_import"] + totals["valued_export"]
    known = (
        (totals["imported"] > 0 and _known(totals, "import"))
        or (totals["exported"] > 0 and _known(totals, "export"))
        or (energy == 0 and (priced or totals["sampled"]))
        or totals["import_cost"] != 0
        or totals["feed_credit"] != 0
    )
    cost = totals["import_cost"] - totals["feed_credit"] if known else None
    shift = totals["shift"] if totals["comparisons"] else None
    # Combined comparison B-C already includes load shifts replayed through
    # the model. Only add independent load comparisons outside that window.
    hems = shift
    if totals["model_seconds"]:
        hems = (
            totals["virtual_cost"]
            - totals["model_net"]
            + totals["stock"]
            + totals["shift"]
            - totals["model_shift"]
        )
    if hems is not None and abs(hems) < 1e-10:
        hems = 0.0
    reference_seconds = totals["reference_seconds"]
    pv = (
        totals["reference"] - totals["reference_net"] + totals["pv_shift"]
        if reference_seconds > 0
        else None
    )
    complete = abs(reference_seconds - priced) < 0.01
    # Do not extrapolate price coverage for partially priced legacy data.
    coverage = None
    if energy and abs(energy - tracked) < 1e-9:
        coverage = min(100.0, 100 * valued / energy)
    elif totals["sampled"] and abs(priced - totals["sampled"]) < 0.01:
        coverage = 100.0
    return {
        "cost": cost,
        "pv_saving": pv,
        "shift_saving": shift,
        "hems_saving": hems,
        "total_saving": pv + (shift or 0) if pv is not None and complete else None,
        "comparable_saving": pv
        + (totals["shift"] if complete else totals["reference_shift"])
        if pv is not None
        else None,
        "price_coverage": coverage,
        "reference_coverage": 100 * reference_seconds / priced if priced else None,
    }


def _power_energy(before, after, start_fraction, end_fraction, duration):
    """Integrate signed power in a subinterval and split at a zero crossing."""
    if before is None or after is None:
        return None, None
    a = before * (1 - start_fraction) + after * start_fraction
    b = before * (1 - end_fraction) + after * end_fraction
    scale = duration / _WATT_SECONDS_PER_KWH
    if (a < 0 < b) or (b < 0 < a):
        positive, negative = max(a, b), -min(a, b)
        peak = max(positive, negative)
        up, down = positive / peak, negative / peak
        triangle = scale / 2 / (up + down)
        return triangle * up * positive, triangle * down * negative
    energy = (a / 2 + b / 2) * scale
    return max(0.0, energy), max(0.0, -energy)


class EnergyCosts:
    """Store historical prices with energy and keep a short ledger for load comparisons."""

    def __init__(self, hass, entry, load):
        self.hass = hass
        self.load = load
        self.config = load.workspace.get("energy_costs", {})
        self.comparison = PlantComparison(self)
        self.replay = ReplayInputs(load.workspace)
        self.diagnostics = CostDiagnostics(self)
        self._context: dict[float, dict] = {}
        self.from_power = costs_grid_source(self.config) == "power"
        self.loads = [
            device
            for device in load.managed.active
            if device.get("cost_reference_time")
        ]
        self.store = costs_store(hass, entry.entry_id)
        self.data = {
            "days": {},
            "archived": {},
            "flows": {},
            "pending": [],
            "events": [],
        }
        self.previous = None
        self._series: dict[str, Samples] = {}
        self._efficiencies: dict[float, tuple[float, float]] = {}
        self._cursor: float | None = None
        self._island = False
        self._house_meter = self.config.get("house_energy")
        self._start: float | None = None
        self.island_status: str | None = None
        self.runs = {}
        self.dirty = False
        self._restoring = False
        self._unavailable = False
        self._zone = None
        self._today = None

    @property
    def enabled(self):
        return self.config.get("enabled", False)

    async def async_setup(self):
        self._unavailable = not await self.store.async_setup(self.data)
        if not self._unavailable:
            self.comparison.check_basis()

    async def async_close(self):
        if self.previous:
            self.diagnostics.flush(self.previous.stamp, close=True)
        await self.store.async_close(self.data)

    def export_history(self) -> dict:
        """Export finished accounting, without in-progress comparisons."""
        return COST_HISTORY_SCHEMA(
            {
                "version": 1,
                **(
                    {"comparison": self.data["comparison"]}
                    if "comparison" in self.data
                    else {}
                ),
                "days": self.data["days"],
                "archived": self.data["archived"],
                "archived_months": self.data.get("archived_months", {}),
                "first_archived_day": self.data.get("first_archived_day"),
                "starts": self.data.get("starts", {}),
                "events": self.data["events"][-_EVENT_RETENTION:],
            }
        )

    async def async_restore_history(self, history: dict) -> bool:
        """Replace the accounting after the restored store has been verified."""
        replacement = {
            **{key: history[key] for key in ("days", "archived", "events")},
            **(
                {"comparison": history["comparison"]} if "comparison" in history else {}
            ),
            "archived_months": history.get("archived_months", {}),
            "first_archived_day": history.get("first_archived_day"),
            "starts": history.get("starts", {}),
            "flows": {},
            "pending": [],
        }
        self._restoring = True
        try:
            if not await self.store.async_replace(self.data, replacement):
                return False
            self._last_prune = None
            self.diagnostics = CostDiagnostics(self)
            self.pause()
            self.comparison.status = "waiting"
            self.dirty = False
            return True
        finally:
            self._restoring = False

    def lifetime_values(self) -> dict[str, float | None]:
        """Expose cumulative amounts beyond the daily breakdown's retention."""
        if not self.enabled or self._unavailable:
            return {}
        totals: defaultdict[str, float] = defaultdict(float, self.data["archived"])
        for row in self.data["days"].values():
            for key, value in row.items():
                totals[key] += value
        return {f"lifetime_{key}": value for key, value in _amounts(totals).items()}

    async def async_replay_inputs(
        self, start: date, end: date, now: datetime, zone: tzinfo
    ) -> tuple[list[dict], list[dict]]:
        left, right = replay_bounds(start, end, now, zone)
        rows = await self.store.async_rows(self.data, ceil(left), ceil(right), True)
        return replay_snapshot(rows, start, end, now, zone)

    async def async_savings(
        self, now: datetime, zone: tzinfo, day: date | None = None
    ) -> dict | list:
        left = ceil((now - LOG_RETENTION).timestamp())
        right = int(now.timestamp()) + 1
        if day is not None:
            left = max(left, int(datetime.combine(day, time.min, zone).timestamp()))
            # A night forecast also needs the following local calendar day.
            right = min(
                right,
                int(
                    datetime.combine(
                        day + timedelta(days=2), time.min, zone
                    ).timestamp()
                ),
            )
        rows = await self.store.async_rows(self.data, left, right, False)
        if day is not None:
            return self.diagnostics.details(day.isoformat(), now, zone, rows)
        return self.savings_details(now, zone, rows)

    def savings_details(
        self, now: datetime, zone: tzinfo, intervals: dict | None = None
    ) -> dict[str, Any]:
        """Build a read-only monthly breakdown on demand, at local calendar boundaries."""
        today = now.astimezone(zone).date().isoformat()
        first = self.data.get("first_archived_day")
        months: dict[str, defaultdict[str, float]] = {}
        starts: defaultdict[str, dict[str, str]] = defaultdict(dict)
        indexed: defaultdict[str, float] = defaultdict(float)
        for month, row in self.data.get("archived_months", {}).items():
            months[month] = defaultdict(float, row)
            _merge_starts(starts[month], self.data, month, row)
            for key, value in row.items():
                indexed[key] += value
        # An older backup can contain totals that no longer have a date.
        legacy = any(
            not isclose(value, indexed[key], abs_tol=1e-8)
            for key, value in self.data["archived"].items()
        )
        for day, row in self.data["days"].items():
            if day > today:
                continue
            if _measured(row):
                first = min(day, first or day)
                _merge_starts(starts[day[:7]], self.data, day, row)
            totals = months.setdefault(day[:7], defaultdict(float))
            for key, value in row.items():
                totals[key] += value

        rows = []
        recent = self.diagnostics.days(now, zone, intervals)
        overall: dict[str, str] = {}
        for month, totals in sorted(months.items(), reverse=True):
            if month > today[:7] or not _measured(totals):
                continue
            # Earlier months replace later starts, independently for each series.
            overall.update(starts[month])
            start = datetime.combine(date.fromisoformat(f"{month}-01"), time.min, zone)
            end = (
                now
                if month == today[:7]
                else (start + timedelta(days=32)).replace(day=1)
            )
            elapsed = end.timestamp() - start.timestamp()
            comparable = totals["reference_seconds"] > 0
            amounts = _amounts(totals)
            # The whole month's bills can only explain the net comparison
            # when they cover the same intervals, including any export credit.
            show_bill = (
                amounts["total_saving"] is not None
                and amounts["cost"] is not None
                and isclose(amounts["cost"], totals["reference_net"], abs_tol=1e-8)
                and abs(totals["sampled"] - totals["priced"]) < 0.01
            )
            rows.append(
                {
                    "month": month,
                    "missing_reference_seconds": max(
                        0, totals["priced"] - totals["reference_seconds"]
                    ),
                    "recent": [
                        recent[d]
                        for d in sorted(recent, reverse=True)
                        if d.startswith(month)
                    ],
                    "starts": starts[month],
                    **amounts,
                    "import_cost": totals["import_cost"] if show_bill else None,
                    "feed_credit": totals["feed_credit"] if show_bill else None,
                    "reference": totals["reference"] if comparable else None,
                    "reference_net": totals["reference_net"] if comparable else None,
                    "pv_shift": totals["pv_shift"] if comparable else None,
                    "load_correction": totals["pv_shift"] + totals["reference_shift"],
                    "virtual_cost": totals["virtual_cost"]
                    if totals["model_seconds"]
                    else None,
                    "model_net": totals["model_net"],
                    "stock": totals["stock"],
                    "outside_shift": totals["shift"] - totals["model_shift"],
                    "model_coverage": 100 * totals["model_seconds"] / totals["priced"]
                    if totals["priced"]
                    else None,
                    "coverage": min(100, 100 * totals["priced"] / elapsed)
                    if elapsed > 0
                    else 0,
                    "estimated_house": totals["estimated_seconds"] > 0,
                }
            )
        return {
            "as_of": today,
            "first_day": first,
            "starts": overall,
            "legacy_archive": legacy,
            "months": rows,
        }

    def _counter(self, entity: str, stamp: float) -> tuple[float, float | None]:
        state = self.hass.states.get(entity)
        if state is None:
            return stamp, None
        reported = state.last_reported.timestamp()
        if not 0 <= stamp - reported <= _SAMPLE_GAP:
            return stamp, None
        return reported, number(state, COST_ENERGY_UNITS, minimum=0)

    def _day(self, stamp):
        key = datetime.fromtimestamp(stamp, self._zone).date().isoformat()
        self.store.changes.days.add(key)
        return self.data["days"].setdefault(key, {})

    def _record_start(
        self, stamp: float, name: str, *, already_counted: bool = False
    ) -> None:
        # Keep dates separate from the additive CHF, energy and duration totals.
        local = datetime.fromtimestamp(stamp, self._zone).replace(tzinfo=None)
        starts = self.data.setdefault("starts", {}).setdefault(
            local.date().isoformat(), {}
        )
        # Load comparisons can be booked later for an earlier minute. Never
        # replace an existing day-only total with the time of a later event.
        if already_counted and name not in starts:
            return
        value = local.isoformat(timespec="seconds")
        starts[name] = min(starts.get(name, value), value)

    @staticmethod
    def _increase(row, key, value):
        row[key] = row.get(key, 0) + value

    def pause(self) -> None:
        """Never integrate a counter or compare a run across a supply change."""
        self.previous = self._cursor = None
        self._series.clear()
        self._efficiencies.clear()
        self._context.clear()
        self.runs.clear()
        self.island_status = None

    def update(
        self,
        now: datetime,
        house_power: float | None,
        zone: tzinfo,
        *,
        grid_power: float | None = None,
        island: bool = False,
        house_reported: datetime | None = None,
        pv_power: float | None = None,
        forecast_w: float | None = None,
        forecast_tomorrow: float | None = None,
        forecast_day: date | None = None,
        soc: float | None = None,
        battery_efficiency: float = 1,
        inverter_efficiency: float = 1,
    ) -> None:
        if self._restoring or self._unavailable:
            return
        stamp = now.timestamp()
        if not self.enabled:
            if self.diagnostics.prune(stamp):
                self.store.async_delay_save(self.data, 1)
            return
        local_day = now.astimezone(zone).date()
        self._zone = zone
        self._today = local_day
        # A dedicated island measurement takes precedence over the normal
        # house counter. Never join a power sample to a counter or across modes.
        meter = self.config.get("house_energy")
        if island and house_power is not None:
            meter = None
        if (island, meter) != (self._island, self._house_meter):
            self.pause()
            self._island, self._house_meter = island, meter
        loads = (
            {}
            if island
            else {
                row["id"]: (
                    self._counter(row["cost_energy"], stamp),
                    self.hass.states.get(row["switch"]),
                )
                for row in self.loads
            }
        )
        previous, self.previous = self.previous, CostSample(stamp, loads)
        if previous is None or not 0 < stamp - previous.stamp <= _SAMPLE_GAP:
            self.runs.clear()
            self._series.clear()
            self._efficiencies.clear()
            self._context.clear()
            self._cursor = None
            self._start = stamp
            checkpoint = self.data.get("comparison")
            if checkpoint and not 0 <= stamp - checkpoint["end"] <= _SAMPLE_GAP:
                self.comparison.interrupt("waiting")
            self.island_status = "waiting" if island else None
        elif not island and self.loads:
            self._track_runs(previous, loads, stamp)
        points = {}
        if self.comparison.enabled and not island:
            points["pv"] = (stamp, pv_power)
            points["soc"] = (stamp, soc)
            self._efficiencies[stamp] = (battery_efficiency, inverter_efficiency)
            self._context[stamp] = {
                "decision": getattr(
                    getattr(self.load, "log", None), "cost_decision", {}
                ),
                "control": self.replay.capture(self.load),
                "forecast_w": forecast_w,
                "tomorrow": forecast_tomorrow,
                "target_day": forecast_day.isoformat() if forecast_day else None,
            }
        else:
            self._series.pop("pv", None)
            self._series.pop("soc", None)
            self._efficiencies.clear()
            self._context.clear()
            self.comparison.interrupt("island" if island else "off")
        if not island:
            if self.from_power:
                points["grid"] = (stamp, grid_power)
            else:
                for key in ("import_energy", "export_energy"):
                    points[key] = self._counter(self.config[key], stamp)
        points["house"] = (
            self._counter(meter, stamp)
            if meter
            else (house_reported.timestamp() if house_reported else stamp, house_power)
        )
        for key, (reported, value) in points.items():
            # Reports made before the confirmed transition cannot establish
            # a baseline for the new mode, even if they are still fresh.
            if self._start is not None and reported < self._start:
                if island:
                    # Wait for the first report under the new supply.
                    return
                reported, value = self._start, None
            if island and value is None:
                self._series.clear()
                self._cursor = None
                self.island_status = "missing_house"
                return
            if island and self._cursor is None:
                self.island_status = "waiting"
            self._series.setdefault(key, Samples()).add(reported, value)

        # Wait for the common measured interval. Re-reading a state is not a
        # report. Each meter retains its own time base even with staggered updates.
        end = min(series.points[-1][0] for series in self._series.values())
        if self._cursor is not None and end > self._cursor:
            self._account(self._cursor, end)
            # Counters may arrive later than PV and SOC. Keep only the
            # measurements still needed for the next common interval.
            for series in self._series.values():
                series.discard_through(end)
            self._efficiencies = {
                at: factors for at, factors in self._efficiencies.items() if at > end
            }
            if self._context:
                # Keep the left endpoint for a delayed house or grid meter.
                first = self._series["soc"].points[0][0]
                self._context = {
                    at: row for at, row in self._context.items() if at >= first
                }
            if not island:
                self._book_pending(end)
        self._cursor = end
        self.diagnostics.flush(stamp, through=end)
        if self.dirty:
            self._prune(stamp)
            self.store.changes.metadata = True
            self.dirty = False
            self.store.async_delay_save(self.data, 300)

    def _account(self, start: float, stamp: float) -> None:
        start_time = datetime.fromtimestamp(start, UTC)
        now = datetime.fromtimestamp(stamp, UTC)
        vse = self.load.vse
        price = self.config.get("fixed_buy_price") if vse is None else None
        buy_slots = (
            self.load.accounting_prices(start_time, now) if price is None else ()
        )
        feed_price = None if self._island else self.config.get("feed_price")
        sell_slots = (
            vse.accounting(start_time, now, feed=True)
            if not self._island and vse and self.config.get("use_imported_feed")
            else ()
        )

        def overlapping(slots):
            return [
                (slot.start.timestamp(), slot.end.timestamp(), slot.price)
                for slot in slots
                if slot.end.timestamp() > start and slot.start.timestamp() < stamp
            ]

        buys, sells = overlapping(buy_slots), overlapping(sell_slots)
        boundaries = [
            minute * _MINUTE
            for minute in range(int(start // _MINUTE) + 1, int(stamp // _MINUTE) + 1)
        ]
        boundaries.extend(
            t for left, right, _ in (*buys, *sells) for t in (left, right)
        )
        boundaries.extend(
            t for series in self._series.values() for t, _ in series.points
        )
        pieces = list(_split(start, stamp, boundaries))

        def rate_at(slot_start, intervals, default):
            return next(
                (rate for begin, end, rate in intervals if begin <= slot_start < end),
                default,
            )

        rates = [
            (rate_at(left, buys, price), rate_at(left, sells, feed_price))
            for left, _ in pieces
        ]
        buy_change = len({buy for buy, _ in rates}) > 1
        sell_change = len({sell for _, sell in rates}) > 1
        for (left, right), (buy, sell) in zip(pieces, rates, strict=True):
            house, _ = self._series["house"].energy(
                left, right, power=not self._house_meter
            )
            if self._island:
                # Only verified demand with a contemporaneous reference price
                # contributes. Unpriced or missing intervals remain gaps.
                if house is None or house < 0:
                    self.island_status = "missing_house"
                    continue
                if buy is None or not isfinite(house * buy):
                    self.island_status = "missing_price"
                    continue
                self.island_status = "active"
                imported = exported = 0.0
            elif self.from_power:
                imported, exported = self._series["grid"].energy(
                    left, right, power=True
                )
            else:
                imported, _ = self._series["import_energy"].energy(
                    left, right, power=False
                )
                exported, _ = self._series["export_energy"].energy(
                    left, right, power=False
                )
            estimated_tariff = (
                not self.from_power
                and (
                    (bool(imported) and buy_change) or (bool(exported) and sell_change)
                )
            ) or (bool(self._house_meter) and bool(house) and buy_change)
            self._record(
                left,
                right - left,
                imported,
                exported,
                house,
                buy,
                sell,
                estimated_tariff,
            )

    def _record(
        self, stamp, duration, imported, exported, house, buy, sell, estimated_tariff
    ):
        if imported is None or exported is None:
            self.comparison.interrupt("missing")
            return
        day = self._day(stamp)
        if not _measured(day):
            self._record_start(stamp, "measurement")
        for key, value in (
            ("sampled", duration),
            ("imported", imported),
            ("exported", exported),
        ):
            self._increase(day, key, value)
        self.dirty = True
        if self.from_power and not self._island:
            self._increase(day, "estimated_grid_seconds", duration)
        if estimated_tariff:
            self._increase(day, "estimated_tariff_seconds", duration)
        buy_valid = (
            buy is not None and isfinite(imported * buy) and isfinite(buy * duration)
        )
        sell_valid = sell is not None and isfinite(exported * sell)
        self._increase(day, "tracked_import", imported)
        self._increase(day, "tracked_export", exported)
        if buy_valid:
            self._increase(day, "import_cost", imported * buy)
            self._increase(day, "import_priced", duration)
            self._increase(day, "valued_import", imported)
        if sell_valid:
            self._increase(day, "feed_credit", exported * sell)
            self._increase(day, "feed_priced", duration)
            self._increase(day, "valued_export", exported)
        if self.comparison.enabled and not self._island:
            if not buy_valid or not sell_valid:
                self.comparison.interrupt("tariff")
            elif (
                house is None
                or house < 0
                or "pv" not in self._series
                or len(self._series["soc"].points) < 2
            ):
                self.comparison.interrupt("missing")
            else:
                end = stamp + duration
                solar, _ = self._series["pv"].energy(stamp, end, power=True)
                levels = self._series["soc"]
                levels.discard_through(stamp)
                if len(levels.points) < 2:
                    self.comparison.interrupt("missing")
                else:
                    self.comparison.record(
                        stamp,
                        end,
                        house,
                        solar,
                        levels.level(stamp),
                        levels.level(end),
                        imported,
                        exported,
                        self._context.get(levels.points[0][0], {}),
                        buy,
                        sell,
                        *self._efficiencies[levels.points[1][0]],
                    )
        if (imported and not buy_valid) or (exported and not sell_valid):
            return
        self._increase(day, "priced", duration)
        comparable = house is not None and buy_valid and isfinite(house * buy)
        if comparable:
            if not _compared(day):
                self._record_start(stamp, "savings")
            self._increase(day, "reference", house * buy)
            self._increase(
                day, "reference_net", imported * buy - exported * (sell or 0)
            )
            self._increase(day, "reference_seconds", duration)
            if not self._house_meter:
                self._increase(day, "estimated_seconds", duration)
        # A hypothetical load shift can reverse the direction of grid flow.
        if self._island or not buy_valid or not sell_valid:
            return
        self.store.changes.minutes.add(str(int(stamp // _MINUTE)))
        slot = self.data["flows"].setdefault(str(int(stamp // _MINUTE)), [0.0] * 6)
        if comparable:
            slot[5] += duration
        for index, value in enumerate(
            (duration, imported - exported, buy * duration, sell * duration)
        ):
            slot[index] += value

    def _track_runs(self, previous, loads, stamp):
        for device in self.loads:
            key, switch = device["id"], device["switch"]
            (reported, current_energy), current = loads[key]
            (old_time, before_energy), before = previous.loads[key]
            state = current.state if current else None
            energy = _diff(before_energy, current_energy)
            run = self.runs.get(key)
            if run is None:
                command = self.load.commands.get(switch)
                decision = self.load.managed.status.get(key, {})
                if (
                    state == "on"
                    and before is not None
                    and before.state == "off"
                    and command
                    and command.target == "on"
                    and command.confirmed
                    and stamp - _SAMPLE_GAP <= command.sent_at.timestamp() <= stamp
                    and decision.get("rule_id") is not None
                    and decision.get("action") == "on"
                ):
                    run = self.runs[key] = {
                        "name": device["name"],
                        "trigger": self.replay.loads.get(decision["rule_id"]),
                        "priority": next(
                            (
                                r["priority"]
                                for r in self.load.workspace.get("rules", ())
                                if r.get("id") == decision["rule_id"]
                            ),
                            None,
                        ),
                        "start": min(
                            stamp, max(previous.stamp, command.sent_at.timestamp())
                        ),
                        "usual": device["cost_reference_time"],
                        "profile": {},
                    }
            if run is None:
                continue
            if (
                state not in ("on", "off")
                or energy is None
                or not 0 <= reported - old_time <= _SAMPLE_GAP
                or (state == "off" and reported < current.last_changed.timestamp())
                or stamp - run["start"] > _MAX_SESSION
            ):
                self.runs.pop(key)
                continue
            if energy > 0 and reported > old_time and reported >= run["start"]:
                energy_start = max(old_time, run["start"])
                if energy_start == reported:
                    self._increase(
                        run["profile"],
                        str(int((reported - 0.000001) // _MINUTE)),
                        energy,
                    )
                else:
                    cuts = range(
                        int(energy_start // _MINUTE) + 1, int(reported // _MINUTE) + 1
                    )
                    for left, right in _split(
                        energy_start, reported, (m * _MINUTE for m in cuts)
                    ):
                        overlap = right - max(left, energy_start)
                        if overlap > 0:
                            slot = str(int(left // _MINUTE))
                            self._increase(
                                run["profile"],
                                slot,
                                energy * overlap / (reported - energy_start),
                            )
            if state == "off":
                self.runs.pop(key)
                self._queue(run)

    def _queue(self, run):
        if not run["profile"]:
            return
        local = datetime.fromtimestamp(run["start"], self._zone)
        usual = datetime.combine(
            local.date(), time.fromisoformat(run["usual"]), self._zone
        )
        moment = usual.timestamp()
        usual_again = datetime.fromtimestamp(moment, self._zone)
        # A skipped DST time cannot be used as a comparative start.
        if usual_again.replace(tzinfo=None) != usual.replace(tzinfo=None):
            self._increase(self._day(run["start"]), "missing_comparisons", 1)
            return
        offset = int(moment // _MINUTE) - int(run["start"] // _MINUTE)
        if offset:
            self.data["pending"].append({**run, "offset": offset, "reference": moment})
            self.dirty = True

    def _book_pending(self, stamp):
        keep = []
        for run in self.data["pending"]:
            offset = run["offset"]
            last = max(map(int, run["profile"]))
            if (max(last, last + offset) + 1) * _MINUTE > stamp:
                keep.append(run)
                continue
            self._compare(run)
            self.dirty = True
        self.data["pending"] = keep

    def _compare(self, run):
        changes = defaultdict(float)
        for slot, energy in run["profile"].items():
            changes[int(slot)] -= energy
            changes[int(slot) + run["offset"]] += energy
        available = self.data["flows"]
        if any(
            available.get(str(slot), [0])[0] < _MINUTE - 0.01
            for slot in changes
            if changes[slot]
        ):
            self._increase(self._day(run["start"]), "missing_comparisons", 1)
            return
        modeled = any(
            str(slot) in self.data.get("simulation", {})
            for slot in changes
            if changes[slot]
        )
        if modeled and not self.comparison.replay(changes):
            self._increase(self._day(run["start"]), "missing_comparisons", 1)
            return
        saved = 0
        run = {**run, "count": sum(1 for delta in changes.values() if delta)}
        for slot, delta in changes.items():
            if not delta:
                continue
            flow = available[str(slot)]
            seconds, net, buy_total, sell_total, adjustment, reference_seconds = flow
            buy, sell = buy_total / seconds, sell_total / seconds
            before = net + adjustment
            change_cost = _net_cost(before + delta, buy, sell) - _net_cost(
                before, buy, sell
            )
            self.store.changes.minutes.add(str(slot))
            flow[4] += delta
            day = self._day(slot * _MINUTE)
            self._record_start(
                slot * _MINUTE, "savings", already_counted=_compared(day)
            )
            self.diagnostics.shift(
                slot * _MINUTE, delta, change_cost, modeled, run, net, buy, sell
            )
            self._increase(day, "shift", change_cost)
            if modeled:
                self._increase(day, "model_shift", change_cost)
            if reference_seconds >= _MINUTE - 0.01:
                self._increase(day, "pv_shift", delta * buy - change_cost)
                self._increase(day, "reference_shift", change_cost)
            self._increase(day, "comparisons", 1)
            saved += change_cost
        self.data["events"].append(
            {
                "name": run["name"],
                "actual": run["start"],
                "reference": run["reference"],
                "energy": sum(run["profile"].values()),
                "saved": saved,
            }
        )

    def _prune(self, stamp):
        if getattr(self, "_last_prune", None) == self._today:
            return
        self._last_prune = self._today
        minimum = (self._today - timedelta(days=_DAY_RETENTION)).isoformat()
        for day in tuple(self.data["days"]):
            if day < minimum:
                self.store.changes.days.add(day)
                _archive(self.data, day)
        self.store.changes.minute_floor = ceil((stamp - _FLOW_RETENTION) / _MINUTE)
        self.data["flows"] = {
            key: row
            for key, row in self.data["flows"].items()
            if int(key) * _MINUTE >= stamp - _FLOW_RETENTION
        }
        if "simulation" in self.data:
            self.data["simulation"] = {
                k: v
                for k, v in self.data["simulation"].items()
                if k in self.data["flows"]
            }
        self.data["events"] = [
            event
            for event in self.data["events"]
            if event["actual"] >= stamp - _DAY_RETENTION * _MAX_SESSION
        ][-_EVENT_RETENTION:]

    def snapshot(self, now, zone):
        if not self.enabled or self._unavailable:
            return None
        today = now.astimezone(zone).date()
        periods = {}
        last_events = sorted(
            self.data["events"], key=lambda event: event["actual"], reverse=True
        )
        for label, begin in (
            ("today", today),
            ("month", today.replace(day=1)),
            ("year", today.replace(month=1, day=1)),
        ):
            totals = defaultdict(float)
            starts: dict[str, str] = {}
            for day, row in self.data["days"].items():
                if begin.isoformat() <= day <= today.isoformat():
                    _merge_starts(starts, self.data, day, row)
                    for key, value in row.items():
                        totals[key] += value
            priced = totals["priced"]
            elapsed = (
                now.timestamp() - datetime.combine(begin, time.min, zone).timestamp()
            )
            known_import = _known(totals, "import")
            known_feed = _known(totals, "export")
            reference_seconds = totals["reference_seconds"]
            periods[label] = {
                "starts": starts,
                **_amounts(totals),
                "import_cost": totals["import_cost"] if known_import else None,
                "feed_credit": totals["feed_credit"] if known_feed else None,
                "imported": totals["imported"] if totals["sampled"] else None,
                "exported": totals["exported"] if totals["sampled"] else None,
                "reference_coverage": 100 * reference_seconds / priced if priced else 0,
                "missing_buy": totals["tracked_import"] - totals["valued_import"]
                > 1e-9,
                "missing_sell": totals["tracked_export"] - totals["valued_export"]
                > 1e-9,
                "missing_comparisons": int(totals["missing_comparisons"]),
                "model_coverage": 100 * totals["model_seconds"] / priced
                if priced
                else None,
                "estimated_house": totals["estimated_seconds"] > 0,
                "estimated_grid": totals["estimated_grid_seconds"] > 0,
                "estimated_tariff": totals["estimated_tariff_seconds"] > 0,
                "coverage": min(100, 100 * priced / elapsed) if elapsed > 0 else 0,
                "events": [
                    event
                    for event in last_events
                    if begin
                    <= datetime.fromtimestamp(event["actual"], zone).date()
                    <= today
                ][:30],
            }
        # Show the original start even when the overview defaults to today.
        overall = periods["year"]["starts"].copy()
        for day, row in self.data["days"].items():
            if day[:4] < str(today.year):
                _merge_starts(overall, self.data, day, row)
        for month, row in self.data.get("archived_months", {}).items():
            if month <= today.isoformat()[:7]:
                _merge_starts(overall, self.data, month, row)
        state = self.data.get("comparison")
        return {
            "periods": periods,
            "starts": overall,
            "comparison_status": self.comparison.status
            if self.comparison.enabled
            else "off",
            "virtual_soc": 100 * state["energy"] / state["capacity"] if state else None,
            "storage_value": state["price"] if state else None,
        }
