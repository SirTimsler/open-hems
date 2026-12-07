"""Validate and normalize Home Assistant source readings."""

from __future__ import annotations

from datetime import datetime, timedelta
from math import isfinite

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, State

from .const import MAX_SAMPLE_AGE

POWER_TO_WATTS = {None: 1.0, "W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}
ENERGY_TO_KWH = {None: 1.0, "Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}
PERCENT = {None: 1.0, "%": 1.0}


def reading(
    hass: HomeAssistant,
    entity_id: str | None,
    now: datetime,
    max_age: timedelta = MAX_SAMPLE_AGE,
) -> State | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or not timedelta(0) <= now - state.last_reported <= max_age:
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
