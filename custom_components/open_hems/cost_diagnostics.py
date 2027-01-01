"""Short-lived evidence for the combined cost comparison. Never drives an output."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo
from math import ceil
from typing import TYPE_CHECKING, Any

from .const import LOG_RETENTION
from .rule_replay import record_frame

if TYPE_CHECKING:
    from .energy_costs import EnergyCosts

_WINDOW = 900
_KEEP = LOG_RETENTION.total_seconds()
_PARTS = ("import_delta", "credit_delta", "stock", "outside_shift")


def _slot(at: float) -> int:
    return int(at // _WINDOW) * _WINDOW


def _total(row: dict) -> float:
    value = sum(row.get(part, 0) for part in _PARTS)
    return 0.0 if abs(value) < 1e-10 else value


def _minor(value: float) -> bool:
    """Group sub-rappen differences in the panel only, allowing for float noise."""
    return abs(value) < 0.01 - 1e-10


def _report(row: dict, zone: tzinfo) -> dict[str, Any]:
    """Financial causes are additive. Simultaneous observations are only clues."""
    result = {k: v for k, v in row.items() if not k.startswith("_")}
    for field in ("start", "end"):
        result[field] = datetime.fromtimestamp(row[field], zone).isoformat()
    if "starts" in row:
        result["starts"] = [
            [datetime.fromtimestamp(t, zone).isoformat() for t in pair]
            for pair in row["starts"]
        ]
    result["saving"] = saving = _total(row)
    if saving < 0:
        result["driver"] = min(_PARTS, key=lambda key: row.get(key, 0))
    if "actual" in row:
        result["virtual_cost"] = (
            row["actual"] + row["import_delta"] + row["credit_delta"]
        )
    if row.get("forecast_seconds"):
        result["pv_delta"] = row["matched_pv"] - row["forecast"]
    return result


class CostDiagnostics:
    """Aggregate the same bookings as the ledger, including late corrections."""

    def __init__(self, ledger: EnergyCosts) -> None:
        self.ledger = ledger
        self._changed: set[int] = set()
        self._cutoff: int | None = None

    @property
    def rows(self) -> dict[str, dict]:
        return self.ledger.data.setdefault("cost_intervals", {})

    def _interval(self, start: float, end: float) -> dict:
        key = _slot(start)
        self._changed.add(key)
        self.ledger.store.changes.quarters.add(str(key))
        row = self.rows.setdefault(str(key), {"start": start, "end": end})
        row["start"] = min(row["start"], start)
        row["end"] = max(row["end"], end)
        return row

    def measured(
        self,
        sample: dict,
        before: float,
        after: float,
        imported: float,
        exported: float,
        context: dict,
    ) -> None:
        """Use only observations already available at the left measurement."""
        start, end = sample["start"], sample["end"]
        duration = end - start
        row = self._interval(start, end)
        model = self.ledger.comparison.model
        if model and (self.ledger.replay.battery or self.ledger.loads):
            record_frame(
                row,
                sample,
                before,
                after,
                context.get("control"),
                model,
                imported * sample["buy"] - exported * sample["sell"],
            )
        increase = self.ledger._increase
        increase(row, "seconds", duration)
        increase(row, "actual", imported * sample["buy"] - exported * sample["sell"])
        increase(row, "import_delta", -imported * sample["buy"])
        increase(row, "credit_delta", exported * sample["sell"])
        increase(row, "imported", imported)
        increase(row, "exported", exported)
        increase(row, "pv", sample["solar"])
        increase(row, "house", sample["house"])
        increase(row, "battery_factor_seconds", sample["eta"] * duration)
        increase(row, "inverter_factor_seconds", sample["inverter"] * duration)
        row.setdefault("soc_start", before)
        row["soc_end"] = after
        for key in ("buy", "sell", "price"):
            if row.setdefault(key, sample[key]) != sample[key]:
                row["rates_changed"] = True
        state = context.get("decision", {})
        if row.setdefault("decision", state) != state:
            row["decision_changed"] = True
        if state.get("command") in (
            "battery_unconfirmed",
            "battery_controls_unavailable",
        ):
            row["unconfirmed"] = True
        if state.get("invalid"):
            row["invalid"] = True
        if (
            "first_model" not in row
            and context.get("tomorrow") is not None
            and context.get("target_day")
        ):
            row.setdefault("tomorrow", context["tomorrow"])
            row.setdefault("target_day", context["target_day"])
        expected = context.get("forecast_w")
        if expected is not None:
            increase(row, "forecast_seconds", duration)
            increase(row, "forecast", expected * duration / 3_600_000)
            increase(row, "matched_pv", sample["solar"])

    def simulated(
        self,
        sample: dict,
        opening: float,
        energy: float,
        capacity: float,
        net: float,
        stock: float,
    ) -> None:
        """Replace a provisional minute on every merge or replay, never add it twice."""
        if not sample.get("diagnosed"):
            return
        row = self._interval(sample["start"], sample["end"])
        previous = sample.get("grid", 0)
        self.ledger._increase(
            row, "import_delta", (max(net, 0) - max(previous, 0)) * sample["buy"]
        )
        self.ledger._increase(
            row, "credit_delta", (min(net, 0) - min(previous, 0)) * sample["sell"]
        )
        self.ledger._increase(row, "stock", stock - sample.get("stock", 0))
        sample["grid"] = net
        if sample["start"] <= row.get("first_model", sample["start"]):
            row["first_model"] = sample["start"]
            row["virtual_start"] = 100 * opening / capacity
        if sample["end"] >= row.get("last_model", sample["end"]):
            row["last_model"] = sample["end"]
            row["virtual_end"] = 100 * energy / capacity

    def shift(
        self,
        at: float,
        delta: float,
        change: float,
        modeled: bool,
        run: dict,
        net: float,
        buy: float,
        sell: float,
    ) -> None:
        row = self._interval(at, at + 60)
        if run.get("trigger"):
            row.setdefault("_shifts", []).append(
                {
                    "rule": run["trigger"],
                    "count": run["count"],
                    "at": at,
                    "start": run["start"],
                    "modeled": modeled,
                    "delta": delta,
                    "net": net,
                    "buy": buy,
                    "sell": sell,
                    "actual": net * (buy if net >= 0 else sell),
                }
            )
        if not modeled:
            self.ledger._increase(row, "outside_shift", change)
        self.ledger._increase(row, "load_delta", delta)
        # No entity IDs, rule names or user strings in the operating log.
        priority = run.get("priority")
        if priority is not None and priority not in row.setdefault(
            "load_priorities", []
        ):
            row["load_priorities"].append(priority)
        pair = [run["start"], run["reference"]]
        starts = row.setdefault("starts", [])
        if pair not in starts and len(starts) < 8:
            starts.append(pair)

    def prune(self, now: float) -> bool:
        # Expire the whole quarter once its first second falls outside the window.
        cutoff = ceil((now - _KEEP) / _WINDOW) * _WINDOW
        if cutoff == self._cutoff:
            return False
        self._cutoff = cutoff
        if not self.rows:
            return False
        self.ledger.store.changes.quarter_floor = cutoff
        expired = [key for key in self.rows if int(key) < cutoff]
        for key in expired:
            del self.rows[key]
        # Older quarters can still be on disk outside the correction buffer.
        return True

    def flush(
        self, now: float, *, through: float | None = None, close: bool = False
    ) -> None:
        """Publish completed windows as snapshots. The latest revision replaces older ones."""
        if self.prune(now):
            self.ledger.dirty = True
        cutoff = now - _KEEP
        log = getattr(self.ledger.load, "log", None)
        for key in sorted(self._changed):
            if not close and key + _WINDOW > (through if through is not None else now):
                continue
            self._changed.remove(key)
            row = self.rows.get(str(key))
            if log and row and key >= cutoff:
                log.add(
                    datetime.fromtimestamp(key, UTC),
                    "cost_interval",
                    **_report(row, self.ledger._zone),
                )

    def days(
        self, now: datetime, zone: tzinfo, rows: dict | None = None
    ) -> dict[str, dict]:
        """Summarise the retained windows, independently of the lifetime totals."""
        result = {}
        for row in self._available(now, rows):
            day = datetime.fromtimestamp(row["start"], zone).date().isoformat()
            summary = result.setdefault(day, {"day": day, "saving": 0, "negative": 0})
            value = _total(row)
            summary["saving"] += value
            if value < 0 and not _minor(value):
                summary["negative"] += 1
        return result

    def _available(self, now: datetime, rows: dict | None = None) -> list[dict]:
        stamp = now.timestamp()
        return [
            row
            for key, row in (self.rows if rows is None else rows).items()
            if stamp - _KEEP <= int(key) and row["end"] <= stamp
        ]

    def details(
        self, day: str, now: datetime, zone: tzinfo, rows: dict | None = None
    ) -> list[dict]:
        available = self._available(now, rows)
        reports = [
            _report(row, zone)
            for row in available
            if datetime.fromtimestamp(row["start"], zone).date().isoformat() == day
        ]
        for report in reports:
            report["minor"] = _minor(report["saving"])
        if not reports:
            return []
        # Compare a night decision's original next-day forecast only with a
        # fully observed day. A local day can have 23 or 25 hours.
        target = datetime.fromisoformat(day).replace(tzinfo=zone) + timedelta(days=1)
        finish = (target + timedelta(days=1)).timestamp()
        if finish <= now.timestamp():
            measured = [
                row for row in available if target.timestamp() <= row["start"] < finish
            ]
            seconds = sum(row.get("seconds", 0) for row in measured)
            if abs(seconds - (finish - target.timestamp())) < 0.01:
                actual = sum(row.get("pv", 0) for row in measured)
                for item in reports:
                    if item.get("target_day") == target.date().isoformat():
                        item["target_pv"] = actual
                        item["target_delta"] = actual - item["tomorrow"]
        return sorted(reports, key=lambda item: (item["saving"], item["start"]))
