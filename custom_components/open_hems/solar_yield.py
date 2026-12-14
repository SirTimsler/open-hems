"""Read today's measured PV yield from the Energy dashboard's counters."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from math import isfinite

from homeassistant.components.energy.data import async_get_manager
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    StatisticsRow,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from sqlalchemy.exc import SQLAlchemyError

_LOGGER = logging.getLogger(__name__)
_INTERVAL = timedelta(minutes=5)
_MAX_LAG = timedelta(minutes=15)


def daily_solar_yield(
    rows: dict[str, list[StatisticsRow]],
    statistic_ids: set[str],
    start: datetime,
    now: datetime,
) -> float | None:
    """Compare all counters at midnight and their latest common boundary."""
    baseline = (start - _INTERVAL).timestamp()
    readings = {}
    for statistic_id in statistic_ids:
        readings[statistic_id] = {
            record["start"]: total
            for record in rows.get(statistic_id, ())
            if (total := record.get("sum")) is not None and isfinite(total)
        }
        if baseline not in readings[statistic_id]:
            return None
    if not readings:
        return None
    common = set.intersection(*(set(values) for values in readings.values()))
    last_complete = (now - _INTERVAL).timestamp()
    latest = max(
        (stamp for stamp in common if baseline < stamp <= last_complete),
        default=None,
    )
    if latest is None or latest < last_complete - _MAX_LAG.total_seconds():
        return None
    deltas = [values[latest] - values[baseline] for values in readings.values()]
    total = sum(deltas)
    return total if isfinite(total) and all(delta >= 0 for delta in deltas) else None


class SolarYield:
    """Cache the reading to avoid querying Recorder on every live update."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._sample: tuple[datetime, int] | None = None
        self._value: float | None = None

    async def update(self, now: datetime) -> float | None:
        if not {"energy", "recorder"} <= self.hass.config.components:
            return None
        start = dt_util.start_of_local_day(dt_util.as_local(now)).astimezone(UTC)
        sample = (start, int(now.timestamp() // 60))
        if self._sample == sample:
            return self._value
        self._sample = sample
        self._value = None
        try:
            manager = await async_get_manager(self.hass)
            sources = {
                statistic_id
                for source in (manager.data or {}).get("energy_sources", ())
                if source["type"] == "solar"
                and (statistic_id := source.get("stat_energy_from"))
            }
            if sources:
                rows = await get_instance(self.hass).async_add_executor_job(
                    statistics_during_period,
                    self.hass,
                    start - _INTERVAL,
                    now,
                    sources,
                    "5minute",
                    {"energy": "kWh"},
                    {"sum"},
                )
                self._value = daily_solar_yield(rows, sources, start, now)
        except (HomeAssistantError, SQLAlchemyError):
            _LOGGER.debug("Could not read the PV yield from Recorder", exc_info=True)
        return self._value
