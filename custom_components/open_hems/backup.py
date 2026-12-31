"""Portable settings and their Home Assistant references."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

import voluptuous as vol
from homeassistant.core import valid_entity_id

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_FORECAST_POWER,
    CONF_FORECAST_REMAINING,
    CONF_GRID_POWER,
    CONF_PV_POWER,
)
from .energy_costs import costs_grid_source
from .load_management import GRID_LIMITS, PHASES, TARIFF, WALLBOX, WALLBOX_RULE_TARGET
from .workspace import WORKSPACE, validate_battery_sources, validate_rule_sources

FULL_BACKUP = 1
PORTABLE_BACKUP = 2

_CORE_FIELDS = (
    CONF_PV_POWER,
    CONF_GRID_POWER,
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_FORECAST_POWER,
    CONF_FORECAST_REMAINING,
)
_WORKSPACE_ITEMS = (
    "forecasts",
    "points",
    "loads",
    "permissions",
    "rules",
    "device_rules",
    "battery_rules",
    "formulas",
)
_REFERENCE_FIELDS = {
    *_CORE_FIELDS,
    *PHASES,
    *(f"ev_{phase}" for phase in PHASES),
    "entity",
    "entry",
    "switch",
    "shed_switches",
    "enable_switch",
    "request",
    "current_number",
    "price_source",
    "common_output",
    "current",
    "output",
    "cost_energy",
    "frequency",
    "contact",
    "house_power",
    "available_power",
    "inverter_ac",
    "inverter_dc",
    "profile_exclusions",
    "recipients",
    "mode_entity",
    "grid_charge_switch",
    "power",
    "today",
    "remaining",
    "tomorrow",
    "import_energy",
    "export_energy",
    "house_energy",
}
_SLOT = "$reference"
_FORECAST_ENTRY = "forecast_solar_entry"


@dataclass(frozen=True)
class Setting:
    """A setting that can be assigned or discarded as a unit."""

    path: tuple[str | int, ...]
    kind: str
    name: str | None = None

    @property
    def key(self) -> str:
        return "/".join(map(str, self.path))


def _settings(configuration: dict) -> list[Setting]:
    data = configuration["data"]
    options = configuration["options"]
    workspace = options.get(WORKSPACE, {})
    return [
        *(Setting(("data", key), key) for key in _CORE_FIELDS if key in data),
        *(
            Setting(("options", key), key)
            for key in (GRID_LIMITS, WALLBOX)
            if key in options
        ),
        *(
            [Setting(("options", TARIFF, "price_source"), "price_source")]
            if "price_source" in options.get(TARIFF, {})
            else []
        ),
        *(
            Setting(("options", WORKSPACE, key), key)
            for key in (
                "voltage",
                "frequency",
                "battery_cycle",
                "energy_costs",
                "energy_flow",
                "profile_exclusions",
                "island",
                "notifications",
            )
            if key in workspace
        ),
        *(
            Setting(("options", WORKSPACE, key, index), key, row.get("name"))
            for key in _WORKSPACE_ITEMS
            for index, row in enumerate(workspace.get(key, []))
        ),
    ]


def _parent(configuration: dict, setting: Setting) -> tuple[Any, str | int]:
    parent: Any = configuration
    for key in setting.path[:-1]:
        parent = parent[key]
    return parent, setting.path[-1]


def _walk(parent, key, field="", context=()):
    value = parent[key]
    role = key if isinstance(key, str) else field
    if role in _REFERENCE_FIELDS and (
        isinstance(value, str)
        and (role == "entry" or valid_entity_id(value))
        or isinstance(value, dict)
        and _SLOT in value
    ):
        yield parent, key, role, context
    elif isinstance(value, dict):
        for child in value:
            _walk_context = context
            if child in {"current", "output"} and value.get("phase") in PHASES:
                _walk_context = (*context, value["phase"].upper())
            yield from _walk(value, child, context=_walk_context)
    elif isinstance(value, list):
        for index in range(len(value)):
            yield from _walk(value, index, role, (*context, index + 1))


def portable_configuration(configuration: dict) -> dict:
    """Replace installation-specific IDs with typed, reusable placeholders."""
    configuration = deepcopy(configuration)
    slots: dict[tuple[str, str], str] = {}
    for setting in _settings(configuration):
        if setting.kind == "loads":
            parent, key = _parent(configuration, setting)
            parent[key].pop("override", None)
            parent[key].pop("override_until", None)
        for parent, key, role, _ in _walk(*_parent(configuration, setting)):
            value = parent[key]
            if not isinstance(value, str):
                raise vol.Invalid("Die Sicherung enthält bereits einen Platzhalter.")
            domain = _FORECAST_ENTRY if role == "entry" else value.split(".", 1)[0]
            slot = slots.setdefault((domain, value), f"ref-{len(slots) + 1}")
            parent[key] = {_SLOT: slot, "domain": domain}
    return configuration


def _placeholder(value, role: str) -> tuple[str, str]:
    if (
        not isinstance(value, dict)
        or value.keys() != {_SLOT, "domain"}
        or not isinstance(slot := value[_SLOT], str)
        or not slot.startswith("ref-")
        or not slot[4:].isdigit()
        or not isinstance(domain := value["domain"], str)
        or (role == "entry") != (domain == _FORECAST_ENTRY)
        or not valid_entity_id(f"{domain}.placeholder")
    ):
        raise vol.Invalid("Ungültiger Entitätsplatzhalter in der Sicherung.")
    return slot, domain


def portable_settings(configuration: dict) -> list[dict]:
    """List settings and reference fields in their import order."""
    result = []
    domains: dict[str, str] = {}
    for setting in _settings(configuration):
        fields = {}
        for container, key, role, context in _walk(*_parent(configuration, setting)):
            slot, domain = _placeholder(container[key], role)
            if domains.setdefault(slot, domain) != domain:
                raise vol.Invalid("Uneinheitlicher Entitätstyp in der Sicherung.")
            fields.setdefault(slot, {"slot": slot, "domain": domain, "uses": []})[
                "uses"
            ].append({"role": role, "context": context})
        if fields:
            result.append(
                {
                    "id": setting.key,
                    "kind": setting.kind,
                    "name": setting.name,
                    "fields": list(fields.values()),
                }
            )
    return result


def _omit_dependencies(configuration: dict) -> list[dict]:
    """Remove control settings whose configured prerequisites were discarded."""
    data = configuration["data"]
    options = configuration["options"]
    workspace = options.get(WORKSPACE, {})
    omitted = []

    def omit(kind, name=None):
        omitted.append({"kind": kind, "name": name})

    grid_available = bool(options.get(GRID_LIMITS, {}).get("l1"))
    if not grid_available and options.get(WALLBOX, {}).get("enable_switch"):
        del options[WALLBOX]
        omit(WALLBOX)

    loads = workspace.get("loads", [])
    available_loads = [
        row
        for row in loads
        if row.get("control") == "profile"
        or (
            grid_available and (row["mode"] != "asymmetric" or workspace.get("voltage"))
        )
    ]
    for row in loads:
        if row not in available_loads:
            omit("loads", row["name"])
    if loads:
        workspace["loads"] = available_loads

    targets = {row["id"] for row in available_loads}
    if options.get(WALLBOX, {}).get("enable_switch"):
        targets.add(WALLBOX_RULE_TARGET)
    if "rules" in workspace:
        for row in workspace["rules"]:
            if row["load"] not in targets:
                omit("rules", row["name"])
        workspace["rules"] = [
            row for row in workspace["rules"] if row["load"] in targets
        ]

    cycle = workspace.get("battery_cycle", {})
    if dispatch := cycle.get("dispatch"):
        refs = dispatch["loads"]
        dispatch["loads"] = [ref for ref in refs if ref["load"] in targets]
        if len(refs) != len(dispatch["loads"]):
            omit("dispatch")
        if not dispatch["loads"]:
            del cycle["dispatch"]
    if "battery_cycle" not in workspace:
        for row in workspace.pop("battery_rules", []):
            omit("battery_rules", row["name"])
    try:
        validate_battery_sources(cycle, data)
    except vol.Invalid:
        cycle["enabled"] = False
        omit("battery_cycle")

    for rule in list(workspace.get("battery_rules", ())):
        if rule["action"] == "dispatch":
            rule["loads"] = [ref for ref in rule["loads"] if ref["load"] in targets]
            if not rule["loads"]:
                workspace["battery_rules"].remove(rule)
                omit("battery_rules", rule["name"])
    try:
        validate_rule_sources(workspace.get("battery_rules", ()), data)
    except vol.Invalid:
        # Losing a reserve or gate must not accidentally enable the other modes.
        for rule in workspace["battery_rules"]:
            rule["enabled"] = False
        omit("battery_rules")

    if workspace.get("energy_flow", {}).get("method") == "ac" and not data.get(
        CONF_GRID_POWER
    ):
        del workspace["energy_flow"]
        omit("energy_flow")

    runtime = workspace.get("island", {})
    retained = {row["id"] for row in workspace.get("formulas", [])}
    for part in ("battery", "inverter"):
        key = f"{part}_efficiency_formula"
        mode = f"{part}_efficiency_mode"
        if (key in runtime and runtime[key] not in retained) or (
            runtime.get(mode) == "ac_dc" and not workspace.get("energy_flow")
        ):
            runtime.pop(key, None)
            runtime[mode] = "static"
            omit(mode)

    costs = workspace.get("energy_costs", {})
    if (
        costs.get("enabled")
        and costs_grid_source(costs) == "power"
        and not data.get(CONF_GRID_POWER)
    ):
        costs["enabled"] = False
        omit("energy_costs")

    if not grid_available and not data.get(CONF_GRID_POWER) and workspace.get("island"):
        workspace["island"]["mode"] = "off"
    for notice in list(workspace.get("notifications", {}).get("rules", [])):
        bucket, _, key = notice["trigger"].partition(":")
        if bucket != "supply" and not any(
            row["id"] == key for row in workspace.get(bucket, [])
        ):
            workspace["notifications"]["rules"].remove(notice)
            omit("notifications", notice["name"])
    if workspace.get("tariff_mode") == "sensor" and not options.get(TARIFF, {}).get(
        "price_source"
    ):
        workspace["tariff_mode"] = "off"
    return omitted


def resolve_portable(
    configuration: dict,
    assignments: dict[str, str],
    discarded: list[str],
    forecast_entries: set[str],
) -> tuple[dict, list[dict]]:
    """Substitute selected references and discard settings as complete units."""
    configuration = deepcopy(configuration)
    settings = portable_settings(configuration)
    to_discard = set(discarded)
    if not to_discard <= {setting["id"] for setting in settings}:
        raise vol.Invalid("Unbekannte Einstellung in der Importauswahl.")
    omitted = [
        {"kind": setting["kind"], "name": setting["name"]}
        for setting in settings
        if setting["id"] in to_discard
    ]
    for setting in reversed(_settings(configuration)):
        if setting.key in to_discard:
            parent, key = _parent(configuration, setting)
            del parent[key]

    if to_discard:
        omitted.extend(_omit_dependencies(configuration))
    for setting in _settings(configuration):
        for parent, key, role, _ in _walk(*_parent(configuration, setting)):
            slot, domain = _placeholder(parent[key], role)
            selected = assignments.get(slot, "")
            if (
                selected not in forecast_entries
                if domain == _FORECAST_ENTRY
                else not valid_entity_id(selected)
                or selected.split(".", 1)[0] != domain
            ):
                raise vol.Invalid(
                    f"{setting.name or setting.kind}: Fehlende oder unpassende Entitätszuordnung ({role})."
                )
            parent[key] = selected
    return configuration, omitted
