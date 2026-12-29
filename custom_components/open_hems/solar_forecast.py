"""Read and combine solar forecasts from configured Home Assistant sources."""

from __future__ import annotations

from asyncio import Task, gather, timeout
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import CONF_FORECAST_POWER, CONF_FORECAST_REMAINING, MAX_FORECAST_AGE
from .readings import ENERGY_TO_KWH, POWER_TO_WATTS, number, oldest_report

FORECAST_SOLAR = "forecast_solar"
SWISS_SOLAR = "swiss_solar_forecast"
FORECAST_ACTION = "get_forecast"
FORECAST_METRICS = {
    "power": POWER_TO_WATTS,
    "today": ENERGY_TO_KWH,
    "remaining": ENERGY_TO_KWH,
    "tomorrow": ENERGY_TO_KWH,
}
# Only plant totals. A Swiss plant also creates sensors per roof plane.
FORECAST_PROVIDERS = {
    FORECAST_SOLAR: {
        "power": "power_production_now",
        "today": "energy_production_today",
        "remaining": "energy_production_today_remaining",
        "tomorrow": "energy_production_tomorrow",
    },
    SWISS_SOLAR: {
        "power": "power_now",
        "today": "energy_today",
        "remaining": "energy_remaining_today",
        "tomorrow": "energy_tomorrow",
    },
}
DISPLAY_LIMIT = timedelta(hours=12)
_DAYS = ("today", "tomorrow")
_REFERENCE_AGE = timedelta(minutes=5)
_HOUR = timedelta(hours=1)
Hours = dict[datetime, float]


def rule_age(workspace: Mapping) -> timedelta:
    """Return the configured control limit, independent of display freshness."""
    hours = workspace.get("forecast_rule_hours")
    return timedelta(hours=hours) if hours is not None else MAX_FORECAST_AGE


def swiss_run_entity(hass: HomeAssistant, entry_id: str) -> str | None:
    """The optional model timestamp sensor is disabled by default."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("sensor", SWISS_SOLAR, f"{entry_id}_run")
    registered = registry.async_get(entity_id) if entity_id else None
    return entity_id if registered and not registered.disabled else None


def run_for_sensor(hass: HomeAssistant, entity_id: str) -> str | None:
    """Find the run for a Swiss sensor used directly in a rule or manual source."""
    registered = er.async_get(hass).async_get(entity_id)
    if registered and registered.platform == SWISS_SOLAR and registered.config_entry_id:
        run = swiss_run_entity(hass, registered.config_entry_id)
        if run != entity_id:
            return run
    return None


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.astimezone(UTC) if stamp.tzinfo else None
    except (ValueError, OverflowError):
        return None


def forecast_run(
    hass: HomeAssistant, run: str, now: datetime, max_age: timedelta = MAX_FORECAST_AGE
) -> datetime | None:
    """Swiss Solar Forecast may republish a cached model during a service outage."""
    state = hass.states.get(run)
    reported = oldest_report(state, now) if state else None
    stamp = _timestamp(state.state) if state else None
    if not reported or not stamp or stamp > now:
        return None
    oldest = min(stamp, reported)
    return oldest if now - oldest <= max_age else None


@callback
def forecast_entries(hass: HomeAssistant) -> list[dict]:
    """Expose the provider and title without location or other entry data."""
    entries = []
    for domain in FORECAST_PROVIDERS:
        for entry in hass.config_entries.async_entries(domain):
            item = {"id": entry.entry_id, "title": entry.title, "domain": domain}
            if domain == SWISS_SOLAR:
                item["run_entity"] = swiss_run_entity(hass, entry.entry_id)
            entries.append(item)
    return sorted(entries, key=lambda item: (item["domain"], item["title"].casefold()))


def _total(rows: list[float | None]) -> float | None:
    """A missing roof plane invalidates the sum, while zero is a valid yield."""
    if not rows or None in rows:
        return None
    return sum(value for value in rows if value is not None)


def _valid_watts(value: object) -> bool:
    return type(value) in (int, float) and 0 <= value < float("inf")


def _mapped_hours(periods: object, day: date) -> Hours:
    """One hour of energy in Wh corresponds to its mean power in W."""
    if not isinstance(periods, Mapping):
        return {}
    return {
        start: wh
        for timestamp, wh in periods.items()
        if (start := _timestamp(timestamp)) is not None
        and dt_util.as_local(start).date() == day
        and _valid_watts(wh)
    }


def _swiss_periods(state: State, day: date, today: State | None) -> Hours:
    """Read a local day's mean power in W, keeping repeated DST hours distinct."""
    rows = state.attributes.get("forecast")
    if rows is None:
        # Before v1.1.0, only today's sensor carried the multi-day curve.
        return _mapped_hours(today.attributes.get("hourly"), day) if today else {}
    if not isinstance(rows, (list, tuple)):
        return {}
    hours: Hours = {}
    for row in rows:
        if not isinstance(row, Mapping):
            return {}
        start = _timestamp(row.get("start"))
        end = _timestamp(row.get("end"))
        if (
            start is None
            or end is None
            or end - start != _HOUR
            or dt_util.as_local(start).date() != day
            or start in hours
            or not _valid_watts(row.get("value"))
        ):
            return {}
        hours[start] = row["value"]
    return hours


class SolarForecast:
    """Expose current totals, plus today's and tomorrow's hourly profiles."""

    def __init__(
        self,
        hass: HomeAssistant,
        core: dict,
        profiles: list[dict],
        max_age: timedelta = MAX_FORECAST_AGE,
    ) -> None:
        self.max_age = max_age
        self.display: dict = {}
        self.issues: list[dict] = []
        self.ages: dict[str, float] = {}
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
        self.hourly: Hours = {}
        self._hourly_day: date | None = None
        self._refresh_at: datetime | None = None
        self.hourly_updated_at: datetime | None = None
        self._task: Task | None = None
        self._closed = False
        self._solar_series: list[Hours] = []
        self._solar_at: datetime | None = None
        self._swiss_series: list[Hours] = []
        self._swiss_at: datetime | None = None

    def _domain(self, entry_id: str) -> str:
        # The config entry id remains the only persisted reference, also on import.
        entry = self.hass.config_entries.async_get_entry(entry_id)
        return entry.domain if entry else FORECAST_SOLAR

    def entities(self, source: dict) -> dict[str, str | None]:
        if (entry_id := source.get("entry")) is None:
            return {
                field: source[field] for field in FORECAST_METRICS if field in source
            }
        registry = er.async_get(self.hass)
        domain = self._domain(entry_id)
        if domain not in FORECAST_PROVIDERS:
            return dict.fromkeys(FORECAST_METRICS)
        return {
            field: registry.async_get_entity_id("sensor", domain, f"{entry_id}_{key}")
            for field, key in FORECAST_PROVIDERS[domain].items()
        }

    def _read_metric(
        self, entity: str | None, run: str | None, now: datetime, field: str
    ) -> tuple[State | None, datetime | None, str | None]:
        """Keep known timestamps on expiry, but never restore unavailable sensors."""
        state = self.hass.states.get(entity) if entity else None
        if state is None or state.state in ("unknown", "unavailable"):
            return None, None, "sensor_unavailable"
        if number(state, FORECAST_METRICS[field], minimum=0) is None:
            return None, None, "invalid_value_or_unit"
        oldest = oldest_report(state, now)
        if not oldest:
            return None, None, "invalid_source_time"
        reason = "sensor_too_old"
        if run:
            stamp = forecast_run(self.hass, run, now, timedelta.max)
            if not stamp:
                return None, None, "invalid_run"
            if stamp <= oldest:
                oldest, reason = stamp, "run_too_old"
        # A pre-midnight daily sensor still describes yesterday's calendar dates.
        if (
            field in (*_DAYS, "remaining")
            and dt_util.as_local(state.last_reported).date()
            != dt_util.as_local(now).date()
        ):
            return None, oldest, "previous_day"
        if now - oldest >= DISPLAY_LIMIT:
            return None, oldest, reason
        return state, oldest, reason if now - oldest > self.max_age else None

    def update(self, now: datetime, entry: ConfigEntry) -> dict[str, float | None]:
        values: dict[str, list[float | None]] = {
            field: [] for field in FORECAST_METRICS
        }
        today = dt_util.as_local(now).date()
        tomorrow = today + timedelta(days=1)
        solar_ids: list[str] = []
        self._swiss_series = []
        timestamps: list[datetime] = []
        self.issues = []
        self.ages = {}
        daily: dict[str, list[float | None]] = {day: [] for day in _DAYS}
        for index, source in enumerate(self.sources, 1):
            entry_id = source.get("entry")
            domain = self._domain(entry_id) if entry_id else None
            run = (
                swiss_run_entity(self.hass, entry_id) if domain == SWISS_SOLAR else None
            )
            states: dict[str, State] = {}
            entities = self.entities(source)
            for field, factors in FORECAST_METRICS.items():
                if not entry_id and field not in source:
                    continue
                entity = entities.get(field)
                model = (
                    run_for_sensor(self.hass, entity) if not domain and entity else run
                )
                state, stamp, reason = self._read_metric(entity, model, now, field)
                value = number(state, factors, minimum=0)
                if stamp:
                    self.ages[field] = max(
                        self.ages.get(field, 0), (now - stamp).total_seconds()
                    )
                if field in daily:
                    daily[field].append(value)
                if reason:
                    self.issues.append(
                        {
                            "source": index,
                            "field": field,
                            "reason": reason,
                            "display_eligible": value is not None and field in daily,
                        }
                    )
                values[field].append(None if reason else value)
                if state and not reason:
                    states[field] = state
                    if domain == SWISS_SOLAR and field in daily and stamp:
                        timestamps.append(stamp)
            if domain == FORECAST_SOLAR:
                solar_ids.append(entry_id)
            elif domain == SWISS_SOLAR:
                hours: Hours = {}
                for key, day in (("today", today), ("tomorrow", tomorrow)):
                    if state := states.get(key):
                        hours.update(_swiss_periods(state, day, states.get("today")))
                self._swiss_series.append(hours)
        self._swiss_at = min(timestamps, default=None)
        totals = {field: _total(rows) for field, rows in values.items()}
        self.display = {}
        for day, rows in daily.items():
            total = _total(rows)
            self.display[day] = total
            if total is not None and (
                self.ages[day] > MAX_FORECAST_AGE.total_seconds() or totals[day] is None
            ):
                self.display[day + "_warning"] = {
                    "age_seconds": int(self.ages[day]),
                    "excluded": totals[day] is None,
                }
        automatic = len(solar_ids) + len(self._swiss_series) == len(self.sources)
        eligible = automatic and totals["tomorrow"] is not None
        if self._hourly_day != tomorrow or not eligible:
            self._hourly_day = tomorrow if eligible else None
            self.hourly_tomorrow = []
            self.hourly = {}
            self._solar_series = []
            self._solar_at = self.hourly_updated_at = self._refresh_at = None
            if self._task and not self._task.done():
                self._task.cancel()
        if not eligible or self._closed:
            return totals
        if self._swiss_series:
            self._combine_hours(tomorrow)
        if (
            solar_ids
            and (self._task is None or self._task.done())
            and (self._refresh_at is None or now >= self._refresh_at)
            and self.hass.services.has_service(FORECAST_SOLAR, FORECAST_ACTION)
        ):
            self._refresh_at = now + _REFERENCE_AGE
            self._task = entry.async_create_background_task(
                self.hass,
                self._update_hours(tomorrow, solar_ids),
                "Open HEMS hourly solar forecast",
            )
        return totals

    async def async_close(self) -> None:
        self._closed = True
        if self._task:
            self._task.cancel()
            await gather(self._task, return_exceptions=True)

    async def _update_hours(self, tomorrow: date, solar_ids: list[str]) -> None:
        series = await gather(*(self._get_hours(key, tomorrow) for key in solar_ids))
        if self._closed or self._hourly_day != tomorrow or not all(series):
            return
        self._solar_series = series
        self._solar_at = dt_util.utcnow()
        self._combine_hours(tomorrow)

    def _combine_hours(self, tomorrow: date) -> None:
        """Use a curve only for days covered by every configured provider."""
        series = self._solar_series + self._swiss_series
        days = {tomorrow - timedelta(days=1), tomorrow}
        if len(series) != len(self.sources):
            days.clear()
        for hours in series:
            days.intersection_update(dt_util.as_local(start).date() for start in hours)
        self.hourly = {
            start: sum(hours.get(start, 0) for hours in series)
            for start in sorted(set().union(*series))
            if dt_util.as_local(start).date() in days
        }
        self.hourly_tomorrow = [
            {
                "start": dt_util.as_local(start).isoformat(),
                "power_w": round(watts, 2),
            }
            for start, watts in self.hourly.items()
            if dt_util.as_local(start).date() == tomorrow
        ]
        self.hourly_updated_at = (
            min((ts for ts in (self._solar_at, self._swiss_at) if ts), default=None)
            if self.hourly
            else None
        )

    async def _get_hours(self, entry_id: str, tomorrow: date) -> Hours:
        try:
            async with timeout(3):
                response = await self.hass.services.async_call(
                    FORECAST_SOLAR,
                    FORECAST_ACTION,
                    {"config_entry": entry_id, "resolution": "hourly"},
                    blocking=True,
                    return_response=True,
                )
            periods = (response or {}).get("wh_period")
            return {
                **_mapped_hours(periods, tomorrow - timedelta(days=1)),
                **_mapped_hours(periods, tomorrow),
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
