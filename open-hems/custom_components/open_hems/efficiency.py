"""Measurement calculations independent of Home Assistant."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from math import isclose, isfinite

BATTERY_METER_INTERVAL = 120.0
BATTERY_SOC_SPAN = 10.0
_BATTERY_REVERSE_DEADBAND_KWH = 0.02
_BATTERY_PAIR_MAX_AGE = 48 * 3600
_HEATER_MIN_INPUT_KWH = 0.02


def inverter_efficiency(
    ac_power: float, dc_power: float, minimum_dc_power: float
) -> float | None:
    """Return the instantaneous DC-to-AC ratio in percent."""
    if dc_power < minimum_dc_power or not 0 < ac_power <= dc_power:
        return None
    return 100 * (ac_power / dc_power)


@dataclass(frozen=True)
class BatterySample:
    time: float
    soc: float
    charged: float
    discharged: float

    def at_soc(self, other: BatterySample, target: float) -> BatterySample:
        """Interpolate the meter readings at a crossed SoC boundary."""
        fraction = (target - self.soc) / (other.soc - self.soc)
        return BatterySample(
            self.time + fraction * (other.time - self.time),
            target,
            self.charged + fraction * (other.charged - self.charged),
            self.discharged + fraction * (other.discharged - self.discharged),
        )


class BatteryPowerMeter:
    """Integrate signed watts into two in-memory energy counters."""

    def __init__(self, max_power_w: float) -> None:
        self.max_power_w = max_power_w
        self.reset()

    def reset(self) -> None:
        self.previous: tuple[float, float] | None = None
        self.charged = self.discharged = 0.0

    def update(self, time: float, soc: float, watts: float) -> BatterySample | None:
        """Integrate new power reports, with discharge as the positive direction."""
        if abs(watts) > self.max_power_w:
            self.reset()
            return None

        if self.previous is not None:
            previous_time, previous_power = self.previous
            elapsed = time - previous_time
            if elapsed == 0:
                return BatterySample(time, soc, self.charged, self.discharged)
            if not 0 < elapsed <= BATTERY_METER_INTERVAL:
                self.reset()
                self.previous = (time, watts)
                return None

            kwh_per_watt = elapsed / 3_600_000
            if previous_power * watts < 0:
                # The linear segment crosses zero. Integrate both triangles.
                charging = max(-previous_power, -watts)
                discharging = max(previous_power, watts)
                scale = kwh_per_watt / (2 * (charging + discharging))
                self.charged += charging * charging * scale
                self.discharged += discharging * discharging * scale
            else:
                energy = (previous_power + watts) * 0.5 * kwh_per_watt
                self.charged += max(0.0, -energy)
                self.discharged += max(0.0, energy)

        self.previous = (time, watts)
        return BatterySample(time, soc, self.charged, self.discharged)


@dataclass(frozen=True)
class BatteryResult:
    charged_kwh: float
    discharged_kwh: float
    lower_soc: float
    upper_soc: float

    @property
    def percent(self) -> float:
        return 100 * (self.discharged_kwh / self.charged_kwh)

    @property
    def valid(self) -> bool:
        return (
            isfinite(self.charged_kwh)
            and isfinite(self.discharged_kwh)
            and self.charged_kwh > _BATTERY_REVERSE_DEADBAND_KWH
            and 0 < self.discharged_kwh <= self.charged_kwh
            and 0 <= self.lower_soc < self.upper_soc <= 100
            and isclose(self.upper_soc - self.lower_soc, BATTERY_SOC_SPAN)
        )


class BatteryWindow:
    """Compare the last ten SoC points of charging with the return through them."""

    def __init__(self, max_power_w: float) -> None:
        self.max_increment = max_power_w * BATTERY_METER_INTERVAL / 3_600_000 + 0.01
        self._charge_points: deque[BatterySample] = deque()
        self._discharge_start: BatterySample | None = None
        self.previous: BatterySample | None = None
        self.status = "waiting_for_charge"

    def _reset(self, status: str, sample: BatterySample | None) -> None:
        self.previous = sample
        self._charge_points.clear()
        self._discharge_start = None
        self.status = status

    def update(self, sample: BatterySample | None) -> BatteryResult | None:
        if sample is None:
            self._reset("waiting_for_data", None)
            return None

        previous = self.previous
        if previous is None:
            self.previous = sample
            self.status = "waiting_for_charge"
            return None
        if sample.time == previous.time:
            return None

        if not (
            0 < sample.time - previous.time <= BATTERY_METER_INTERVAL
            and 0 <= sample.charged - previous.charged <= self.max_increment
            and 0 <= sample.discharged - previous.discharged <= self.max_increment
        ):
            self._reset("invalid_cycle", sample)
            return None
        self.previous = sample

        if (start := self._discharge_start) is not None:
            return self._discharge(start, previous, sample)
        if sample.soc < previous.soc:
            if not self._charge_points or self.status != "waiting_for_discharge":
                self._reset("waiting_for_charge", sample)
                return None
            start = self._charge_points[-1]
            if sample.time - start.time > _BATTERY_PAIR_MAX_AGE:
                self._reset("waiting_for_charge", sample)
                return None
            self._discharge_start = start
            self.status = "discharging"
            return self._discharge(start, previous, sample)

        self._remember_charge(previous, sample)
        return None

    def _remember_charge(self, previous: BatterySample, sample: BatterySample) -> None:
        points = self._charge_points
        if not points:
            if sample.soc == previous.soc and sample.charged == previous.charged:
                return
            if sample.discharged - previous.discharged > _BATTERY_REVERSE_DEADBAND_KWH:
                return
            points.append(previous)
            self.status = "charging"

        top = points[-1]
        if sample.soc == top.soc:
            # Keep the initial baseline and stop advancing the peak once
            # discharge energy starts rising, even if the displayed SoC is flat.
            if (
                len(points) > 1
                and sample.charged > top.charged
                and sample.discharged == top.discharged
            ):
                points[-1] = sample
            return

        if sample.discharged - points[0].discharged > _BATTERY_REVERSE_DEADBAND_KWH:
            self._reset("invalid_cycle", sample)
            if sample.discharged - previous.discharged > _BATTERY_REVERSE_DEADBAND_KWH:
                return
            points.append(previous)
        points.append(sample)
        lower = sample.soc - BATTERY_SOC_SPAN
        # Retain the two samples bracketing the lower edge of the current window.
        while len(points) > 2 and points[1].soc <= lower:
            points.popleft()
        self.status = "waiting_for_discharge" if points[0].soc <= lower else "charging"

    def _discharge(
        self, start: BatterySample, previous: BatterySample, sample: BatterySample
    ) -> BatteryResult | None:
        if sample.soc > previous.soc:
            self._reset("invalid_cycle", sample)
            self._remember_charge(previous, sample)
            return None

        lower = start.soc - BATTERY_SOC_SPAN
        end = (
            previous.at_soc(sample, lower)
            if previous.soc > lower >= sample.soc
            else sample
        )
        if (
            end.charged - start.charged > _BATTERY_REVERSE_DEADBAND_KWH
            or end.time - start.time > _BATTERY_PAIR_MAX_AGE
        ):
            self._reset("invalid_cycle", sample)
            return None
        if end.soc > lower:
            return None

        first, second = self._charge_points[0], self._charge_points[1]
        lower_charge = first if first.soc == lower else first.at_soc(second, lower)
        result = BatteryResult(
            start.charged - lower_charge.charged,
            end.discharged - start.discharged,
            lower,
            start.soc,
        )
        self._reset("waiting_for_charge" if result.valid else "invalid_cycle", sample)
        return result if result.valid else None


@dataclass(frozen=True)
class HeatingSample:
    time: float
    electric_kwh: float
    output: float


class HeatingWindow:
    """Compute a ratio over a fixed elapsed period."""

    def __init__(self, duration: float, *, cumulative_output: bool = False) -> None:
        self.duration = duration
        self.cumulative_output = cumulative_output
        self.samples: deque[HeatingSample] = deque()

    def update(self, sample: HeatingSample | None) -> float | None:
        if sample is None:
            self.samples.clear()
            return None
        if self.samples:
            previous = self.samples[-1]
            if sample.time <= previous.time:
                return None
            if (
                sample.time - previous.time > 15
                or sample.electric_kwh < previous.electric_kwh
                or (self.cumulative_output and sample.output < previous.output)
            ):
                self.samples.clear()
        self.samples.append(sample)

        boundary = sample.time - self.duration
        while len(self.samples) > 1 and self.samples[1].time <= boundary:
            self.samples.popleft()
        first = self.samples[0]
        if first.time > boundary or len(self.samples) < 2:
            return None

        second = self.samples[1]
        fraction = (boundary - first.time) / (second.time - first.time)
        energy_at_boundary = first.electric_kwh + fraction * (
            second.electric_kwh - first.electric_kwh
        )
        used_kwh = sample.electric_kwh - energy_at_boundary
        if used_kwh < _HEATER_MIN_INPUT_KWH:
            return None
        output_at_boundary = first.output + fraction * (second.output - first.output)
        return (sample.output - output_at_boundary) / used_kwh
