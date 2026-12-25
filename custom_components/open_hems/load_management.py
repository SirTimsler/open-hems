"""Calculations for phase-current limits and tariff scheduling."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from itertools import pairwise
from math import isfinite
from typing import Any

GRID_LIMITS = "grid_limits"
WALLBOX = "wallbox"
WALLBOX_RULE_TARGET = "open_hems_wallbox"
TARIFF = "tariff"
PHASES = ("l1", "l2", "l3")

DEFAULT_FUSE = 25
DEFAULT_RESERVE = 2
DEFAULT_CHARGE_MIN = 6
DEFAULT_CHARGE_MAX = 16
DEFAULT_TARIFF_MINUTES = 120


def wallbox_budget(
    limit: float,
    mains: dict[str, float],
    charging: dict[str, float],
    maximum: float,
) -> float:
    """Compute a shared current limit from the tightest charging phase."""
    return max(
        0.0,
        min(
            maximum,
            *(
                limit - max(0, mains[phase]) + current
                for phase, current in charging.items()
            ),
        ),
    )


@dataclass(frozen=True)
class PriceSlot:
    start: datetime
    end: datetime
    price: float


def price_slots(data: Any, *, max_slots: int = 672) -> tuple[PriceSlot, ...]:
    """Parse interval prices in CHF/kWh with explicit UTC offsets."""
    if not isinstance(data, list) or not 0 < len(data) <= max_slots:
        return ()
    slots = []
    try:
        for item in data:
            start = datetime.fromisoformat(item["start"])
            end = datetime.fromisoformat(item["end"])
            if isinstance(item["price"], bool):
                return ()
            price = float(item["price"])
            if start.tzinfo is None or end.tzinfo is None or not isfinite(price):
                return ()
            start, end = start.astimezone(UTC), end.astimezone(UTC)
            if start >= end:
                return ()
            slots.append(PriceSlot(start, end, price))
    except (TypeError, ValueError, KeyError, OverflowError):
        return ()
    slots.sort(key=lambda slot: slot.start)
    if any(a.end > b.start for a, b in pairwise(slots)):
        return ()
    return tuple(slots)


def two_rate_level(price: float | None, rates: set[float]) -> str | None:
    """Classify a price within a schedule with two distinct published rates."""
    if len(rates) == 2 and price in rates:
        return "high" if price == max(rates) else "low"
    return None


def next_peak_start(
    now: datetime,
    slots: Iterable[PriceSlot],
    classify: Callable[[datetime, float], str | None],
) -> datetime | None:
    """Follow an uninterrupted off-peak period, even across new seasonal rates."""
    cursor = now
    for slot in slots:
        if slot.end <= cursor:
            continue
        if slot.start > cursor:
            return None
        level = classify(cursor, slot.price)
        if level != "low":
            return cursor if level == "high" and cursor > now else None
        cursor = slot.end
    return None


def cheapest_window(
    slots: tuple[PriceSlot, ...],
    day: date,
    zone: tzinfo,
    duration: timedelta,
    max_price: float | None,
) -> tuple[datetime, datetime] | None:
    """Return only the chosen window for callers not using plan completeness."""
    return tariff_plan(slots, day, zone, duration, max_price)[1]


def tariff_plan(
    slots: tuple[PriceSlot, ...],
    day: date,
    zone: tzinfo,
    duration: timedelta,
    max_price: float | None,
) -> tuple[bool, tuple[datetime, datetime] | None]:
    """Distinguish missing intervals from a complete day with no eligible window."""
    start = datetime.combine(day, time.min, zone).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(UTC)
    # Require a complete day so missing intervals cannot bias the choice.
    cursor = start
    day_slots = []
    for slot in slots:
        if slot.end <= start or slot.start >= end:
            continue
        clipped = PriceSlot(max(start, slot.start), min(end, slot.end), slot.price)
        if clipped.start != cursor:
            return False, None
        day_slots.append(clipped)
        cursor = clipped.end
    if cursor != end:
        return False, None

    edges = {start, *(slot.end for slot in day_slots)}
    candidates = sorted(edges | {edge - duration for edge in edges})
    best = None
    best_cost = float("inf")
    for begin in candidates:
        finish = begin + duration
        if begin < start or finish > end:
            continue
        cost = 0.0
        for slot in day_slots:
            seconds = (min(finish, slot.end) - max(begin, slot.start)).total_seconds()
            if seconds <= 0:
                continue
            if max_price is not None and slot.price > max_price:
                break
            cost += slot.price * seconds
        else:
            if cost < best_cost - 1e-9:
                best = (begin, finish)
                best_cost = cost
    return True, best
