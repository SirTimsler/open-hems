"""Read Home Assistant entities and publish energy measurements."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from time import monotonic

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_EXPORT_LIMIT,
    CONF_NOTIFY_ENABLED,
    CONF_WASHER_MIN_WINDOW,
    CONF_WASHER_POWER,
    DEFAULT_EXPORT_LIMIT,
    DEFAULT_UPDATE_INTERVAL,
    DEFAULT_WASHER_MIN_WINDOW,
    DEFAULT_WASHER_POWER,
    DOMAIN,
    EVENT_ADVISORY,
)
from .energy import SustainedCondition, energy_balance
from .energy_costs import EnergyCosts
from .formula import FormulaError, compile_formula, evaluate_formula
from .load_controller import LoadController
from .readings import energy_readings
from .solar_forecast import SolarForecast
from .vse_tariffs import ZONE

_LOGGER = logging.getLogger(__name__)


class OpenHemsCoordinator(
    DataUpdateCoordinator[dict[str, float | str | datetime | bool | None]]
):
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
        self.load = LoadController(hass, entry)
        self.energy_costs = EnergyCosts(hass, entry, self.load)
        self.forecast = SolarForecast(
            hass, entry.data, self.load.workspace.get("forecasts", [])
        )
        self.formulas = self.load.workspace.get("formulas", [])
        self._formula_instructions = {
            formula["id"]: compile_formula(formula["tokens"])
            for formula in self.formulas
        }
        self.formula_errors: dict[str, FormulaError] = {}
        self._washer_window = SustainedCondition()
        self._washer_recommended = False
        self._notification_initialized = False
        self._notification_id = f"{DOMAIN}_washing_machine_{entry.entry_id}"

    async def _async_setup(self) -> None:
        await self.load.battery_cycle.async_setup()
        await self.energy_costs.async_setup()
        if self.load.vse:
            await self.load.vse.async_setup()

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

    async def _async_update_data(
        self,
    ) -> dict[str, float | str | datetime | bool | None]:
        config = self.entry.data
        forecast = await self.forecast.update(dt_util.utcnow())
        load_data = await self.load.async_update(dt_util.utcnow())
        now = dt_util.utcnow()
        sample_time = monotonic()
        pv, grid, battery, soc = energy_readings(self.hass, config, now)

        balance = energy_balance(
            pv=pv,
            grid=grid,
            battery=battery,
            has_battery=bool(
                config.get(CONF_BATTERY_POWER) or config.get(CONF_BATTERY_SOC)
            ),
            forecast=forecast["power"],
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

        self._update_advisory(recommended, surplus, forecast["power"])
        formula_values = {}
        self.formula_errors.clear()
        for formula_id, instructions in self._formula_instructions.items():
            try:
                formula_values[f"formula_{formula_id}"] = evaluate_formula(
                    instructions, self.hass.states
                )
            except FormulaError as error:
                self.formula_errors[formula_id] = error

        measured_house = balance["house_load"]
        self.energy_costs.update(
            now,
            measured_house
            if measured_house is not None and measured_house >= 0
            else None,
            ZONE if self.load.vse else dt_util.DEFAULT_TIME_ZONE,
            grid_power=grid,
        )
        return {
            **balance,
            **load_data,
            **formula_values,
            "pv_power": pv,
            "grid_power": grid,
            "battery_power": battery,
            "battery_soc": soc,
            "forecast_power_now": forecast["power"],
            "forecast_remaining_today": forecast["remaining"],
            "forecast_today": forecast["today"],
            "forecast_tomorrow": forecast["tomorrow"],
            "washing_machine_recommended": recommended,
            "washing_machine_window_progress": washer_progress,
        }
