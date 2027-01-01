"""Register the sidebar panel and expose read-only system status."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_GRID_POWER,
    DOMAIN,
    MAX_SAMPLE_AGE,
)
from .coordinator import OpenHemsCoordinator
from .energy import energy_balance
from .energy_costs import COST_ENERGY_UNITS
from .formula import DEFAULT_FORMULA_DECIMALS
from .island_limits import measure_reserve
from .load_controller import (
    CURRENT_SOURCE_AGE,
    CURRENT_UNITS,
    LoadCommand,
    LoadController,
)
from .load_management import price_slots
from .readings import (
    PERCENT,
    POWER_TO_WATTS,
    house_measurement,
    input_state,
    number,
    pv_sources,
)
from .readings import (
    fresh as reading_is_fresh,
)
from .settings import async_register_settings, formula_readouts
from .solar_forecast import FORECAST_PROVIDERS
from .tariff_source import TARIFF_SOURCE_AGE
from .vse_tariffs import ZONE
from .workspace import (
    FREQUENCY_UNITS,
    VOLTAGE_UNITS,
    condition_max_age,
    condition_readings,
)

_PANEL_PATH = "open-hems"
_MODULE_PATH = "/open_hems_static/overview.js"
_COMMAND_GRACE = timedelta(seconds=15)


async def async_setup_overview(hass: HomeAssistant) -> None:
    """Set up shared services once for all Open HEMS entries."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                f"/open_hems_static/{file}",
                str(Path(__file__).parent / "frontend" / file),
                False,
            )
            for file in (
                "overview.js",
                "island.js",
                "runtime-charts.js",
                "savings.js",
                "cost-diagnostics.js",
                "settings.js",
                "formula-windows.js",
                "pv-dispatch.js",
                "entity-search.js",
                "vse-view.js",
            )
        ]
    )
    websocket_api.async_register_command(hass, websocket_overview)
    async_register_settings(hass)


async def async_show_overview(hass: HomeAssistant, version: str) -> None:
    if _PANEL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        return
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=_PANEL_PATH,
        webcomponent_name="open-hems-overview",
        module_url=f"{_MODULE_PATH}?v={version}-cost-diagnostics1",
        sidebar_title="Open HEMS",
        sidebar_icon="mdi:home-lightning-bolt-outline",
        require_admin=True,
    )


@callback
def async_hide_overview(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, _PANEL_PATH, warn_if_unknown=False)


def _command_status(command: LoadCommand, state: str | None, now: datetime) -> str:
    if command.result == "failed":
        return "command_failed"
    if command.result == "sending":
        return "sending"
    if command.result == "issued":
        return "issued"
    if command.observe(state):
        return "confirmed"
    if command.confirmed:
        return "changed"
    if now - command.waiting_since >= _COMMAND_GRACE:
        return "unconfirmed"
    return "pending"


def _active_rules(load: LoadController, now: datetime) -> list[dict]:
    rules = []
    for device in load.managed.active:
        status = load.managed.status.get(device["id"], {})
        blocked = status.get("blocked_rule")
        if status.get("rule_id") is None and blocked is None:
            continue
        action = status["action"]
        command = load.commands.get(device["switch"])
        state = load.hass.states.get(device["switch"])
        rules.append(
            {
                "kind": "load",
                "name": blocked if blocked is not None else status["reason"],
                **({"reason": status["reason"]} if blocked is not None else {}),
                "target": device["name"],
                "status": action,
                "command_status": _command_status(
                    command, state.state if state else None, now
                )
                if command and command.target == action
                else None,
            }
        )

    if (
        (decision := load.wallbox_decision)
        and decision.rule_id
        and (plan := load.wallbox_plan)
    ):
        state = load.hass.states.get(load.ev_switch)
        command = load.commands.get(load.ev_switch)
        rules.append(
            {
                "kind": "load",
                "name": decision.reason,
                "target": state.name if state else load.ev_switch,
                "status": plan.action,
                "reason": plan.reason if plan.reason != decision.reason else None,
                "command_status": _command_status(
                    command, state.state if state else None, now
                )
                if command and command.target == plan.action
                else None,
            }
        )

    for run in load.device_rules.active_runs:
        rules.append(
            {
                "kind": "device",
                "name": run.rule["name"],
                "status": "rule_starting"
                if run.task and not run.task.done()
                else "rule_running",
            }
        )

    if load.active_permissions:
        priority = max(rule["priority"] for rule in load.active_permissions)
        for rule in load.active_permissions:
            if rule["priority"] == priority:
                state = load.hass.states.get(rule["entity"])
                rules.append(
                    {
                        "kind": "permission",
                        "name": rule["name"],
                        "target": state.name if state else rule["entity"],
                        "status": "rule_blocking",
                    }
                )

    cycle = load.battery_cycle
    if cycle.active and cycle.status is not None:
        plan = cycle.plan
        for rule in sorted(plan.selected.values(), key=lambda row: -row["priority"]):
            action = rule["action"]
            target = None
            status = cycle.status
            if action == "reserve":
                target = f"{rule['lower_soc']:g} %"
                if not plan.block:
                    status = (
                        "battery_reserve_active"
                        if plan.at_reserve
                        else "battery_reserve_ready"
                    )
            elif action == "charge_limit":
                target = f"{rule['upper_soc']:g} %"
                if plan.phase and not plan.block:
                    status = "battery_phase_" + plan.phase
            elif action == "pv_priority" and not plan.block:
                status = (
                    "battery_priority_done"
                    if plan.phase == "discharge"
                    else "battery_priority_ready"
                )
            elif (
                action == "release"
                and not plan.block
                and plan.mode in ("automatic", "charge_only")
                and cycle.status == plan.status
            ):
                status = "battery_gate_ready"
            elif action in ("profile", "discharge_power", "charge_power"):
                direction = "charge" if action == "charge_power" else "discharge"
                if direction not in plan.power:
                    continue
                target = f"{plan.power[direction]:g} W"
            elif action == "dispatch":
                status = plan.block or "battery_dispatch_ready"
            rules.append(
                {
                    "kind": "battery_" + action,
                    "name": rule["name"],
                    "target": target,
                    "tariff_level": cycle.tariff_level if action == "mode" else None,
                    "morning": asdict(plan.morning)
                    if action == "mode" and plan.morning
                    else None,
                    "status": status,
                    "command_status": cycle.command_status,
                }
            )
        if not plan.selected or plan.tariff == "unknown":
            rules.append(
                {
                    "kind": "battery_mode",
                    "name": None,
                    "tariff_level": cycle.tariff_level,
                    "status": cycle.status,
                    "command_status": cycle.command_status,
                }
            )
    return rules


def overview_snapshot(
    coordinator: OpenHemsCoordinator, now: datetime, *, with_readouts: bool = False
) -> dict[str, Any]:
    """Report mapped inputs, latest requests and independently reported states."""
    load = coordinator.load
    supply = load.supply
    config = supply.sources
    groups: dict[str, list[dict]] = {}
    workspace = load.workspace
    point_meta = {row["entity"]: row for row in workspace.get("points", [])}
    group_names = {
        f"group:{row['id']}": row["name"] for row in workspace.get("groups", [])
    }

    def point(
        group: str,
        role: str,
        entity_id: str | None,
        *,
        age: timedelta | None = MAX_SAMPLE_AGE,
        units: dict[str | None, float] | None = None,
        minimum: float | None = None,
        maximum: float | None = None,
        fuse: float | None = None,
        binary: bool = False,
        actuator: bool = False,
        tariff: bool = False,
        load_name: str | None = None,
        load_group: str | None = None,
        load_id: str | None = None,
    ) -> float | None:
        if not entity_id:
            return None
        state = coordinator.hass.states.get(entity_id)
        value = state.state if state is not None else None
        if role in {"request", "input"}:
            value = input_state(
                value, workspace["input_polarities"].get(entity_id, True)
            )
        numeric = (
            number(state, units, minimum=minimum, maximum=maximum)
            if units is not None
            else None
        )
        if (
            state is None
            or value == "unavailable"
            or (value == "unknown" and not entity_id.startswith("button."))
        ):
            status = "unavailable"
        elif age is not None and not reading_is_fresh(state, now, age):
            status = "stale"
        elif (
            (units is not None and numeric is None)
            or (binary and value not in {"on", "off"})
            or (tariff and not price_slots(state.attributes.get("prices")))
        ):
            status = "invalid"
        elif fuse is not None and numeric is not None and abs(numeric) > fuse:
            status = "phase_overload"
        else:
            status = "ok"
        command = load.commands.get(entity_id) if actuator else None
        custom = point_meta.get(entity_id, {})
        assigned = custom.get("group") or load_group
        if assigned:
            group = f"group:{assigned}"
        if any(
            row.get("entity") == entity_id and row.get("role") == role
            for row in groups.get(group, [])
        ):
            return None
        groups.setdefault(group, []).append(
            {
                "role": role,
                "entity": entity_id,
                "name": custom.get("name")
                or load_name
                or (state.name if state else entity_id),
                "load_status": load.managed.status.get(load_id)
                if load_id
                else (
                    {
                        "action": load.wallbox_plan.action,
                        "reason": load.wallbox_plan.reason,
                        "targets": load.wallbox_plan.targets,
                    }
                    if entity_id == load.ev_switch and load.wallbox_plan
                    else None
                ),
                "history": [
                    row for row in load.managed.history if row["load"] == load_id
                ][:10]
                if load_id
                else [],
                "unit": state.attributes.get("unit_of_measurement") if state else None,
                "value": value,
                "reported_at": state.last_reported.isoformat() if state else None,
                "status": status,
                "actuator": actuator,
                "command": {
                    "target": command.target,
                    "sent_at": command.sent_at.isoformat(),
                    "status": _command_status(command, value, now),
                }
                if command
                else None,
            }
        )
        return numeric if status in {"ok", "phase_overload"} else None

    house = house_measurement(coordinator.hass, workspace, now)
    sources = pv_sources(config)
    pv, grid, battery, soc = supply.readings(now)
    if len(sources) > 1:
        groups.setdefault("pv", []).append(
            {
                "role": "pv_power_total",
                "virtual": True,
                "value": round(pv, 2) if pv is not None else None,
                "unit": "W",
                "status": "calculated" if pv is not None else "unavailable",
            }
        )
    for entity in sources:
        point("pv", "pv_power", entity, units=POWER_TO_WATTS, minimum=0)
    if supply.paused:
        if supply.island:
            for entity in supply.cfg.get("available_power", []):
                point(
                    "energy",
                    "available_power",
                    entity,
                    age=min(CURRENT_SOURCE_AGE, supply.max_age),
                    units=POWER_TO_WATTS,
                    minimum=0,
                )
            point(
                "energy",
                "backup_power",
                supply.cfg.get("house_power"),
                age=supply.max_age,
                units=POWER_TO_WATTS,
            )
    else:
        point("energy", "grid_power", config.get(CONF_GRID_POWER), units=POWER_TO_WATTS)
        for entity in workspace.get("profile_exclusions", []):
            point("energy", "profile_exclusion", entity, units=POWER_TO_WATTS, minimum=0)
        flow = workspace.get("energy_flow", {})
        for role in ("inverter_ac", "inverter_dc", "house_power"):
            point("energy", role, flow.get(role), units=POWER_TO_WATTS)
    point(
        "battery_cycle",
        "battery_power",
        config.get(CONF_BATTERY_POWER),
        units=POWER_TO_WATTS,
    )
    point(
        "battery_cycle",
        "battery_soc",
        config.get(CONF_BATTERY_SOC),
        units=PERCENT,
        minimum=0,
        maximum=100,
    )
    forecast_sources = coordinator.forecast.sources
    forecast_entities = {
        entity
        for source in forecast_sources
        for entity in coordinator.forecast.entities(source).values()
        if entity is not None
    }
    registry = er.async_get(coordinator.hass)

    def is_forecast(entity_id: str) -> bool:
        registered = registry.async_get(entity_id)
        return entity_id in forecast_entities or (
            registered is not None and registered.platform in FORECAST_PROVIDERS
        )

    phase_currents: dict[str, float | None] = {}
    phase_reserves: dict[str, float | None] = {}
    mains = supply.cfg.get("currents", {}) if supply.paused else load.phases
    for phase, entity_id in mains.items():
        current = point(
            "mains",
            phase,
            entity_id,
            age=CURRENT_SOURCE_AGE,
            units=CURRENT_UNITS,
            fuse=supply.cfg.get("limit_a") if supply.paused else load.fuse,
        )
        phase_currents[phase] = current
        phase_reserves[phase] = (
            100 * (load.fuse - abs(current)) / load.fuse
            if current is not None
            else None
        )
    known_reserves = [
        reserve for reserve in phase_reserves.values() if reserve is not None
    ]
    reserve_percent = (
        min(known_reserves)
        if known_reserves and len(known_reserves) == len(phase_reserves)
        else None
    )
    for entity_id in load.shed_switches:
        point("mains", "shedding", entity_id, age=None, binary=True, actuator=True)

    point("wallbox", "enable", load.ev_switch, age=None, binary=True, actuator=True)
    point("wallbox", "request", load.wallbox.get("request"), age=None, binary=True)
    point(
        "wallbox",
        "setpoint",
        load.wallbox.get("current_number"),
        age=None,
        units={"A": 1.0},
        minimum=0,
        actuator=True,
    )
    for phase, entity_id in load.charging_phases.items():
        point(
            "wallbox",
            phase,
            entity_id,
            age=CURRENT_SOURCE_AGE,
            units=CURRENT_UNITS,
            minimum=0,
            maximum=load.wallbox.get("maximum_a"),
        )

    point(
        "tariff",
        "price_sensor",
        None if supply.paused else load.tariff_source.entity,
        age=TARIFF_SOURCE_AGE,
        tariff=True,
    )

    phase_config = supply.cfg if supply.paused else workspace
    for phase, entity in phase_config.get("voltage", {}).items():
        point(
            "mains",
            f"voltage_{phase}",
            entity,
            age=CURRENT_SOURCE_AGE,
            units=VOLTAGE_UNITS,
            minimum=1,
        )
    point(
        "mains",
        "frequency",
        phase_config.get("frequency"),
        age=supply.max_age if supply.paused else CURRENT_SOURCE_AGE,
        units=FREQUENCY_UNITS,
        minimum=1,
    )
    for item in load.managed.loads:
        group = item.get("group")
        point(
            "loads",
            "enable",
            item.get("switch"),
            age=None,
            binary=True,
            actuator=True,
            load_name=item["name"],
            load_group=group,
            load_id=item["id"],
        )
        point("loads", "request", item.get("request"), age=None, load_group=group)
        if item["mode"] == "pv":
            point(
                "loads",
                "power",
                item.get("power"),
                units=POWER_TO_WATTS,
                load_group=group,
            )
            point(
                "loads",
                "setpoint",
                item.get("output"),
                age=None,
                actuator=True,
                load_name=item["name"],
                load_group=group,
                load_id=item["id"],
            )
        if item["mode"] == "symmetric":
            point(
                "loads",
                "setpoint",
                item.get("common_output"),
                age=None,
                units={"A": 1.0},
                actuator=True,
                load_group=group,
            )
        for row in item["phases"]:
            phase = row["phase"]
            if item["mode"] != "switch":
                point(
                    "loads",
                    phase,
                    row.get("current"),
                    age=CURRENT_SOURCE_AGE,
                    units=CURRENT_UNITS,
                    minimum=0,
                    load_group=group,
                )
            if item["mode"] == "asymmetric":
                point(
                    "loads",
                    f"setpoint_{phase}",
                    row.get("output"),
                    age=None,
                    units={"A": 1.0},
                    actuator=True,
                    load_group=group,
                )
    for formula in coordinator.formulas:
        group = formula.get("group")
        bucket = groups.setdefault(f"group:{group}" if group else "efficiency", [])
        result = coordinator.data.get(f"formula_{formula['id']}")
        error = coordinator.formula_errors.get(formula["id"])
        window = coordinator.measurements.windows.get(formula["id"])
        progress = (
            window.counters.progress()
            if window and window.counters and window.last is None
            else None
        )
        bucket.append(
            {
                "name": formula["name"],
                "role": "formula",
                **({"soc_progress": progress} if progress else {}),
                "virtual": True,
                "unit": formula.get("unit"),
                "decimals": formula.get("decimals", DEFAULT_FORMULA_DECIMALS),
                "value": result,
                "status": error.code
                if error
                else "calculated"
                if result is not None
                else "awaiting_calculation",
            }
        )
    cycle = load.battery_cycle
    if cycle.active:
        groups.setdefault("battery_cycle", []).append(
            {
                "name": None,
                "role": "battery_cycle",
                "virtual": True,
                "value": f"battery_tariff_{cycle.tariff_level}"
                if cycle.tariff_level
                else f"battery_phase_{cycle.state.phase}"
                if cycle.state.phase and not cycle.mode_rule
                else None,
                "status": cycle.status or "battery_applying",
                "command_status": cycle.command_status,
                "rule_name": cycle.mode_rule,
                "dispatch": load.pv_dispatch.status,
                "cycle_selected": "charge_limit" in cycle.plan.selected
                and cycle.status is not None
                and not cycle.mode_rule,
            }
        )
        if "charge" in cycle.plan.power:
            rule = cycle.plan.selected["charge_power"]
            groups["battery_cycle"].append(
                {
                    "name": rule["name"],
                    "role": "battery_charge_power",
                    "virtual": True,
                    "value": cycle.confirmed_limits.get("charge"),
                    "unit": "W",
                    "requested_watts": rule["watts"],
                    "rule_name": rule["name"],
                    "status": cycle.status,
                }
            )
        if cycle.profile:
            groups["battery_cycle"].append(
                {
                    "name": cycle.profile["name"],
                    "role": "battery_discharge_profile",
                    "virtual": True,
                    "value": cycle.confirmed_watts,
                    "unit": "W",
                    "status": "battery_profile_active"
                    if cycle.confirmed_watts is not None
                    else "battery_profile_pending",
                    "rule_name": cycle.profile_rule,
                    "requested_watts": cycle.profile["watts"],
                }
            )
        if (
            not supply.paused
            and (gate := cycle.plan.selected.get("release"))
            and gate.get("pv_release") != "none"
            and "min_surplus_w" in gate
        ):
            groups["battery_cycle"].append(
                {
                    "role": "battery_available_pv",
                    "virtual": True,
                    "value": round(cycle.surplus)
                    if cycle.surplus is not None
                    else None,
                    "unit": "W",
                    "status": "calculated"
                    if cycle.surplus is not None
                    else "unavailable",
                }
            )
        for entity in cycle.outputs:
            point(
                "battery_cycle",
                "output",
                entity,
                age=None,
                binary=entity == cycle.grid_charge,
                actuator=True,
            )
    cost_config = workspace.get("energy_costs", {})
    if cost_config.get("enabled") and not supply.paused:
        for key, role in (
            ("import_energy", "cost_import_energy"),
            ("export_energy", "cost_export_energy"),
            ("house_energy", "cost_house_energy"),
        ):
            point(
                "cost_meters",
                role,
                cost_config.get(key),
                age=None,
                units=COST_ENERGY_UNITS,
                minimum=0,
            )
        for device in load.managed.active:
            if device.get("cost_energy"):
                point(
                    "cost_meters",
                    "cost_load_energy",
                    device["cost_energy"],
                    age=None,
                    units=COST_ENERGY_UNITS,
                    minimum=0,
                    load_group=device.get("group"),
                )
    for rule in workspace.get("device_rules", []):
        for step in (*rule["start"], *rule["stop"]):
            entity = step["entity"]
            if not any(
                row.get("entity") == entity for rows in groups.values() for row in rows
            ):
                point(
                    "output",
                    "output",
                    entity,
                    age=None,
                    actuator=True,
                    load_group=rule.get("group"),
                )
    rule_readings = {}
    for rule in (
        *workspace.get("rules", []),
        *workspace.get("device_rules", []),
        *workspace.get("battery_rules", []),
    ):
        for condition in rule["conditions"]:
            for row in condition_readings(condition):
                entity = row["entity"]
                age = condition_max_age(coordinator.hass, row, workspace)
                previous = rule_readings.get(entity)
                if previous is None or age is not None and age < previous:
                    rule_readings[entity] = age
    for entity, age in rule_readings.items():
        if not is_forecast(entity) and not any(
            row.get("entity") == entity for rows in groups.values() for row in rows
        ):
            point("input", "input", entity, age=age)
    for rule in workspace.get("permissions", ()):
        entity = rule["entity"]
        if any(row.get("entity") == entity for rows in groups.values() for row in rows):
            continue
        age = timedelta(seconds=rule["max_age"]) if "max_age" in rule else None
        point("input", "input", entity, age=age, binary=True)
    for item in point_meta.values():
        entity = item["entity"]
        if not is_forecast(entity) and not any(
            row.get("entity") == entity for rows in groups.values() for row in rows
        ):
            kind = item["kind"]
            point(
                kind,
                kind,
                entity,
                age=MAX_SAMPLE_AGE if kind == "measurement" else None,
                actuator=kind == "output",
            )

    data = coordinator.data or {}
    if load.tariff_source.url and not supply.paused:
        last_success = load.tariff_source.last_success
        fresh = (
            last_success is not None
            and timedelta() <= now - last_success <= TARIFF_SOURCE_AGE
        )
        if load.tariff_source.last_fetch_failed:
            api_status = "api_cached" if fresh else "api_failed"
        elif last_success is None:
            api_status = "api_waiting"
        else:
            api_status = "ok" if fresh else "stale"
        groups.setdefault("tariff", []).insert(
            0,
            {
                "role": "price_api",
                "reported_at": last_success.isoformat() if last_success else None,
                "status": api_status,
            },
        )
    if load.vse and not supply.paused:
        source = load.vse
        state = source.status(now)["state"]
        groups.setdefault("tariff", []).insert(0, {
            "role": "price_api",
            "reported_at": source.last_success.isoformat() if source.last_success else None,
            "status": {"connected": "ok", "cached": "api_cached", "waiting": "api_waiting"}.get(
                state, "api_failed"
            ),
        })
    window_start = data.get("tariff_window_start")
    window_end = data.get("tariff_window_end")
    tariff = bool(
        load.tariff_source.entity
        or load.tariff_source.url
        or load.tariff_mode in ("weekly", "vse")
    )
    notices = []
    if not coordinator.last_update_success:
        notices.append("update_failed")
    if any(
        row["status"] == "phase_overload" for rows in groups.values() for row in rows
    ):
        notices.append("phase_overload" if supply.paused else "overload")
    if supply.paused:
        tariff = False
    if tariff and data.get("current_tariff") is None:
        notices.append("no_current_price")
    if tariff and data.get("tariff_window_start") is None:
        notices.append(
            "incomplete_tariff_day"
            if data.get("tariff_window_active") is None
            else "no_tariff_window"
        )

    house_load = energy_balance(
        house=house,
        pv=pv,
        grid=grid,
        battery=battery,
        has_battery=bool(
            config.get(CONF_BATTERY_POWER) or config.get(CONF_BATTERY_SOC)
        ),
        forecast=None,
        export_limit=0,
    )["house_load"]
    if supply.paused:
        house_load = supply.house(now)
        phase_currents, phase_reserves, reserve_percent = {}, {}, None
    return {
        "entry": coordinator.entry.entry_id,
        **({"formula_readouts": formula_readouts(coordinator)} if with_readouts else {}),
        "supply": {
            "mode": supply.state,
            "active": supply.active,
            "paused": supply.paused,
            "frequency": supply.hz,
            "frequency_entity": supply.cfg.get("frequency"),
            "conflict": supply.conflict,
            "grid_ready": supply.grid_ready,
            "remaining": round(supply.remaining),
            "count": supply.count,
            "house_entity": coordinator.island_demand.entity,
            "estimated": coordinator.island_demand.estimated,
            "inverter_reserve": measure_reserve(supply, now).summary()
            if supply.island
            and (supply.cfg.get("currents") or supply.cfg.get("limit_a"))
            else None,
            "island_current": coordinator.island_demand.current,
            "island_average": coordinator.island_demand.average,
            "island_remaining": coordinator.island_demand.remaining,
            "island_rolling": coordinator.island_demand.rolling,
            "runtime_island": data.get("runtime_island"),
            "island_budget": data.get("island_budget"),
            "island_margin": data.get("island_margin"),
            "island_budget_status": data.get("island_budget_status"),
            "island_budget_until": until.isoformat()
            if (until := data.get("island_budget_until"))
            else None,
            "base_load": data.get("base_load"),
            "profile": coordinator.profile.summary(now),
            "provisional": coordinator.baseload.peak is not None or house_load is None,
            "runtime_profile": data.get("runtime_profile"),
            "profile_runtime_status": coordinator.profile_runtime.status,
            "profile_learned": coordinator.profile_runtime.learned,
            "profile_used_baseload": coordinator.profile_runtime.used_baseload,
            "runtime_base": data.get("runtime_base"),
            "runtime_now": data.get("runtime_now"),
            "runtime_reserve": coordinator.runtime_config.get("reserve_soc", 10)
            if coordinator.runtime_config.get("capacity_kwh")
            else None,
            "savings_status": coordinator.energy_costs.island_status,
            "pv_method": coordinator.pv_method,
            "runtime_efficiency": coordinator.runtime_efficiency,
            "runtime_details": coordinator.runtime_details,
            "inverter_curve": coordinator.curve.summary(),
            "capacity_series": coordinator.measurements.capacity_series(
                coordinator.formulas
            ),
            "battery_control": load.battery_cycle.active,
            "pending_off": [
                s
                for s in sorted(load.backup.switches)
                if load._state(s) != "off"
                and not any(
                    row["switch"] == s
                    and load.notifications.allowed(key)
                    and (
                        load.wallbox_plan.action == "on"
                        if s == load.ev_switch and load.wallbox_plan
                        else load.managed.status.get(key, {}).get("action") == "on"
                    )
                    for key, row in load.backup.loads.items()
                )
            ]
            + [
                row["name"]
                for row in load.pv_dispatch.loads
                if row["id"] in load.pv_dispatch.pending_off
            ]
            if supply.paused
            else [],
            "loads": [
                {
                    "name": row["name"],
                    "reason": (
                        load.wallbox_plan.reason
                        if row["switch"] == load.ev_switch and load.wallbox_plan
                        else load.managed.status.get(key, {}).get("reason")
                    ),
                }
                for key, row in load.backup.loads.items()
            ]
            if supply.paused
            else [],
        },
        "notifications": load.notifications.snapshot(),
        "title": coordinator.entry.title,
        "group_names": group_names,
        "groups": groups,
        "notices": notices,
        "active_rules": [] if supply.paused else _active_rules(load, now),
        "pv_forecast": coordinator.forecast.display if forecast_sources else None,
        "energy_costs": coordinator.energy_costs.snapshot(
            now, ZONE if load.vse else dt_util.DEFAULT_TIME_ZONE
        ),
        "summary": {
            "pv_power": pv,
            "pv_yield_today": data.get("pv_yield_today"),
            "pv_source_count": len(sources),
            "house_method": None if supply.paused else house.method,
            "house_load": house_load
            if house_load is not None and house_load >= 0
            else None,
            "grid_power": grid,
            "battery_power": battery,
            "battery_soc": soc,
            "mains": bool(load.phases) and not supply.paused,
            "fuse": load.fuse,
            "margin": data.get("service_margin"),
            "reserve_percent": reserve_percent,
            "phase_reserve_percent": phase_reserves,
            "phase_current_a": phase_currents,
            "wallbox": bool(load.ev_switch),
            "charge_limit": data.get("wallbox_current_limit"),
            "tariff": tariff,
            "price": data.get("current_tariff"),
            "window_start": window_start.isoformat()
            if isinstance(window_start, datetime)
            else None,
            "window_end": window_end.isoformat()
            if isinstance(window_end, datetime)
            else None,
        },
    }


@websocket_api.websocket_command(
    {"type": "open_hems/overview", vol.Optional("formula_entry"): str}
)
@websocket_api.require_admin
@callback
def websocket_overview(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    now = dt_util.utcnow()
    connection.send_result(
        msg["id"],
        [
            overview_snapshot(
                coordinator,
                now,
                with_readouts=msg.get("formula_entry") == coordinator.entry.entry_id,
            )
            for coordinator in hass.data.get(DOMAIN, {}).values()
        ],
    )
