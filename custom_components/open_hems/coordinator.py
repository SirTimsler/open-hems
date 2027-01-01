"""Read Home Assistant entities and publish energy measurements."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from time import monotonic

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .autonomy import (
    BaseLoad,
    ProfileRuntime,
    autonomy,
    estimate_details,
    profile_autonomy,
    solar_intervals,
    usable_energy_wh,
)
from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SIGN,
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
from .formula_measurements import FormulaMeasurements
from .inverter_curve import InverterCurve
from .island_runtime import IslandBudget, IslandDemand, island_budget
from .load_controller import LoadController
from .load_profile import LoadProfile
from .readings import house_measurement
from .runtime_efficiency import resolve_efficiency
from .runtime_metrics import runtime_metrics
from .solar_forecast import SolarForecast, rule_age
from .solar_yield import SolarYield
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
        self._control_started = False
        self.load = LoadController(hass, entry)
        self.baseload = BaseLoad(self.load.supply.cfg)
        self.island_demand = IslandDemand()
        self.profile = LoadProfile(
            hass, entry.entry_id, entry.data, self.load.workspace
        )
        self.runtime_efficiency: dict = {}
        self.runtime_details: dict = {}
        self.curve = InverterCurve(
            hass, entry.entry_id, self.load.workspace.get("energy_flow", {})
        )
        self.profile_runtime = ProfileRuntime()
        self.runtime_config = dict(self.load.supply.cfg)
        dispatch = self.load.workspace.get("battery_cycle", {})
        if dispatch.get("capacity_kwh"):
            self.runtime_config.setdefault("capacity_kwh", dispatch["capacity_kwh"])
        self.pv_method = "none"
        self.energy_costs = EnergyCosts(hass, entry, self.load)
        self.forecast = SolarForecast(
            hass,
            entry.data,
            self.load.workspace.get("forecasts", []),
            rule_age(self.load.workspace),
        )
        self.solar_yield = SolarYield(hass)
        self.formulas = self.load.workspace.get("formulas", [])
        self.measurements = FormulaMeasurements(
            hass,
            entry.entry_id,
            self.formulas,
            positive_discharge=entry.data.get(CONF_BATTERY_SIGN, True),
        )
        self._formula_instructions = {
            formula["id"]: compile_formula(formula["tokens"])
            for formula in self.formulas
        }
        self.formula_sources: dict[str, datetime] = {}
        self.formula_errors: dict[str, FormulaError] = {}
        self.has_legacy_washer_advisory = any(
            key in entry.data
            for key in (CONF_WASHER_POWER, CONF_WASHER_MIN_WINDOW, CONF_NOTIFY_ENABLED)
        )
        self._washer_window = (
            SustainedCondition() if self.has_legacy_washer_advisory else None
        )
        self._washer_recommended = False
        self._notification_initialized = False
        self._notification_id = f"{DOMAIN}_washing_machine_{entry.entry_id}"

    async def _async_setup(self) -> None:
        self.load.log.start()
        await self.load.battery_cycle.async_setup()
        await self.energy_costs.async_setup()
        await self.measurements.async_setup()
        await self.profile.async_setup()
        await self.curve.async_setup()
        if self.load.vse:
            await self.load.vse.async_setup()

    async def async_close(self) -> None:
        try:
            await self._close_components()
        finally:
            await self.load.log.close()

    async def _close_components(self) -> None:
        await self.forecast.async_close()
        if self._control_started:
            await self.load.async_close()
        elif self.load.vse:
            await self.load.vse.async_close()
        await self.energy_costs.async_close()
        await self.measurements.async_close()
        await self.profile.async_close()
        await self.curve.async_close()
        self.dismiss_notification()

    def dismiss_notification(self) -> None:
        if self.has_legacy_washer_advisory:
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
        self._control_started = True
        now = dt_util.utcnow()
        forecast = self.forecast.update(now, self.entry)
        if self.forecast.sources:
            self.load.log.forecast(
                now, self.forecast.issues, self.forecast.ages, self.forecast.max_age
            )
        dispatch = self.load.pv_dispatch
        dispatch.forecast = forecast
        dispatch.forecast_at = now
        dispatch.hourly = self.forecast.hourly
        dispatch.updated = self.forecast.hourly_updated_at
        load_data = await self.load.async_update(now)
        now = dt_util.utcnow()
        supply = self.load.supply
        pv, grid, battery, soc = supply.readings(now)
        self.load.log.system(now, self.load, load_data, pv, grid, battery, soc)

        balance = energy_balance(
            house=house_measurement(self.hass, self.load.workspace, now),
            pv=pv,
            grid=grid,
            battery=battery,
            has_battery=bool(
                config.get(CONF_BATTERY_POWER) or config.get(CONF_BATTERY_SOC)
            ),
            forecast=forecast["power"],
            export_limit=float(config.get(CONF_EXPORT_LIMIT, DEFAULT_EXPORT_LIMIT)),
        )

        island_sample = supply.house_sample(now)
        if supply.paused:
            balance["house_load"] = island_sample[1] if island_sample else None
        washer_progress: float | None = None
        recommended: bool | None = None
        if self._washer_window is not None:
            surplus = balance["measured_pv_surplus"]
            washer_progress = self._washer_window.progress(
                surplus is not None
                and surplus >= config.get(CONF_WASHER_POWER, DEFAULT_WASHER_POWER),
                monotonic(),
                config.get(CONF_WASHER_MIN_WINDOW, DEFAULT_WASHER_MIN_WINDOW) * 60,
                DEFAULT_UPDATE_INTERVAL * 3,
            )
            recommended = washer_progress >= 1.0
            self._update_advisory(recommended, surplus, forecast["power"])
        self.measurements.update(now)
        formula_values = {}
        self.formula_sources.clear()
        self.formula_errors.clear()
        for formula_id, instructions in self._formula_instructions.items():
            try:
                reports: list[datetime] = []
                measurements = None
                if window := self.measurements.windows.get(formula_id):
                    if window.last is None:
                        continue
                    reports.append(datetime.fromtimestamp(window.last.reported, UTC))
                    measurements = window.last.values
                formula_values[f"formula_{formula_id}"] = evaluate_formula(
                    instructions,
                    self.hass.states,
                    reports=reports,
                    measurements=measurements,
                )
                if reports:
                    self.formula_sources[f"formula_{formula_id}"] = min(reports)
            except FormulaError as error:
                self.formula_errors[formula_id] = error

        efficiency = resolve_efficiency(
            self.hass,
            now,
            self.runtime_config,
            self.load.workspace.get("energy_flow", {}),
            island=supply.island,
            values=formula_values,
            reports=self.formula_sources,
            windows=set(self.measurements.windows),
        )
        measured_house = balance["house_load"]
        if supply.paused and not supply.island:
            self.energy_costs.pause()
            self.energy_costs.comparison.interrupt("island")
        else:
            expected = forecast["power"]
            updated = self.forecast.hourly_updated_at
            if (
                expected is None
                and updated
                and timedelta() <= now - updated <= self.forecast.max_age
            ):
                expected = self.forecast.hourly.get(
                    now.replace(minute=0, second=0, microsecond=0)
                )
            tomorrow = forecast["tomorrow"]
            if self.runtime_config.get("forecast_pv_side", "ac") == "dc":
                if expected is not None:
                    expected *= efficiency.inverter.factor
                if tomorrow is not None:
                    tomorrow *= efficiency.inverter.factor
            self.energy_costs.update(
                now,
                measured_house
                if measured_house is not None and measured_house >= 0
                else None,
                ZONE if self.load.vse else dt_util.DEFAULT_TIME_ZONE,
                grid_power=grid,
                pv_power=pv,
                forecast_w=expected,
                forecast_tomorrow=tomorrow,
                forecast_day=dt_util.as_local(now).date() + timedelta(days=1),
                soc=soc,
                battery_efficiency=efficiency.battery.factor,
                inverter_efficiency=efficiency.inverter.factor,
                island=supply.island,
                house_reported=island_sample[0] if island_sample else None,
            )
        profile_w = self.profile.update(
            now, measured_house, grid=supply.state in ("disabled", "grid")
        )
        demand = self.island_demand
        if supply.island != (demand.started is not None):
            self.baseload = BaseLoad(supply.cfg)
            self.island_demand = demand = IslandDemand()
        if supply.island:
            demand.update(now, supply, self.load.workspace.get("energy_flow", {}))
        base = self.baseload.sample(now, measured_house)
        # Keep the filter history over short gaps without publishing a held
        # sample as a fresh rule input when the power balance is unavailable.
        if measured_house is None or measured_house < 0:
            base = None
        dispatch.base = base
        dispatch.base_updated = now if base is not None else None
        runtime = runtime_now = runtime_island = None
        budget = IslandBudget()
        self.profile_runtime = ProfileRuntime()
        self.runtime_efficiency = efficiency.summary()
        self.curve.update(now, supply.state, efficiency.sample)
        cfg = self.runtime_config
        self.runtime_details = {
            "at": now.isoformat(),
            "capacity_kwh": cfg.get("capacity_kwh"),
            "soc": soc,
            "charge_w": cfg.get("charge_w", 0),
            "energy_kwh": usable_energy_wh(soc, cfg) / 1000
            if soc is not None and cfg.get("capacity_kwh")
            else None,
        }
        self.pv_method = "none"
        if (
            (
                (supply.island and demand.average is not None)
                or (supply.state in ("disabled", "grid") and base is not None)
            )
            and self.runtime_config.get("capacity_kwh")
            and soc is not None
        ):
            inverter = efficiency.inverter.factor
            intervals, self.pv_method = solar_intervals(
                self.hass,
                now,
                pv,
                forecast,
                self.forecast.hourly,
                self.forecast.hourly_updated_at,
                self.forecast.max_age,
                live_divisor=inverter
                if self.runtime_config.get("live_pv_side", "dc") == "ac"
                else 1,
                forecast_divisor=inverter
                if self.runtime_config.get("forecast_pv_side", "ac") == "ac"
                else 1,
            )

            def constant(key: str, watts: float | None) -> float | None:
                def simulate(solar: list[tuple[float, float]]) -> float | None:
                    return autonomy(
                        watts,
                        soc,
                        cfg,
                        solar,
                        inverter=inverter,
                        battery=efficiency.battery.factor,
                    )

                hours = simulate(intervals)
                self.runtime_details[key] = estimate_details(
                    now, hours, simulate([]), intervals
                )
                return hours

            runtime = constant("base", base)
            runtime_now = constant("now", measured_house)
            if supply.island:
                budget = island_budget(
                    now,
                    demand,
                    soc,
                    self.runtime_config,
                    efficiency,
                    self.forecast.hourly,
                    self.forecast.hourly_updated_at,
                    self.forecast.max_age,
                )
                runtime_island = constant("island", demand.average)
                # The display can use AC fallback even without a configured
                # house meter. Keep the existing runtime_now sensor unchanged.
                constant("current", demand.current)
            elif self.profile.status == "recording" and base is not None:

                def simulate_profile(
                    solar: list[tuple[float, float]],
                ) -> ProfileRuntime:
                    return profile_autonomy(
                        now,
                        self.profile.zone,
                        self.profile.week,
                        base,
                        soc,
                        cfg,
                        solar,
                        inverter=inverter,
                        battery=efficiency.battery.factor,
                    )

                self.profile_runtime = simulate_profile(intervals)
                dry = simulate_profile([])
                self.runtime_details["profile"] = {
                    **estimate_details(
                        now, self.profile_runtime.hours, dry.hours, intervals
                    ),
                    "without_pv_status": dry.status,
                    "without_pv_baseload": dry.used_baseload,
                }
        data = {
            **balance,
            **runtime_metrics(self, now, efficiency),
            "base_load": base,
            "load_profile": profile_w,
            "supply_mode": supply.state,
            "runtime_island": runtime_island,
            "island_budget": budget.watts,
            "island_margin": budget.margin,
            "island_budget_until": budget.until,
            "island_budget_status": budget.status,
            "runtime_profile": self.profile_runtime.hours,
            "runtime_base": runtime,
            "runtime_now": runtime_now,
            **load_data,
            **formula_values,
            **self.energy_costs.lifetime_values(),
            "pv_power": pv,
            "grid_power": grid,
            "battery_power": battery,
            "battery_soc": soc,
            "forecast_power_now": forecast["power"],
            "forecast_remaining_today": forecast["remaining"],
            "forecast_today": forecast["today"],
            "forecast_tomorrow": forecast["tomorrow"],
            "pv_yield_today": await self.solar_yield.update(now),
            "washing_machine_recommended": recommended,
            "washing_machine_window_progress": washer_progress,
        }
        self.load.log.runtime(now, self, data, efficiency.sample_status)
        return data
