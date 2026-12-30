"""Energy calculations and timing independent of Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import TypedDict


@dataclass
class SustainedCondition:
    """Track a condition observed continuously across samples."""

    since: float | None = None
    last_sample: float | None = None

    def progress(
        self, matches: bool, now: float, required_seconds: float, max_gap: float
    ) -> float:
        if not matches:
            self.since = self.last_sample = None
            return 0.0
        if (
            self.since is None
            or self.last_sample is None
            or now - self.last_sample > max_gap
        ):
            self.since = now
        self.last_sample = now
        return min(1.0, (now - self.since) / required_seconds)


@dataclass(frozen=True)
class HouseMeasurement:
    """One grid-connected measurement method, with positive supply to the house."""

    method: str = "dc"
    power: float | None = None
    entity: str | None = None

    def demand(
        self, pv: float | None, grid: float | None, battery: float | None
    ) -> float | None:
        """Use only inputs on the selected side of the inverter."""
        if self.method == "direct":
            value = self.power
        elif self.method == "ac":
            # The inverter's AC output already includes battery power and losses.
            value = None if self.power is None or grid is None else self.power + grid
        elif (
            self.method == "dc"
            and pv is not None
            and battery is not None
            and grid is not None
        ):
            value = pv + battery + grid
        else:
            return None
        return value if value is not None and isfinite(value) and value >= 0 else None


class EnergyBalance(TypedDict):
    house_load: float | None
    grid_import: float | None
    grid_export: float | None
    at_export_limit: bool | None
    estimated_curtailed_power: float | None
    available_power: float | None
    measured_pv_surplus: float | None


def energy_balance(
    *,
    pv: float | None,
    grid: float | None,
    battery: float | None,
    has_battery: bool,
    forecast: float | None,
    export_limit: float,
    house: HouseMeasurement = HouseMeasurement(),
) -> EnergyBalance:
    """Calculate measured power and an explicitly advisory forecast estimate."""
    grid_import = None if grid is None else max(0.0, grid)
    grid_export = None if grid is None else max(0.0, -grid)
    balance_battery = battery if has_battery else 0.0
    house_load = house.demand(pv, grid, balance_battery)
    measured_surplus = available = curtailed = at_limit = None

    if pv is not None and grid is not None and grid_export is not None:
        tolerance = min(150.0, export_limit * 0.05)
        at_limit = export_limit > 0 and grid_export >= export_limit - tolerance
        if not at_limit:
            curtailed = 0.0
        elif forecast is not None:
            curtailed = max(0.0, forecast - pv)

        if balance_battery is not None:
            # Count only exported power that can conservatively be attributed to PV.
            measured_surplus = min(
                pv, max(0.0, grid_export - max(0.0, balance_battery))
            )
            available = measured_surplus + (curtailed or 0.0)

    return {
        "house_load": house_load,
        "grid_import": grid_import,
        "grid_export": grid_export,
        "at_export_limit": at_limit,
        "estimated_curtailed_power": curtailed,
        "available_power": available,
        "measured_pv_surplus": measured_surplus,
    }
