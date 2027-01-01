"""Validate and evaluate the equipment and rules configured in the panel."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from functools import lru_cache
from math import isfinite, prod
from operator import eq, ge, gt, le, lt, ne
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_GRID_POWER,
    CONF_PV_POWER,
    MAX_SAMPLE_AGE,
)
from .energy_costs import costs_grid_source
from .formula import MAX_FORMULA_DECIMALS, FormulaError, compile_formula, finite_number
from .formula_measurements import METHODS
from .load_management import (
    GRID_LIMITS,
    PHASES,
    WALLBOX,
    WALLBOX_RULE_TARGET,
    PriceSlot,
)
from .morning_reserve import MORNING_SOURCES
from .readings import (
    BINARY_DOMAINS,
    HOUSE_SOURCES,
    POWER_TO_WATTS,
    fresh,
    input_state,
    pv_sources,
    reading,
)
from .solar_forecast import (
    FORECAST_METRICS,
    FORECAST_PROVIDERS,
    forecast_run,
    rule_age,
    run_for_sensor,
)
from .vse_source import public_https
from .vse_tariffs import KINDS

WORKSPACE = "workspace"
AUTOMATIC_BATTERY_PRIORITY = 10001
VOLTAGE_UNITS = {"V": 1.0, "kV": 1000.0}
FREQUENCY_UNITS = {"Hz": 1.0, "kHz": 1000.0}
COMPARATORS = {"eq": eq, "ne": ne, "lt": lt, "le": le, "gt": gt, "ge": ge}
CONDITION_LOGIC = ("all", "any", "nand", "nor", "xor", "xnor", "one")
CALCULATIONS = ("sum", "difference", "average", "min", "max", "product", "quotient")
CALCULATION_UNITS = {
    **{unit: ("W", factor) for unit, factor in POWER_TO_WATTS.items() if unit},
    "Wh": ("kWh", 0.001),
    "kWh": ("kWh", 1),
    "MWh": ("kWh", 1000),
    "mA": ("A", 0.001),
    "A": ("A", 1),
    "mV": ("V", 0.001),
    **{unit: ("V", factor) for unit, factor in VOLTAGE_UNITS.items()},
    **{unit: ("Hz", factor) for unit, factor in FREQUENCY_UNITS.items()},
}
DEVICE_ACTIONS = {
    "switch": ("turn_on", "turn_off"),
    "number": ("set_value",),
    "select": ("select_option",),
    "button": ("press",),
}
_PHASE_WARNING = (
    "Asymmetrische Steuerung: Die Aussenleiter der Netz-Messpunkte, der "
    "Verbrauchermessung und der Sollwertausgänge müssen physisch übereinstimmen. "
    "L1 muss überall derselbe Aussenleiter sein, ebenso L2 und L3."
)


def bounded(low: float, high: float) -> vol.All:
    return vol.All(vol.Coerce(float), _require_finite, vol.Range(min=low, max=high))


def _require_finite(value: float) -> float:
    if not isfinite(value):
        raise vol.Invalid("Zahlenwert muss endlich sein")
    return value


def domain(*domains: str) -> vol.All:
    return vol.All(cv.entity_id, lambda entity: _check_domain(entity, domains))


def _check_domain(entity: str, domains: tuple[str, ...]) -> str:
    if entity.split(".", 1)[0] not in domains:
        raise vol.Invalid(f"{entity}: erwartet wird {', '.join(domains)}")
    return entity


def text(limit: int) -> vol.All:
    return vol.All(str, str.strip, vol.Length(min=1, max=limit))


_SENSOR = domain("sensor")
_SWITCH = domain("switch")
_NUMBER = domain("number")
_REQUEST = domain("sensor", "binary_sensor", "input_boolean")
_OUTPUT = domain(*DEVICE_ACTIONS)
_ID = vol.Match(r"^[a-zA-Z0-9_-]{1,64}$")
_DURATION = bounded(0, 1440)
_PRIORITY = vol.All(vol.Coerce(int), vol.Range(min=-10000, max=10000))
_AMPS = bounded(0, 1000)
_META = {vol.Required("id"): _ID, vol.Required("name"): text(100)}
_GROUP = vol.Schema(_META)
_POINT = vol.Schema(
    {
        **_META,
        vol.Required("entity"): cv.entity_id,
        vol.Required("kind"): vol.In(("measurement", "input", "output")),
        vol.Optional("active_on"): bool,
        vol.Optional("group"): _ID,
    }
)
_PERMISSION = vol.Schema(
    {
        **_META,
        vol.Required("entity"): domain(*BINARY_DOMAINS),
        vol.Optional("state", default="on"): vol.In(("on", "off")),
        vol.Optional("enabled", default=True): bool,
        vol.Optional("priority", default=10000): _PRIORITY,
        vol.Optional("max_age"): bounded(1, 86400),
    }
)
_FORECAST = vol.Schema(
    {
        **_META,
        vol.Optional("entry"): _ID,
        vol.Optional("power"): _SENSOR,
        vol.Optional("today"): _SENSOR,
        vol.Optional("remaining"): _SENSOR,
        vol.Optional("tomorrow"): _SENSOR,
    }
)
_LOAD = vol.Schema(
    {
        **_META,
        vol.Optional("switch"): _SWITCH,
        vol.Optional("control"): vol.In(
            ("profile", "switch", "watts", "amps", "feed_in")
        ),
        vol.Optional("min_power_w"): bounded(1, 1000000),
        vol.Optional("max_power_w"): bounded(1, 1000000),
        vol.Optional("step_w"): bounded(1, 1000000),
        vol.Optional("output"): _NUMBER,
        vol.Optional("power"): _SENSOR,
        vol.Optional("enabled", default=False): bool,
        vol.Optional("group"): _ID,
        vol.Optional("mode", default="switch"): vol.In(
            ("switch", "symmetric", "asymmetric", "pv")
        ),
        vol.Optional("request"): _REQUEST,
        vol.Optional("common_output"): _NUMBER,
        vol.Optional("phase_confirmed", default=False): bool,
        vol.Optional("minimum", default=0): _AMPS,
        vol.Optional("min_on", default=0): _DURATION,
        vol.Optional("min_off", default=0): _DURATION,
        vol.Optional("override"): vol.In(("on", "off")),
        vol.Optional("override_until"): cv.datetime,
        vol.Optional("cost_energy"): _SENSOR,
        vol.Optional("cost_reference_time"): vol.Match(r"^(?:[01]\d|2[0-3]):[0-5]\d$"),
        vol.Optional("phases", default=list): vol.All(
            [
                {
                    vol.Required("phase"): vol.In(PHASES),
                    vol.Required("maximum"): bounded(0.01, 1000),
                    vol.Optional("current"): _SENSOR,
                    vol.Optional("output"): _NUMBER,
                }
            ],
            vol.Length(max=3),
        ),
    }
)
_CONDITION_READING = {
    vol.Optional("attribute"): text(120),
    vol.Optional("max_age"): bounded(1, 86400),
}
_OPERAND = vol.Schema({vol.Required("entity"): cv.entity_id, **_CONDITION_READING})
_CONDITION = vol.Schema(
    {
        vol.Required("source"): vol.In(
            (
                "entity",
                "calculation",
                *MORNING_SOURCES,
                "supply",
                "price",
                "window",
                "tariff_level",
                "time",
                "time_range",
                "weekday",
            )
        ),
        vol.Required("op"): vol.In(COMPARATORS),
        vol.Required("value"): vol.Any(str, float, int, [vol.In(range(7))]),
        vol.Optional("entity"): cv.entity_id,
        **_CONDITION_READING,
        vol.Optional("end_time"): str,
        vol.Optional("calculation"): vol.In(CALCULATIONS),
        vol.Optional("operands"): vol.All([_OPERAND], vol.Length(min=2, max=12)),
    }
)
_CONDITION_GROUP = vol.Schema(
    {
        vol.Required("source"): vol.In(("group",)),
        vol.Optional("logic"): vol.In(CONDITION_LOGIC),
        vol.Required("conditions"): vol.All([_CONDITION], vol.Length(min=1, max=12)),
    }
)
_RULE_CONDITIONS = {
    vol.Optional("logic"): vol.In(CONDITION_LOGIC),
    vol.Optional("conditions", default=list): vol.All(
        [vol.Any(_CONDITION, _CONDITION_GROUP)], vol.Length(max=12)
    ),
}
_RULE = vol.Schema(
    {
        **_META,
        vol.Required("load"): _ID,
        vol.Required("action"): vol.In(("on", "off")),
        vol.Optional("priority", default=0): _PRIORITY,
        vol.Optional("enabled", default=False): bool,
        **_RULE_CONDITIONS,
    }
)
_DEVICE_ACTION = vol.Schema(
    {
        vol.Required("entity"): _OUTPUT,
        vol.Required("service"): vol.In(
            ("turn_on", "turn_off", "set_value", "select_option", "press")
        ),
        vol.Optional("value"): vol.Any(str, float, int),
    }
)
_DEVICE_RULE = vol.Schema(
    {
        **_META,
        vol.Optional("group"): _ID,
        vol.Optional("priority", default=0): _PRIORITY,
        vol.Optional("enabled", default=False): bool,
        **_RULE_CONDITIONS,
        vol.Required("start"): vol.All([_DEVICE_ACTION], vol.Length(min=1, max=12)),
        vol.Optional("stop", default=list): vol.All(
            [_DEVICE_ACTION], vol.Length(max=12)
        ),
    }
)
BATTERY_MODES = ("automatic", "hold", "charge_only", "discharge_only")
_DISPATCH_LOADS = vol.All(
    [
        {
            vol.Required("load"): _ID,
            vol.Optional("priority", default=0): vol.All(
                int, vol.Range(min=0, max=10000)
            ),
        }
    ],
    vol.Length(max=40),
)
_DISPATCH = vol.Schema(
    {
        vol.Required("loads"): vol.All(_DISPATCH_LOADS, vol.Length(min=1)),
        vol.Required("capacity_kwh"): bounded(0.1, 10000),
        vol.Required("charge_w"): bounded(1, 1000000),
        vol.Optional("strategy", default="fast"): vol.In(("fast", "optimized")),
        vol.Optional("deadline", default="16:00"): vol.Match(
            r"^(?:sunset|(?:[01]\d|2[0-3]):[0-5]\d)$"
        ),
        vol.Optional("efficiency", default=95): bounded(1, 100),
        vol.Optional("reserve_pct", default=15): bounded(0, 100),
        vol.Optional("margin_w", default=50): bounded(0, 100000),
    }
)
_POWER_W = bounded(1, 1000000)
_BATTERY_ACTIONS = {
    "mode": {
        vol.Required("target"): vol.In(BATTERY_MODES),
        vol.Optional("morning_start"): str,
    },
    "profile": {vol.Required("target"): _ID},
    "reserve": {vol.Required("lower_soc"): bounded(0, 100)},
    "charge_limit": {
        vol.Required("upper_soc"): bounded(0, 100),
        vol.Optional("before_upper_soc_mode", default="unchanged"): vol.In(
            ("unchanged", "charge_only")
        ),
        vol.Optional("after_upper_soc_mode", default="unchanged"): vol.In(
            ("unchanged", *BATTERY_MODES)
        ),
    },
    "release": {
        vol.Optional("pv_release", default="thresholds"): vol.In(
            ("thresholds", "none")
        ),
        vol.Optional("min_pv_w"): _POWER_W,
        vol.Optional("min_surplus_w"): _POWER_W,
        vol.Optional("combination", default="all"): vol.In(("all", "any")),
        vol.Optional("stability_seconds", default=30): bounded(0, 3600),
        vol.Optional("charge_phase_only", default=False): bool,
    },
    "charge_power": {vol.Required("watts"): _POWER_W},
    "discharge_power": {vol.Required("watts"): _POWER_W},
    "pv_priority": {
        key: value
        for key, value in _DISPATCH.schema.items()
        if key.schema in {"strategy", "deadline", "efficiency", "reserve_pct"}
    },
    "dispatch": {
        vol.Required("loads"): _DISPATCH_LOADS,
        vol.Optional("margin_w", default=50): bounded(0, 100000),
    },
}
_BATTERY_SCHEMAS = {
    action: vol.Schema(
        {
            **_META,
            vol.Required("action"): action,
            vol.Optional("priority", default=0): bounded(
                -10000, AUTOMATIC_BATTERY_PRIORITY
            ),
            vol.Optional("enabled", default=False): bool,
            **_RULE_CONDITIONS,
            vol.Optional("start_time"): str,
            vol.Optional("end_time"): str,
            vol.Optional("tariff_window"): vol.In(("low", "high")),
            **fields,
        }
    )
    for action, fields in _BATTERY_ACTIONS.items()
}


def _battery_rule(row: dict) -> dict:
    if (
        not isinstance(row, dict)
        or not isinstance(row.get("action"), str)
        or row["action"] not in _BATTERY_SCHEMAS
    ):
        raise vol.Invalid("Ungültige Batterieaktion")
    return _BATTERY_SCHEMAS[row["action"]](row)


# Only wiring, hardware ratings and reusable profiles remain after migration.
_BATTERY_HARDWARE = (
    "mode_entity",
    "grid_charge_switch",
    "discharge_profiles",
    "capacity_kwh",
    "charge_w",
)
_BATTERY_CYCLE = vol.Schema(
    {
        vol.Optional("enabled", default=False): bool,
        vol.Optional("mode_entity"): domain("select"),
        vol.Optional("capacity_kwh"): bounded(0.1, 10000),
        vol.Optional("charge_w"): _POWER_W,
        vol.Optional("grid_charge_switch"): _SWITCH,
        vol.Optional("tariff_modes"): {
            vol.Required("high"): vol.In(BATTERY_MODES),
            vol.Required("low"): vol.In(BATTERY_MODES),
        },
        vol.Optional("dispatch"): _DISPATCH,
        vol.Optional("upper_soc", default=80): bounded(0, 100),
        vol.Optional("lower_soc", default=35): bounded(0, 100),
        vol.Optional("after_upper_soc_mode"): vol.In(BATTERY_MODES),
        vol.Optional("pv_release", default="thresholds"): vol.In(
            ("thresholds", "none")
        ),
        vol.Optional("min_pv_w"): bounded(1, 1000000),
        vol.Optional("min_surplus_w"): bounded(1, 1000000),
        vol.Optional("combination", default="all"): vol.In(("all", "any")),
        vol.Optional("stability_seconds", default=30): bounded(0, 3600),
        # Only accepted when reading a workspace saved with the old input gate.
        vol.Optional("priority"): _PRIORITY,
        vol.Optional("rule_priority"): bounded(-10000, AUTOMATIC_BATTERY_PRIORITY),
        vol.Optional("discharge_profiles"): vol.All(
            [{**_META, vol.Required("watts"): bounded(1, 1000000)}], vol.Length(max=40)
        ),
    }
)
_WEEKLY = vol.Schema(
    {
        vol.Required("day"): vol.All(vol.Coerce(int), vol.Range(min=0, max=6)),
        vol.Required("start"): vol.Match(r"^(?:[01]\d|2[0-3]):[0-5]\d$"),
        vol.Required("end"): vol.Match(r"^(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)$"),
        vol.Required("price"): bounded(-10, 100),
    }
)


def _window_value(value: float) -> float:
    if finite_number(value) is None:
        raise vol.Invalid("Gültige Zahl für das Messfenster angeben")
    return value


_FORMULA_WINDOW = vol.Any(
    {
        vol.Required("mode"): "duration",
        vol.Required("minutes"): vol.All(
            _window_value, int, vol.Range(min=1, max=525600)
        ),
    },
    {
        vol.Required("mode"): "soc_delta",
        vol.Required(CONF_BATTERY_SOC): _SENSOR,
        vol.Required("delta"): vol.All(_window_value, bounded(0.1, 100)),
    },
    {
        vol.Required("mode"): "soc",
        vol.Required(CONF_BATTERY_SOC): _SENSOR,
        vol.Required("start"): vol.All(_window_value, bounded(0, 100)),
        vol.Required("end"): vol.All(_window_value, bounded(0, 100)),
        vol.Optional("round_trip"): bool,
    },
)
_FORMULA_TOKEN = vol.Any(
    vol.Schema(
        {
            vol.Required("kind"): "entity",
            vol.Required("entity"): cv.entity_id,
            vol.Optional("reference"): bool,
            vol.Optional("measurement"): vol.In(METHODS),
        }
    ),
    vol.Schema(
        {
            vol.Required("kind"): "number",
            vol.Required("value"): vol.All(vol.Coerce(float), _require_finite),
        }
    ),
    vol.Schema(
        {
            vol.Required("kind"): "operator",
            vol.Required("value"): vol.In(("+", "-", "*", "/", "(", ")")),
        }
    ),
)
_FORMULA = vol.Schema(
    {
        **_META,
        vol.Optional("group"): _ID,
        vol.Optional("unit"): text(24),
        vol.Optional("window"): _FORMULA_WINDOW,
        vol.Optional("decimals"): vol.All(
            int, vol.Range(min=0, max=MAX_FORMULA_DECIMALS)
        ),
        vol.Required("tokens"): vol.All([_FORMULA_TOKEN], vol.Length(min=1, max=150)),
    }
)
_FORMULA_ERRORS = {
    "formula_missing_parenthesis": "Schliessende Klammer fehlt",
    "formula_expected_value": "Eine Entität, Zahl oder Klammer erwartet",
    "formula_expected_operator": "Rechenzeichen fehlt oder schliessende Klammer ist überzählig",
}

_ENERGY_COSTS = vol.Schema(
    {
        vol.Optional("enabled", default=False): bool,
        vol.Optional("grid_source"): vol.In(("power", "counters")),
        vol.Optional("comparison_mode"): vol.In(("auto", "on", "off")),
        vol.Optional("comparison_min_soc"): bounded(0, 99.9),
        vol.Optional("comparison_charge_w"): bounded(0, 1000000),
        vol.Optional("comparison_discharge_w"): bounded(0, 1000000),
        vol.Optional("comparison_value"): bounded(-10, 100),
        vol.Optional("import_energy"): _SENSOR,
        vol.Optional("export_energy"): _SENSOR,
        vol.Optional("house_energy"): _SENSOR,
        vol.Optional("feed_price"): bounded(-10, 100),
        vol.Optional("use_imported_feed", default=False): bool,
        vol.Optional("fixed_buy_price"): bounded(-10, 100),
    }
)
VSE_SETTINGS = vol.Schema({
    vol.Optional("name"): text(150),
    vol.Optional("url"): vol.All(str, str.strip, vol.Length(max=2048)),
    vol.Optional("operator"): vol.All(int, vol.Range(min=10**10, max=10**11 - 1)),
    vol.Optional("product"): vol.Match(r"^[a-f0-9]{24}$"),
    vol.Optional("components", default=dict): {vol.In(KINDS): vol.Match(r"^[a-f0-9]{24}$")},
    vol.Optional("refresh_hours", default=24): vol.All(vol.Coerce(int), vol.Range(min=1, max=168)),
    vol.Optional("vat"): vol.In(("gross", "net")),
    vol.Optional("vat_rate"): bounded(0, 100),
    vol.Optional("municipality"): vol.All(vol.Coerce(int), vol.Range(min=0, max=9999)),
    vol.Optional("canton"): vol.Match(r"^[A-Z]{2}$"),
    vol.Optional("fees_in_grid", default=False): bool,
    vol.Optional("fees_confirmed", default=False): bool,
    vol.Optional("dynamic_url"): vol.All(str, vol.Length(max=2048)),
    vol.Optional("feed_url"): vol.All(str, vol.Length(max=2048)),
    vol.Optional("fallback"): bounded(-10, 100),
})
_ISLAND = vol.Schema(
    {
        vol.Optional("mode", default="off"): vol.In(("off", "observe", "active")),
        vol.Optional("frequency"): _SENSOR,
        vol.Optional("contact"): domain("binary_sensor", "input_boolean"),
        vol.Optional("hz", default=51): bounded(50.6, 55),
        vol.Optional("max_age", default=15): bounded(5, 120),
        vol.Optional("enter_seconds", default=10): bounded(5, 300),
        vol.Optional("return_seconds", default=60): bounded(10, 600),
        vol.Optional("house_power"): _SENSOR,
        vol.Optional("ac_estimate", default=False): bool,
        vol.Optional("invert", default=False): bool,
        vol.Optional(CONF_BATTERY_SOC): _SENSOR,
        vol.Optional(CONF_BATTERY_POWER): _SENSOR,
        vol.Optional(CONF_PV_POWER): vol.All(
            [_SENSOR], vol.Length(max=12), vol.Unique()
        ),
        vol.Optional("currents", default=dict): {vol.In(PHASES): _SENSOR},
        vol.Optional("voltage", default=dict): {vol.In(PHASES): _SENSOR},
        vol.Optional("limit_a"): bounded(0.1, 1000),
        vol.Optional("limit_w"): bounded(1, 1000000),
        vol.Optional("available_power"): vol.All(
            [_SENSOR], vol.Length(max=13), vol.Unique()
        ),
        vol.Optional("source_percent"): bounded(1, 100),
        vol.Optional("capacity_kwh"): bounded(0.1, 10000),
        vol.Optional("reserve_soc", default=10): bounded(0, 99.9),
        vol.Optional("efficiency", default=90): bounded(1, 100),
        vol.Optional("battery_efficiency_mode"): vol.In(
            ("static", "cycle", "direction")
        ),
        vol.Optional("battery_efficiency_formula"): _ID,
        vol.Optional("inverter_efficiency"): bounded(1, 100),
        vol.Optional("inverter_efficiency_mode"): vol.In(
            ("static", "ac_dc", "formula")
        ),
        vol.Optional("inverter_efficiency_formula"): _ID,
        vol.Optional("live_pv_side"): vol.In(("ac", "dc")),
        vol.Optional("forecast_pv_side"): vol.In(("ac", "dc")),
        vol.Optional("charge_w"): bounded(0, 1000000),
        vol.Optional("peak_w", default=450): bounded(10, 100000),
        vol.Optional("peak_minutes", default=60): bounded(1, 240),
    }
)
_NOTIFICATIONS = vol.Schema(
    {
        vol.Optional("recipients", default=list): vol.All(
            [vol.All(domain("notify"), vol.NotIn(["notify.send_message"]))],
            vol.Unique(),
            vol.Length(max=12),
        ),
        vol.Optional("timeout", default=300): bounded(15, 3600),
        vol.Optional("rules", default=list): vol.All(
            [
                {
                    **_META,
                    vol.Required("trigger"): text(100),
                    vol.Optional("enabled", default=False): bool,
                    vol.Optional("level", default="info"): vol.In(("info", "warning")),
                    vol.Optional("message"): text(500),
                    vol.Optional("repeat_minutes", default=0): bounded(0, 1440),
                }
            ],
            vol.Length(max=80),
        ),
    }
)


def _forecast_hours(value: object) -> int:
    if type(value) is not int or not 1 <= value <= 12:
        raise vol.Invalid("PV-Prognosen · Ganze Stunden von 1 bis 12 auswählen.")
    return value


_SCHEMA = vol.Schema(
    {
        vol.Optional("island"): _ISLAND,
        vol.Optional("notifications"): _NOTIFICATIONS,
        vol.Optional("groups", default=list): vol.All([_GROUP], vol.Length(max=100)),
        vol.Optional("points", default=list): vol.All([_POINT], vol.Length(max=300)),
        vol.Optional("loads", default=list): vol.All([_LOAD], vol.Length(max=40)),
        vol.Optional("rules", default=list): vol.All([_RULE], vol.Length(max=200)),
        vol.Optional("device_rules", default=list): vol.All(
            [_DEVICE_RULE], vol.Length(max=40)
        ),
        vol.Optional("permissions", default=list): vol.All(
            [_PERMISSION], vol.Length(max=40)
        ),
        vol.Optional("battery_cycle", default=dict): _BATTERY_CYCLE,
        vol.Optional("battery_rules"): vol.All([_battery_rule], vol.Length(max=100)),
        vol.Optional("forecast_rule_hours"): _forecast_hours,
        vol.Optional("forecasts", default=list): vol.All(
            [_FORECAST], vol.Length(max=12)
        ),
        vol.Optional("profile_exclusions"): vol.All([_SENSOR], vol.Length(max=40)),
        vol.Optional("energy_flow"): {
            vol.Optional("method", default="dc"): vol.In(("dc", *HOUSE_SOURCES)),
            vol.Optional("house_power"): _SENSOR,
            vol.Optional("inverter_ac"): _SENSOR,
            vol.Optional("inverter_dc"): _SENSOR,
            vol.Optional("invert_house_power"): bool,
            vol.Optional("invert_inverter_ac"): bool,
        },
        vol.Optional("energy_costs"): _ENERGY_COSTS,
        vol.Optional("formulas", default=list): vol.All([_FORMULA], vol.Length(max=40)),
        vol.Optional("vse"): VSE_SETTINGS,
        vol.Optional("weekly", default=list): vol.All([_WEEKLY], vol.Length(max=336)),
        vol.Optional("voltage", default=dict): {vol.In(PHASES): _SENSOR},
        vol.Optional("frequency"): _SENSOR,
        vol.Optional("imbalance_va"): bounded(1, 100000),
        vol.Optional("tariff_mode", default="legacy"): vol.In(
            ("legacy", "weekly", "vse", "api", "sensor", "off")
        ),
    }
)

PHASE_WARNING = _PHASE_WARNING


def valid_tariff_url(url: str) -> bool:
    try:
        parsed = urlsplit(url.strip())
        return bool(
            parsed.scheme == "https"
            and parsed.hostname
            and parsed.username is None
            and not parsed.fragment
        )
    except ValueError:
        return False


def _validate_pv_load(load: dict) -> None:
    name = load["name"]
    minimum = load.get("min_power_w")
    control = load.setdefault("control", "profile")
    if not minimum or minimum > load.get("max_power_w", minimum):
        raise vol.Invalid(f"{name} · Gültige Mindest- und Maximalleistung angeben.")
    if load.get("common_output") or any(p.get("output") for p in load["phases"]):
        raise vol.Invalid(f"{name} · Nur den Ausgang des PV-Verbrauchers zuordnen.")
    if load.get("cost_energy"):
        raise vol.Invalid(
            f"{name} · Der Vergleich mit einer üblichen Startzeit erfordert eine geschaltete Last."
        )
    if load.get("override") == "on":
        raise vol.Invalid(
            f"{name} · PV-Verbraucher werden nur von der Batteriezyklus-Regel freigegeben."
        )
    if control == "profile":
        if (
            load["enabled"]
            or load.get("switch")
            or load.get("output")
            or load["phases"]
            or load.get("power")
        ):
            raise vol.Invalid(
                f"{name} · Ein Planungsprofil hat keine aktiven Ausgänge."
            )
        return
    if not load.get("power"):
        raise vol.Invalid(f"{name} · Gemessene Wirkleistung des Verbrauchers zuordnen.")
    if control == "switch":
        if (
            not load.get("switch")
            or load.get("output")
            or load.get("max_power_w", minimum) != minimum
        ):
            raise vol.Invalid(
                f"{name} · Für eine feste Leistung nur einen Schalter zuordnen."
            )
    elif not (load.get("output") and load.get("max_power_w") and load.get("step_w")):
        raise vol.Invalid(
            f"{name} · Zahlenwert, Maximalleistung und Schrittweite zuordnen."
        )
    if load.get("max_power_w", minimum) > 230 * sum(
        row["maximum"] for row in load["phases"]
    ):
        raise vol.Invalid(
            f"{name} · Leistung und maximale Phasenströme bei 230 V prüfen."
        )
    if control == "amps" and load["phases"]:
        watts_per_amp = 230 * len(load["phases"])
        if any(load[key] % watts_per_amp for key in ("min_power_w", "step_w")) or any(
            load["max_power_w"] > p["maximum"] * watts_per_amp for p in load["phases"]
        ):
            raise vol.Invalid(
                f"{name} · Ganze Ampere bei 230 V je Phase und die Stromgrenzen beachten."
            )


def battery_cycle_priority(cycle: dict) -> float:
    """The automatic cycle starts above all rules until the user moves it."""
    return cycle.get("rule_priority", AUTOMATIC_BATTERY_PRIORITY)


def upgrade_battery_order(workspace: dict) -> dict:
    """Fold the former input threshold into the rule order once, also on import."""
    cycle = dict(workspace.get("battery_cycle", {}))
    if "priority" not in cycle:
        return workspace
    threshold = cycle.pop("priority")
    result = {**workspace, "battery_cycle": cycle}
    if not cycle.get("enabled"):
        return result

    # Keep the cycle as close to its position as possible. Permissions win
    # ties, so the lowest previously required permission is an upper bound.
    old = battery_cycle_priority(cycle)
    position = old
    ceiling: float = AUTOMATIC_BATTERY_PRIORITY
    for permission in workspace.get("permissions", ()):
        priority = permission["priority"]
        if priority >= threshold:
            ceiling = min(ceiling, priority)
        else:
            position = max(position, priority + 1)

    # A mode at N can override the cycle while a permission at N-1 need
    # not gate it. Allow the cycle to sit between adjacent integer ranks
    # without moving either rule or changing its effect on other devices.
    rules = workspace.get("battery_rules", ())
    for rule in rules:
        if rule["action"] == "mode" and rule["priority"] > old:
            ceiling = min(ceiling, rule["priority"] - 0.5)
    position = min(position, ceiling)
    if position != old:
        cycle["rule_priority"] = position
    if any(
        rule["action"] == "mode" and position < rule["priority"] <= old
        for rule in rules
    ):
        # Keep lower modes below the cycle. A stable sort preserves their
        # relative order even if several now share the cycle's priority.
        result["battery_rules"] = [
            {**rule, "priority": position}
            if rule["action"] == "mode" and position < rule["priority"] <= old
            else rule
            for rule in sorted(rules, key=lambda rule: -rule["priority"])
        ]
    return result


def split_battery_rules(workspace: dict) -> dict:
    """Upgrade a saved v6 entry or backup without changing existing rule IDs."""
    workspace = upgrade_battery_order(workspace)
    old = workspace.get("battery_cycle", {})
    if not old.keys() - set(_BATTERY_HARDWARE):
        return workspace
    cycle = _BATTERY_CYCLE(old)
    hardware = {key: cycle[key] for key in _BATTERY_HARDWARE if key in cycle}
    result = {**workspace, "battery_cycle": hardware}
    # Older editors also serialised default fields on untouched installations.
    if not cycle["enabled"] and cycle == _BATTERY_CYCLE(hardware):
        return result
    rules = list(workspace.get("battery_rules", ()))
    ids = {row["id"] for row in rules}
    converted = []

    def add(action: str, name: str, **fields: Any) -> None:
        key = (
            "battery_"
            + action
            + ("_" + fields["conditions"][0]["value"] if action == "mode" else "")
        )
        candidate = key
        index = 1
        while candidate in ids:
            index += 1
            candidate = f"{key}_{index}"
        ids.add(candidate)
        converted.append(
            _battery_rule(
                {
                    "id": candidate,
                    "name": name,
                    "action": action,
                    "priority": battery_cycle_priority(cycle),
                    "enabled": cycle["enabled"],
                    **fields,
                }
            )
        )

    if cycle["enabled"] and cycle["lower_soc"] >= cycle["upper_soc"]:
        raise vol.Invalid(
            "Die untere Ladezustandsgrenze muss kleiner als die obere sein"
        )
    add("reserve", "Entladegrenze", lower_soc=cycle["lower_soc"])
    tariffs = cycle.get("tariff_modes")
    if tariffs:
        for level, label in (("high", "Hochtarif"), ("low", "Niedertarif")):
            add(
                "mode",
                label,
                target=tariffs[level],
                conditions=[{"source": "tariff_level", "op": "eq", "value": level}],
            )
    add(
        "charge_limit",
        "Ladegrenze",
        upper_soc=cycle["upper_soc"],
        before_upper_soc_mode="unchanged" if tariffs else "charge_only",
        after_upper_soc_mode="unchanged"
        if tariffs
        else cycle.get("after_upper_soc_mode", "discharge_only"),
    )
    if (
        cycle["pv_release"] == "thresholds"
        or "min_pv_w" in cycle
        or "min_surplus_w" in cycle
    ):
        add(
            "release",
            "PV-Ladefreigabe",
            charge_phase_only=True,
            **{
                key: cycle[key]
                for key in (
                    "pv_release",
                    "min_pv_w",
                    "min_surplus_w",
                    "combination",
                    "stability_seconds",
                )
                if key in cycle
            },
        )
    if plan := cycle.get("dispatch"):
        hardware.update({key: plan[key] for key in ("capacity_kwh", "charge_w")})
        for action, name in (
            ("pv_priority", "PV-Ladepriorität"),
            ("dispatch", "PV-Überschuss verteilen"),
        ):
            add(
                action,
                name,
                **{key.schema: plan[key.schema] for key in _BATTERY_ACTIONS[action]},
            )
    # Stable order keeps ties behind permissions and ahead of existing modes.
    result["battery_rules"] = converted + rules
    return result


def validate_rule_sources(rules: list, core: dict) -> None:
    """Validate all potentially active alternatives, not just today's winners."""
    for rule in rules:
        if not rule["enabled"]:
            continue
        if "morning_start" in rule and not all(
            core.get(key)
            for key in (
                CONF_PV_POWER,
                CONF_GRID_POWER,
                CONF_BATTERY_POWER,
                CONF_BATTERY_SOC,
            )
        ):
            raise vol.Invalid(
                f"{rule['name']} · Für die Morgenreserve PV-, Netz- und "
                "Batterieleistung sowie den Ladezustand zuordnen.",
                error_type="morning_reserve",
            )
        if rule["action"] in ("mode", "profile", "charge_power", "discharge_power"):
            continue
        validate_battery_sources(
            {
                "enabled": True,
                "pv_release": rule.get("pv_release", "none"),
                "min_surplus_w": rule.get("min_surplus_w"),
                "dispatch": rule["action"] == "dispatch",
            },
            core,
        )


def _validate_energy_flow(flow: dict, core: dict) -> None:
    """Do not substitute another measurement when the selected source is absent."""
    method = flow["method"]
    grid = core.get(CONF_GRID_POWER)
    if method == "ac" and not (grid and flow.get("inverter_ac")):
        raise vol.Invalid(
            "Energiefluss · AC-Leistung und Netzleistung zuordnen.",
            error_type="energy_flow",
        )
    if method == "direct" and not flow.get("house_power"):
        raise vol.Invalid(
            "Energiefluss · Direkte Hausleistung zuordnen.", error_type="energy_flow"
        )
    meters = [
        flow[key] for key in (*HOUSE_SOURCES.values(), "inverter_dc") if key in flow
    ]
    if (
        len(set(meters)) != len(meters)
        or set(meters).intersection(
            {grid, core.get(CONF_BATTERY_POWER), core.get(CONF_BATTERY_SOC)}
        )
        or flow.get("inverter_dc") in pv_sources(core)
    ):
        raise vol.Invalid(
            "Energiefluss · Unterschiedliche Messpunkte wählen. DC-Gesamtleistung separat von PV erfassen.",
            error_type="energy_flow",
        )


def _validate_runtime_efficiency(config: dict) -> None:
    """Keep saved runtime sources tied to actual percentage measurements."""
    cfg = config.get("island", {})
    flow = config.get("energy_flow", {})
    valid = {
        row["id"]
        for row in config["formulas"]
        if row.get("unit") == "%"
        and any(t["kind"] == "entity" and not t.get("reference") for t in row["tokens"])
    }
    used = set()
    for part in ("battery", "inverter"):
        mode = cfg.get(f"{part}_efficiency_mode", "static")
        key = f"{part}_efficiency_formula"
        if mode in ("static", "ac_dc"):
            cfg.pop(key, None)
            if mode == "ac_dc" and not (
                flow.get("inverter_ac") and flow.get("inverter_dc")
            ):
                raise vol.Invalid(
                    "Akkurestlaufzeit · Unter Messungen → Energiefluss AC-Leistung und DC-Gesamtleistung zuordnen."
                )
            continue
        if cfg.get(key) not in valid:
            raise vol.Invalid(
                "Akkurestlaufzeit · Unter Batterie eine gespeicherte Messformel mit Einheit % wählen oder auf statisch umstellen."
            )
        if cfg[key] in used:
            raise vol.Invalid(
                "Akkurestlaufzeit · Batterie und Wechselrichter benötigen getrennte Messformeln."
            )
        used.add(cfg[key])


def validate_workspace(
    raw: dict, options: dict, *, core=None, require_phase_confirmation: bool = True
) -> dict:
    """Check references, electrical mappings and the weekly time table."""
    config = split_battery_rules(_SCHEMA(raw))
    _validate_runtime_efficiency(config)
    if flow := config.get("energy_flow"):
        _validate_energy_flow(flow, core or {})
    if excluded := config.get("profile_exclusions"):
        meters = core or {}
        flow = config.get("energy_flow", {})
        reserved = {
            *pv_sources(meters),
            meters.get(CONF_GRID_POWER),
            meters.get(CONF_BATTERY_POWER),
            meters.get(CONF_BATTERY_SOC),
            flow.get("house_power"),
            flow.get("inverter_ac"),
            flow.get("inverter_dc"),
        }
        if len(set(excluded)) != len(excluded) or reserved.intersection(excluded):
            raise vol.Invalid(
                "Verbrauchsprofil · Jeden Verbraucher einmal und separat von der Hausbilanz messen.",
                error_type="profile_exclusions",
            )
    island = config.get("island", {})
    if available := island.get("available_power"):
        blocked = {
            (core or {}).get(CONF_GRID_POWER),
            (core or {}).get(CONF_BATTERY_POWER),
            (core or {}).get(CONF_BATTERY_SOC),
            island.get("house_power"),
            island.get(CONF_BATTERY_POWER),
            island.get(CONF_BATTERY_SOC),
            island.get("frequency"),
            *island["currents"].values(),
            *island["voltage"].values(),
        }
        if "source_percent" not in island or blocked.intersection(available):
            raise vol.Invalid(
                "Inselbetrieb · Verfügbare Leistung und nutzbaren Anteil angeben. "
                "Hausverbrauch und momentaner Batteriefluss sind keine Leistungsgrenzen."
            )
    if island.get("mode", "off") != "off":
        grid = options.get(GRID_LIMITS, {})
        mains = {grid[p] for p in PHASES if grid.get(p)}
        if not island.get("frequency") or not (
            mains or (core or {}).get(CONF_GRID_POWER)
        ):
            raise vol.Invalid("Inselbetrieb · Hausfrequenz und Netzmessung zuordnen.")
        mains.update(config.get("voltage", {}).values())
        mains.update(options.get(WALLBOX, {}).get("ev_" + phase) for phase in PHASES)
        mains.update(
            row.get("current") for load in config["loads"] for row in load["phases"]
        )
        mains.add((core or {}).get(CONF_GRID_POWER))
        sources = [
            island[k]
            for k in ("frequency", "house_power", CONF_BATTERY_SOC, CONF_BATTERY_POWER)
            if k in island
        ]
        sources.extend(
            [
                *island["currents"].values(),
                *island["voltage"].values(),
                *island.get(CONF_PV_POWER, []),
            ]
        )
        if mains.intersection(sources + island.get("available_power", [])) or len(
            sources
        ) != len(set(sources)):
            raise vol.Invalid(
                "Inselbetrieb · Unterschiedliche Messpunkte der Hausseite wählen. Netzwerte sind keine Ersatzwerte."
            )
    notices = config.get("notifications", {}).get("rules", [])
    choices = {"supply:island", "supply:grid", "supply:uncertain"}
    choices.update(
        f"{bucket}:{row['id']}"
        for bucket in ("rules", "battery_rules", "device_rules", "permissions")
        for row in config.get(bucket, [])
    )
    if any(n["trigger"] not in choices for n in notices) or len(
        {n["id"] for n in notices}
    ) != len(notices):
        raise vol.Invalid(
            "Benachrichtigungen · Vorhandene Regel auswählen und doppelte Kennungen entfernen."
        )
    costs = config.get("energy_costs", {})
    if config["tariff_mode"] == "vse":
        vse = config.get("vse", {})
        if not all(vse.get(key) for key in ("operator", "url", "product", "components", "vat")):
            raise vol.Invalid("Stromtarife: Verbindung testen und Tarifprodukt, Komponenten sowie MWST auswählen.")
        if vse["product"] not in vse["components"].values():
            raise vol.Invalid("Stromtarife: Das Tarifprodukt muss einer gewählten Komponente entsprechen.")
        if vse["vat"] == "net" and "vat_rate" not in vse:
            raise vol.Invalid("Stromtarife: MWST-Satz für Nettopreise angeben.")
        if not all(public_https(vse[key]) for key in ("url", "dynamic_url", "feed_url") if key in vse):
            raise vol.Invalid("Stromtarife: Öffentliche HTTPS-Adresse ohne Anmeldedaten angeben.")

    from_power = costs_grid_source(costs) == "power"
    meter_keys = ("house_energy",) if from_power else ("import_energy", "export_energy", "house_energy")
    cost_meters = [costs[key] for key in meter_keys if key in costs]
    for load in config["loads"]:
        if bool(load.get("cost_energy")) != bool(load.get("cost_reference_time")):
            raise vol.Invalid(
                f"{load['name']} · Für den Kostenvergleich Energiezähler und übliche Startzeit angeben"
            )
        if load.get("cost_energy"):
            cost_meters.append(load["cost_energy"])
    if len(set(cost_meters)) != len(cost_meters):
        raise vol.Invalid(
            "Energiekosten · Jeder Zähler darf nur einmal verwendet werden"
        )
    if costs.get("enabled"):
        validate_cost_source(costs, core or {})
        if not from_power and not {"import_energy", "export_energy"} <= costs.keys():
            raise vol.Invalid("Energiekosten · Zähler für Netzbezug und Einspeisung zuordnen.")
        if "feed_price" not in costs and not (
            costs.get("use_imported_feed")
            and config["tariff_mode"] == "vse"
            and config.get("vse", {}).get("feed_url")
        ):
            raise vol.Invalid("Energiekosten · Rückliefertarif angeben.")
    groups = {item["id"] for item in config["groups"]}
    for key in (
        "groups",
        "points",
        "loads",
        "rules",
        "device_rules",
        "permissions",
        "formulas",
        "forecasts",
    ):
        items = config[key]
        if len({item["id"] for item in items}) != len(items):
            raise vol.Invalid(f"{key}: doppelte Kennung")
        if any(item.get("group") and item["group"] not in groups for item in items):
            raise vol.Invalid(f"{key}: zuerst die Gruppenzuordnung entfernen")
    point_entities = set()
    for point in config["points"]:
        entity = point["entity"]
        if entity in point_entities:
            raise vol.Invalid(
                f"{entity} hat bereits einen Anzeigenamen und eine Zuordnung"
            )
        point_entities.add(entity)
        allowed = {
            "measurement": ("sensor",),
            "input": (
                "sensor",
                "binary_sensor",
                "input_boolean",
                "switch",
                "number",
                "select",
            ),
            "output": tuple(DEVICE_ACTIONS),
        }[point["kind"]]
        _check_domain(entity, allowed)
        if "active_on" in point:
            if point["kind"] != "input":
                raise vol.Invalid("Die Kontaktart ist nur bei Eingängen auswählbar")
            _check_domain(entity, BINARY_DOMAINS)

    grid = options.get(GRID_LIMITS, {})
    voltage = config["voltage"]
    mains = {phase: grid[phase] for phase in PHASES if grid.get(phase)}
    metering = [*mains.values(), *voltage.values()]
    if config.get("frequency"):
        metering.append(config["frequency"])
    if len(set(metering)) != len(metering):
        raise vol.Invalid(
            "Zuleitung: Messpunkte für Strom, Spannung und Frequenz müssen verschieden sein"
        )
    shared = set(grid.get("shed_switches", []))
    legacy = options.get(WALLBOX, {})
    used_outputs = shared | {legacy.get("enable_switch"), legacy.get("current_number")}
    used_currents = set(metering) | {legacy.get(f"ev_{phase}") for phase in PHASES}
    power_sources = {
        *pv_sources(core or {}),
        *(
            (core or {}).get(key)
            for key in (CONF_GRID_POWER, CONF_BATTERY_POWER, CONF_BATTERY_SOC)
        ),
    }
    for load in config["loads"]:
        phases = load["phases"]
        label = load["name"]
        mode = load["mode"]
        if mode == "pv":
            _validate_pv_load(load)
            if load["control"] == "profile":
                continue
        elif not load.get("switch") or load.get("control") or load.get("output"):
            raise vol.Invalid(
                f"{label} · Freigabeschalter zuordnen oder PV-Verbraucher wählen."
            )
        if not phases or not grid.get("import_positive") or not mains:
            raise vol.Invalid(
                f"{label}: zuerst Strommessung und Vorzeichen unter Zuleitung bestätigen"
            )
        if len({row["phase"] for row in phases}) != len(phases) or any(
            row["phase"] not in mains for row in phases
        ):
            raise vol.Invalid(
                f"{label}: pro genutztem Aussenleiter wird genau eine Netzstrommessung benötigt"
            )
        if any(row["maximum"] > grid.get("fuse_a", 25) for row in phases):
            raise vol.Invalid(
                f"{label}: Strom je Aussenleiter muss zur eingestellten Hauptsicherung passen"
            )
        outputs = [load["switch"]] if load.get("switch") else []
        currents: list[str] = []
        if mode == "pv":
            if load["power"] in power_sources:
                raise vol.Invalid(
                    f"{label} · Einen eigenen Leistungssensor für die Last wählen."
                )
            if load.get("output"):
                outputs.append(load["output"])
            currents = [
                load["power"],
                *(row["current"] for row in phases if row.get("current")),
            ]
        elif mode != "switch":
            currents = [row.get("current", "") for row in phases]
            if not all(currents) or any(
                load["minimum"] > row["maximum"] for row in phases
            ):
                raise vol.Invalid(
                    f"{label}: aktuellen Verbraucherstrom und gültige Stromgrenzen je Aussenleiter angeben"
                )
        if mode == "symmetric":
            if not load.get("common_output"):
                raise vol.Invalid(f"{label}: gemeinsamen Strom-Sollwert zuordnen")
            outputs.append(load["common_output"])
        elif mode == "asymmetric":
            if require_phase_confirmation and not load["phase_confirmed"]:
                raise vol.Invalid(PHASE_WARNING)
            if (
                mains.keys() != set(PHASES)
                or voltage.keys() != set(PHASES)
                or not config.get("imbalance_va")
            ):
                raise vol.Invalid(
                    f"{label}: für asymmetrische Steuerung alle Netzströme, Spannungen und die zulässige Schieflast in VA hinterlegen"
                )
            if not all(row.get("output") for row in phases):
                raise vol.Invalid(
                    f"{label}: pro genutztem Aussenleiter einen eigenen Strom-Sollwert zuordnen"
                )
            outputs.extend(row["output"] for row in phases)
        if (
            len(outputs) != len(set(outputs))
            or not used_outputs.isdisjoint(outputs)
            or len(currents) != len(set(currents))
            or not used_currents.isdisjoint(currents)
        ):
            raise vol.Invalid(
                f"{label}: Schalter, Sollwerte und Strommessungen dürfen nur einer aktiven Regelung zugeordnet sein"
            )
        used_outputs.update(outputs)
        used_currents.update(currents)
        if load.get("override") and not load.get("override_until"):
            raise vol.Invalid(
                f"{label}: vorübergehende Freigabe/Sperre braucht ein Ablaufdatum"
            )
        if load.get("override_until"):
            if load["override_until"].tzinfo is None:
                raise vol.Invalid(f"{label}: Ablaufdatum braucht einen UTC-Offset")
            load["override_until"] = load["override_until"].isoformat()

    load_ids = {load["id"] for load in config["loads"]}
    if WALLBOX_RULE_TARGET in load_ids:
        raise vol.Invalid("Die Kennung der Ladestation ist reserviert")
    pv_ids = {load["id"] for load in config["loads"] if load["mode"] == "pv"}
    load_ids -= pv_ids
    if legacy.get("enable_switch"):
        load_ids.add(WALLBOX_RULE_TARGET)
    for rule in config["rules"]:
        if rule["load"] not in load_ids:
            raise vol.Invalid(f"{rule['name']}: zuerst eine vorhandene Last wählen")
    for rule in config["device_rules"]:
        for action in (*rule["start"], *rule["stop"]):
            _check_device_action(rule["name"], action, used_outputs)
    cycle = config["battery_cycle"]
    battery_rules = config.get("battery_rules", ())
    discharge_profiles = cycle.get("discharge_profiles", ())
    profile_ids = {profile["id"] for profile in discharge_profiles}
    if len(profile_ids) != len(discharge_profiles) or len(
        {rule["id"] for rule in battery_rules}
    ) != len(battery_rules):
        raise vol.Invalid("Batterie: Doppelte Kennung bei Regeln oder Entladeprofilen")
    if core is not None:
        validate_rule_sources(battery_rules, core)
    if any(rule["enabled"] and rule["action"] != "profile" for rule in battery_rules):
        if not cycle.get("mode_entity") or not cycle.get("grid_charge_switch"):
            raise vol.Invalid("Batterie: Betriebsart und Netzladefreigabe zuordnen")
        if cycle["grid_charge_switch"] in used_outputs:
            raise vol.Invalid(
                "Batterie: Netzladefreigabe wird bereits durch die Laststeuerung bedient"
            )
    # Reject a permanent contradiction immediately. Conditional pairs are
    # checked against the actual winners in each evaluation.
    first_by_action = {}
    for row in sorted(battery_rules, key=lambda item: -item["priority"]):
        if row["enabled"]:
            first_by_action.setdefault(row["action"], row)
    reserve = first_by_action.get("reserve")
    target = first_by_action.get("charge_limit")
    if (
        reserve
        and target
        and not any(
            r.get("start_time") or r.get("tariff_window") or r.get("conditions")
            for r in (reserve, target)
        )
        and reserve["lower_soc"] >= target["upper_soc"]
    ):
        raise vol.Invalid(
            "Die untere Ladezustandsgrenze muss kleiner als die obere sein"
        )
    for rule in battery_rules:
        action = rule["action"]
        if action == "profile" and rule["target"] not in profile_ids:
            raise vol.Invalid(f"{rule['name']} · Vorhandenes Entladeprofil wählen")
        if action == "dispatch":
            refs = [row["load"] for row in rule["loads"]]
            if (rule["enabled"] and not refs) or len(refs) != len(set(refs)) or not set(refs) <= pv_ids:
                raise vol.Invalid(
                    "PV-Verteilung · Vorhandene PV-Verbraucher jeweils einmal auswählen."
                )
        if rule["enabled"]:
            if (
                action == "release"
                and rule["pv_release"] == "thresholds"
                and not (rule.get("min_pv_w") or rule.get("min_surplus_w"))
            ):
                raise vol.Invalid(
                    f"{rule['name']} · Mindestens eine PV-Schwelle setzen."
                )
            if (
                action == "pv_priority"
                and rule["strategy"] == "optimized"
                and not (cycle.get("charge_w") and cycle.get("capacity_kwh"))
            ):
                raise vol.Invalid(
                    f"{rule['name']} · Unter Batterie Kapazität und maximale Ladeleistung zuordnen."
                )
        start, end = rule.get("start_time"), rule.get("end_time")
        period = rule.get("tariff_window")
        if period and (start is not None or end is not None):
            raise vol.Invalid(
                f"{rule['name']} · Entweder Uhrzeiten oder Tarifwechsel auswählen.",
                error_type="morning_period",
            )
        if (start is not None or end is not None) and (
            not start
            or not end
            or not _valid_time(start)
            or not _valid_time(end)
            or start == end
        ):
            raise vol.Invalid(
                f"{rule['name']}: Zwei unterschiedliche Uhrzeiten im Format HH:MM angeben"
            )
        if "morning_start" in rule:
            morning = rule["morning_start"]
            valid_window = (
                period == "low" and morning == "tariff"
                if period
                else _valid_time(morning) and start and end and end <= morning < start
            )
            if (
                rule["target"] not in ("automatic", "discharge_only")
                or not valid_window
            ):
                raise vol.Invalid(
                    f"{rule['name']} · Morgenreserve nur bei Automatik oder Nur Entladen. "
                    "NT bis HT oder Nachtfenster bis spätestens zum HT-Beginn wählen.",
                    error_type="morning_period",
                )
            if rule["enabled"] and not (
                cycle.get("capacity_kwh") or island.get("capacity_kwh")
            ):
                raise vol.Invalid(
                    f"{rule['name']} · Für die Morgenreserve unter Batterie "
                    "die nutzbare Kapazität in kWh eintragen.",
                    error_type="morning_capacity",
                )
    for rule in (*config["rules"], *config["device_rules"], *battery_rules):
        for condition in rule["conditions"]:
            for member in condition.get("conditions", [condition]):
                if member["source"] in MORNING_SOURCES and "morning_start" not in rule:
                    raise vol.Invalid(
                        f"{rule['name']} · Die PV-Prognose für den Zieltag setzt "
                        "eine aktive Morgenreserve voraus.",
                        error_type="morning_source",
                    )
                _validate_condition(rule["name"], member)
    forecasts = set()
    for source in config["forecasts"]:
        sensors = [source[key] for key in FORECAST_METRICS if key in source]
        entry = source.get("entry")
        if bool(entry) == bool(sensors):
            raise vol.Invalid(
                f"{source['name']}: Prognoseeintrag oder mindestens einen Prognosesensor wählen"
            )
        entities = [entry] if entry else sensors
        if len(set(entities)) != len(entities) or forecasts.intersection(entities):
            raise vol.Invalid(f"{source['name']}: Prognosequelle bereits zugeordnet")
        forecasts.update(entities)
    for index, formula in enumerate(config["formulas"]):
        window = formula.get("window")
        inputs = [token for token in formula["tokens"] if token["kind"] == "entity"]
        if window and window["mode"] == "soc" and window["start"] == window["end"]:
            raise vol.Invalid(
                "Start- und Ziel-SOC müssen verschieden sein.",
                path=["formulas", index, "window", "end"],
            )
        if (window and not inputs) or any(
            ("measurement" in token) != bool(window)
            or (window and token.get("reference"))
            for token in inputs
        ):
            raise vol.Invalid(
                "Messfenster und Auswertung der Entitäten prüfen.",
                path=["formulas", index, "window"],
            )
        try:
            compile_formula(formula["tokens"])
        except FormulaError as error:
            raise vol.Invalid(
                f"{formula['name']} · {_FORMULA_ERRORS[error.code]}"
            ) from error
    for day in range(7):
        rows = sorted(
            (row for row in config["weekly"] if row["day"] == day),
            key=lambda row: row["start"],
        )
        previous_end = "00:00"
        for row in rows:
            if row["start"] >= row["end"] or row["start"] < previous_end:
                raise vol.Invalid(
                    "Tarifzeiten eines Wochentags dürfen sich nicht überschneiden und brauchen ein späteres Ende"
                )
            previous_end = row["end"]
    if config["tariff_mode"] == "weekly" and not config["weekly"]:
        raise vol.Invalid("Mindestens ein Zeitfenster für den Wochentarif hinterlegen")
    return config


def validate_cost_source(costs: dict, core: dict) -> None:
    if (
        costs.get("enabled")
        and costs_grid_source(costs) == "power"
        and not core.get(CONF_GRID_POWER)
    ):
        raise vol.Invalid(
            "Energiekosten · Unter Messungen die Netzleistung zuordnen.",
            error_type="cost_grid",
        )


def validate_battery_sources(cycle: dict, core: dict) -> None:
    if not cycle.get("enabled"):
        return
    if not core.get(CONF_BATTERY_SOC):
        raise vol.Invalid(
            "Batterie: Unter Messungen den Ladezustand zuordnen",
            error_type="battery_soc",
        )
    if cycle.get("pv_release") == "none" and not cycle.get("dispatch"):
        return
    required = [CONF_PV_POWER]
    if cycle.get("min_surplus_w") or cycle.get("dispatch"):
        required.extend((CONF_GRID_POWER, CONF_BATTERY_POWER))
    if not all(core.get(key) for key in required):
        raise vol.Invalid(
            "Batterie: Unter Messungen PV-Leistung und Ladezustand zuordnen. "
            "Für die Überschussschwelle oder PV-Verteilung auch Netz- und Batterieleistung zuordnen",
            error_type="battery_power",
        )


def _check_device_action(name: str, action: dict, used_outputs: set) -> None:
    entity = action["entity"]
    service = action["service"]
    if service not in DEVICE_ACTIONS[entity.split(".", 1)[0]]:
        raise vol.Invalid(f"{name}: Aktion passt nicht zu {entity}")
    if entity in used_outputs:
        raise vol.Invalid(
            f"{name}: {entity} wird bereits durch die Laststeuerung bedient"
        )
    if service == "set_value":
        raw = action.get("value")
        value = None if isinstance(raw, bool) else _finite(raw)
        if value is None:
            raise vol.Invalid(f"{name}: gültigen Zahlenwert für {entity} angeben")
        action["value"] = value
    elif service == "select_option":
        if not isinstance(action.get("value"), str) or not action["value"].strip():
            raise vol.Invalid(f"{name}: Option für {entity} wählen")
    elif "value" in action:
        raise vol.Invalid(f"{name}: {entity} erwartet bei dieser Aktion keinen Wert")


def _validate_condition(name: str, condition: dict) -> None:
    source, target = condition["source"], condition["value"]
    if source == "entity" and not condition.get("entity"):
        raise vol.Invalid(f"{name}: Entität für die Bedingung fehlt")
    if source == "calculation" and (
        not condition.get("calculation") or not condition.get("operands")
    ):
        raise vol.Invalid(f"{name}: Rechenart und mindestens zwei Entitäten wählen")
    if source in ("time", "time_range"):
        if not isinstance(target, str) or not _valid_time(target):
            raise vol.Invalid(f"{name}: Uhrzeit im Format HH:MM angeben")
        if source == "time_range" and (
            not (end := condition.get("end_time"))
            or not _valid_time(end)
            or target == end
        ):
            raise vol.Invalid(f"{name}: Zwei unterschiedliche Uhrzeiten angeben")
    if source == "weekday" and (not isinstance(target, list) or not target):
        raise vol.Invalid(f"{name}: Mindestens einen Wochentag wählen")
    if isinstance(target, list) and source != "weekday":
        raise vol.Invalid(f"{name}: Einzelnen Vergleichswert angeben")
    if source == "supply" and (
        target not in ("grid", "island", "uncertain")
        or condition["op"] not in ("eq", "ne")
    ):
        raise vol.Invalid("Betriebsart wählen.")
    if source == "window" and target not in ("on", "off"):
        raise vol.Invalid(f"{name}: Tarifstatus als on oder off angeben")
    if source == "tariff_level" and (
        target not in ("high", "low") or condition["op"] not in ("eq", "ne")
    ):
        raise vol.Invalid(f"{name}: Hoch- oder Niedertarif auswählen")
    numeric = source in ("price", "calculation", *MORNING_SOURCES) or (
        source == "entity" and condition["op"] not in ("eq", "ne")
    )
    if numeric and _finite(target) is None:
        raise vol.Invalid(f"{name}: Zahlenwert für den Vergleich angeben")


def condition_readings(condition: dict) -> tuple[dict, ...]:
    """Return the Home Assistant readings used by a condition."""
    source = condition["source"]
    if source == "group":
        return tuple(
            row
            for member in condition["conditions"]
            for row in condition_readings(member)
        )
    if source == "calculation":
        return tuple(condition["operands"])
    return (condition,) if source == "entity" else ()


def condition_max_age(hass: HomeAssistant, row: dict, config: dict) -> timedelta | None:
    if "max_age" in row:
        return timedelta(seconds=row["max_age"])
    entity = row["entity"]
    if not entity.startswith("sensor."):
        return None
    registered = er.async_get(hass).async_get(entity)
    if registered is not None and registered.platform in FORECAST_PROVIDERS:
        return rule_age(config)
    return MAX_SAMPLE_AGE


def _valid_time(value: str) -> bool:
    try:
        return time.fromisoformat(value).strftime("%H:%M") == value
    except ValueError:
        return False


def _finite(value: Any) -> float | None:
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if isfinite(value) else None


def weekly_slots(rows: list[dict], day: date, zone: tzinfo) -> tuple[PriceSlot, ...]:
    """Build real elapsed intervals using local weekdays, including DST folds."""
    schedule = tuple(
        (row["start"], row["end"], row["price"])
        for row in rows
        if row["day"] == day.weekday()
    )
    return _weekly_day(schedule, day, zone)


@lru_cache(maxsize=32)
def _weekly_day(
    schedule: tuple[tuple[str, str, float], ...], day: date, zone: tzinfo
) -> tuple[PriceSlot, ...]:
    """Reuse the same local days across control cycles and draft previews."""
    start = datetime.combine(day, time.min, zone).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(UTC)
    prices: list[float | None] = [None] * 1440
    for left, right, price in schedule:
        first, last = _minute(left), _minute(right)
        prices[first:last] = [price] * (last - first)
    slots: list[PriceSlot] = []
    while start < end:
        local = start.astimezone(zone)
        price = prices[local.hour * 60 + local.minute]
        next_minute = start + timedelta(minutes=1)
        if price is not None:
            if slots and slots[-1].end == start and slots[-1].price == price:
                slots[-1] = PriceSlot(slots[-1].start, next_minute, price)
            else:
                slots.append(PriceSlot(start, next_minute, price))
        start = next_minute
    return tuple(slots)


def _minute(value: str) -> int:
    hour, minute = map(int, value.split(":"))
    return hour * 60 + minute


@dataclass(frozen=True)
class Decision:
    action: str
    priority: int
    reason: str
    rule_id: str | None = None


def with_input_polarities(workspace: dict) -> dict:
    polarities = {
        row["entity"]: row["active_on"]
        for row in workspace.get("points", ())
        if row["kind"] == "input" and "active_on" in row
    }
    return {**workspace, "input_polarities": polarities}


def _permission_state(
    hass: HomeAssistant, rule: dict, now: datetime, polarities: dict[str, bool]
) -> str | None:
    entity = rule["entity"]
    if max_age := rule.get("max_age"):
        state = reading(hass, entity, now, timedelta(seconds=max_age))
    else:
        state = hass.states.get(entity)
    return input_state(state.state, polarities.get(entity, True)) if state else None


def blocking_permissions(hass: HomeAssistant, config: dict, now: datetime):
    """Yield the configured input rules whose release is missing."""
    polarities = config.get("input_polarities", {})
    for rule in config.get("permissions", ()):
        if not rule["enabled"]:
            continue
        if _permission_state(hass, rule, now, polarities) != rule["state"]:
            yield rule


def blocked_priority(hass: HomeAssistant, config: dict, now: datetime) -> int:
    """Find the highest priority blocked by a configured input requirement."""
    return max(
        (rule["priority"] for rule in blocking_permissions(hass, config, now)),
        default=-10002,
    )


def decide(
    hass: HomeAssistant,
    config: dict,
    load: dict,
    now: datetime,
    local: datetime,
    price: float | None,
    window: bool | None,
) -> Decision:
    if load.get("request"):
        state = hass.states.get(load["request"])
        if (
            state is None
            or input_state(
                state.state,
                config.get("input_polarities", {}).get(load["request"], True),
            )
            != "on"
        ):
            return Decision("off", 10001, "missing_request")
    if (
        load.get("override")
        and load.get("override_until")
        and now < datetime.fromisoformat(load["override_until"])
    ):
        return Decision(load["override"], 10000, "override")
    candidates = [
        rule
        for rule in config.get("rules", [])
        if rule["load"] == load["id"]
        and rule["enabled"]
        and matches_conditions(hass, config, rule, now, local, price, window)
    ]
    if not candidates:
        return Decision("off", -10001, "no_rule")
    winner = max(
        candidates, key=lambda rule: (rule["priority"], rule["action"] == "off")
    )
    return Decision(
        winner["action"], winner["priority"], winner["name"], winner.get("id")
    )


def matches_conditions(hass, config, rule, now, local, price, window) -> bool:
    return evaluate_conditions(hass, config, rule, now, local, price, window) is True


def evaluate_conditions(
    hass, config, rule, now, local, price, window, issues=None, checks=None
) -> bool | None:
    """Return an indeterminate result when unavailable inputs prevent evaluation."""
    if period := rule.get("tariff_window"):
        # The window is a gate on the whole rule, independent of AND/OR/XOR.
        level = config.get("current_tariff_level")
        if config.get("tariff_paused") or level not in ("low", "high"):
            _condition_issue(issues, "rule_tariff_level_unavailable")
            return None
        if period != level:
            return False
        if rule.get("morning_start") == "tariff" and not config.get("tariff_peak"):
            _condition_issue(issues, "morning_no_peak")
            return None
    if not rule["conditions"]:
        return True
    if config.get("tariff_paused") and any(
        part["source"] in {"price", "window", "tariff_level"}
        for item in rule["conditions"]
        for part in item.get("conditions", [item])
    ):
        return None
    morning = config.get("morning_values", {}).get(rule.get("morning_start"))
    results = [
        _matches(hass, row, now, local, price, window, config, issues, morning)
        for row in rule["conditions"]
    ]
    if checks is not None:
        checks.extend(
            {"source": row["source"], "matched": result}
            for row, result in zip(rule["conditions"], results, strict=True)
        )
    return _combine_conditions(rule.get("logic", "all"), results)


def evaluate_draft_condition(
    hass: HomeAssistant,
    config: dict,
    draft: dict,
    now: datetime,
    local: datetime,
    price: float | None,
    window: bool | None,
) -> bool | None:
    """Check a condition independently of the rest of the draft rule."""
    try:
        if draft.get("source") == "permission":
            rule = _PERMISSION(
                {
                    **{key: value for key, value in draft.items() if key != "source"},
                    "id": "preview",
                    "name": "Preview",
                }
            )
            state = _permission_state(
                hass, rule, now, config.get("input_polarities", {})
            )
            return state == rule["state"] if state in ("on", "off") else None
        draft = dict(draft)
        start = draft.pop("morning_start", None)
        if start not in (None, "tariff") and (
            not isinstance(start, str) or not _valid_time(start)
        ):
            return None
        condition = vol.Any(_CONDITION_GROUP, _CONDITION)(draft)
        for row in condition.get("conditions", [condition]):
            if isinstance(row["value"], str) and not row["value"].strip():
                return None
            _validate_condition("Bedingung", row)
    except vol.Invalid:
        return None
    return evaluate_conditions(
        hass,
        config,
        {"conditions": [condition], "morning_start": start},
        now,
        local,
        price,
        window,
    )


def _combine_conditions(logic: str, results: list[bool | None]) -> bool | None:
    matched = results.count(True)
    unknown = results.count(None)
    maximum = matched + unknown
    if logic in ("all", "nand"):
        result = (
            True
            if matched == len(results)
            else (False if maximum < len(results) else None)
        )
    elif logic in ("any", "nor"):
        result = True if matched > 0 else False if maximum == 0 else None
    elif logic == "one":
        result = matched == 1 if not unknown else False if matched > 1 else None
    else:
        result = None if unknown else matched % 2 == 1
    if result is not None and logic in ("nand", "nor", "xnor"):
        return not result
    return result


def _condition_issue(issues: list | None, reason: str, entity: str | None = None):
    if issues is not None:
        issue = {"reason": reason}
        if entity is not None:
            issue["entity"] = entity
        if issue not in issues:
            issues.append(issue)


def _condition_value(
    hass: HomeAssistant, row: dict, now: datetime, issues: list | None, config: dict
) -> tuple[Any, str]:
    entity = row["entity"]
    state = hass.states.get(entity)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        _condition_issue(issues, "rule_input_unavailable", entity)
        return None, ""
    max_age = condition_max_age(hass, row, config)
    run = run_for_sensor(hass, entity) if entity.startswith("sensor.") else None
    if max_age is not None and (
        not fresh(state, now, max_age)
        or (run and forecast_run(hass, run, now, max_age) is None)
    ):
        _condition_issue(issues, "rule_input_stale", entity)
        return None, ""
    if attribute := row.get("attribute"):
        value = state.attributes.get(attribute)
        if not isinstance(value, (str, int, float)):
            _condition_issue(issues, "rule_input_invalid", entity)
            return None, ""
        return value, ""
    return state.state, state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or ""


def _calculate_condition(
    hass: HomeAssistant, row: dict, now: datetime, issues: list | None, config: dict
) -> float | None:
    values = []
    units = []
    operation = row["calculation"]
    for operand in row["operands"]:
        raw, unit = _condition_value(hass, operand, now, issues, config)
        if raw is None:
            continue
        value = None if isinstance(raw, bool) else _finite(raw)
        if value is None:
            _condition_issue(issues, "rule_input_invalid", operand["entity"])
            continue
        unit, factor = CALCULATION_UNITS.get(unit, (unit, 1))
        values.append(value * factor)
        units.append(unit)
    if len(values) != len(row["operands"]):
        return None
    if operation not in ("product", "quotient") and len(set(units)) != 1:
        _condition_issue(issues, "rule_unit_mismatch")
        return None

    first, *rest = values
    if operation == "product":
        value = prod(values)
    elif operation == "quotient":
        for divisor in rest:
            if divisor == 0:
                _condition_issue(issues, "rule_division_zero")
                return None
            first /= divisor
        value = first
    elif operation == "difference":
        value = first - sum(rest)
    elif operation == "average":
        value = sum(values) / len(values)
    elif operation == "min":
        value = min(values)
    elif operation == "max":
        value = max(values)
    else:
        value = sum(values)
    result = _finite(value)
    if result is None:
        _condition_issue(issues, "rule_input_invalid")
    return result


def _matches(
    hass: HomeAssistant,
    row: dict,
    now: datetime,
    local: datetime,
    price: float | None,
    window: bool | None,
    config: dict,
    issues: list | None,
    morning: dict[str, float] | None,
) -> bool | None:
    source = row["source"]
    if source == "group":
        return _combine_conditions(
            row.get("logic", "all"),
            [
                _matches(
                    hass, member, now, local, price, window, config, issues, morning
                )
                for member in row["conditions"]
            ],
        )
    target = row["value"]
    if source == "supply":
        supply = config.get("supply")
        if (
            supply is None
            or supply == "disabled"
            or (supply not in ("grid", "island") and target != "uncertain")
        ):
            return None
        return COMPARATORS[row["op"]](supply, target)
    if source == "weekday":
        return local.weekday() in target
    if source == "time_range":
        clock, end = local.strftime("%H:%M"), row["end_time"]
        return target <= clock < end if target < end else clock >= target or clock < end
    if source == "entity":
        value, _ = _condition_value(hass, row, now, issues, config)
        if value is not None and not row.get("attribute"):
            value = input_state(
                value, config.get("input_polarities", {}).get(row["entity"], True)
            )
        if isinstance(value, bool):
            value = "true" if value else "false"
    elif source == "calculation":
        value = _calculate_condition(hass, row, now, issues, config)
    elif source in MORNING_SOURCES:
        value = (morning or {}).get(source)
        if value is None:
            _condition_issue(issues, "morning_no_forecast")
            return None
    elif source == "price":
        value = price
    elif source == "tariff_level":
        tariff_level = config.get("current_tariff_level")
        if tariff_level is None:
            _condition_issue(issues, "rule_tariff_level_unavailable")
            return None
        value = tariff_level
    elif source == "time":
        value = local.strftime("%H:%M")
    else:
        if window is None:
            _condition_issue(issues, "rule_price_unavailable")
            return None
        value = "on" if window else "off"
    if source in ("price", "calculation", *MORNING_SOURCES) or (
        source == "entity"
        and (row["op"] not in ("eq", "ne") or not isinstance(target, str))
    ):
        original = value
        value, target = _finite(value), _finite(target)
        if source == "entity" and original is not None and value is None:
            _condition_issue(issues, "rule_input_invalid", row["entity"])
        elif source == "price" and value is None:
            _condition_issue(issues, "rule_price_unavailable")
    elif source == "entity" and value is not None:
        numeric_state = row.get("attribute") or row["entity"].split(".", 1)[0] in (
            "sensor",
            "number",
            "input_number",
        )
        numeric_value, numeric_target = _finite(value), _finite(target)
        if numeric_state and numeric_value is not None and numeric_target is not None:
            value, target = numeric_value, numeric_target
        else:
            value = str(value)
    if value is None or target is None:
        return None
    return COMPARATORS[row["op"]](value, target)
