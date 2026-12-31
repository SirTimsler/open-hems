"""House baseload and battery autonomy. All energies below are in Wh."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from itertools import pairwise
from math import cos, inf, isfinite, pi
from statistics import median

from homeassistant.core import HomeAssistant
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from .const import MAX_FORECAST_AGE
from .load_profile import BLOCKS, DAYS, Week

_HOUR = timedelta(hours=1)


class BaseLoad:
    """Keep a time-weighted 15-minute mean of the reconstructed power curve."""

    def __init__(self, config: dict) -> None:
        self.threshold = config.get("peak_w", 450)
        self.maximum = 60 * config.get("peak_minutes", 60)
        self.points: deque[tuple[float, float]] = deque(maxlen=1000)
        self.peak: float | None = None
        self.last: float | None = None
        self.returns: list[tuple[float, float]] = []
        self.value: float | None = None

    def sample(self, now: datetime, power: float | None) -> float | None:
        t = now.timestamp()
        if self.last is not None and (t < self.last or t - self.last > 180):
            self.points.clear()
            self.peak = self.last = self.value = None
            self.returns.clear()
        if power is None or power < 0 or not isfinite(power):
            self.returns.clear()
            return self.value
        if self.last is not None and t - self.last < 4:
            return self.value
        self.last = t
        reference = (
            median([v for _, v in list(self.points)[-12:]]) if self.points else power
        )
        if (
            self.peak is None
            and len(self.points) >= 3
            and power - reference >= self.threshold
        ):
            self.peak = t
        if self.peak is not None:
            if t - self.peak >= self.maximum:
                # A sustained level is a new load, not an indefinitely excluded spike.
                self.points.clear()
            elif power - reference <= self.threshold * 0.5:
                self.returns.append((t, power))
                if len(self.returns) < 3:
                    return self.value
                # Omitting the spike joins its two flanks with a straight segment.
                self.points.extend(self.returns[:-1])
            else:
                self.returns.clear()
                return self.value
            self.peak = None
            self.returns.clear()
        self.points.append((t, power))
        cutoff = t - 900
        while len(self.points) > 1 and self.points[1][0] <= cutoff:
            self.points.popleft()
        a, left = self.points[0]
        if a < cutoff:
            b, right = self.points[1]
            self.points[0] = (cutoff, left + (right - left) * (cutoff - a) / (b - a))
        start = self.points[0][0]
        if t <= start:
            self.value = power
        else:
            area = 0.0
            a, left = self.points[0]
            for b, right in self.points:
                area += (b - a) * (left + right) / 2
                a, left = b, right
            self.value = area / (t - start)
        return self.value


def solar_intervals(
    hass: HomeAssistant,
    now: datetime,
    pv: float | None,
    forecast: dict,
    hourly: dict[datetime, float],
    updated: datetime | None,
    max_age: timedelta = MAX_FORECAST_AGE,
    *,
    live_divisor: float = 1,
    forecast_divisor: float = 1,
) -> tuple[list[tuple[float, float]], str]:
    """Build ordered (hours, W) segments. Never move future energy into the night."""
    if not updated or not timedelta() <= now - updated <= max_age:
        hourly = {}
    # Put live production and the remaining forecast budget on the same DC
    # side before subtracting the first five minutes from today's energy.
    if pv is not None:
        pv /= live_divisor
    local = dt_util.as_local(now)
    result: list[tuple[float, float]] = []
    methods = set()
    live_end = now + timedelta(minutes=5) if pv is not None else now
    for offset, key in enumerate(("remaining", "tomorrow")):
        day = local.date() + timedelta(days=offset)
        start = max(
            now,
            datetime.combine(day, datetime.min.time(), local.tzinfo).astimezone(UTC),
        )
        end = datetime.combine(
            day + timedelta(days=1), datetime.min.time(), local.tzinfo
        ).astimezone(UTC)
        profile = {
            s: v / forecast_divisor
            for s, v in hourly.items()
            if start < s + _HOUR and s < end
        }
        total = forecast.get(key)
        full_day = not offset and total is None and not profile
        if full_day:
            total = forecast.get("today")
        if total is not None:
            total /= forecast_divisor
        edges = {start, end, min(end, max(start, live_end))}
        dawn = dusk = None
        if profile:
            methods.add("hourly")
            for ts in profile:
                edges.update((max(start, ts), min(end, ts + _HOUR)))
        elif total and total > 0:
            dawn = get_astral_event_date(hass, "sunrise", day)
            dusk = get_astral_event_date(hass, "sunset", day)
            if dawn and dusk and dawn < dusk and dusk > start:
                methods.add("daylight")
                edges.update(max(start, min(end, x)) for x in (dawn, dusk))
                hour = start.replace(minute=0, second=0, microsecond=0) + _HOUR
                while hour < end:
                    edges.add(hour)
                    hour += _HOUR
        rows = []
        live_wh = 0.0
        sorted_edges = sorted(edges)
        for a, b in pairwise(sorted_edges):
            dt = (b - a) / _HOUR
            if a < live_end and pv is not None:
                result.append((dt, pv))
                live_wh += dt * pv
                continue
            midpoint = a + (b - a) / 2
            if profile:
                watts = next(
                    (v for ts, v in profile.items() if ts <= midpoint < ts + _HOUR), 0.0
                )
            elif dawn and dusk and dawn < midpoint < dusk:
                # Integral of the normalised daylight curve over this interval.
                watts = (
                    cos(pi * ((a - dawn) / (dusk - dawn)))
                    - cos(pi * ((b - dawn) / (dusk - dawn)))
                ) / (2 * dt)
            else:
                watts = 0.0
            rows.append((dt, watts))
        weighted = sum(dt * w for dt, w in rows)
        scale = 1.0
        if total is not None and weighted:
            scale = max(0, total * 1000 - live_wh) / weighted
            if full_day:
                # Only the fraction after the live measurements remains available.
                scale = total * 1000
            elif profile:
                scale = min(1.0, scale)
        result.extend((dt, w * scale) for dt, w in rows)
    method = (
        "mixed"
        if len(methods) > 1
        else next(iter(methods), "live" if pv is not None else "none")
    )
    return result, method


def usable_energy_wh(soc: float, cfg: dict) -> float:
    """Stored energy above the configured reserve, before conversion losses."""
    return max(0, soc - cfg.get("reserve_soc", 10)) * (cfg["capacity_kwh"] * 10)


class _Runtime:
    """Integrate one constant AC demand and DC generation segment at a time."""

    def __init__(
        self, soc: float, cfg: dict, inverter: float, battery: float | None
    ) -> None:
        self.energy = usable_energy_wh(soc, cfg)
        self.capacity = usable_energy_wh(100, cfg)
        self.efficiency = (
            battery if battery is not None else cfg.get("efficiency", 90) / 100
        )
        self.inverter = inverter
        self.charge_w = cfg.get("charge_w", 0)
        self.elapsed = 0.0

    def advance(self, duration: float, watts: float, pv: float) -> bool:
        """Stop at the first reserve crossing, even if PV would return later."""
        if self.energy <= 0:
            return True
        # DC surplus can charge the battery without crossing the inverter.
        deficit = watts / self.inverter - pv
        if deficit > 0:
            hours = self.energy * self.efficiency / deficit
            # Ignore nanosecond rounding at a boundary before the next PV segment.
            if hours <= duration + 1e-12:
                self.elapsed += min(hours, duration)
                return True
            self.energy -= duration * deficit / self.efficiency
        elif self.charge_w > 0:
            self.energy = min(
                self.capacity,
                self.energy + min(-deficit, self.charge_w) * self.efficiency * duration,
            )
        self.elapsed += duration
        return False


def autonomy(
    watts: float | None,
    soc: float | None,
    cfg: dict,
    intervals: list[tuple[float, float]],
    *,
    inverter: float = 1,
    battery: float | None = None,
) -> float | None:
    """Hours to reserve at constant demand. After the horizon assume no further PV."""
    if soc is None or not cfg.get("capacity_kwh") or watts is None or watts <= 0:
        return None
    runtime = _Runtime(soc, cfg, inverter, battery)
    for duration, pv in intervals:
        if runtime.advance(duration, watts, pv):
            return runtime.elapsed
    runtime.advance(inf, watts, 0)
    return runtime.elapsed


@dataclass(frozen=True)
class ProfileRuntime:
    """Only publish hours when the profile yields a finite time to reserve."""

    hours: float | None = None
    status: str = "unavailable"
    learned: int = 0
    used_baseload: bool = False


def profile_autonomy(
    now: datetime,
    zone: tzinfo,
    week: Week,
    base: float,
    soc: float,
    cfg: dict,
    intervals: list[tuple[float, float]],
    *,
    inverter: float = 1,
    battery: float | None = None,
) -> ProfileRuntime:
    """Intersect solar intervals with local load blocks, measuring elapsed time in UTC."""
    blocks = [week.mean(i).watts for i in range(BLOCKS)]
    learned = sum(w is not None for w in blocks)
    if not learned:
        return ProfileRuntime(status="learning")
    runtime = _Runtime(soc, cfg, inverter, battery)
    if runtime.energy <= 0:
        return ProfileRuntime(0, "profile", learned)
    cursor = now.astimezone(UTC)
    # A zero-load profile may never reach reserve. Bound the simulation and
    # never turn that lower bound into a numeric rule input.
    horizon = timedelta(days=DAYS)
    end = cursor + horizon
    used_profile = used_baseload = False
    for duration, pv in [*intervals, (horizon / _HOUR, 0.0)]:
        stop = min(end, cursor + timedelta(hours=duration))
        while cursor < stop:
            local = cursor.astimezone(zone)
            index = local.hour // 2
            boundary = (
                local.replace(hour=index * 2, minute=0, second=0, microsecond=0, fold=0)
                + 2 * _HOUR
            )
            until = min(stop, boundary.astimezone(UTC))
            if until <= cursor:
                return ProfileRuntime(learned=learned)
            watts = blocks[index]
            if watts is None:
                watts = base
                used_baseload = True
            else:
                used_profile = True
            if runtime.advance((until - cursor) / _HOUR, watts, pv):
                if not used_profile:
                    return ProfileRuntime(status="learning", learned=learned)
                return ProfileRuntime(
                    runtime.elapsed, "profile", learned, used_baseload
                )
            cursor = until
        if cursor >= end:
            break
    return ProfileRuntime(None, "beyond", learned, used_baseload)


def estimate_details(
    now: datetime,
    hours: float | None,
    without_pv: float | None,
    intervals: list[tuple[float, float]],
) -> dict:
    """Integrate gross DC generation only until the simulated reserve crossing."""
    result = {"hours": hours, "without_pv": without_pv, "until": None, "pv_kwh": None}
    if hours is None or not isfinite(hours):
        return result
    remaining = hours
    wh = 0.0
    for duration, watts in intervals:
        if remaining <= 0:
            break
        wh += min(remaining, duration) * watts
        remaining -= duration
    result["pv_kwh"] = wh / 1000
    try:
        result["until"] = (now.astimezone(UTC) + timedelta(hours=hours)).isoformat()
    except OverflowError:
        # A near-zero demand can put the crossing outside the calendar.
        pass
    return result
