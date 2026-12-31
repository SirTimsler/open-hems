"""Open HEMS integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_loaded_integration

from .battery_cycle import cycle_store
from .const import DOMAIN, PLATFORMS
from .coordinator import OpenHemsCoordinator
from .decision_log import log_path, remove_log
from .energy_costs import costs_store
from .formula_measurements import measurement_store
from .inverter_curve import curve_store
from .load_profile import profile_store
from .migration import (
    async_remove_legacy_efficiency,
    migrate_battery_order,
    migrate_battery_rules,
    migrate_input_rules,
    migrate_tariff_rules,
)
from .outputs import OutputConflict, check_outputs, release_outputs
from .overview import async_hide_overview, async_setup_overview, async_show_overview
from .vse_source import vse_store

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await async_setup_overview(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Upgrade input gates, legacy efficiency profiles and rule ordering."""
    if entry.version > 7:
        return False
    if entry.version < 3:
        migrate_input_rules(hass, entry)
    if entry.version < 4:
        await async_remove_legacy_efficiency(hass, entry)
    if entry.version < 5:
        migrate_tariff_rules(hass, entry)
    if entry.version < 6:
        migrate_battery_order(hass, entry)
    if entry.version < 7:
        migrate_battery_rules(hass, entry)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = OpenHemsCoordinator(hass, entry)
    try:
        check_outputs(hass, entry.entry_id, entry.options, reserve=True)
    except OutputConflict as err:
        raise ConfigEntryError(str(err)) from err
    entries = hass.data.setdefault(DOMAIN, {})
    try:
        await coordinator.async_config_entry_first_refresh()
        entries[entry.entry_id] = coordinator
        coordinator.load.notifications.start()
        if len(entries) == 1:
            integration = async_get_loaded_integration(hass, DOMAIN)
            await async_show_overview(hass, integration.version or "dev")
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        if coordinator.load.vse:
            coordinator.load.vse.start(coordinator.async_refresh)
    except BaseException:
        entries.pop(entry.entry_id, None)
        try:
            await coordinator.async_close()
        finally:
            release_outputs(hass, entry.entry_id)
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entries = hass.data[DOMAIN]
    coordinator = entries.pop(entry.entry_id)
    try:
        await coordinator.async_close()
    finally:
        release_outputs(hass, entry.entry_id)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the saved measurements and control state with their entry."""
    await hass.async_add_executor_job(remove_log, log_path(hass, entry.entry_id))
    await measurement_store(hass, entry.entry_id).async_remove()
    await curve_store(hass, entry.entry_id).async_remove()
    await profile_store(hass, entry.entry_id).async_remove()
    await cycle_store(hass, entry.entry_id).async_remove()
    await costs_store(hass, entry.entry_id).async_remove()
    await vse_store(hass, entry.entry_id).async_remove()
    if not hass.data.get(DOMAIN):
        async_hide_overview(hass)
