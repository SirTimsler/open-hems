"""Open HEMS integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_loaded_integration

from .battery_cycle import cycle_store
from .const import DOMAIN, PLATFORMS
from .coordinator import OpenHemsCoordinator
from .efficiency_monitor import battery_store
from .migration import migrate_input_rules
from .overview import async_hide_overview, async_setup_overview, async_show_overview
from .workspace import WORKSPACE

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await async_setup_overview(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Move old input gates into the configured rule workspace."""
    if entry.version > 3:
        return False
    if entry.version < 3:
        migrate_input_rules(hass, entry)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = OpenHemsCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entries = hass.data.setdefault(DOMAIN, {})
    entries[entry.entry_id] = coordinator
    if len(entries) == 1:
        integration = async_get_loaded_integration(hass, DOMAIN)
        await async_show_overview(hass, integration.version or "dev")
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entries = hass.data[DOMAIN]
    coordinator = entries.pop(entry.entry_id)
    await coordinator.load.async_close()
    coordinator.dismiss_notification()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove saved efficiency data when the integration entry is deleted."""
    await battery_store(hass, entry.entry_id).async_remove()
    await cycle_store(hass, entry.entry_id).async_remove()
    for item in entry.options.get(WORKSPACE, {}).get("profiles", []):
        await battery_store(hass, f"{entry.entry_id}.{item['id']}").async_remove()
    if not hass.data.get(DOMAIN):
        async_hide_overview(hass)
