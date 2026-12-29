"""Protect the full baseload from the start of peak hours until solar coverage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from math import isfinite

from homeassistant.util import dt as dt_util

from .const import MAX_FORECAST_AGE, MAX_SAMPLE_AGE

_HOUR = timedelta(hours=1)


MORNING_SOURCES = ("morning_kwh", "morning_peak_kw")


def peak_start(now: datetime, start: str) -> datetime:
    """Return the same local morning before and after midnight."""
    local = dt_util.as_local(now)
    day = local.date() + timedelta(days=int(local.strftime("%H:%M") >= start))
    return datetime.combine(day, time.fromisoformat(start), local.tzinfo)


@dataclass(frozen=True)
class MorningReserve:
    """An unavailable estimate never authorises night discharge."""

    start: str
    reason: str | None = None
    coverage: str | None = None
    base_w: float | None = None
    energy_kwh: float | None = None
    minimum_soc: float | None = None
    limit_soc: float | None = None
    available_kwh: float | None = None

    @property
    def stop(self) -> bool:
        return self.available_kwh is None or self.available_kwh <= 0


def morning_reserve(
    now: datetime,
    start: str | datetime,
    *,
    base_w: float | None,
    base_updated: datetime | None,
    hourly: dict[datetime, float],
    updated: datetime | None,
    max_age: timedelta = MAX_FORECAST_AGE,
    capacity_kwh: float | None,
    minimum_soc: float | None,
    soc: float | None,
) -> MorningReserve:
    """Use the upcoming local morning on both sides of midnight.

    All durations use actual elapsed time. The power profile locates the first
    sufficient hour only. Earlier production is never credited to the battery.
    """
    peak = start if isinstance(start, datetime) else peak_start(now, start)
    day = peak.date()
    begin = peak.astimezone(UTC)
    stamp = peak.isoformat()
    if minimum_soc is None:
        return MorningReserve(stamp, "morning_no_floor")
    if not capacity_kwh or not isfinite(capacity_kwh) or capacity_kwh <= 0:
        return MorningReserve(stamp, "morning_no_capacity")
    if soc is None or not isfinite(soc) or not 0 <= soc <= 100:
        return MorningReserve(stamp, "battery_missing_measurement")
    if (
        base_w is None
        or not isfinite(base_w)
        or base_w < 0
        or not base_updated
        or not timedelta() <= now - base_updated <= MAX_SAMPLE_AGE
    ):
        return MorningReserve(stamp, "morning_no_base")
    if not updated or not timedelta() <= now - updated <= max_age:
        return MorningReserve(stamp, "morning_no_forecast")
    profile = [
        (at.astimezone(UTC), watts)
        for at, watts in hourly.items()
        if at.tzinfo is not None
        and at.astimezone(UTC) + _HOUR > begin
        and dt_util.as_local(at).date() == day
        and isfinite(watts)
        and watts >= 0
    ]
    if not profile:
        return MorningReserve(stamp, "morning_no_forecast")
    first = min((at for at, watts in profile if watts >= base_w), default=None)
    if first is None:
        return MorningReserve(stamp, "morning_no_coverage", base_w=base_w)
    coverage = max(begin, first)
    energy = base_w * ((coverage - begin) / _HOUR) / 1000
    limit = minimum_soc + 100 * energy / capacity_kwh
    return MorningReserve(
        start=stamp,
        coverage=dt_util.as_local(coverage).isoformat(),
        base_w=base_w,
        energy_kwh=energy,
        minimum_soc=minimum_soc,
        limit_soc=min(100.0, limit),
        available_kwh=max(0.0, (soc - limit) * capacity_kwh / 100),
    )
