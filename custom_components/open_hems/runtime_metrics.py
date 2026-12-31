"""Derived measurements shared by Home Assistant, rule shortcuts and the log."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from .island_limits import measure_reserve
from .load_profile import BLOCKS
from .runtime_efficiency import MAX_RESULT_AGE, RuntimeEfficiency

if TYPE_CHECKING:
    from .coordinator import OpenHemsCoordinator

# All numeric shortcuts resolve to the actual registry ID, never a guessed slug.
COMMON = {"load_profile": "W", "profile_progress": "%"}
RUNTIME = {
    "runtime_dynamic": "h",
    "runtime_current": "h",
    "battery_energy": "kWh",
    "runtime_pv_energy": "kWh",
    "runtime_reserve_soc": "%",
    "battery_efficiency": "%",
    "inverter_efficiency": "%",
    "runtime_until": None,
}
INVERTER = {"inverter_measured_efficiency": "%", "inverter_loss": "W"}
CAPACITY = {"learned_capacity": "kWh", "capacity_progress": "%"}
CONTROL = {"active_min_soc": "%", "morning_available": "kWh"}
ISLAND = {
    "island_average": "W",
    "island_current": "W",
    "island_progress": "%",
    "island_remaining_w": "W",
    "island_symmetric_a": "A",
    **{f"island_remaining_l{i}": "A" for i in (1, 2, 3)},
}
RULE_KEYS = (
    "base_load",
    "runtime_base",
    "runtime_now",
    "runtime_profile",
    "runtime_island",
    "island_budget",
    "island_margin",
    *(
        key
        for group in (COMMON, RUNTIME, INVERTER, CAPACITY, CONTROL, ISLAND)
        for key, unit in group.items()
        if unit
    ),
)


def metric_units(coordinator: OpenHemsCoordinator) -> dict[str, str | None]:
    units: dict[str, str | None] = {"profile_progress": "%"}
    load = coordinator.load
    if load.supply.active or coordinator.runtime_config.get("capacity_kwh"):
        units.update(RUNTIME)
    if load.supply.active:
        units.update(ISLAND)
    if all(coordinator.curve.sources[:2]):
        units.update(INVERTER)
    if any(w.counters for w in coordinator.measurements.windows.values()):
        units.update(CAPACITY)
    if load.battery_cycle.active:
        units.update(CONTROL)
    return units


def runtime_metrics(
    coordinator: OpenHemsCoordinator, now: datetime, efficiency: RuntimeEfficiency
) -> dict:
    """Use the exact model on the card, including the AC fallback on backup."""
    load = coordinator.load
    supply = load.supply
    cfg = coordinator.runtime_config
    details = coordinator.runtime_details
    model = None
    if supply.island:
        model = "island"
    elif supply.state in ("grid", "disabled"):
        model = (
            "profile"
            if coordinator.profile_runtime.status in ("profile", "beyond")
            else "base"
        )
    primary = details.get(model, {})
    details["model"] = model
    current = details.get("current" if supply.island else "now", {})
    learned = sum(
        coordinator.profile.week.mean(i).watts is not None for i in range(BLOCKS)
    )
    pair = efficiency.sample
    plan = load.battery_cycle.plan
    minimum = available = None
    if load.battery_cycle.active and not supply.paused and not plan.block:
        minimum = plan.selected.get("reserve", {}).get("lower_soc")
        if plan.morning:
            minimum = plan.morning.limit_soc
            available = plan.morning.available_kwh

    windows = {
        key: w for key, w in coordinator.measurements.windows.items() if w.counters
    }
    selected = cfg.get("battery_efficiency_formula")
    window = windows.get(selected)
    if not selected and len(windows) == 1:
        window = next(iter(windows.values()))
    capacity = None
    if window and window.capacity:
        end, kwh = window.capacity[-1]
        # A historic point remains on the chart, not as a fresh rule input.
        if 0 <= now.timestamp() - end <= MAX_RESULT_AGE.total_seconds():
            capacity = kwh
    progress = window.counters.progress() if window else None
    values = {
        "runtime_dynamic": primary.get("hours"),
        "runtime_current": current.get("hours"),
        "runtime_until": datetime.fromisoformat(primary["until"])
        if primary.get("until")
        else None,
        "runtime_pv_energy": primary.get("pv_kwh")
        if coordinator.pv_method != "none"
        else None,
        "battery_energy": details["energy_kwh"],
        "runtime_reserve_soc": cfg.get("reserve_soc", 10)
        if cfg.get("capacity_kwh")
        else None,
        "battery_efficiency": efficiency.battery.factor * 100,
        "inverter_efficiency": efficiency.inverter.factor * 100
        if efficiency.inverter.source != "included"
        else None,
        "inverter_measured_efficiency": pair.ac / pair.dc * 100 if pair else None,
        "inverter_loss": pair.dc - pair.ac if pair else None,
        "profile_progress": learned * 100 / BLOCKS,
        "learned_capacity": capacity,
        "capacity_progress": min(progress["charge"], progress["discharge"])
        * 100
        / progress["target"]
        if progress
        else None,
        "active_min_soc": minimum,
        "morning_available": available,
        **dict.fromkeys(ISLAND),
    }
    if supply.island:
        demand = coordinator.island_demand
        reserve = measure_reserve(supply, now).summary()
        values.update(
            island_average=demand.average,
            island_current=demand.current,
            island_progress=demand.progress,
            island_remaining_w=reserve["remaining_w"],
            island_symmetric_a=reserve["symmetric_a"],
            **{
                f"island_remaining_{phase}": margin
                for phase, margin in reserve["phase_a"].items()
            },
        )
        details["reserve_reason"] = reserve["reason"]
    return values
