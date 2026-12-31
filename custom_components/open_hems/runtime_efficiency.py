"""Resolve battery and DC-to-AC losses for runtime estimates only."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite, sqrt

from homeassistant.core import HomeAssistant

from .const import MAX_SAMPLE_AGE
from .managed_loads import SAMPLE_SKEW
from .readings import POWER_TO_WATTS, number, oldest_report, reading

MAX_RESULT_AGE = timedelta(days=30)


@dataclass(frozen=True)
class Efficiency:
    """A fraction (0–1) and the source actually applied."""

    factor: float
    source: str = "static"

    def summary(self) -> dict[str, float | str]:
        return {"percent": round(self.factor * 100, 2), "source": self.source}


@dataclass(frozen=True)
class InverterSample:
    ac: float
    dc: float
    ac_time: float
    dc_time: float


@dataclass(frozen=True)
class RuntimeEfficiency:
    battery: Efficiency
    inverter: Efficiency
    sample: InverterSample | None = None
    sample_status: str = "missing"

    def summary(self) -> dict:
        return {"battery": self.battery.summary(), "inverter": self.inverter.summary()}


def _inverter_pair(
    hass: HomeAssistant, flow: dict, now: datetime
) -> InverterSample | str:
    """Only compare synchronised, forward-flow readings above standby power."""
    ac = reading(hass, flow.get("inverter_ac"), now)
    dc = reading(hass, flow.get("inverter_dc"), now)
    output = number(ac, POWER_TO_WATTS)
    incoming = number(dc, POWER_TO_WATTS)
    if ac is None or dc is None or output is None or incoming is None:
        return "missing"
    ac_time, dc_time = oldest_report(ac, now), oldest_report(dc, now)
    if not ac_time or not dc_time or abs(ac_time - dc_time) > SAMPLE_SKEW:
        return "skew"
    if flow.get("invert_inverter_ac"):
        output = -output
    if incoming < 100 or output <= 0:
        return "low_power"
    if not 0.01 <= output / incoming <= 1:
        return "invalid"
    return InverterSample(output, incoming, ac_time.timestamp(), dc_time.timestamp())


def resolve_efficiency(
    hass: HomeAssistant,
    now: datetime,
    config: dict,
    flow: dict,
    *,
    island: bool,
    values: dict[str, float],
    reports: dict[str, datetime],
    windows: set[str],
) -> RuntimeEfficiency:
    """Use unrounded results from this refresh, including completed SOC cycles."""

    def formula(key: str, mode: str, fallback: float) -> Efficiency:
        if mode == "static":
            return Efficiency(fallback)
        formula_id = config.get(key)
        name = f"formula_{formula_id}"
        value, report = values.get(name), reports.get(name)
        if value is None or report is None:
            return Efficiency(fallback, "missing")
        age = MAX_RESULT_AGE if formula_id in windows else MAX_SAMPLE_AGE
        if not timedelta() <= now - report <= age:
            return Efficiency(fallback, "stale")
        if not isfinite(value) or not 1 <= value <= 100:
            return Efficiency(fallback, "invalid")
        # A cycle measures the product of charge and discharge efficiencies.
        factor = sqrt(value / 100) if mode == "cycle" else value / 100
        return Efficiency(factor, mode)

    battery = formula(
        "battery_efficiency_formula",
        config.get("battery_efficiency_mode", "static"),
        config.get("efficiency", 90) / 100,
    )
    mode = config.get("inverter_efficiency_mode", "static")
    fallback = config.get("inverter_efficiency", 100) / 100
    pair = _inverter_pair(hass, flow, now) if flow.get("inverter_dc") else "missing"
    if not island and flow.get("method", "dc") == "dc":
        # The legacy house balance already counts conversion losses as demand.
        inverter = Efficiency(1, "included")
    elif mode == "ac_dc":
        inverter = (
            Efficiency(fallback, pair)
            if isinstance(pair, str)
            else Efficiency(pair.ac / pair.dc, "ac_dc")
        )
    else:
        inverter = formula("inverter_efficiency_formula", mode, fallback)
    return RuntimeEfficiency(
        battery,
        inverter,
        pair if isinstance(pair, InverterSample) else None,
        pair if isinstance(pair, str) else "measured",
    )
