"""PV allocation in watts. Forecast intervals and charge requirements use Wh."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import floor


@dataclass(frozen=True)
class ChargePlan:
    required_wh: float
    available_wh: float | None = None
    earliest: datetime | None = None
    transferable_wh: float = 0


def charge_plan(
    cycle: dict,
    now: datetime,
    deadline: datetime | None,
    intervals: list[tuple[float, float]],
    *,
    soc: float,
    baseline_w: float,
    smallest_w: float,
) -> ChargePlan:
    """Charge as early as possible, valuing later unusable PV separately."""
    config = cycle["dispatch"]
    needed = (
        max(0, cycle["upper_soc"] - soc)
        * config["capacity_kwh"]
        * 1000
        / config["efficiency"]
    )
    if not needed or not intervals or not deadline or deadline <= now:
        return ChargePlan(needed)
    horizon = (deadline - now).total_seconds() / 3600
    elapsed = available = tail = 0.0
    earliest = None
    for hours, watts in intervals:
        hours = min(hours, horizon - elapsed)
        if hours <= 0:
            break
        # solar_intervals uses measured PV during the first five minutes.
        factor = (
            1 if elapsed + hours <= 5 / 60 + 1e-9 else 1 - config["reserve_pct"] / 100
        )
        surplus = max(0, watts * factor - baseline_w)
        charge = min(surplus, config["charge_w"])
        if charge:
            required_hours = max(0, needed - available) / charge
            if earliest is None and required_hours <= hours + 1e-9:
                earliest = now + timedelta(hours=elapsed + required_hours)
            if surplus < smallest_w + config["margin_w"]:
                tail += max(0, hours - required_hours) * charge
            available += charge * hours
        elapsed += hours
    # Only move whole steps forward against energy that would otherwise
    # be too weak for any load after the battery reaches its target.
    transferable = (
        min(tail, max(0, available - needed))
        if config["strategy"] == "optimized"
        else 0
    )
    return ChargePlan(needed, available, earliest, transferable)


def whole_steps(load: dict, budget: float) -> float:
    """A device starts at its minimum and then accepts discrete increments."""
    minimum = load["min_power_w"]
    if budget < minimum:
        return 0
    step = load.get("step_w", minimum)
    ceiling = min(budget, load.get("max_power_w", minimum))
    return minimum + floor((ceiling - minimum) / step + 1e-9) * step


@dataclass(frozen=True)
class Allocation:
    load: dict
    watts: float
    signal: float
    priority: int
    running: bool


def allocate(
    loads: list[dict],
    priorities: dict[str, int],
    plan: ChargePlan,
    *,
    free_w: float,
    export_w: float,
    charging: bool,
    margin_w: float,
    running: str | None,
    measured_w: float,
    locked: bool = False,
) -> Allocation | None:
    """Choose one feasible device. A preference cannot bypass its minimum."""
    candidates = []
    for load in loads:
        active = running == load["id"]
        budget = free_w
        if charging:
            # Retain measured export above the battery's actual acceptance.
            # Re-evaluate the energy commitment on each new measurement.
            hours = max(5, load.get("min_on", 0)) / 60
            budget = min(free_w, max(0, export_w) + plan.transferable_wh / hours)
        watts = whole_steps(load, budget - margin_w)
        if not watts:
            continue
        signal = watts
        if load["control"] == "feed_in":
            # This is a meter reading, not the desired heating power.
            # Remove the running load from the budget exactly once.
            signal = (measured_w if active else 0) - min(
                budget, load["max_power_w"] + margin_w
            )
        elif load["control"] == "amps":
            signal = watts / (230 * len(load["phases"]))
        candidates.append(
            Allocation(load, watts, signal, priorities[load["id"]], active)
        )
    return max(
        candidates,
        key=lambda c: (
            locked and c.running,
            c.priority,
            c.watts,
            c.running,
            c.load["id"],
        ),
        default=None,
    )
