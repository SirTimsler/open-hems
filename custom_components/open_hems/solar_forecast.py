"""Read and combine solar forecasts from configured Home Assistant sources."""

from __future__ import annotations

from asyncio import Task, gather, timeout
from datetime import UTC, date, datetime, timedelta
from math import isfinite

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import CONF_FORECAST_POWER, CONF_FORECAST_REMAINING, MAX_FORECAST_AGE
from .readings import ENERGY_TO_KWH, POWER_TO_WATTS, number, reading

FORECAST_SOLAR = "forecast_solar"
FORECAST_ACTION = "get_forecast"
FORECAST_METRICS = {
    "power": ("power_production_now", POWER_TO_WATTS),
    "today": ("energy_production_today", ENERGY_TO_KWH),
    "remaining": ("energy_production_today_remaining", ENERGY_TO_KWH),
    "tomorrow": ("energy_production_tomorrow", ENERGY_TO_KWH),
}
_REFERENCE_AGE = timedelta(minutes=5)


@callback
def forecast_entries(hass: HomeAssistant) -> list[dict]:
    """List only identifiers and titles of existing provider entries."""
    return sorted(
        (
            {"id": entry.entry_id, "title": entry.title}
            for entry in hass.config_entries.async_entries(FORECAST_SOLAR)
        ),
        key=lambda entry: entry["title"].casefold(),
    )


def _periods(response: dict | None, tomorrow: date) -> dict[datetime, float]:
    """Read hourly energy and keep repeated DST hours distinct by using UTC."""
    periods = (response or {}).get("wh_period")
    if not isinstance(periods, dict):
        return {}
    hours = {}
    for timestamp, wh in periods.items():
        start = dt_util.parse_datetime(timestamp)
        if (
            not start
            or start.tzinfo is None
            or dt_util.as_local(start).date() != tomorrow
        ):
            continue
        if isinstance(wh, (int, float)) and isfinite(wh) and wh >= 0:
            hours[start.astimezone(UTC)] = wh
    return hours


class SolarForecast:
    """Expose current totals, plus today's and tomorrow's hourly profiles."""

    def __init__(self, hass: HomeAssistant, core: dict, profiles: list[dict]) -> None:
        self.hass = hass
        legacy = {
            field: core[key]
            for field, key in (
                ("power", CONF_FORECAST_POWER),
                ("remaining", CONF_FORECAST_REMAINING),
            )
            if key in core
        }
        self.sources = profiles or ([legacy] if legacy else [])
        self.hourly_tomorrow: list[dict] = []
        self.hourly: dict[datetime, float] = {}
        self._hourly_day: date | None = None
        self._refresh_at: datetime | None = None
        self.hourly_updated_at: datetime | None = None
        self._task: Task | None = None
        self._closed = False

    def entities(self, source: dict) -> dict[str, str | None]:
        if (entry_id := source.get("entry")) is None:
            return {
                field: source[field] for field in FORECAST_METRICS if field in source
            }
        registry = er.async_get(self.hass)
        return {
            field: registry.async_get_entity_id(
                "sensor", FORECAST_SOLAR, f"{entry_id}_{key}"
            )
            for field, (key, _) in FORECAST_METRICS.items()
        }

    def update(self, now: datetime, entry: ConfigEntry) -> dict[str, float | None]:
        values: dict[str, list[float | None]] = {
            field: [] for field in FORECAST_METRICS
        }
        for source in self.sources:
            for field, entity_id in self.entities(source).items():
                values[field].append(
                    number(
                        reading(self.hass, entity_id, now, MAX_FORECAST_AGE),
                        FORECAST_METRICS[field][1],
                        minimum=0,
                    )
                )
        totals = {
            field: sum(value for value in rows if value is not None)
            if rows and None not in rows
            else None
            for field, rows in values.items()
        }
        tomorrow = dt_util.as_local(now).date() + timedelta(days=1)
        if self._hourly_day != tomorrow or totals["tomorrow"] is None:
            self._hourly_day = tomorrow if totals["tomorrow"] is not None else None
            self.hourly_tomorrow = []
            self.hourly.clear()
            self.hourly_updated_at = self._refresh_at = None
            if self._task and not self._task.done():
                self._task.cancel()
        if (
            not self._closed
            and self._hourly_day
            and (self._task is None or self._task.done())
            and (self._refresh_at is None or now >= self._refresh_at)
            and all("entry" in source for source in self.sources)
            and self.hass.services.has_service(FORECAST_SOLAR, FORECAST_ACTION)
        ):
            self._refresh_at = now + _REFERENCE_AGE
            self._task = entry.async_create_background_task(
                self.hass,
                self._update_hours(tomorrow),
                "Open HEMS hourly solar forecast",
            )
        return totals

    async def async_close(self) -> None:
        self._closed = True
        if self._task:
            self._task.cancel()
            await gather(self._task, return_exceptions=True)

    async def _update_hours(self, tomorrow: date) -> None:
        series = await gather(
            *(self._get_hours(source["entry"], tomorrow) for source in self.sources)
        )
        if self._closed or self._hourly_day != tomorrow or not all(series):
            return
        self.hourly = {
            start: sum(hours.get(start, 0) for hours in series)
            for start in sorted(set().union(*series))
        }
        self.hourly_tomorrow = [
            {
                "start": dt_util.as_local(start).isoformat(),
                "power_w": round(watts, 2),
            }
            for start, watts in self.hourly.items()
            if dt_util.as_local(start).date() == tomorrow
        ]
        self.hourly_updated_at = dt_util.utcnow()

    async def _get_hours(self, entry_id: str, tomorrow: date) -> dict[datetime, float]:
        try:
            async with timeout(3):
                response = await self.hass.services.async_call(
                    FORECAST_SOLAR,
                    FORECAST_ACTION,
                    {"config_entry": entry_id, "resolution": "hourly"},
                    blocking=True,
                    return_response=True,
                )
            return {
                **_periods(response, tomorrow - timedelta(days=1)),
                **_periods(response, tomorrow),
            }
        except (
            HomeAssistantError,
            TimeoutError,
            OSError,
            TypeError,
            ValueError,
            OverflowError,
            AttributeError,
        ):
            return {}
