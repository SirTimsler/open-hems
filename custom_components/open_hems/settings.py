"""Admin configuration and previews for the Open HEMS sidebar panel."""

from __future__ import annotations

import sqlite3
import struct
import zlib
from asyncio import Lock
from copy import deepcopy
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from json import dumps
from typing import TYPE_CHECKING, Any
from zipfile import BadZipFile

import voluptuous as vol
from aiohttp import ClientError
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import archive, archive_transfer, rule_replay
from .backup import (
    FULL_BACKUP,
    PORTABLE_BACKUP,
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from .battery_comparison import BatteryModel
from .config_flow import (
    _OPTIONS_SCHEMA,
    PANEL_CORE_SCHEMA,
    _load_options_error,
    pv_sources_error,
)
from .const import (
    CONF_BATTERY_SOC,
    CONF_PV_POWER,
    DOMAIN,
    MAX_SAMPLE_AGE,
)
from .cost_storage import CostUnavailableError
from .energy_costs import COST_HISTORY_SCHEMA
from .formula import DEFAULT_FORMULA_DECIMALS, MAX_FORMULA_DECIMALS
from .learning import export_learning, restore_learning, validate_learning
from .load_management import GRID_LIMITS, PHASES, TARIFF, WALLBOX, WALLBOX_RULE_TARGET
from .outputs import check_outputs
from .readings import HOUSE_SOURCES, pv_sources
from .runtime_metrics import RULE_KEYS
from .solar_forecast import (
    FORECAST_PROVIDERS,
    SWISS_SOLAR,
    SolarForecast,
    forecast_entries,
    rule_age,
    run_for_sensor,
)
from .tariff_source import async_fetch_prices
from .vse_source import async_catalog
from .vse_tariffs import ZONE, Book, TariffError
from .workspace import (
    CALCULATION_UNITS,
    PHASE_WARNING,
    VSE_SETTINGS,
    WORKSPACE,
    evaluate_draft_condition,
    valid_tariff_url,
    validate_workspace,
    with_input_polarities,
)

if TYPE_CHECKING:
    from .coordinator import OpenHemsCoordinator
    from .load_controller import LoadController

_SAVE_LOCK = f"{DOMAIN}_settings_lock"
_READ = "open_hems/settings"
_SAVE = "open_hems/settings/save"
_IMPORT = "open_hems/settings/import"
_EXPORT = "open_hems/settings/export"
_PREVIEW = "open_hems/settings/preview"
_API_TEST = "open_hems/settings/test_tariff"
@callback
def async_register_settings(hass: HomeAssistant) -> None:
    hass.data[_SAVE_LOCK] = Lock()
    for handler in (
        websocket_savings,
        websocket_replay,
        websocket_supply_response,
        websocket_get,
        websocket_save,
        websocket_export,
        websocket_archive,
        websocket_log,
        websocket_import,
        websocket_preview,
        websocket_tariff,
        websocket_vse_test,
        websocket_vse_status,
        websocket_vse_refresh,
    ):
        websocket_api.async_register_command(hass, handler)


def _coordinator(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
):
    coordinator = hass.data.get(DOMAIN, {}).get(msg["entry"])
    if coordinator is None:
        connection.send_error(
            msg["id"], "not_found", "Open HEMS ist für diesen Eintrag nicht aktiv."
        )
    return coordinator


@websocket_api.websocket_command(
    {
        "type": "open_hems/savings",
        vol.Required("entry"): str,
        vol.Optional("day"): vol.Match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_savings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the monthly history only when the savings dialog is opened."""
    if coordinator := _coordinator(hass, connection, msg):
        zone = ZONE if coordinator.load.vse else dt_util.DEFAULT_TIME_ZONE
        try:
            day = date.fromisoformat(msg["day"]) if "day" in msg else None
            result = await coordinator.energy_costs.async_savings(
                dt_util.utcnow(), zone, day
            )
        except CostUnavailableError:
            connection.send_error(
                msg["id"], "history_unavailable", "Kostenhistorie nicht verfügbar."
            )
            return
        except (ValueError, OverflowError):
            connection.send_error(msg["id"], "invalid_period", "Ungültiges Datum.")
            return
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        "type": "open_hems/rule_replay",
        vol.Required("entry"): str,
        vol.Required("start"): vol.Match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
        vol.Required("end"): vol.Match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
        vol.Optional("rule"): vol.Match(r"^[0-9a-f]{24}$"),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_replay(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Accept only a historical identifier and local dates. No preview or actuator calls."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    zone = ZONE if coordinator.load.vse else dt_util.DEFAULT_TIME_ZONE
    ledger = coordinator.energy_costs
    try:
        start, end = date.fromisoformat(msg["start"]), date.fromisoformat(msg["end"])
        now = dt_util.utcnow()
        frames, shifts = await ledger.async_replay_inputs(start, end, now, zone)
    except CostUnavailableError:
        connection.send_error(
            msg["id"], "history_unavailable", "Kostenhistorie nicht verfügbar."
        )
        return
    except (ValueError, OverflowError):
        connection.send_error(msg["id"], "invalid_period", "Ungültiger Zeitraum.")
        return
    try:
        if "rule" in msg:
            result = await hass.async_add_executor_job(
                rule_replay.simulate, frames, shifts, msg["rule"], zone
            )
            # Count elapsed seconds across local 23- and 25-hour days.
            left = datetime.combine(start, time.min, zone).timestamp()
            right = datetime.combine(
                end + timedelta(days=1), time.min, zone
            ).timestamp()
            if result["seconds"] + 1 < min(now.timestamp(), right) - left:
                result["warnings"].append("partial")
        else:
            result = await hass.async_add_executor_job(
                rule_replay.options, frames, shifts, ledger.replay.labels
            )
    except ValueError as exc:
        reason = "no_history" if str(exc) == "no_history" else "incomplete"
        connection.send_error(msg["id"], reason, "Keine passende Messreihe.")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        "type": "open_hems/island/respond",
        vol.Required("entry"): str,
        vol.Required("request"): str,
        vol.Required("approve"): bool,
    }
)
@websocket_api.require_admin
@callback
def websocket_supply_response(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    coordinator = _coordinator(hass, connection, msg)
    if coordinator is None:
        return
    ok = coordinator.load.notifications.respond(
        msg["request"], msg["approve"], dt_util.utcnow()
    )
    connection.send_result(msg["id"], {"accepted": ok})


def _revision(entry: ConfigEntry) -> str:
    encoded = dumps([dict(entry.data), dict(entry.options)], sort_keys=True)
    return sha256(encoded.encode()).hexdigest()


def formula_readouts(coordinator: OpenHemsCoordinator) -> dict:
    """Read completed operands only for the editor of this installation."""
    return {
        key: {
            **window.status(),
            "value": coordinator.data.get(f"formula_{key}"),
            "error": error.code
            if (error := coordinator.formula_errors.get(key))
            else None,
        }
        for key, window in coordinator.measurements.windows.items()
    }


def _snapshot(entry: ConfigEntry, hass: HomeAssistant | None = None) -> dict:
    forecast_sensors = (
        [
            item.entity_id
            for item in er.async_get(hass).entities.values()
            if item.domain == "sensor" and item.platform in FORECAST_PROVIDERS
        ]
        if hass
        else []
    )
    return {
        "title": entry.title,
        "revision": _revision(entry),
        "data": deepcopy(dict(entry.data)),
        "options": deepcopy(dict(entry.options)),
        "phase_warning": PHASE_WARNING,
        "forecast_solar_entries": forecast_entries(hass) if hass else [],
        "notify_services": sorted(
            "notify." + key
            for key in hass.services.async_services().get("notify", {})
            if key != "send_message"
        )
        if hass
        else [],
        "log_timezone": str(dt_util.DEFAULT_TIME_ZONE),
        "battery_rules_supported": True,
        "independent_battery_rules": True,
        "formulas_supported": True,
        "formula_readouts": formula_readouts(coordinator)
        if hass and (coordinator := hass.data.get(DOMAIN, {}).get(entry.entry_id))
        else {},
        "formula_decimals": {
            "default": DEFAULT_FORMULA_DECIMALS,
            "maximum": MAX_FORMULA_DECIMALS,
        },
        "energy_costs_supported": True,
        "vse_tariffs_supported": True,
        "wallbox_rule_target": WALLBOX_RULE_TARGET,
        "flat_rules_supported": True,
        "battery_rule_priorities_supported": True,
        # Bind shortcuts to this installation's registered entities, including
        # renamed sensors. Conditions keep the standard entity format.
        "rule_estimate_entities": {
            key: entity_id
            for key in RULE_KEYS
            if hass
            and (
                entity_id := er.async_get(hass).async_get_entity_id(
                    "sensor", DOMAIN, f"{entry.entry_id}_{key}"
                )
            )
            and hass.states.get(entity_id) is not None
        },
        "pv_dispatch_supported": True,
        "rule_forecast_age_seconds": rule_age(
            entry.options.get(WORKSPACE, {})
        ).total_seconds(),
        "rule_forecast_entities": forecast_sensors,
        "rule_forecast_runs": {
            sensor: run
            for sensor in forecast_sensors
            if (run := run_for_sensor(hass, sensor))
        }
        if hass
        else {},
        "rule_calculation_units": CALCULATION_UNITS,
        "rule_sample_age_seconds": MAX_SAMPLE_AGE.total_seconds(),
    }


def _only_battery_control_changed(previous: dict, updated: dict) -> bool:
    old_workspace = previous.get(WORKSPACE, {})
    old_rules = old_workspace.get("battery_rules", [])
    new_rules = updated[WORKSPACE].get("battery_rules", [])
    if len(old_rules) != len(new_rules) or not any(
        rule["enabled"] for rule in old_rules
    ):
        return False
    if any(rule["enabled"] and rule["action"] == "dispatch" for rule in old_rules):
        return False
    for old, new in zip(old_rules, new_rules, strict=True):
        if old == new:
            continue
        if old["action"] not in {"release", "charge_limit"} or any(
            old.get(k) != new.get(k)
            for k in (
                "action",
                "id",
                "enabled",
                "priority",
                "conditions",
                "logic",
                "start_time",
                "end_time",
                "tariff_window",
                "upper_soc",
            )
        ):
            return False
    return updated == {
        **previous,
        WORKSPACE: {**old_workspace, "battery_rules": new_rules},
    }


def _phase_mapping(load: dict, grid: dict, voltage: dict) -> tuple:
    return (
        load.get("switch"),
        tuple((p, grid.get(p), voltage.get(p)) for p in PHASES),
        tuple(
            sorted(
                (row["phase"], row.get("current"), row.get("output"))
                for row in load["phases"]
            )
        ),
    )


def _validate_forecasts(
    hass: HomeAssistant,
    entry: ConfigEntry,
    forecasts: list[dict],
    preparing_import: bool,
) -> None:
    """Reject unrelated entries and avoid counting a Swiss roof twice."""
    configured = SolarForecast(hass, {}, forecasts)
    registry = er.async_get(hass)
    selected = {row["entry"] for row in forecasts if "entry" in row}
    previous = {
        row.get("entry")
        for row in entry.options.get(WORKSPACE, {}).get("forecasts", [])
    }
    sources = []
    for source in forecasts:
        sensors = configured.entities(source)
        if entry_id := source.get("entry"):
            provider = hass.config_entries.async_get_entry(entry_id)
            if (provider and provider.domain not in FORECAST_PROVIDERS) or (
                not provider
                and entry_id not in previous
                and not any(sensors.values())
                and not preparing_import
            ):
                raise vol.Invalid("PV-Prognosen: Unbekannter Prognoseeintrag")
        else:
            for entity_id in sensors.values():
                sensor = registry.async_get(entity_id) if entity_id else None
                if (
                    sensor
                    and sensor.platform == SWISS_SOLAR
                    and sensor.config_entry_id in selected
                ):
                    raise vol.Invalid(
                        "PV-Prognosen: Dieselbe Anlage ist in mehreren Quellen enthalten. "
                        "Swiss Solar Forecast enthält bereits alle Dachflächen."
                    )
        sources.extend(entity for entity in sensors.values() if entity)
    if len(sources) != len(set(sources)):
        raise vol.Invalid(
            "PV-Prognosen: Dieselbe Entität ist in mehreren Quellen enthalten"
        )


def _validated(
    entry: ConfigEntry,
    body: dict,
    confirmations: list[str],
    hass: HomeAssistant | None = None,
    *,
    preparing_import: bool = False,
) -> tuple[dict, dict]:
    core = {**entry.data, **PANEL_CORE_SCHEMA(body["data"])}
    for key in PANEL_CORE_SCHEMA.schema:
        name = key.schema
        if name not in body["data"] and isinstance(key, vol.Optional):
            core.pop(name, None)
    sources = pv_sources(core)
    if sources == pv_sources(entry.data):
        # A representation change alone must not reload the integration.
        if CONF_PV_POWER in entry.data:
            core[CONF_PV_POWER] = entry.data[CONF_PV_POWER]
        else:
            core.pop(CONF_PV_POWER, None)
    elif error := pv_sources_error(hass, sources):
        raise vol.Invalid(_OPTION_ERRORS[error])

    raw_options = body["options"]
    configured = {key: value for key, value in raw_options.items() if key != WORKSPACE}
    sections = _OPTIONS_SCHEMA(configured)
    options = {**entry.options, **sections}
    raw_workspace = raw_options.get(WORKSPACE, {})
    if not isinstance(raw_workspace, dict):
        raise vol.Invalid("Konfiguration der Regeln prüfen.")
    legacy = raw_workspace.get("battery_cycle", {})
    if (
        isinstance(legacy, dict)
        and legacy.get("enabled")
        and "after_upper_soc_mode" not in legacy
        and not preparing_import
    ):
        selector = (
            hass.states.get(legacy.get("mode_entity"))
            if hass and isinstance(legacy.get("mode_entity"), str)
            else None
        )
        supported = selector.attributes.get("options") if selector else None
        if supported and "automatic" in supported:
            raw_workspace = {
                **raw_workspace,
                "battery_cycle": {**legacy, "after_upper_soc_mode": "automatic"},
            }
    workspace = validate_workspace(
        raw_workspace,
        options,
        core=core,
        require_phase_confirmation=not preparing_import,
    )
    if hass:
        registry = er.async_get(hass)
        flow = workspace.get("energy_flow", {})
        meters = tuple(
            flow[key] for key in (*HOUSE_SOURCES.values(), "inverter_dc") if key in flow
        )
        if flow != entry.options.get(WORKSPACE, {}).get(
            "energy_flow"
        ) and pv_sources_error(hass, meters):
            raise vol.Invalid(
                "Energiefluss · Leistungssensoren in W, kW oder MW wählen."
            )
        excluded = tuple(workspace.get("profile_exclusions", []))
        previous_exclusions = entry.options.get(WORKSPACE, {}).get(
            "profile_exclusions", []
        )
        if set(excluded) != set(previous_exclusions) and pv_sources_error(
            hass, excluded
        ):
            raise vol.Invalid(
                "Verbrauchsprofil · Leistungssensoren in W, kW oder MW wählen."
            )
        for entity_id in (*meters, *excluded):
            source = registry.async_get(entity_id)
            if (
                source
                and source.platform == DOMAIN
                and source.config_entry_id == entry.entry_id
            ):
                raise vol.Invalid(
                    "Energiefluss · Externe Messwerte wählen, um eine Rückkopplung zu vermeiden."
                )
        for formula in workspace["formulas"]:
            entities = [t["entity"] for t in formula["tokens"] if t["kind"] == "entity"]
            if soc := formula.get("window", {}).get(CONF_BATTERY_SOC):
                entities.append(soc)
            for entity_id in entities:
                source = registry.async_get(entity_id)
                if (
                    source
                    and source.domain == Platform.SENSOR
                    and source.platform == DOMAIN
                    and "_formula_" in source.unique_id
                ):
                    raise vol.Invalid(
                        f"{formula['name']} · Wähle die ursprünglichen Messentitäten für die Formel."
                    )
    forecasts = workspace["forecasts"]
    if hass and forecasts:
        _validate_forecasts(hass, entry, forecasts, preparing_import)
    old = entry.options.get(WORKSPACE, {})
    cycle = workspace["battery_cycle"]
    selector = (
        hass.states.get(cycle["mode_entity"])
        if hass and cycle.get("mode_entity")
        else None
    )
    supported = selector.attributes.get("options") if selector else None
    if isinstance(supported, (list, tuple)) and supported:
        for rule in workspace.get("battery_rules", ()):
            if not rule["enabled"]:
                continue
            if rule["action"] == "mode" and rule["target"] not in supported:
                raise vol.Invalid(
                    f"{rule['name']} · Der Selektor unterstützt diese Betriebsart nicht."
                )
            if rule["action"] == "charge_limit" and rule[
                "after_upper_soc_mode"
            ] not in ("unchanged", *supported):
                raise vol.Invalid(
                    f"{rule['name']} · Der Selektor unterstützt die Betriebsart nach der Ladegrenze nicht."
                )
    tariff = options[TARIFF]
    mode = workspace["tariff_mode"]
    if mode in ("weekly", "off", "sensor"):
        tariff.pop("price_url", None)
    if mode in ("weekly", "off", "api"):
        tariff.pop("price_source", None)
    if mode == "api" and not tariff.get("price_url"):
        raise vol.Invalid("Stromtarife: HTTPS-URL der API angeben")
    if mode == "sensor" and not tariff.get("price_source"):
        raise vol.Invalid("Stromtarife: Tarif-Entität wählen")
    live_tariff = tariff if mode != "vse" else {
        key: value for key, value in tariff.items() if key not in ("price_url", "price_source")
    }
    if error := _load_options_error(
        options[GRID_LIMITS], options[WALLBOX], live_tariff
    ):
        raise vol.Invalid(_OPTION_ERRORS[error])
    old_loads = {load["id"]: load for load in old.get("loads", [])}
    for load in workspace["loads"]:
        if load["mode"] != "asymmetric":
            load["phase_confirmed"] = False
            continue
        previous = old_loads.get(load["id"], {})
        old_confirmed = previous.get("mode") == "asymmetric" and previous.get(
            "phase_confirmed"
        )
        changed = not old_confirmed or (
            _phase_mapping(load, options[GRID_LIMITS], workspace["voltage"])
            != _phase_mapping(
                previous, entry.options.get(GRID_LIMITS, {}), old.get("voltage", {})
            )
        )
        changed |= any(
            workspace.get("island", {}).get(field, {})
            != old.get("island", {}).get(field, {})
            for field in ("currents", "voltage")
        )
        if changed:
            if preparing_import:
                load["phase_confirmed"] = False
            elif load["id"] not in confirmations:
                raise vol.Invalid(PHASE_WARNING)
    options[WORKSPACE] = workspace
    if hass:
        check_outputs(hass, entry.entry_id, options)
    return core, options


_OPTION_ERRORS = {
    "duplicate_pv_source": "PV-Erzeugung: Jede Entität darf nur einmal gewählt werden.",
    "invalid_pv_unit": "PV-Erzeugung: Einen Leistungssensor in Watt oder Kilowatt wählen.",
    "invalid_number": "Ungültiger Zahlenwert in der Konfiguration",
    "grid_inputs": "Zuleitung: L1 oder L1–L3 mit eindeutigen Sensoren zuordnen. Reserve kleiner als Hauptsicherung wählen.",
    "grid_control": "Zuleitung: Strommessung und Vorzeichen für die Laststeuerung bestätigen.",
    "shared_switch": "Ein Schalter ist mehreren Laststeuerungen zugeordnet.",
    "wallbox_inputs": "Ladestation: Ladefreigabe, Ladeanforderung, Sollwert, Phasenströme und Stromgrenzen prüfen.",
    "tariff_source": "Stromtarife: eine gültige Preisquelle auswählen.",
}
_CONFIGURATION = {vol.Required("data"): dict, vol.Required("options"): dict}
_CONFIG_MESSAGE = {
    vol.Required("entry"): str,
    vol.Required("configuration"): _CONFIGURATION,
    vol.Optional("confirmations", default=list): [str],
}


def _validation_error(exc: Exception) -> tuple[str, dict[str, Any]]:
    """Describe an invalid profile using its visible position in the editor."""
    if isinstance(exc, vol.Invalid):
        if getattr(exc, "error_type", None) in (
            "morning_reserve",
            "morning_period",
            "morning_capacity",
            "morning_source",
        ):
            return str(exc), {
                "translation_domain": DOMAIN,
                "translation_key": exc.error_type,
            }
        match exc.path:
            case ["formulas", int(index), "window", *_]:
                return (
                    f"Wirkungsgrad → Formel {index + 1} · Messdauer, SOC-Differenz, SOC-Grenzen und Entitäten prüfen.",
                    {
                        "translation_domain": DOMAIN,
                        "translation_key": "formula_window",
                        "translation_placeholders": {"formula": str(index + 1)},
                    },
                )
            case ["battery_cycle", "discharge_profiles", int(index), "name"]:
                key = "discharge_profile_name"
                hint = "Gib einen Profilnamen mit 1 bis 100 Zeichen ein."
            case ["battery_cycle", "discharge_profiles", int(index), "watts"]:
                key = "discharge_profile_watts"
                hint = "Gib eine maximale Entladeleistung von 1 bis 1’000’000 W ein."
            case _:
                return str(exc), {}
        return f"Batterie → Entladeprofil {index + 1} · {hint}", {
            "translation_domain": DOMAIN,
            "translation_key": key,
            "translation_placeholders": {"profile": str(index + 1)},
        }
    return str(exc), {}


@websocket_api.websocket_command({"type": _READ, vol.Required("entry"): str})
@websocket_api.require_admin
@callback
def websocket_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    if coordinator := _coordinator(hass, connection, msg):
        connection.send_result(msg["id"], _snapshot(coordinator.entry, hass))


@websocket_api.websocket_command(
    {
        "type": _SAVE,
        **_CONFIG_MESSAGE,
        vol.Required("revision"): str,
        vol.Optional("cost_history"): dict,
        vol.Optional("learning"): dict,
        vol.Optional("archive"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    async with hass.data[_SAVE_LOCK]:
        coordinator = _coordinator(hass, connection, msg)
        if coordinator is None:
            return
        entry = coordinator.entry
        if msg["revision"] != _revision(entry):
            connection.send_error(
                msg["id"],
                "conflict",
                "Die Konfiguration hat sich geändert. Bitte neu laden.",
            )
            return
        try:
            transfer = None
            if "archive" in msg:
                transfer = archive_transfer.lookup(
                    hass,
                    (entry.entry_id, connection.user.id),
                    msg["revision"],
                    msg["archive"],
                )
                archive.require(
                    transfer.mode == "ready"
                    and "cost_history" not in msg
                    and ("learning" in msg) == ("learning" in transfer.selected)
                )
            history = (
                COST_HISTORY_SCHEMA(msg["cost_history"])
                if "cost_history" in msg
                else None
            )
            core, options = _validated(
                entry, msg["configuration"], msg["confirmations"], hass
            )
            if transfer and transfer.model is not None:
                workspace = options[WORKSPACE]
                model = BatteryModel.from_workspace(workspace)
                if (
                    not model
                    or asdict(model) != transfer.model
                    or not any(
                        load["enabled"]
                        and load["mode"] != "pv"
                        and load.get("cost_reference_time")
                        for load in workspace.get("loads", [])
                    )
                ):
                    raise vol.Invalid(
                        "Lasten oder Vergleichsbatterie passen nicht zum Minutenpuffer."
                    )
            learning = (
                validate_learning(msg["learning"], options[WORKSPACE])
                if "learning" in msg
                else None
            )
        except (ValueError, TypeError, KeyError, OverflowError, vol.Invalid) as exc:
            message, details = _validation_error(exc)
            connection.send_error(msg["id"], "invalid_config", message, **details)
            return
        previous_data, previous_options = dict(entry.data), dict(entry.options)
        changed = hass.config_entries.async_update_entry(
            entry, data=core, options=options
        )
        if (
            changed
            and transfer is None
            and history is None
            and learning is None
            and core == previous_data
            and _only_battery_control_changed(previous_options, options)
            and await coordinator.load.async_apply_battery_rules(
                options[WORKSPACE]["battery_rules"]
            )
        ):
            # Hot edits bypass the reload that normally versions the rule inputs.
            coordinator.energy_costs.replay = rule_replay.ReplayInputs(
                coordinator.load.workspace
            )
            connection.send_result(msg["id"], _snapshot(entry, hass))
            return
        if changed and not await hass.config_entries.async_reload(entry.entry_id):
            hass.config_entries.async_update_entry(
                entry, data=previous_data, options=previous_options
            )
            await hass.config_entries.async_reload(entry.entry_id)
            connection.send_error(
                msg["id"],
                "reload_failed",
                "Open HEMS konnte die Konfiguration nicht laden. Die vorherige Konfiguration wurde gespeichert.",
            )
            return
        if history is not None or transfer is not None:
            active = hass.data[DOMAIN][entry.entry_id]
            success = (
                await archive_transfer.restore(hass, active, transfer)
                if transfer
                else await active.energy_costs.async_restore_history(history)
            )
            if not success:
                if changed:
                    hass.config_entries.async_update_entry(
                        entry, data=previous_data, options=previous_options
                    )
                    await hass.config_entries.async_reload(entry.entry_id)
                connection.send_error(
                    msg["id"],
                    "cost_history_save_failed",
                    "Die Sicherung konnte nicht übernommen werden."
                    if transfer
                    else "Die Kostenhistorie konnte nicht gespeichert werden.",
                )
                return
            active.async_set_updated_data(
                {**active.data, **active.energy_costs.lifetime_values()}
            )
        if transfer:
            transfer.discard(hass)
        if learning is not None:
            restore_learning(hass.data[DOMAIN][entry.entry_id], learning)
        if changed:
            previous = {
                formula["id"]
                for formula in previous_options.get(WORKSPACE, {}).get("formulas", ())
            }
            current = {formula["id"] for formula in options[WORKSPACE]["formulas"]}
            registry = er.async_get(hass)
            for formula_id in previous - current:
                if entity_id := registry.async_get_entity_id(
                    "sensor", DOMAIN, f"{entry.entry_id}_formula_{formula_id}"
                ):
                    registry.async_remove(entity_id)
        connection.send_result(msg["id"], _snapshot(entry, hass))


@websocket_api.websocket_command(
    {
        "type": "open_hems/settings/log",
        vol.Required("entry"): str,
        vol.Required("start"): vol.All(str, vol.Length(max=16)),
        vol.Required("end"): vol.All(str, vol.Length(max=16)),
        vol.Required("after"): vol.All(int, vol.Range(min=0, max=2**53 - 1)),
        vol.Optional("through", default=0): vol.All(int, vol.Range(min=0, max=2**53 - 1)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_log(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Read one page from this entry without re-evaluating the rules."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    try:
        result = await coordinator.load.log.page(
            msg["start"], msg["end"], msg["after"], msg.get("through", 0)
        )
    except CostUnavailableError:
        connection.send_error(msg["id"],"history_unavailable","Kostenhistorie nicht verfügbar.")
        return
    except (ValueError, OverflowError):
        connection.send_error(msg["id"], "invalid_period", "Ungültiger Zeitraum.")
        return
    if result is None:
        connection.send_error(msg["id"], "log_unavailable", "Protokoll nicht verfügbar.")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        "type": _EXPORT,
        vol.Required("entry"): str,
        vol.Optional("include_entities", default=True): bool,
        vol.Optional("include_cost_history", default=False): bool,
        vol.Optional("include_learning", default=False): bool,
    }
)
@websocket_api.require_admin
@callback
def websocket_export(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Return the saved settings with IDs or portable placeholders."""
    if (coordinator := _coordinator(hass, connection, msg)) is None:
        return
    if msg.get("include_cost_history") and not coordinator.energy_costs.store.available:
        connection.send_error(
            msg["id"], "history_unavailable", "Kostenhistorie nicht verfügbar."
        )
        return
    try:
        result = _export_snapshot(coordinator, msg)
    except (ValueError, vol.Invalid):
        connection.send_error(
            msg["id"], "unsafe_export", "Tarif-URLs und Zugangsdaten prüfen."
        )
        return
    connection.send_result(msg["id"], result)


def _export_snapshot(coordinator: OpenHemsCoordinator, msg: dict) -> dict:
    entry = coordinator.entry
    archive.require(
        not msg.get("include_cost_history") or coordinator.energy_costs.store.available
    )
    configuration = {"data": dict(entry.data), "options": dict(entry.options)}
    archive.check_public(configuration)
    include_entities = msg["include_entities"]
    return {
        "format": DOMAIN,
        "version": FULL_BACKUP if include_entities else PORTABLE_BACKUP,
        "configuration": configuration
        if include_entities
        else portable_configuration(configuration),
        **(
            {"learning": export_learning(coordinator)}
            if msg.get("include_learning")
            else {}
        ),
        **(
            {"cost_history": coordinator.energy_costs.export_history()}
            if msg.get("include_cost_history")
            else {}
        ),
    }


@websocket_api.websocket_command(
    {
        "type": "open_hems/settings/archive",
        vol.Required("entry"): str,
        vol.Required("revision"): str,
        vol.Required("action"): vol.In(
            ("download", "upload", "chunk", "prepare", "discard")
        ),
        vol.Optional("token"): str,
        vol.Optional("offset"): vol.All(int, vol.Range(min=0, max=archive.MAX_SIZE)),
        vol.Optional("data"): vol.All(str, vol.Length(max=archive.CHUNK * 4 // 3)),
        vol.Optional("include_entities", default=True): bool,
        vol.Optional("include_cost_history", default=False): bool,
        vol.Optional("include_learning", default=False): bool,
        vol.Optional("analysis", default=False): bool,
        vol.Optional("log", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_archive(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    async with hass.data[_SAVE_LOCK]:
        coordinator = _coordinator(hass, connection, msg)
        if coordinator is None:
            return
        revision = _revision(coordinator.entry)
        if msg["revision"] != revision:
            connection.send_error(msg["id"], "conflict", "Konfiguration neu laden.")
            return
        action = msg["action"]
        owner = (msg["entry"], connection.user.id)
        transfer = None
        try:
            if msg.get("analysis"):
                msg["include_cost_history"] = True
            if action in ("upload", "download"):
                transfer = await archive_transfer.begin(hass, owner, revision, action)
                if action == "download":
                    await archive_transfer.export(
                        hass, coordinator, transfer, msg, _export_snapshot
                    )
                result = {
                    "token": transfer.token,
                    "size": transfer.size,
                    "chunk": archive.CHUNK,
                }
            else:
                transfer = archive_transfer.lookup(hass, owner, revision, msg["token"])
                if action == "chunk":
                    archive.require(transfer.offset == msg["offset"])
                    result = await hass.async_add_executor_job(
                        transfer.chunk, msg.get("data")
                    )
                    if transfer.mode == "download" and transfer.offset == transfer.size:
                        transfer.discard(hass)
                elif action == "prepare":
                    archive.require(
                        transfer.mode == "upload" and transfer.offset == msg["offset"]
                    )
                    selected = {
                        k
                        for k in ("cost_history", "learning", "analysis", "log")
                        if msg.get(k) or msg.get("include_" + k)
                    }
                    backup, transfer.model = await hass.async_add_executor_job(
                        archive.prepare, transfer.path, transfer.stage, selected
                    )
                    transfer.selected = selected
                    transfer.mode = "ready"
                    result = {
                        "backup": backup,
                        "sections": {key: True for key in selected},
                        "token": transfer.token,
                    }
                else:
                    transfer.discard(hass)
                    result = {}
        except (
            AttributeError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            OverflowError,
            RuntimeError,
            OSError,
            sqlite3.Error,
            BadZipFile,
            struct.error,
            zlib.error,
            vol.Invalid,
        ):
            # Do not expose paths, archive contents or parser exceptions.
            if transfer:
                transfer.discard(hass)
            connection.send_error(msg["id"], "archive_error", "Open HEMS ZIP")
            return
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        "type": _IMPORT,
        vol.Required("entry"): str,
        vol.Required("revision"): str,
        vol.Required("backup"): {
            vol.Required("format"): DOMAIN,
            vol.Required("version"): vol.In((FULL_BACKUP, PORTABLE_BACKUP)),
            vol.Required("configuration"): _CONFIGURATION,
            vol.Optional("cost_history"): dict,
            vol.Optional("learning"): dict,
        },
        vol.Optional("remap", default=False): bool,
        vol.Optional("assignments"): {str: str},
        vol.Optional("discarded", default=list): [str],
    }
)
@websocket_api.require_admin
@callback
def websocket_import(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Validate a backup and return an editable configuration without saving."""
    coordinator = _coordinator(hass, connection, msg)
    if coordinator is None:
        return
    entry = coordinator.entry
    if msg["revision"] != _revision(entry):
        connection.send_error(
            msg["id"],
            "conflict",
            "Die Konfiguration hat sich geändert. Bitte neu laden.",
        )
        return
    backup = msg["backup"]
    configuration = backup["configuration"]
    omitted = []
    try:
        restored_history = (
            {"cost_history": COST_HISTORY_SCHEMA(backup["cost_history"])}
            if "cost_history" in backup
            else {}
        )
        portable = backup["version"] == PORTABLE_BACKUP
        if not portable and msg.get("remap"):
            configuration = portable_configuration(configuration)
            backup = {
                **backup,
                "version": PORTABLE_BACKUP,
                "configuration": configuration,
            }
            portable = True
        if portable:
            if "assignments" not in msg and (
                settings := portable_settings(configuration)
            ):
                connection.send_result(
                    msg["id"], {"backup": backup, "settings": settings}
                )
                return
            configuration, omitted = resolve_portable(
                configuration,
                msg.get("assignments", {}),
                msg.get("discarded", []),
                {entry["id"] for entry in forecast_entries(hass)},
            )
        core, options = _validated(
            entry, configuration, [], hass, preparing_import=True
        )
        if "learning" in backup:
            restored_history["learning"] = validate_learning(
                backup["learning"], options[WORKSPACE]
            )
    except (
        AttributeError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        vol.Invalid,
    ) as exc:
        message, details = _validation_error(exc)
        connection.send_error(msg["id"], "invalid_config", message, **details)
        return
    connection.send_result(
        msg["id"],
        {
            **_snapshot(entry, hass),
            "data": core,
            "options": options,
            "omitted": omitted,
            **restored_history,
        },
    )


def _draft_condition_settings(
    load: LoadController, raw_options: dict, now: datetime, local: datetime
) -> tuple[dict, float | None, bool | None]:
    """Extract inputs and tariffs even while a draft rule cannot be saved."""
    raw = raw_options.get(WORKSPACE, {})
    if not isinstance(raw, dict):
        return {}, None, None
    points = raw.get("points", [])
    config = with_input_polarities(
        {
            "points": [
                row
                for row in points
                if isinstance(row, dict)
                and isinstance(row.get("entity"), str)
                and row.get("kind") == "input"
                and isinstance(row.get("active_on"), bool)
            ]
            if isinstance(points, list)
            else [],
        }
    )
    try:
        tariff = _OPTIONS_SCHEMA({TARIFF: raw_options.get(TARIFF, {})})[TARIFF]
        tariff_work = validate_workspace(
            {key: raw[key] for key in ("tariff_mode", "weekly", "vse") if key in raw},
            {},
        )
    except vol.Invalid:
        return config, None, None
    price, window, config["current_tariff_level"] = load.preview_tariff(
        tariff_work, tariff, now, local
    )
    return config, price, window


@websocket_api.websocket_command(
    {
        "type": _PREVIEW,
        **_CONFIG_MESSAGE,
        vol.Optional("condition_checks"): vol.All([dict], vol.Length(max=44000)),
    }
)
@websocket_api.require_admin
@callback
def websocket_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    coordinator = _coordinator(hass, connection, msg)
    if coordinator is None:
        return
    now = dt_util.utcnow()
    checks = msg.get("condition_checks")
    rows, error, details = [], None, {}
    try:
        core, options = _validated(
            coordinator.entry, msg["configuration"], msg["confirmations"], hass
        )
    except (ValueError, TypeError, KeyError, vol.Invalid) as exc:
        error, details = _validation_error(exc)
        if checks is None:
            connection.send_error(msg["id"], "invalid_config", error, **details)
            return
    else:
        rows = coordinator.load.preview(options[WORKSPACE], options, now, core=core)
    if checks is None:
        connection.send_result(msg["id"], rows)
        return
    local = dt_util.as_local(now)
    if error is None:
        config = with_input_polarities(options[WORKSPACE])
        price, window, config["current_tariff_level"] = coordinator.load.preview_tariff(
            config, options[TARIFF], now, local
        )
        config = coordinator.load.morning_context(config, now)
    else:
        config, price, window = _draft_condition_settings(
            coordinator.load, msg["configuration"]["options"], now, local
        )
    config.update(
        supply=coordinator.load.supply.state,
        tariff_paused=coordinator.load.supply.paused,
    )
    connection.send_result(
        msg["id"],
        {
            "conditions": [
                evaluate_draft_condition(hass, config, draft, now, local, price, window)
                for draft in checks
            ],
            "rows": rows,
            "error": error,
            **details,
        },
    )


@websocket_api.websocket_command(
    {"type": _API_TEST, vol.Required("entry"): str, vol.Required("url"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_tariff(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    if not _coordinator(hass, connection, msg):
        return
    if not valid_tariff_url(msg["url"]):
        connection.send_error(
            msg["id"],
            "invalid_url",
            "Eine gültige HTTPS-URL ohne Anmeldedaten angeben.",
        )
        return
    try:
        slots = await async_fetch_prices(hass, msg["url"].strip())
    except (ClientError, TimeoutError, ValueError, RecursionError):
        connection.send_error(
            msg["id"],
            "tariff_failed",
            "Die API liefert keine gültigen Preisintervalle.",
        )
        return
    now = dt_util.utcnow()
    connection.send_result(
        msg["id"],
        {
            "count": len(slots),
            "price": next(
                (slot.price for slot in slots if slot.start <= now < slot.end), None
            ),
            "from": slots[0].start.isoformat(),
            "until": slots[-1].end.isoformat(),
        },
    )


@websocket_api.websocket_command({
    "type": "open_hems/settings/vse_test",
    vol.Required("entry"): str,
    vol.Required("configuration"): VSE_SETTINGS,
})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_vse_test(hass, connection, msg):
    """Discover source products and validate selected price components."""
    if not _coordinator(hass, connection, msg):
        return
    config = msg["configuration"]
    try:
        catalog = await async_catalog(hass, config.get("url", ""))
        result = await hass.async_add_executor_job(catalog.describe)
    except (ClientError, TimeoutError, ValueError, RecursionError) as error:
        connection.send_error(msg["id"], "vse_failed",
                              str(error) if isinstance(error, TariffError)
                              else "Die Quelle liefert kein gültiges VSE-Tarifdokument.")
        return
    if config.get("operator") == catalog.number and config.get("vat") and config.get("components"):
        try:
            rows = await hass.async_add_executor_job(catalog.selected, config)
            if config["vat"] == "net" and "vat_rate" not in config:
                raise TariffError("MWST-Satz für Nettopreise angeben.")
            await hass.async_add_executor_job(Book, rows, config)
        except TariffError as error:
            result["selection_error"] = str(error)
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({"type": "open_hems/settings/vse_status", vol.Required("entry"): str})
@websocket_api.require_admin
@callback
def websocket_vse_status(hass, connection, msg):
    """Return the saved source's status and price forecast."""
    if (coordinator := _coordinator(hass, connection, msg)) is not None:
        source = coordinator.load.vse
        result = source.status(dt_util.utcnow()) if source else None
        if result and source.catalog:
            result["catalog"] = source.describe_catalog()
        connection.send_result(msg["id"], result)


@websocket_api.websocket_command({"type": "open_hems/settings/vse_refresh", vol.Required("entry"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_vse_refresh(hass, connection, msg):
    """Refresh the confirmed configuration without changing draft settings."""
    if (coordinator := _coordinator(hass, connection, msg)) is not None:
        if (source := coordinator.load.vse) is None:
            connection.send_error(msg["id"], "vse_inactive", "Zuerst die VSE-Konfiguration speichern.")
            return
        await source.async_refresh(force=True)
        result = source.status(dt_util.utcnow())
        if source.catalog:
            result["catalog"] = source.describe_catalog()
        connection.send_result(msg["id"], result)
