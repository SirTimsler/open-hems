"""Expose EW and recommendation states."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OpenHemsCoordinator

_SENSORS = {
    "at_export_limit": "At export limit",
    "washing_machine_recommended": "Washing machine recommended",
    "ew_lock_active": "EW lock active",
    "ew_override_allowed": "EW local-PV override allowed",
    "ew_override_active": "EW local-PV override active",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    sensors: dict[str, str | None] = dict(_SENSORS)
    if coordinator.load.phases:
        sensors["service_overload"] = None
    if (
        coordinator.load.tariff_source.entity
        or coordinator.load.tariff_source.url
        or coordinator.load.tariff_mode == "weekly"
    ):
        sensors["tariff_window_active"] = None
    async_add_entities(
        OpenHemsBinary(coordinator, entry.entry_id, key, name)
        for key, name in sensors.items()
    )


class OpenHemsBinary(CoordinatorEntity[OpenHemsCoordinator], BinarySensorEntity):
    """Expose unknown input states as unavailable."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OpenHemsCoordinator,
        entry_id: str,
        key: str,
        name: str | None,
    ) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_name = name
        if name is None:
            self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)}, name="Open HEMS"
        )

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.data.get(self._key)
        return None if value is None else bool(value)
