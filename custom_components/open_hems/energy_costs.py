"""Record metered energy costs and compare actual and usual load start times."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from math import isfinite
from typing import Any, NamedTuple

import voluptuous as vol
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .readings import ENERGY_TO_KWH, number

_SAMPLE_GAP = 120
_MINUTE = 60
_WATT_SECONDS_PER_KWH = 3_600_000
_MAX_SESSION = 24 * 3600
_FLOW_RETENTION = 4 * _MAX_SESSION
_DAY_RETENTION = 400
_EVENT_RETENTION = 2500
COST_ENERGY_UNITS = {unit: factor for unit, factor in ENERGY_TO_KWH.items() if unit}
LIFETIME_COST_KEYS = ("cost", "pv_saving", "shift_saving", "total_saving")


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
            )
        },
        **{
            vol.Optional(key): vol.All(_number, vol.Range(min=0))
            for key in (
                "sampled",
                "imported",
                "exported",
                "import_priced",
                "feed_priced",
                "priced",
                "reference_seconds",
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
COST_HISTORY_SCHEMA = vol.Schema(
    {
        vol.Required("version"): 1,
        vol.Required("days"): vol.All(
            {vol.All(str, _day_key): _DAY_ROW}, vol.Length(max=_DAY_RETENTION + 1)
        ),
        vol.Required("archived"): _DAY_ROW,
        vol.Required("events"): vol.All([_EVENT], vol.Length(max=_EVENT_RETENTION)),
    }
)


def costs_grid_source(config):
    """Preserve configured energy counters and default new setups to grid power."""
    return config.get("grid_source") or (
        "counters"
        if config.get("import_energy") or config.get("export_energy")
        else "power"
    )


class CostSample(NamedTuple):
    stamp: float
    counters: tuple[float | None, float | None, float | None]
    house_power: float | None
    loads: dict
    grid_power: float | None


def costs_store(hass, entry_id):
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.energy_costs", atomic_writes=True)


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


def _amounts(totals: defaultdict[str, float]) -> dict[str, float | None]:
    priced = totals["priced"]
    cost = (
        totals["import_cost"] - totals["feed_credit"]
        if totals["import_priced"] or totals["feed_priced"] or priced
        else None
    )
    shift = totals["shift"] if totals["comparisons"] else None
    reference_seconds = totals["reference_seconds"]
    pv = (
        totals["reference"] - totals["reference_net"] + totals["pv_shift"]
        if reference_seconds > 0
        else None
    )
    return {
        "cost": cost,
        "pv_saving": pv,
        "shift_saving": shift,
        "total_saving": (
            pv + (shift or 0)
            if pv is not None and abs(reference_seconds - priced) < 0.01
            else None
        ),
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
        self.runs = {}
        self.dirty = False
        self._restoring = False
        self._zone = None
        self._today = None
        self._next_save = 0

    @property
    def enabled(self):
        return self.config.get("enabled", False)

    async def async_setup(self):
        if saved := await self.store.async_load():
            self.data.update(saved)

    async def async_close(self):
        if self.dirty:
            await self.store.async_save(self.data)

    def export_history(self) -> dict:
        """Export finished accounting, without in-progress comparisons."""
        return deepcopy(
            {
                "version": 1,
                "days": self.data["days"],
                "archived": self.data["archived"],
                "events": self.data["events"][-_EVENT_RETENTION:],
            }
        )

    async def async_restore_history(self, history: dict) -> bool:
        """Replace the accounting after the restored store has been verified."""
        replacement = {
            **{key: history[key] for key in ("days", "archived", "events")},
            "flows": {},
            "pending": [],
        }
        self._restoring = True
        try:
            await self.store.async_save(replacement)
            if await self.store.async_load() != replacement:
                self._next_save = 0
                return False
            self.data = replacement
            self.previous = None
            self.runs.clear()
            self.dirty = False
            return True
        finally:
            self._restoring = False

    def lifetime_values(self) -> dict[str, float | None]:
        """Expose cumulative amounts beyond the daily breakdown's retention."""
        if not self.enabled:
            return {}
        totals: defaultdict[str, float] = defaultdict(float, self.data["archived"])
        for row in self.data["days"].values():
            for key, value in row.items():
                totals[key] += value
        return {f"lifetime_{key}": value for key, value in _amounts(totals).items()}

    def _counter(self, entity):
        return (
            number(self.hass.states.get(entity), COST_ENERGY_UNITS, minimum=0)
            if entity
            else None
        )

    def _day(self, stamp):
        key = datetime.fromtimestamp(stamp, self._zone).date().isoformat()
        return self.data["days"].setdefault(key, {})

    @staticmethod
    def _increase(row, key, value):
        row[key] = row.get(key, 0) + value

    def update(self, now, house_power, zone, *, grid_power=None):
        if not self.enabled or self._restoring:
            return
        stamp = now.timestamp()
        local_day = now.astimezone(zone).date()
        self._zone = zone
        self._today = local_day
        counters = (
            None
            if self.from_power
            else self._counter(self.config.get("import_energy")),
            None
            if self.from_power
            else self._counter(self.config.get("export_energy")),
            self._counter(self.config.get("house_energy")),
        )
        loads = {
            row["id"]: (
                self._counter(row["cost_energy"]),
                self.hass.states.get(row["switch"]),
            )
            for row in self.loads
        }
        previous, self.previous = (
            self.previous,
            CostSample(stamp, counters, house_power, loads, grid_power),
        )
        if previous is None:
            return
        elapsed = stamp - previous.stamp
        if not 0 < elapsed <= _SAMPLE_GAP:
            self.runs.clear()
            return

        start = previous.stamp
        start_time = datetime.fromtimestamp(start, UTC)
        vse = self.load.vse
        price = self.config.get("fixed_buy_price") if vse is None else None
        buy_slots = (
            self.load.accounting_prices(start_time, now) if price is None else ()
        )
        feed_price = self.config.get("feed_price")
        sell_slots = (
            vse.accounting(start_time, now, feed=True)
            if vse and self.config.get("use_imported_feed")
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
        pieces = list(_split(start, stamp, boundaries))
        imported, exported, house = (
            _diff(a, b) for a, b in zip(previous.counters, counters, strict=True)
        )

        def rate_at(slot_start, intervals, default):
            return next(
                (rate for begin, end, rate in intervals if begin <= slot_start < end),
                default,
            )

        rates = [
            (rate_at(left, buys, price), rate_at(left, sells, feed_price))
            for left, _ in pieces
        ]
        estimated_tariff = (
            (bool(imported) and len({buy for buy, _ in rates}) > 1)
            or (bool(exported) and len({sell for _, sell in rates}) > 1)
            or (bool(house) and len({buy for buy, _ in rates}) > 1)
        )
        for (left, right), (buy, sell) in zip(pieces, rates, strict=True):
            duration = right - left
            fraction = duration / elapsed
            begin_fraction, end_fraction = (
                (left - start) / elapsed,
                (right - start) / elapsed,
            )
            if self.from_power:
                piece_import, piece_export = _power_energy(
                    previous.grid_power,
                    grid_power,
                    begin_fraction,
                    end_fraction,
                    duration,
                )
            else:
                piece_import = imported * fraction if imported is not None else None
                piece_export = exported * fraction if exported is not None else None
            if self.config.get("house_energy"):
                piece_house = house * fraction if house is not None else None
            else:
                piece_house, _ = _power_energy(
                    previous.house_power,
                    house_power,
                    begin_fraction,
                    end_fraction,
                    duration,
                )
            self._record(
                left,
                duration,
                piece_import,
                piece_export,
                piece_house,
                buy,
                sell,
                estimated_tariff,
            )
        self._track_runs(previous, loads, pieces, stamp)
        self._book_pending(stamp)
        if self.dirty and stamp >= self._next_save:
            self._next_save = stamp + 300
            self._prune(stamp)
            self.store.async_delay_save(lambda: self.data, 1)

    def _record(
        self, stamp, duration, imported, exported, house, buy, sell, estimated_tariff
    ):
        if imported is None or exported is None:
            return
        day = self._day(stamp)
        for key, value in (
            ("sampled", duration),
            ("imported", imported),
            ("exported", exported),
        ):
            self._increase(day, key, value)
        self.dirty = True
        if self.from_power:
            self._increase(day, "estimated_grid_seconds", duration)
        if estimated_tariff:
            self._increase(day, "estimated_tariff_seconds", duration)
        buy_valid = (
            buy is not None and isfinite(imported * buy) and isfinite(buy * duration)
        )
        sell_valid = sell is not None and isfinite(exported * sell)
        if buy_valid:
            self._increase(day, "import_cost", imported * buy)
            self._increase(day, "import_priced", duration)
        if sell_valid:
            self._increase(day, "feed_credit", exported * sell)
            self._increase(day, "feed_priced", duration)
        if not buy_valid or not sell_valid:
            return
        self._increase(day, "priced", duration)
        if house is not None:
            self._increase(day, "reference", house * buy)
            self._increase(day, "reference_net", imported * buy - exported * sell)
            self._increase(day, "reference_seconds", duration)
            if not self.config.get("house_energy"):
                self._increase(day, "estimated_seconds", duration)
        slot = self.data["flows"].setdefault(str(int(stamp // _MINUTE)), [0.0] * 6)
        if house is not None:
            slot[5] += duration
        for index, value in enumerate(
            (duration, imported - exported, buy * duration, sell * duration)
        ):
            slot[index] += value

    def _track_runs(self, previous, loads, pieces, stamp):
        for device in self.loads:
            key, switch = device["id"], device["switch"]
            current_energy, current = loads[key]
            before_energy, before = previous.loads[key]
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
                or stamp - run["start"] > _MAX_SESSION
            ):
                self.runs.pop(key)
                continue
            if energy > 0:
                energy_start = max(previous.stamp, run["start"])
                if energy_start == stamp:
                    self._increase(
                        run["profile"], str(int((stamp - 0.000001) // _MINUTE)), energy
                    )
                else:
                    for left, right in pieces:
                        overlap = right - max(left, energy_start)
                        if overlap > 0:
                            slot = str(int(left // _MINUTE))
                            self._increase(
                                run["profile"],
                                slot,
                                energy * overlap / (stamp - energy_start),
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
        saved = 0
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
            flow[4] += delta
            day = self._day(slot * _MINUTE)
            self._increase(day, "shift", change_cost)
            if reference_seconds >= _MINUTE - 0.01:
                self._increase(day, "pv_shift", delta * buy - change_cost)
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
                for key, value in self.data["days"].pop(day).items():
                    self._increase(self.data["archived"], key, value)
        self.data["flows"] = {
            key: row
            for key, row in self.data["flows"].items()
            if int(key) * _MINUTE >= stamp - _FLOW_RETENTION
        }
        self.data["events"] = [
            event
            for event in self.data["events"]
            if event["actual"] >= stamp - _DAY_RETENTION * _MAX_SESSION
        ][-_EVENT_RETENTION:]

    def snapshot(self, now, zone):
        if not self.enabled:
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
            for day, row in self.data["days"].items():
                if begin.isoformat() <= day <= today.isoformat():
                    for key, value in row.items():
                        totals[key] += value
            priced = totals["priced"]
            has_data = priced > 0
            elapsed = (
                now.timestamp() - datetime.combine(begin, time.min, zone).timestamp()
            )
            known_import = bool(totals["import_priced"] or has_data)
            known_feed = bool(totals["feed_priced"] or has_data)
            reference_seconds = totals["reference_seconds"]
            periods[label] = {
                **_amounts(totals),
                "import_cost": totals["import_cost"] if known_import else None,
                "feed_credit": totals["feed_credit"] if known_feed else None,
                "imported": totals["imported"] if totals["sampled"] else None,
                "exported": totals["exported"] if totals["sampled"] else None,
                "reference_coverage": 100 * reference_seconds / priced if priced else 0,
                "missing_comparisons": int(totals["missing_comparisons"]),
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
        return {"periods": periods}
