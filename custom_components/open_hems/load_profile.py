"""Time-weighted grid consumption by local two-hour period."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, tzinfo
from math import isfinite

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SIGN,
    CONF_BATTERY_SOC,
    CONF_GRID_POWER,
    CONF_GRID_SIGN,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)
from .readings import POWER_TO_WATTS, number, pv_sources, reading

DAYS = 7
BLOCKS = 12
MIN_SECONDS = 5 * 60
MAX_GAP = 3 * DEFAULT_UPDATE_INTERVAL


def profile_store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.load_profile", atomic_writes=True)


def _sources(core: dict, workspace: dict) -> list:
    """Invalidate history only when a contributing measurement changes."""
    flow = workspace.get("energy_flow", {})
    method = flow.get("method", "dc")
    sources = [method, sorted(workspace.get("profile_exclusions", []))]
    if method == "direct":
        return [
            *sources,
            flow.get("house_power"),
            flow.get("invert_house_power", False),
        ]
    sources.extend([core.get(CONF_GRID_POWER), core.get(CONF_GRID_SIGN, True)])
    if method == "ac":
        return [
            *sources,
            flow.get("inverter_ac"),
            flow.get("invert_inverter_ac", False),
        ]
    return [
        *sources,
        sorted(pv_sources(core)),
        core.get(CONF_BATTERY_POWER),
        core.get(CONF_BATTERY_SIGN, True),
        bool(core.get(CONF_BATTERY_POWER) or core.get(CONF_BATTERY_SOC)),
    ]


@dataclass
class Block:
    """Accumulate watt-seconds and actual observation time, including measured zero."""

    area: float = 0
    seconds: float = 0

    @property
    def watts(self) -> float | None:
        return self.area / self.seconds if self.seconds >= MIN_SECONDS else None


class Week:
    """Keep today and the preceding six local dates, with no raw sample history."""

    def __init__(self) -> None:
        self.days: dict[date, list[Block]] = {}
        self.previous: tuple[datetime, float] | None = None

    def _trim(self, today: date) -> None:
        for day in list(self.days):
            if not 0 <= (today - day).days < DAYS:
                del self.days[day]

    def _add(self, local: datetime, power: float, seconds: float) -> None:
        if seconds <= 0:
            return
        day = local.date()
        if day not in self.days:
            self.days[day] = [Block() for _ in range(BLOCKS)]
        block = self.days[day][local.hour // 2]
        block.area += power * seconds
        block.seconds += seconds

    def sample(self, now: datetime, power: float | None, zone: tzinfo) -> None:
        """Hold a valid reading until the next sample, never across a gap."""
        now = now.astimezone(UTC)
        local = now.astimezone(zone)
        self._trim(local.date())
        previous = self.previous
        self.previous = None
        if power is None or not isfinite(power) or power < 0:
            return
        self.previous = now, power
        if previous is None:
            return
        start, watts = previous
        elapsed = (now - start).total_seconds()
        if not 0 < elapsed <= MAX_GAP:
            return
        # Use elapsed UTC seconds even when 02–04 lasts one or three hours.
        boundary = local.replace(
            hour=local.hour // 2 * 2, minute=0, second=0, microsecond=0, fold=0
        ).astimezone(UTC)
        if start < boundary <= now:
            self._add(start.astimezone(zone), watts, (boundary - start).total_seconds())
            elapsed = (now - boundary).total_seconds()
        self._add(local, watts, elapsed)

    def mean(self, index: int) -> Block:
        return Block(
            sum(row[index].area for row in self.days.values()),
            sum(row[index].seconds for row in self.days.values()),
        )

    def dump(self) -> dict:
        return {
            day.isoformat(): [[b.area, b.seconds] for b in blocks]
            for day, blocks in self.days.items()
        }

    def restore(self, data: dict, today: date) -> None:
        for key, row in data.items():
            try:
                day = date.fromisoformat(key)
                if not 0 <= (today - day).days < DAYS or len(row) != BLOCKS:
                    continue
                blocks = [Block(float(area), float(seconds)) for area, seconds in row]
                if all(
                    0 <= b.seconds <= 10800
                    and isfinite(b.area)
                    and b.area >= 0
                    and (b.seconds or not b.area)
                    for b in blocks
                ):
                    self.days[day] = blocks
            except (TypeError, ValueError, OverflowError):
                continue


class LoadProfile:
    """Track grid-side history separately from the short-term control filter."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, core: dict, workspace: dict
    ) -> None:
        self.hass = hass
        self.store = profile_store(hass, entry_id)
        self.sources = _sources(core, workspace)
        self.exclusions = workspace.get("profile_exclusions", [])
        self.week = Week()
        self.zone = dt_util.DEFAULT_TIME_ZONE
        self.status = "waiting"
        self._loaded = False
        self._next_save = 0.0
        self._dirty = False

    def _snapshot(self) -> dict:
        return {
            "zone": str(self.zone),
            "sources": self.sources,
            "days": self.week.dump(),
        }

    async def async_setup(self) -> None:
        saved = await self.store.async_load()
        if (
            isinstance(saved, dict)
            and saved.get("zone") == str(self.zone)
            and saved.get("sources") == self.sources
            and isinstance(saved.get("days"), dict)
        ):
            self.week.restore(saved["days"], dt_util.now().date())
        self._loaded = True

    async def async_close(self) -> None:
        if self._loaded:
            await self.store.async_save(self._snapshot())

    def update(self, now: datetime, house: float | None, *, grid: bool) -> float | None:
        if self.zone != dt_util.DEFAULT_TIME_ZONE:
            self.zone = dt_util.DEFAULT_TIME_ZONE
            self.week = Week()
            self._dirty = True
        power = house if grid else None
        self.status = "recording" if grid else "paused"
        if grid and (power is None or power < 0 or not isfinite(power)):
            power = None
            self.status = "missing"
        for entity in self.exclusions:
            if power is None:
                break
            value = number(reading(self.hass, entity, now), POWER_TO_WATTS, minimum=0)
            if value is None or value > power:
                self.status = "excluded_load_invalid"
                power = None
                break
            power -= value
        self.week.sample(now, power, self.zone)
        self._dirty |= power is not None
        if self._dirty and now.timestamp() >= self._next_save:
            self._dirty = False
            self._next_save = now.timestamp() + 900
            self.store.async_delay_save(self._snapshot, 5)
        if not grid:
            return None
        return self.week.mean(now.astimezone(self.zone).hour // 2).watts

    def summary(self, now: datetime) -> dict:
        """Expose only aggregates to the panel, never one entity per period."""
        rows = []
        for index in range(BLOCKS):
            mean = self.week.mean(index)
            rows.append(
                {
                    "watts": round(mean.watts, 1) if mean.watts is not None else None,
                    "minutes": int(mean.seconds // 60),
                    "days": sum(
                        row[index].seconds > 0 for row in self.week.days.values()
                    ),
                }
            )
        return {
            "current": now.astimezone(self.zone).hour // 2,
            "blocks": rows,
            "status": self.status,
            "exclusions": len(self.exclusions),
        }
