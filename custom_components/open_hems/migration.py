"""Upgrade legacy settings to ordinary inputs and permission rules."""

from __future__ import annotations

import logging
from uuid import uuid4

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .load_management import GRID_LIMITS, PHASES, TARIFF, WALLBOX, WALLBOX_RULE_TARGET
from .workspace import WORKSPACE, split_battery_rules, upgrade_battery_order

_LOGGER = logging.getLogger(__name__)
_RETIRED_FIELDS = {
    "ew_lock_entity",
    "ew_active_on",
    "ew_load_power_w",
    "ew_min_window_s",
    "ew_min_soc",
    "ew_auto_override",
    "ew_override_actuator_entity",
    "ew_release_grace_s",
    "ew_max_grid_import_w",
    "ew_max_battery_discharge_w",
}
_RETIRED_ENTITIES = {
    "binary_sensor": ("ew_lock_active", "ew_override_allowed", "ew_override_active"),
    "sensor": ("ew_override_window_progress", "ew_release_progress"),
}


def migrate_input_rules(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Retain configured input polarity and prevent enabling formerly gated loads."""
    core = entry.data
    workspace = dict(entry.options.get(WORKSPACE, {}))
    mode = workspace.pop("ew_mode", "priority")
    priority = workspace.pop("ew_priority", 1000)

    if entity := core.get("ew_lock_entity"):
        points = [dict(row) for row in workspace.get("points", ())]
        active_on = core.get("ew_active_on", True)
        point = next((row for row in points if row["entity"] == entity), None)
        if point is None:
            points.append(
                {
                    "id": uuid4().hex,
                    "name": "Übernommener Eingang",
                    "kind": "input",
                    "entity": entity,
                    "active_on": active_on,
                }
            )
        else:
            point["active_on"] = active_on
        workspace["points"] = points

        if mode in {"priority", "mandatory"}:
            workspace["permissions"] = [
                *workspace.get("permissions", ()),
                {
                    "id": uuid4().hex,
                    "name": "Übernommene Freigabe",
                    "entity": entity,
                    "state": "off",
                    "enabled": True,
                    "priority": 10000 if mode == "mandatory" else priority,
                    "max_age": 120,
                },
            ]

    if core.get("ew_auto_override") or core.get("ew_override_actuator_entity"):
        _LOGGER.warning(
            "Legacy external switching has been retired. Verify the former PV "
            "request is cleared at the installation and review legacy automations."
        )
    if entry.version == 1:
        persistent_notification.async_dismiss(hass, f"{DOMAIN}_washing_machine")
    persistent_notification.async_dismiss(hass, f"{DOMAIN}_load_{entry.entry_id}_ew")

    registry = er.async_get(hass)
    for domain, keys in _RETIRED_ENTITIES.items():
        for key in keys:
            if entity_id := registry.async_get_entity_id(
                domain, DOMAIN, f"{entry.entry_id}_{key}"
            ):
                registry.async_remove(entity_id)

    hass.config_entries.async_update_entry(
        entry,
        data={key: value for key, value in core.items() if key not in _RETIRED_FIELDS},
        options={**entry.options, WORKSPACE: workspace},
        version=3,
    )


async def async_remove_legacy_efficiency(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Retire the old profiles, entities and private cycle data."""
    workspace = dict(entry.options.get(WORKSPACE, {}))
    profile_ids = {
        item["id"]
        for item in workspace.pop("profiles", ())
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    for key in (
        entry.entry_id,
        *(f"{entry.entry_id}.{profile_id}" for profile_id in profile_ids),
    ):
        await Store(hass, 1, f"{DOMAIN}.{key}.efficiency").async_remove()

    registry = er.async_get(hass)
    for key in (
        "inverter_efficiency",
        "battery_round_trip",
        "battery_cycle_charged",
        "battery_cycle_discharged",
        "battery_cycle_lower_soc",
        "battery_cycle_upper_soc",
        "battery_cycle_completed_at",
        "battery_cycle_status",
        "heating_cop",
        "heating_room_response",
    ):
        if entity_id := registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_{key}"
        ):
            registry.async_remove(entity_id)
    devices = dr.async_get(hass)
    device = devices.async_get_device(
        identifiers={(DOMAIN, f"{entry.entry_id}_efficiency")}
    )
    if device and not er.async_entries_for_device(
        registry, device.id, include_disabled_entities=True
    ):
        devices.async_remove_device(device.id)

    options = {
        key: value
        for key, value in entry.options.items()
        if key not in {"inverter", "battery", "heating"}
    }
    if WORKSPACE in options:
        options[WORKSPACE] = workspace
    hass.config_entries.async_update_entry(entry, options=options, version=4)


def migrate_tariff_rules(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Move switching intent to rules while retaining current limiting."""
    options = dict(entry.options)
    tariff = dict(options.get(TARIFF, {}))
    wallbox = dict(options.get(WALLBOX, {}))
    switches = tariff.pop("switches", ())
    allowance = tariff.pop("start_current_a", None)
    follow_tariff = wallbox.pop("follow_tariff", False)
    if switches or wallbox.get("enable_switch"):
        workspace = dict(options.get(WORKSPACE, {}))
        loads = list(workspace.get("loads", ()))
        rules = list(workspace.get("rules", ()))
        conditions = [{"source": "window", "op": "eq", "value": "on"}]
        grid = options.get(GRID_LIMITS, {})
        phases = [
            {"phase": phase, "maximum": allowance}
            for phase in PHASES
            if grid.get(phase)
        ]

        def add_rule(name, target, conditions):
            rules.append(
                {
                    "id": uuid4().hex,
                    "name": name,
                    "load": target,
                    "action": "on",
                    "priority": 0,
                    "enabled": True,
                    "conditions": [dict(row) for row in conditions],
                }
            )

        assigned = {load.get("switch") for load in loads}
        for switch in switches:
            if switch in assigned:
                continue
            name = f"Tariffenster · {switch}"[:80]
            load_id = uuid4().hex
            # A legacy group's full reserve is a conservative bound per
            # migrated switch. The normal load controller sequences starts.
            loads.append(
                {
                    "id": load_id,
                    "name": name,
                    "switch": switch,
                    "mode": "switch",
                    "enabled": True,
                    "phases": phases,
                    "min_on": 0,
                    "min_off": 0,
                }
            )
            assigned.add(switch)
            add_rule(name, load_id, conditions)
        if wallbox.get("enable_switch") and not any(
            rule["load"] == WALLBOX_RULE_TARGET for rule in rules
        ):
            add_rule(
                "Ladestation im Tariffenster"
                if follow_tariff
                else "Ladestation bei Ladeanforderung",
                WALLBOX_RULE_TARGET,
                conditions if follow_tariff else [],
            )
        options[WORKSPACE] = {**workspace, "loads": loads, "rules": rules}
    if TARIFF in options:
        options[TARIFF] = tariff
    if WALLBOX in options:
        options[WALLBOX] = wallbox
    hass.config_entries.async_update_entry(entry, options=options, version=5)


def migrate_battery_order(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Replace the separate input threshold with the cycle's visible position."""
    options = dict(entry.options)
    if WORKSPACE in options:
        options[WORKSPACE] = upgrade_battery_order(options[WORKSPACE])
    hass.config_entries.async_update_entry(entry, options=options, version=6)


def migrate_battery_rules(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Replace the singleton with independent rules, including both tariffs."""
    options = dict(entry.options)
    if WORKSPACE in options:
        options[WORKSPACE] = split_battery_rules(options[WORKSPACE])
    hass.config_entries.async_update_entry(entry, options=options, version=7)
