"""Read Home Assistant entities and publish energy and EW diagnostics."""

from __future__ import annotations

import logging
from datetime import timedelta
from time import monotonic

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SIGN,
    CONF_BATTERY_SOC,
    CONF_EW_LOAD_POWER,
    CONF_EW_LOCK,
    CONF_EW_MIN_SOC,
    CONF_EW_MIN_WINDOW,
    CONF_EXPORT_LIMIT,
    CONF_FORECAST_POWER,
    CONF_FORECAST_REMAINING,
    CONF_GRID_POWER,
    CONF_GRID_SIGN,
    CONF_NOTIFY_ENABLED,
    CONF_PV_POWER,
    CONF_WASHER_MIN_WINDOW,
    CONF_WASHER_POWER,
    DEFAULT_EW_LOAD_POWER,
    DEFAULT_EW_MIN_SOC,
    DEFAULT_EW_MIN_WINDOW,
    DEFAULT_EXPORT_LIMIT,
    DEFAULT_UPDATE_INTERVAL,
    DEFAULT_WASHER_MIN_WINDOW,
    DEFAULT_WASHER_POWER,
    DOMAIN,
    EVENT_ADVISORY,
    MAX_FORECAST_AGE,
)
from .efficiency_monitor import EfficiencyMonitor, EfficiencyValue
from .energy import SustainedCondition, energy_balance
from .load_controller import LoadController
from .readings import ENERGY_TO_KWH, PERCENT, POWER_TO_WATTS, number, reading
from .workspace import WORKSPACE, profile_options

_LOGGER = logging.getLogger(__name__)


class OpenHemsCoordinator(DataUpdateCoordinator[dict[str, EfficiencyValue | bool]]):
    """Combine normalized measurements and issue washing-machine advisories."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=DEFAULT_UPDATE_INTERVAL),
        )
        self.entry = entry
        self.efficiency = EfficiencyMonitor(hass, entry)
        self.load = LoadController(hass, entry)
        self.profiles = [
            (
                profile,
                EfficiencyMonitor(
                    hass,
                    entry,
                    options=profile_options(profile),
                    profile_id=profile["id"],
                    profile_soc=profile.get("soc"),
                ),
            )
            for profile in entry.options.get(WORKSPACE, {}).get("profiles", [])
        ]
        self.profile_results: dict[str, dict[str, EfficiencyValue]] = {}
        self._washer_window = SustainedCondition()
        self._ew_window = SustainedCondition()
        self._washer_recommended = False
        self._notification_initialized = False
        self._notification_id = f"{DOMAIN}_washing_machine_{entry.entry_id}"

    async def _async_setup(self) -> None:
        await self.efficiency.async_load()
        await self.load.battery_cycle.async_setup()
        for _, monitor in self.profiles:
            await monitor.async_load()

    def dismiss_notification(self) -> None:
        persistent_notification.async_dismiss(self.hass, self._notification_id)

    def _update_advisory(
        self,
        recommended: bool,
        surplus: float | None,
        forecast: float | None,
    ) -> None:
        if not self._notification_initialized:
            self.dismiss_notification()
            self._notification_initialized = True
        if recommended == self._washer_recommended:
            return

        if recommended and self.entry.data.get(CONF_NOTIFY_ENABLED, True):
            persistent_notification.async_create(
                self.hass,
                "Guter Zeitpunkt für die Waschmaschine. "
                f"Der gemessene PV-Überschuss beträgt ca. {surplus:.0f} W.",
                title="Open HEMS – PV-Fenster",
                notification_id=self._notification_id,
            )
        elif not recommended:
            self.dismiss_notification()

        self._washer_recommended = recommended
        self.hass.bus.async_fire(
            EVENT_ADVISORY,
            {
                "entry_id": self.entry.entry_id,
                "load": "washing_machine",
                "recommended": recommended,
                "available_power_w": None if surplus is None else round(surplus, 1),
                "forecast_power_w": forecast,
                "reason": "pv_window_open" if recommended else "pv_window_closed",
            },
        )

    async def _async_update_data(self) -> dict[str, EfficiencyValue | bool]:
        config = self.entry.data
        now = dt_util.utcnow()
        sample_time = monotonic()

        pv = number(
            reading(self.hass, config.get(CONF_PV_POWER), now),
            POWER_TO_WATTS,
            minimum=0,
        )
        grid = number(
            reading(self.hass, config.get(CONF_GRID_POWER), now), POWER_TO_WATTS
        )
        battery = number(
            reading(self.hass, config.get(CONF_BATTERY_POWER), now), POWER_TO_WATTS
        )
        soc = number(
            reading(self.hass, config.get(CONF_BATTERY_SOC), now),
            PERCENT,
            minimum=0,
            maximum=100,
        )
        forecast = number(
            reading(self.hass, config.get(CONF_FORECAST_POWER), now, MAX_FORECAST_AGE),
            POWER_TO_WATTS,
            minimum=0,
        )
        forecast_remaining = number(
            reading(
                self.hass, config.get(CONF_FORECAST_REMAINING), now, MAX_FORECAST_AGE
            ),
            ENERGY_TO_KWH,
            minimum=0,
        )

        if grid is not None and not config.get(CONF_GRID_SIGN, True):
            grid = -grid
        if battery is not None and not config.get(CONF_BATTERY_SIGN, True):
            battery = -battery
        balance = energy_balance(
            pv=pv,
            grid=grid,
            battery=battery,
            has_battery=bool(
                config.get(CONF_BATTERY_POWER) or config.get(CONF_BATTERY_SOC)
            ),
            forecast=forecast,
            export_limit=float(config.get(CONF_EXPORT_LIMIT, DEFAULT_EXPORT_LIMIT)),
        )

        surplus = balance["measured_pv_surplus"]
        max_gap = DEFAULT_UPDATE_INTERVAL * 3
        washer_progress = self._washer_window.progress(
            surplus is not None
            and surplus >= config.get(CONF_WASHER_POWER, DEFAULT_WASHER_POWER),
            sample_time,
            config.get(CONF_WASHER_MIN_WINDOW, DEFAULT_WASHER_MIN_WINDOW) * 60,
            max_gap,
        )
        recommended = washer_progress >= 1.0

        lock = reading(self.hass, config.get(CONF_EW_LOCK), now)
        ew_lock = {"on": True, "off": False}.get(lock.state) if lock else None
        soc_ok = not config.get(CONF_BATTERY_SOC) or (
            soc is not None and soc >= config.get(CONF_EW_MIN_SOC, DEFAULT_EW_MIN_SOC)
        )
        ew_progress = self._ew_window.progress(
            ew_lock is True
            and soc_ok
            and surplus is not None
            and surplus >= config.get(CONF_EW_LOAD_POWER, DEFAULT_EW_LOAD_POWER),
            sample_time,
            config.get(CONF_EW_MIN_WINDOW, DEFAULT_EW_MIN_WINDOW),
            max_gap,
        )
        self._update_advisory(recommended, surplus, forecast)
        for profile, monitor in self.profiles:
            profile_soc = number(
                reading(self.hass, profile.get("soc"), now),
                PERCENT,
                minimum=0,
                maximum=100,
            )
            self.profile_results[profile["id"]] = await monitor.async_update(
                now, sample_time, profile_soc
            )

        return {
            **balance,
            **await self.load.async_update(now, ew_lock),
            **await self.efficiency.async_update(now, sample_time, soc),
            "pv_power": pv,
            "grid_power": grid,
            "battery_power": battery,
            "battery_soc": soc,
            "forecast_power_now": forecast,
            "forecast_remaining_today": forecast_remaining,
            "washing_machine_recommended": recommended,
            "washing_machine_window_progress": washer_progress,
            "ew_lock_active": ew_lock,
            "ew_override_window_progress": ew_progress if ew_lock is not None else None,
            # Retain registered entities for installations upgrading from v0.2.
            "ew_override_allowed": False,
            "ew_override_active": None,
            "ew_release_progress": None,
        }
