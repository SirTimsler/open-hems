"""Inverter headroom in confirmed backup operation, independent of grid fuses."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import pairwise
from math import isfinite

from .island import Supply
from .managed_loads import SAMPLE_SKEW
from .readings import POWER_TO_WATTS, number, oldest_report, reading
from .workspace import VOLTAGE_UNITS


@dataclass
class InverterReserve:
    """One coherent set of AC limits. A missing value never grants capacity."""

    reason: str | None = "island_measurement"
    amps: dict[str, float] = field(default_factory=dict)
    margins: dict[str, float] = field(default_factory=dict)
    volts: dict[str, float] = field(default_factory=dict)
    limit_w: float | None = None
    remaining_w: float | None = None
    oldest: datetime | None = None
    newest: datetime | None = None

    def include_sample(self, stamp: datetime | None) -> bool:
        """Keep the full set of load readings within the same skew window."""
        if not (
            stamp is not None
            and self.oldest is not None
            and self.newest is not None
            and self.newest - SAMPLE_SKEW <= stamp <= self.oldest + SAMPLE_SKEW
        ):
            return False
        self.oldest = min(self.oldest, stamp)
        self.newest = max(self.newest, stamp)
        return True

    def summary(self) -> dict:
        symmetric = None
        if (
            self.remaining_w is not None
            and self.margins
            and self.volts.keys() == self.margins.keys()
        ):
            symmetric = max(
                0,
                min(
                    min(self.margins.values()),
                    self.remaining_w / sum(self.volts.values()),
                ),
            )
        return {
            "phase_a": self.margins,
            "symmetric_a": symmetric,
            "limit_w": self.limit_w,
            "remaining_w": self.remaining_w,
            "reason": self.reason,
        }

    def cap(
        self, limits: dict[str, float], actual: dict[str, float]
    ) -> dict[str, float]:
        """Fill toward a common current, retaining lower per-phase ceilings.

        Only positive changes cost additional watts. A pending reduction on
        another phase cannot fund an increase until the meter confirms it.
        """
        if self.remaining_w is None or self.remaining_w < 0:
            return dict.fromkeys(limits, 0.0)
        # The cost is piecewise linear in the shared current. Each phase
        # starts drawing extra power at its measured current and stops at its cap.
        edges = sorted({0.0, *limits.values(), *actual.values()})
        left = self.remaining_w
        for low, high in pairwise(edges):
            slope = sum(self.volts[p] for p in limits if actual[p] <= low < limits[p])
            cost = (high - low) * slope
            if cost > left:
                ceiling = low + left / slope
                return {p: min(maximum, ceiling) for p, maximum in limits.items()}
            left -= cost
        return limits


def measure_reserve(
    supply: Supply, now: datetime, required: set[str] | None = None
) -> InverterReserve:
    """Require fresh, consistent house-side samples before each command."""
    result = InverterReserve()
    cfg = supply.cfg
    if not supply.island or not supply.permits(now, backup=True):
        return result
    phases = set(supply.phases or cfg.get("currents", {}))
    age = min(supply.max_age, timedelta(seconds=15))
    stamps: list[datetime] = []

    def sample(
        entity: str | None, factors: dict, minimum: float | None = None
    ) -> float | None:
        state = reading(supply.hass, entity, now, age)
        value = number(state, factors, minimum=minimum)
        if (
            state is None
            or value is None
            or (stamp := oldest_report(state, now)) is None
        ):
            return None
        stamps.append(stamp)
        return value

    amps = supply.currents(now, stamps=stamps)
    if not phases or amps.keys() != phases or not cfg.get("limit_a"):
        return result
    if max(stamps) - min(stamps) > SAMPLE_SKEW:
        result.reason = "measurement_skew"
        return result
    result.amps = amps
    result.margins = {p: cfg["limit_a"] - amps[p] for p in amps}
    if not cfg.get("limit_w"):
        return result
    house = sample(cfg.get("house_power"), POWER_TO_WATTS)
    if house is None:
        return result
    if cfg.get("invert"):
        house = -house
    if house < 0:
        return result
    limit = cfg["limit_w"]
    if sources := cfg.get("available_power"):
        total = 0.0
        for entity in sources:
            value = sample(entity, POWER_TO_WATTS, 0)
            if value is None:
                result.reason = "island_source_missing"
                return result
            total += value
        if not isfinite(total):
            return result
        limit = min(limit, total * (cfg["source_percent"] / 100))

    if max(stamps) - min(stamps) > SAMPLE_SKEW:
        result.reason = "measurement_skew"
        return result
    result.limit_w = limit
    result.remaining_w = limit - house
    for phase in phases if required is None else required:
        volts = sample(cfg.get("voltage", {}).get(phase), VOLTAGE_UNITS, 1)
        if volts is None or phase not in amps:
            return result
        result.volts[phase] = volts
    result.oldest, result.newest = min(stamps), max(stamps)
    if result.newest - result.oldest > SAMPLE_SKEW:
        result.volts.clear()
        result.reason = "measurement_skew"
    elif min(result.margins.values()) < 0:
        result.reason = "phase_limit"
    elif result.remaining_w < 0:
        result.reason = "island_power_limit"
    else:
        result.reason = None
    return result
