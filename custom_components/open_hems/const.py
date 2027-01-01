"""Constants for Open HEMS."""

from datetime import timedelta

DOMAIN = "open_hems"
LOG_RETENTION = timedelta(days=14)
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

DEFAULT_EXPORT_LIMIT = 0.0
DEFAULT_WASHER_POWER = 2000.0
DEFAULT_WASHER_MIN_WINDOW = 30
DEFAULT_UPDATE_INTERVAL = 5

MAX_SAMPLE_AGE = timedelta(seconds=120)
MAX_FORECAST_AGE = timedelta(hours=2)
EVENT_ADVISORY = f"{DOMAIN}_advisory"
