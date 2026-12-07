"""Expose energy measurements and diagnostic progress."""

from __future__ import annotations

from datetime import datetime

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
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OpenHemsCoordinator
from .efficiency_monitor import (
    BATTERY,
    BATTERY_DISABLED,
    HEATING,
    INVERTER,
    battery_source,
)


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
    SensorEntityDescription(
        key="washing_machine_window_progress",
        name="Washing machine PV window progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="ew_override_window_progress",
        name="EW PV surplus window progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="ew_release_progress",
        name="EW override release progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)
_INVERTER_SENSORS = (
    SensorEntityDescription(
        key="inverter_efficiency",
        translation_key="inverter_efficiency",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)
_BATTERY_SENSORS = (
    SensorEntityDescription(
        key="battery_round_trip",
        translation_key="battery_round_trip",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="battery_cycle_charged",
        translation_key="battery_cycle_charged",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
    ),
    SensorEntityDescription(
        key="battery_cycle_discharged",
        translation_key="battery_cycle_discharged",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
    ),
    SensorEntityDescription(
        key="battery_cycle_lower_soc",
        translation_key="battery_cycle_lower_soc",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
    ),
    SensorEntityDescription(
        key="battery_cycle_upper_soc",
        translation_key="battery_cycle_upper_soc",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
    ),
    SensorEntityDescription(
        key="battery_cycle_completed_at",
        translation_key="battery_cycle_completed_at",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(
        key="battery_cycle_status",
        translation_key="battery_cycle_status",
        device_class=SensorDeviceClass.ENUM,
        options=[
            "waiting_for_data",
            "waiting_for_charge",
            "charging",
            "waiting_for_discharge",
            "discharging",
            "invalid_cycle",
        ],
    ),
)
_ROOM_RESPONSE = SensorEntityDescription(
    key="heating_room_response",
    translation_key="heating_room_response",
    native_unit_of_measurement="K/kWh",
    state_class=SensorStateClass.MEASUREMENT,
)
_HEATING_COP = SensorEntityDescription(
    key="heating_cop",
    translation_key="heating_cop",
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

_PROGRESS_KEYS = {
    "washing_machine_window_progress",
    "ew_override_window_progress",
    "ew_release_progress",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    efficiency = []
    if entry.options.get(INVERTER, {}).get("ac_power"):
        efficiency.extend(_INVERTER_SENSORS)
    if battery_source(entry.options.get(BATTERY, {})) != BATTERY_DISABLED:
        efficiency.extend(_BATTERY_SENSORS)
    heating = entry.options.get(HEATING, {})
    if heating.get("room_temperature"):
        efficiency.append(_ROOM_RESPONSE)
    if heating.get("thermal_kwh"):
        efficiency.append(_HEATING_COP)

    descriptions = list(SENSORS)
    load = coordinator.load
    if load.phases:
        descriptions.extend(_GRID_SENSORS)
    if load.ev_switch:
        descriptions.append(_WALLBOX_LIMIT)
    if (
        load.tariff_source.entity
        or load.tariff_source.url
        or load.tariff_mode == "weekly"
    ):
        descriptions.extend(_TARIFF_SENSORS)
    entities = [
        OpenHemsSensor(coordinator, entry.entry_id, item) for item in descriptions
    ]
    entities.extend(
        OpenHemsSensor(coordinator, entry.entry_id, item, efficiency=True)
        for item in efficiency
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
        *,
        efficiency: bool = False,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = (
            DeviceInfo(
                identifiers={(DOMAIN, f"{entry_id}_efficiency")},
                name="Open HEMS Efficiency",
                via_device=(DOMAIN, entry_id),
            )
            if efficiency
            else DeviceInfo(identifiers={(DOMAIN, entry_id)}, name="Open HEMS")
        )

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self) -> dict | None:
        if self.entity_description.key == "forecast_tomorrow":
            return {"hourly_forecast": self.coordinator.forecast.hourly_tomorrow}
        return None

    @property
    def native_value(self) -> float | str | datetime | None:
        key = self.entity_description.key
        value = self.coordinator.data.get(key)
        if value is None or isinstance(value, (str, datetime)):
            return value
        if key in _PROGRESS_KEYS:
            return round(value * 100, 1)
        return round(value, 4 if key == "current_tariff" else 2)
