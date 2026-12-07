"""Adapt Home Assistant inputs and retain the latest completed battery result."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util.dt import parse_datetime

from .const import CONF_BATTERY_POWER, CONF_BATTERY_SIGN, CONF_BATTERY_SOC, DOMAIN
from .efficiency import (
    BatteryPowerMeter,
    BatteryResult,
    BatterySample,
    BatteryWindow,
    HeatingSample,
    HeatingWindow,
    inverter_efficiency,
)
from .readings import ENERGY_TO_KWH, POWER_TO_WATTS, number, reading

INVERTER = "inverter"
BATTERY = "battery"
HEATING = "heating"

BATTERY_DISABLED = "disabled"
BATTERY_COUNTERS = "energy_counters"
BATTERY_SIGNED_POWER = "signed_power"
POWER_SIGN_AUTO = "configured"
POWER_SIGN_DISCHARGE = "positive_discharge"
POWER_SIGN_CHARGE = "positive_charge"

DEFAULT_MIN_INVERTER_DC_W = 100
DEFAULT_MAX_BATTERY_POWER_W = 15_000
DEFAULT_HEATING_WINDOW_MIN = 30

HEATING_SOURCE_AGE = timedelta(minutes=5)
INVERTER_SOURCE_AGE = timedelta(seconds=60)
_INVERTER_MAX_SKEW = timedelta(seconds=15)
_BATTERY_STORE_VERSION = 1

EfficiencyValue = float | str | datetime | None


def battery_source(options: dict[str, Any]) -> str:
    """Recognize the implicit counter selection from Open HEMS 0.4.0."""
    return options.get(
        "source",
        BATTERY_COUNTERS
        if options.get("charge_kwh") or options.get("discharge_kwh")
        else BATTERY_DISABLED,
    )


def battery_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(
        hass,
        _BATTERY_STORE_VERSION,
        f"{DOMAIN}.{entry_id}.efficiency",
        atomic_writes=True,
    )


class EfficiencyMonitor:
    """Measure configured equipment without sending any device commands."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        *,
        options: dict | None = None,
        profile_id: str | None = None,
        profile_soc: str | None = None,
    ) -> None:
        self.hass = hass
        config = entry.options if options is None else options
        self.inverter = config.get(INVERTER, {})
        self.battery = config.get(BATTERY, {})
        self.heating = config.get(HEATING, {})

        self._store = battery_store(
            hass, f"{entry.entry_id}.{profile_id}" if profile_id else entry.entry_id
        )
        self._battery_window: BatteryWindow | None = None
        self._battery_result: BatteryResult | None = None
        self._battery_finished: datetime | None = None
        self._battery_key: list[str | float | None] = []
        self._power_meter: BatteryPowerMeter | None = None
        self.power_entity: str | None = None
        self._power_sign = 1

        source = battery_source(self.battery)
        if source != BATTERY_DISABLED:
            max_power = self.battery.get("max_power_w", DEFAULT_MAX_BATTERY_POWER_W)
            self._battery_window = BatteryWindow(max_power)
            soc_entity = profile_soc if profile_id else entry.data.get(CONF_BATTERY_SOC)

            if source == BATTERY_SIGNED_POWER:
                configured_power = entry.data.get(CONF_BATTERY_POWER)
                self.power_entity = self.battery.get("power_entity") or configured_power
                direction = self.battery.get("power_sign", POWER_SIGN_AUTO)
                positive_discharge = direction == POWER_SIGN_DISCHARGE or (
                    direction == POWER_SIGN_AUTO
                    and (
                        self.power_entity != configured_power
                        or entry.data.get(CONF_BATTERY_SIGN, True)
                    )
                )
                self._power_sign = 1 if positive_discharge else -1
                self._power_meter = BatteryPowerMeter(max_power)
                self._battery_key = [
                    BATTERY_SIGNED_POWER,
                    soc_entity,
                    self.power_entity,
                    self._power_sign,
                    max_power,
                ]
            else:
                self._battery_key = [
                    soc_entity,
                    self.battery.get("charge_kwh"),
                    self.battery.get("discharge_kwh"),
                    max_power,
                ]

        duration = self.heating.get("duration_minutes", DEFAULT_HEATING_WINDOW_MIN) * 60
        self._temperature_window = HeatingWindow(duration)
        self._thermal_window = HeatingWindow(duration, cumulative_output=True)

    async def async_load(self) -> None:
        if self._battery_window is None:
            return
        saved = await self._store.async_load()
        if not saved:
            return
        saved_key = saved.get("key")
        if not isinstance(saved_key, list):
            return
        try:
            if saved_key == self._battery_key:
                lower, upper = saved["lower_soc"], saved["upper_soc"]
            elif (
                len(saved_key) == len(self._battery_key) + 2
                and saved_key[:-3] + saved_key[-1:] == self._battery_key
            ):
                # 0.4.0 and 0.4.1 stored the configured limits in the key.
                lower, upper = saved_key[-3:-1]
            else:
                return
            result = BatteryResult(
                float(saved["charged_kwh"]),
                float(saved["discharged_kwh"]),
                float(lower),
                float(upper),
            )
            timestamp = parse_datetime(saved["finished_at"])
        except (KeyError, ValueError, TypeError):
            return
        if result.valid and timestamp is not None and timestamp.tzinfo is not None:
            self._battery_result = result
            self._battery_finished = timestamp

    def _inverter_efficiency(self, now: datetime) -> float | None:
        ac_state = reading(
            self.hass, self.inverter.get("ac_power"), now, INVERTER_SOURCE_AGE
        )
        dc_state = reading(
            self.hass, self.inverter.get("dc_power"), now, INVERTER_SOURCE_AGE
        )
        if (
            ac_state is None
            or dc_state is None
            or abs(ac_state.last_reported - dc_state.last_reported) > _INVERTER_MAX_SKEW
        ):
            return None
        ac = number(ac_state, POWER_TO_WATTS)
        dc = number(dc_state, POWER_TO_WATTS)
        if ac is None or dc is None:
            return None
        return inverter_efficiency(
            ac, dc, self.inverter.get("minimum_dc_w", DEFAULT_MIN_INVERTER_DC_W)
        )

    def _battery_sample(
        self, now: datetime, sample_time: float, soc: float | None
    ) -> BatterySample | None:
        if self._power_meter is not None:
            state = reading(self.hass, self.power_entity, now)
            watts = number(state, POWER_TO_WATTS)
            if soc is None or state is None or watts is None:
                self._power_meter.reset()
                return None
            return self._power_meter.update(
                state.last_reported.timestamp(), soc, watts * self._power_sign
            )

        charged = number(
            reading(self.hass, self.battery.get("charge_kwh"), now),
            ENERGY_TO_KWH,
            minimum=0,
        )
        discharged = number(
            reading(self.hass, self.battery.get("discharge_kwh"), now),
            ENERGY_TO_KWH,
            minimum=0,
        )
        if soc is None or charged is None or discharged is None:
            return None
        return BatterySample(sample_time, soc, charged, discharged)

    async def _async_battery_readings(
        self, now: datetime, sample_time: float, soc: float | None
    ) -> dict[str, EfficiencyValue]:
        if self._battery_window is None:
            return {}
        sample = self._battery_sample(now, sample_time, soc)
        if result := self._battery_window.update(sample):
            self._battery_result, self._battery_finished = result, now
            saved = {
                "key": self._battery_key,
                "charged_kwh": result.charged_kwh,
                "discharged_kwh": result.discharged_kwh,
                "lower_soc": result.lower_soc,
                "upper_soc": result.upper_soc,
                "finished_at": now.isoformat(),
            }
            await self._store.async_save(saved)

        last_result = self._battery_result
        return {
            "battery_round_trip": last_result.percent if last_result else None,
            "battery_cycle_charged": last_result.charged_kwh if last_result else None,
            "battery_cycle_discharged": last_result.discharged_kwh
            if last_result
            else None,
            "battery_cycle_lower_soc": last_result.lower_soc if last_result else None,
            "battery_cycle_upper_soc": last_result.upper_soc if last_result else None,
            "battery_cycle_completed_at": self._battery_finished,
            "battery_cycle_status": self._battery_window.status,
        }

    def _heating_readings(
        self, now: datetime, sample_time: float
    ) -> dict[str, EfficiencyValue]:
        energy = number(
            reading(
                self.hass, self.heating.get("electric_kwh"), now, HEATING_SOURCE_AGE
            ),
            ENERGY_TO_KWH,
            minimum=0,
        )
        temperature = reading(
            self.hass, self.heating.get("room_temperature"), now, HEATING_SOURCE_AGE
        )
        celsius = number(temperature, {"°C": 1.0, "°F": 5 / 9, "K": 1.0})
        if celsius is not None:
            # Temperature differences use the same scale in K and °C.
            temperature_unit = temperature.attributes.get("unit_of_measurement")
            celsius -= {"°F": 32 * 5 / 9, "K": 273.15}.get(temperature_unit, 0)
        thermal = number(
            reading(
                self.hass, self.heating.get("thermal_kwh"), now, HEATING_SOURCE_AGE
            ),
            ENERGY_TO_KWH,
            minimum=0,
        )
        return {
            "heating_room_response": self._temperature_window.update(
                HeatingSample(sample_time, energy, celsius)
                if energy is not None and celsius is not None
                else None
            ),
            "heating_cop": self._thermal_window.update(
                HeatingSample(sample_time, energy, thermal)
                if energy is not None and thermal is not None
                else None
            ),
        }

    async def async_update(
        self, now: datetime, sample_time: float, soc: float | None
    ) -> dict[str, EfficiencyValue]:
        """Update the active measurements and publish their latest values."""
        values = await self._async_battery_readings(now, sample_time, soc)
        if self.inverter.get("ac_power"):
            values["inverter_efficiency"] = self._inverter_efficiency(now)
        if self.heating.get("electric_kwh"):
            values.update(self._heating_readings(now, sample_time))
        return values
