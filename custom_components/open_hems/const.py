"""Constants for Open HEMS."""

from datetime import timedelta

DOMAIN = "open_hems"
PLATFORMS = ["sensor", "binary_sensor"]

CONF_PV_POWER = "pv_power_entity"
CONF_GRID_POWER = "grid_power_entity"
CONF_BATTERY_POWER = "battery_power_entity"
CONF_BATTERY_SOC = "battery_soc_entity"
CONF_FORECAST_POWER = "forecast_power_entity"
CONF_FORECAST_REMAINING = "forecast_remaining_entity"
CONF_EXPORT_LIMIT = "export_limit_w"
CONF_GRID_SIGN = "grid_positive_is_import"
CONF_BATTERY_SIGN = "battery_positive_is_discharge"
CONF_WASHER_POWER = "washer_power_w"
CONF_WASHER_MIN_WINDOW = "washer_min_window_min"
CONF_NOTIFY_ENABLED = "notify_enabled"
CONF_EW_LOCK = "ew_lock_entity"
CONF_EW_ACTIVE_ON = "ew_active_on"
CONF_EW_LOAD_POWER = "ew_load_power_w"
CONF_EW_MIN_WINDOW = "ew_min_window_s"
CONF_EW_MIN_SOC = "ew_min_soc"

DEFAULT_EXPORT_LIMIT = 0.0
DEFAULT_WASHER_POWER = 2000.0
DEFAULT_WASHER_MIN_WINDOW = 30
DEFAULT_UPDATE_INTERVAL = 5
DEFAULT_EW_LOAD_POWER = 3000.0
DEFAULT_EW_MIN_WINDOW = 60
DEFAULT_EW_MIN_SOC = 40.0

MAX_SAMPLE_AGE = timedelta(seconds=120)
MAX_FORECAST_AGE = timedelta(hours=2)
EVENT_ADVISORY = f"{DOMAIN}_advisory"

LEGACY_EW_CONTROL_KEYS = {
    "ew_auto_override",
    "ew_override_actuator_entity",
    "ew_release_grace_s",
    "ew_max_grid_import_w",
    "ew_max_battery_discharge_w",
}
