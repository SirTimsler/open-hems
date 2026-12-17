"""Reserve writable Home Assistant entities for one active installation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant

from .battery_cycle import fronius_profile_entities
from .battery_rules import has_battery_mode_rule
from .const import DOMAIN
from .load_management import GRID_LIMITS, WALLBOX
from .workspace import WORKSPACE

_CLAIMS = f"{DOMAIN}_output_owners"


def dispatch_loads(config: Mapping[str, Any]) -> list[dict]:
    """Only explicit references of an enabled cycle can own PV actuators."""
    cycle = config.get("battery_cycle", {})
    if not cycle.get("enabled"):
        return []
    refs = {item["load"] for item in cycle.get("dispatch", {}).get("loads", ())}
    return [
        row
        for row in config.get("loads", ())
        if row["id"] in refs
        and row.get("enabled")
        and row["mode"] == "pv"
        and row.get("control", "profile") != "profile"
    ]


def controlled_outputs(hass: HomeAssistant, options: Mapping[str, Any]) -> set[str]:
    """Collect command targets, including stop actions, never read-only mappings."""
    config = options.get(WORKSPACE, {})
    grid = options.get(GRID_LIMITS, {})
    targets = set()
    if grid.get("import_positive"):
        targets.update(grid.get("shed_switches", ()))
        wallbox = options.get(WALLBOX, {})
        if wallbox.get("enable_switch"):
            targets.update((wallbox["enable_switch"], wallbox.get("current_number")))
        for row in dispatch_loads(config):
            targets.update((row.get("switch"), row.get("output")))
        for load in config.get("loads", ()):
            if not load["enabled"] or load["mode"] == "pv":
                continue
            targets.add(load["switch"])
            if load["mode"] == "symmetric":
                targets.add(load["common_output"])
            if load["mode"] == "asymmetric":
                targets.update(row["output"] for row in load["phases"])
    for rule in config.get("device_rules", ()):
        if rule["enabled"]:
            targets.update(step["entity"] for step in (*rule["start"], *rule["stop"]))
    cycle = config.get("battery_cycle", {})
    if cycle.get("enabled") or has_battery_mode_rule(config):
        targets.update((cycle.get("mode_entity"), cycle.get("grid_charge_switch")))
        if cycle.get("discharge_profiles"):
            targets.add(fronius_profile_entities(hass, cycle.get("mode_entity"))[0])
    return {entity for entity in targets if entity}


class OutputConflict(vol.Invalid):
    """Another active entry already controls this output."""


def check_outputs(
    hass: HomeAssistant,
    entry_id: str,
    options: Mapping[str, Any],
    *,
    reserve: bool = False,
) -> None:
    """Check and optionally claim all outputs atomically before the first await."""
    targets = controlled_outputs(hass, options)
    owners = hass.data.get(_CLAIMS, {})
    for entity in sorted(targets):
        if (owner := owners.get(entity)) and owner != entry_id:
            other = hass.config_entries.async_get_entry(owner)
            title = other.title if other else DOMAIN
            raise OutputConflict(
                f"Ausgang {entity} wird bereits von {title} ({owner}) gesteuert. "
                "Zuerst die bisherige Steuerung deaktivieren."
            )
    if reserve:
        hass.data.setdefault(_CLAIMS, {}).update(dict.fromkeys(targets, entry_id))


def claim_command_target(hass: HomeAssistant, entry_id: str, entity_id: str) -> bool:
    """An automatically discovered Fronius limit may appear after setup."""
    owners = hass.data.setdefault(_CLAIMS, {})
    return owners.setdefault(entity_id, entry_id) == entry_id


def release_outputs(hass: HomeAssistant, entry_id: str) -> None:
    """Keep ownership until the final stop command has completed."""
    owners = hass.data.get(_CLAIMS, {})
    for entity in tuple(owners):
        if owners[entity] == entry_id:
            del owners[entity]
