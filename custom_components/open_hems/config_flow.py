"""Set up or reconfigure the Home Assistant entity mappings."""

from __future__ import annotations

from math import isfinite
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SIGN,
    CONF_BATTERY_SOC,
    CONF_EXPORT_LIMIT,
    CONF_FORECAST_POWER,
    CONF_FORECAST_REMAINING,
    CONF_GRID_POWER,
    CONF_GRID_SIGN,
    CONF_NOTIFY_ENABLED,
    CONF_PV_POWER,
    CONF_WASHER_MIN_WINDOW,
    CONF_WASHER_POWER,
    DEFAULT_EXPORT_LIMIT,
    DOMAIN,
)
from .load_management import (
    DEFAULT_CHARGE_MAX,
    DEFAULT_CHARGE_MIN,
    DEFAULT_FUSE,
    DEFAULT_RESERVE,
    DEFAULT_TARIFF_MINUTES,
    GRID_LIMITS,
    PHASES,
    TARIFF,
    WALLBOX,
)
from .outputs import OutputConflict, check_outputs
from .readings import POWER_TO_WATTS, pv_sources
from .workspace import (
    WORKSPACE,
    valid_tariff_url,
    validate_battery_sources,
    validate_cost_source,
    validate_workspace,
)

_SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
_PV_SENSORS = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", multiple=True)
)
_SWITCH = selector.EntitySelector(selector.EntitySelectorConfig(domain="switch"))
_SWITCHES = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="switch", multiple=True)
)
_REQUEST = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["binary_sensor", "input_boolean"])
)
_AMP_SETPOINT = selector.EntitySelector(selector.EntitySelectorConfig(domain="number"))


def _number_selector(
    minimum: float, maximum: float, step: float, unit: str
) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


_SETUP_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_PV_POWER): _PV_SENSORS,
        vol.Optional(CONF_GRID_POWER): _SENSOR,
        vol.Optional(CONF_BATTERY_POWER): _SENSOR,
        vol.Optional(CONF_BATTERY_SOC): _SENSOR,
        vol.Required(CONF_GRID_SIGN, default=True): bool,
        vol.Required(CONF_BATTERY_SIGN, default=True): bool,
        vol.Required(CONF_EXPORT_LIMIT, default=DEFAULT_EXPORT_LIMIT): _number_selector(
            0, 30000, 100, "W"
        ),
    }
)

# Validate legacy settings on sidebar saves and imports without creating defaults.
PANEL_CORE_SCHEMA = _SETUP_SCHEMA.extend(
    {
        vol.Optional(CONF_PV_POWER): vol.Any(_PV_SENSORS, _SENSOR),
        vol.Optional(CONF_FORECAST_POWER): _SENSOR,
        vol.Optional(CONF_FORECAST_REMAINING): _SENSOR,
        vol.Optional(CONF_WASHER_POWER): _number_selector(100, 10000, 100, "W"),
        vol.Optional(CONF_WASHER_MIN_WINDOW): _number_selector(5, 240, 5, "min"),
        vol.Optional(CONF_NOTIFY_ENABLED): bool,
    }
)
_SETUP_FIELDS = frozenset(key.schema for key in _SETUP_SCHEMA.schema)


def pv_sources_error(
    hass: HomeAssistant | None, sources: tuple[str, ...]
) -> str | None:
    if len(sources) != len(set(sources)):
        return "duplicate_pv_source"
    if hass and any(
        (state := hass.states.get(entity)) is not None
        and state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in POWER_TO_WATTS
        for entity in sources
    ):
        return "invalid_pv_unit"
    return None


_OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(GRID_LIMITS, default=dict): section(
            vol.Schema(
                {
                    **{vol.Optional(phase): _SENSOR for phase in PHASES},
                    vol.Required("fuse_a", default=DEFAULT_FUSE): _number_selector(
                        1, 1000, 1, "A"
                    ),
                    vol.Required(
                        "reserve_a", default=DEFAULT_RESERVE
                    ): _number_selector(0, 100, 0.5, "A"),
                    vol.Required("notify", default=True): bool,
                    vol.Required("import_positive", default=False): bool,
                    vol.Optional("shed_switches"): _SWITCHES,
                }
            ),
            {"collapsed": True},
        ),
        vol.Required(WALLBOX, default=dict): section(
            vol.Schema(
                {
                    vol.Optional("enable_switch"): _SWITCH,
                    vol.Optional("current_number"): _AMP_SETPOINT,
                    vol.Optional("request"): _REQUEST,
                    **{vol.Optional(f"ev_{phase}"): _SENSOR for phase in PHASES},
                    vol.Required(
                        "minimum_a", default=DEFAULT_CHARGE_MIN
                    ): _number_selector(1, 100, 1, "A"),
                    vol.Required(
                        "maximum_a", default=DEFAULT_CHARGE_MAX
                    ): _number_selector(1, 100, 1, "A"),
                }
            ),
            {"collapsed": True},
        ),
        vol.Required(TARIFF, default=dict): section(
            vol.Schema(
                {
                    vol.Optional("price_source"): _SENSOR,
                    vol.Optional("price_url"): selector.TextSelector(),
                    vol.Required(
                        "duration_minutes", default=DEFAULT_TARIFF_MINUTES
                    ): _number_selector(15, 1440, 15, "min"),
                    vol.Optional("maximum_price"): _number_selector(
                        -10, 100, 0.001, "CHF/kWh"
                    ),
                }
            ),
            {"collapsed": True},
        ),
    }
)


class OpenHemsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure an Open HEMS installation."""

    VERSION = 7

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> OpenHemsOptionsFlow:
        return OpenHemsOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors = {}
        if user_input is not None:
            if error := pv_sources_error(self.hass, pv_sources(user_input)):
                errors[CONF_PV_POWER] = error
            else:
                return self.async_create_entry(title="Open HEMS", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _SETUP_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        suggested = {**entry.data, CONF_PV_POWER: list(pv_sources(entry.data))}
        errors = {}
        if user_input is not None:
            sources = pv_sources(user_input)
            if sources != pv_sources(entry.data) and (
                error := pv_sources_error(self.hass, sources)
            ):
                errors[CONF_PV_POWER] = error
                suggested = user_input
            else:
                # Fields managed outside this form keep their stored values.
                retained = {
                    key: value
                    for key, value in entry.data.items()
                    if key not in _SETUP_FIELDS
                }
                core = {**retained, **user_input}
                workspace = entry.options.get(WORKSPACE, {})
                cycle = workspace.get("battery_cycle", {})
                costs = workspace.get("energy_costs", {})
                try:
                    validate_battery_sources(cycle, core)
                    validate_cost_source(costs, core)
                    if (
                        workspace.get("battery_rules")
                        or workspace.get("energy_flow")
                        or workspace.get("profile_exclusions")
                        or cycle.get("dispatch")
                        or workspace.get("island", {}).get("mode", "off") != "off"
                    ):
                        validate_workspace(workspace, entry.options, core=core)
                except vol.Invalid as error:
                    errors["base"] = error.error_type or "workspace"
                    suggested = user_input
                else:
                    return self.async_update_reload_and_abort(entry, data=core)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(_SETUP_SCHEMA, suggested),
            errors=errors,
        )


class OpenHemsOptionsFlow(config_entries.OptionsFlowWithReload):
    """Configure service entrance, wallbox and tariffs."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors = {}
        if user_input is not None:
            if load_error := _load_options_error(
                user_input[GRID_LIMITS],
                user_input[WALLBOX],
                user_input[TARIFF],
            ):
                errors["base"] = load_error
            else:
                options = {**self.config_entry.options, **user_input}
                workspace = options.get(WORKSPACE, {})
                try:
                    validate_workspace(workspace, options, core=self.config_entry.data)
                    check_outputs(self.hass, self.config_entry.entry_id, options)
                    old_grid = self.config_entry.options.get(GRID_LIMITS, {})
                    if any(
                        row["mode"] == "asymmetric"
                        for row in workspace.get("loads", [])
                    ) and any(
                        old_grid.get(phase) != options[GRID_LIMITS].get(phase)
                        for phase in PHASES
                    ):
                        raise vol.Invalid("phase mapping changed")
                except OutputConflict:
                    errors["base"] = "output_conflict"
                except vol.Invalid:
                    errors["base"] = "workspace"
                else:
                    return self.async_create_entry(data=options)

        suggested = dict(
            self.config_entry.options if user_input is None else user_input
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(_OPTIONS_SCHEMA, suggested),
            errors=errors,
        )


def _load_options_error(
    grid: dict[str, Any],
    wallbox: dict[str, Any],
    tariff: dict[str, Any],
) -> str | None:
    phases = {phase: grid[phase] for phase in PHASES if grid.get(phase)}
    currents = {
        phase: wallbox[f"ev_{phase}"] for phase in PHASES if wallbox.get(f"ev_{phase}")
    }
    if not all(
        isfinite(value)
        for value in (
            grid["fuse_a"],
            grid["reserve_a"],
            wallbox["minimum_a"],
            wallbox["maximum_a"],
            tariff["duration_minutes"],
            tariff.get("maximum_price", 0),
        )
    ):
        return "invalid_number"
    if phases and (
        tuple(phases) not in (("l1",), PHASES)
        or len(set(phases.values())) != len(phases)
        or grid["reserve_a"] >= grid["fuse_a"]
    ):
        return "grid_inputs"

    shed = set(grid.get("shed_switches", []))
    ev_switch = wallbox.get("enable_switch")
    ev_settings = (
        ev_switch
        or wallbox.get("current_number")
        or wallbox.get("request")
        or currents
    )
    if (shed or ev_settings) and not (phases and grid["import_positive"]):
        return "grid_control"
    if ev_switch in shed:
        return "shared_switch"
    if ev_settings and not (
        ev_switch
        and wallbox.get("current_number")
        and wallbox.get("request")
        and currents
        and currents.keys() <= phases.keys()
        and len(set(currents.values())) == len(currents)
        and set(currents.values()).isdisjoint(phases.values())
        and wallbox["minimum_a"]
        <= min(wallbox["maximum_a"], grid["fuse_a"] - grid["reserve_a"])
    ):
        return "wallbox_inputs"

    url = tariff.get("price_url", "").strip()
    if url and (not valid_tariff_url(url) or tariff.get("price_source")):
        return "tariff_source"
    return None
