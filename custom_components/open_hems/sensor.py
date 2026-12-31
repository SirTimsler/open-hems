"""Expose energy measurements and diagnostic progress."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OpenHemsCoordinator
from .energy_costs import COVERAGE_KEYS, LIFETIME_COST_KEYS
from .formula import DEFAULT_FORMULA_DECIMALS
from .runtime_metrics import metric_units


def _power_sensor(key: str, name: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        name=name,
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    )


SENSORS = (
    _power_sensor("pv_power", "PV actual"),
    _power_sensor("grid_power", "Grid power"),
    _power_sensor("house_load", "House load"),
    SensorEntityDescription(
        key="base_load",
        translation_key="base_load",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="load_profile",
        translation_key="load_profile",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    _power_sensor("battery_power", "Battery power"),
    _power_sensor("measured_pv_surplus", "Measured PV surplus"),
    _power_sensor("available_power", "Available flexible power"),
    _power_sensor("estimated_curtailed_power", "Estimated curtailed PV power"),
    _power_sensor("forecast_power_now", "Forecast PV power now"),
    SensorEntityDescription(
        key="forecast_tomorrow",
        translation_key="forecast_tomorrow",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
    ),
    SensorEntityDescription(
        key="forecast_remaining_today",
        name="Remaining PV forecast today",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
    ),
    SensorEntityDescription(
        key="battery_soc",
        name="Battery SOC",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)
_WASHER_PROGRESS = SensorEntityDescription(
    key="washing_machine_window_progress",
    name="Washing machine PV window progress",
    native_unit_of_measurement=PERCENTAGE,
    state_class=SensorStateClass.MEASUREMENT,
)
_GRID_SENSORS = tuple(
    SensorEntityDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
    )
    for key in ("service_max_current", "service_margin")
)
_WALLBOX_LIMIT = SensorEntityDescription(
    key="wallbox_current_limit",
    translation_key="wallbox_current_limit",
    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    device_class=SensorDeviceClass.CURRENT,
)
_TARIFF_SENSORS = (
    SensorEntityDescription(
        key="current_tariff",
        translation_key="current_tariff",
        native_unit_of_measurement="CHF/kWh",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    *(
        SensorEntityDescription(
            key=key,
            translation_key=key,
            device_class=SensorDeviceClass.TIMESTAMP,
        )
        for key in ("tariff_window_start", "tariff_window_end")
    ),
)

_VSE_SENSORS = (
    SensorEntityDescription(
        key="current_feed_tariff",
        translation_key="current_feed_tariff",
        native_unit_of_measurement="CHF/kWh",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="tariff_next_change",
        translation_key="tariff_next_change",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(key="tariff_source_status", translation_key="tariff_source_status"),
)

_PROGRESS_KEYS = {
    "washing_machine_window_progress",
}
_LIFETIME_COST_SENSORS = tuple(
    SensorEntityDescription(
        key=f"lifetime_{key}",
        translation_key=f"lifetime_{key}",
        native_unit_of_measurement="CHF",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
    )
    for key in LIFETIME_COST_KEYS
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    descriptions = list(SENSORS)
    classes = {
        "W": SensorDeviceClass.POWER,
        "A": SensorDeviceClass.CURRENT,
        "kWh": SensorDeviceClass.ENERGY,
        "h": SensorDeviceClass.DURATION,
        None: SensorDeviceClass.TIMESTAMP,
    }
    descriptions.extend(
        SensorEntityDescription(
            key=key,
            translation_key=key,
            native_unit_of_measurement=unit,
            device_class=classes.get(unit),
            suggested_display_precision=2 if unit else None,
            state_class=SensorStateClass.MEASUREMENT
            if unit in ("A", "W", "%")
            else None,
        )
        for key, unit in metric_units(coordinator).items()
    )
    if coordinator.energy_costs.enabled:
        descriptions.extend(_LIFETIME_COST_SENSORS)
        descriptions.extend(
            SensorEntityDescription(
                key=f"lifetime_{key}",
                translation_key=f"lifetime_{key}",
                native_unit_of_measurement=PERCENTAGE,
                state_class=SensorStateClass.MEASUREMENT,
                suggested_display_precision=1,
            )
            for key in COVERAGE_KEYS
        )
    if coordinator.has_legacy_washer_advisory:
        descriptions.append(_WASHER_PROGRESS)
    load = coordinator.load
    if load.supply.enabled:
        descriptions.append(
            SensorEntityDescription(
                key="supply_mode",
                translation_key="supply_mode",
                device_class=SensorDeviceClass.ENUM,
                options=["grid", "island", "uncertain", "confirming", "returning"],
            )
        )
    if load.supply.active or coordinator.runtime_config.get("capacity_kwh"):
        runtimes = ["runtime_base", "runtime_now", "runtime_profile"]
        if load.supply.active:
            runtimes.append("runtime_island")
            descriptions.extend(
                SensorEntityDescription(
                    key=key,
                    translation_key=key,
                    native_unit_of_measurement=UnitOfPower.WATT,
                    device_class=SensorDeviceClass.POWER,
                    suggested_display_precision=0,
                )
                for key in ("island_budget", "island_margin")
            )
        descriptions.extend(
            SensorEntityDescription(
                key=k,
                translation_key=k,
                device_class=SensorDeviceClass.DURATION,
                native_unit_of_measurement=UnitOfTime.HOURS,
            )
            for k in runtimes
        )
    if load.phases:
        descriptions.extend(_GRID_SENSORS)
    if load.ev_switch:
        descriptions.append(_WALLBOX_LIMIT)
    if (
        load.tariff_source.entity
        or load.tariff_source.url
        or load.tariff_mode in ("weekly", "vse")
    ):
        descriptions.extend(_TARIFF_SENSORS)
    if load.vse:
        descriptions.extend(_VSE_SENSORS)
    entities = [
        OpenHemsSensor(coordinator, entry.entry_id, item) for item in descriptions
    ]
    entities.extend(
        OpenHemsSensor(
            coordinator,
            entry.entry_id,
            SensorEntityDescription(
                key=f"formula_{formula['id']}",
                name=formula["name"],
                native_unit_of_measurement=formula.get("unit"),
                suggested_display_precision=formula.get(
                    "decimals", DEFAULT_FORMULA_DECIMALS
                ),
            ),
        )
        for formula in coordinator.formulas
    )
    async_add_entities(entities)


class OpenHemsSensor(CoordinatorEntity[OpenHemsCoordinator], SensorEntity):
    """Report a single coordinator value."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OpenHemsCoordinator,
        entry_id: str,
        description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name="Open HEMS"
        )

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self) -> dict | None:
        key = self.entity_description.key
        if key in ("battery_efficiency", "inverter_efficiency"):
            return {
                "source": self.coordinator.runtime_efficiency[
                    key.removesuffix("_efficiency")
                ]["source"]
            }
        if key in (
            "runtime_dynamic",
            "runtime_until",
            "runtime_pv_energy",
            "runtime_current",
        ):
            details = self.coordinator.runtime_details
            model = details.get("model")
            if key == "runtime_current":
                model = "current" if model == "island" else "now"
            return {
                "model": model,
                "pv_source": self.coordinator.pv_method,
                "reserve_soc": self.coordinator.data.get("runtime_reserve_soc"),
            }
        if key in ("island_current", "island_average"):
            return {"estimated": self.coordinator.island_demand.estimated}
        if key in ("island_budget", "island_margin"):
            until = self.coordinator.data.get("island_budget_until")
            return {"budget_until": until.isoformat()} if until else None
        if key == "base_load":
            return {
                "provisional": self.coordinator.baseload.peak is not None
                or self.coordinator.data.get("house_load") is None
            }
        if key in ("runtime_base", "runtime_now", "runtime_profile", "runtime_island"):
            attributes = {
                "pv_source": self.coordinator.pv_method,
                "runtime_efficiency": self.coordinator.runtime_efficiency,
            }
            if key == "runtime_profile":
                result = self.coordinator.profile_runtime
                attributes.update(
                    learned_blocks=result.learned,
                    used_baseload=result.used_baseload,
                )
            return attributes
        if self.entity_description.key == "forecast_tomorrow":
            forecast = self.coordinator.forecast
            return {
                "hourly_forecast": forecast.hourly_tomorrow,
                "hourly_updated_at": forecast.hourly_updated_at.isoformat()
                if forecast.hourly_updated_at
                else None,
            }
        if reported := self.coordinator.formula_sources.get(key):
            attributes: dict[str, str | float | None] = {
                "open_hems_oldest_source": reported.isoformat()
            }
            window = self.coordinator.measurements.windows.get(
                key.removeprefix("formula_")
            )
            if window and window.last:
                attributes.update(
                    measurement_start=datetime.fromtimestamp(
                        window.last.start, UTC
                    ).isoformat(),
                    measurement_end=datetime.fromtimestamp(
                        window.last.end, UTC
                    ).isoformat(),
                )
                if window.last.soc_points is not None:
                    attributes["measurement_soc_points"] = window.last.soc_points
                    attributes["measurement_charge_kwh"] = sum(
                        window.last.charge_steps or []
                    )
                    attributes["measurement_discharge_kwh"] = sum(
                        window.last.discharge_steps or []
                    )
                if window.last.lower_soc is not None:
                    attributes["measurement_lower_soc"] = window.last.lower_soc
                    attributes["measurement_upper_soc"] = window.last.upper_soc
            return attributes
        return None

    @property
    def native_value(self) -> float | str | datetime | None:
        key = self.entity_description.key
        value = self.coordinator.data.get(key)
        if value is None or isinstance(value, (str, datetime)):
            return value
        if key in _PROGRESS_KEYS:
            return round(value * 100, 1)
        if key.startswith("formula_"):
            return value
        return round(value, 4 if key in ("current_tariff", "current_feed_tariff") else 2)
