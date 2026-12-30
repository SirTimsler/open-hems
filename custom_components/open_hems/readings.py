"""Validate and normalize Home Assistant source readings."""

from __future__ import annotations

from datetime import datetime, timedelta
from math import isfinite
from typing import NamedTuple

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, State

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SIGN,
    CONF_BATTERY_SOC,
    CONF_GRID_POWER,
    CONF_GRID_SIGN,
    CONF_PV_POWER,
    MAX_SAMPLE_AGE,
)
from .energy import HouseMeasurement

HOUSE_SOURCES = {"ac": "inverter_ac", "direct": "house_power"}
POWER_TO_WATTS = {None: 1.0, "W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}
ENERGY_TO_KWH = {None: 1.0, "Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}
PERCENT = {None: 1.0, "%": 1.0}
BINARY_DOMAINS = ("binary_sensor", "input_boolean", "switch")


def input_state(value: str | None, active_on: bool) -> str | None:
    """Normalize binary contact polarity while preserving missing states."""
    if active_on or value not in ("on", "off"):
        return value
    return "off" if value == "on" else "on"


def oldest_report(state: State, now: datetime) -> datetime | None:
    """A republished formula is only as recent as its oldest input."""
    if state.last_reported > now:
        return None
    if (source := state.attributes.get("open_hems_oldest_source")) is None:
        return state.last_reported
    try:
        stamp = datetime.fromisoformat(source)
        return min(state.last_reported, stamp) if stamp <= now else None
    except (ValueError, TypeError, OverflowError):
        return None


def fresh(state: State, now: datetime, max_age: timedelta) -> bool:
    reported = oldest_report(state, now)
    return reported is not None and now - reported <= max_age


def reading(
    hass: HomeAssistant,
    entity_id: str | None,
    now: datetime,
    max_age: timedelta = MAX_SAMPLE_AGE,
) -> State | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or not fresh(state, now, max_age):
        return None
    return state


def number(
    state: State | None,
    factors: dict[str | None, float],
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if (
        state is None
        or (factor := factors.get(state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)))
        is None
    ):
        return None
    try:
        value = float(state.state) * factor
    except (TypeError, ValueError):
        return None
    if not isfinite(value) or (minimum is not None and value < minimum):
        return None
    if maximum is not None and value > maximum:
        return None
    return value


def house_measurement(
    hass: HomeAssistant,
    workspace: dict,
    now: datetime,
    max_age: timedelta = MAX_SAMPLE_AGE,
) -> HouseMeasurement:
    """Read the selected source. Inverter DC total is diagnostic only."""
    flow = workspace.get("energy_flow", {})
    method = flow.get("method", "dc")
    key = HOUSE_SOURCES.get(method)
    if not key:
        return HouseMeasurement(method)
    entity = flow.get(key)
    power = number(reading(hass, entity, now, max_age), POWER_TO_WATTS)
    if power is not None and flow.get(f"invert_{key}"):
        power = -power
    return HouseMeasurement(method, power, entity)


def pv_sources(config) -> tuple[str, ...]:
    """Support both the original single sensor and a list of PV sources."""
    sources = config.get(CONF_PV_POWER)
    if not sources:
        return ()
    return (sources,) if isinstance(sources, str) else tuple(sources)


def pv_power(
    hass: HomeAssistant, config, now: datetime, max_age: timedelta = MAX_SAMPLE_AGE
) -> float | None:
    """Sum PV production in watts when every configured source has reported."""
    sources = pv_sources(config)
    if not sources:
        return None
    total = 0.0
    for entity in sources:
        value = number(reading(hass, entity, now, max_age), POWER_TO_WATTS, minimum=0)
        if value is None:
            return None
        total += value
    return total if isfinite(total) else None


class EnergyReadings(NamedTuple):
    pv: float | None
    grid: float | None
    battery: float | None
    soc: float | None


def energy_readings(
    hass: HomeAssistant, config, now: datetime, power_age: timedelta = MAX_SAMPLE_AGE
) -> EnergyReadings:
    """Read PV, signed powers in watts and battery state of charge in percent."""
    grid = number(
        reading(hass, config.get(CONF_GRID_POWER), now, power_age), POWER_TO_WATTS
    )
    battery = number(
        reading(hass, config.get(CONF_BATTERY_POWER), now, power_age), POWER_TO_WATTS
    )
    return EnergyReadings(
        pv_power(hass, config, now, power_age),
        -grid if grid is not None and not config.get(CONF_GRID_SIGN, True) else grid,
        -battery
        if battery is not None and not config.get(CONF_BATTERY_SIGN, True)
        else battery,
        number(
            reading(hass, config.get(CONF_BATTERY_SOC), now),
            PERCENT,
            minimum=0,
            maximum=100,
        ),
    )
