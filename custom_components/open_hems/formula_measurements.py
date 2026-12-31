"""Collect synchronised operands for time and state-of-charge formulas."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import CONF_BATTERY_SOC, DEFAULT_UPDATE_INTERVAL, DOMAIN
from .formula import finite_number
from .readings import ENERGY_TO_KWH, PERCENT, POWER_TO_WATTS, number, reading
from .soc_counters import SocCounters

POWER_METHODS = ("energy", "positive", "negative")
METHODS = ("delta", "counter", "average", "start", "end", *POWER_METHODS)
MAX_GAP = DEFAULT_UPDATE_INTERVAL * 3


def measurement_store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(
        hass, 1, f"{DOMAIN}.{entry_id}.formula_measurements", atomic_writes=True
    )


@dataclass
class Sample:
    time: float
    reported: float
    values: list[float]
    units: list[str | None]
    position: float | None


@dataclass
class Interval:
    start: float
    values: list[float]
    seconds: float = 0
    returning: bool = False
    peak: float | None = None


@dataclass
class ChargePoint:
    """Totals at one candidate lower bound of a moving SOC window."""

    soc: float
    time: float
    values: list[float]


@dataclass
class Result:
    start: float
    end: float
    reported: float
    values: list[float]
    units: list[str | None]
    lower_soc: float | None = None
    upper_soc: float | None = None
    soc_points: float | None = None
    charge_steps: list[float] | None = None
    discharge_steps: list[float] | None = None


class FormulaMeasurement:
    """Keep running totals and the most recent complete interval."""

    def __init__(self, formula: dict, *, positive_discharge: bool = True) -> None:
        self.window = formula["window"]
        self.capacity: deque[tuple[float, float]] = deque(maxlen=30)
        self.inputs = [t for t in formula["tokens"] if t["kind"] == "entity"]
        self.methods = [t["measurement"] for t in self.inputs]
        self.counters: SocCounters | None = None
        if self.window["mode"] == "soc_delta" and len(self.methods) == 2:
            if set(self.methods) == {"positive", "negative"}:
                charge = self.methods.index(
                    "negative" if positive_discharge else "positive"
                )
                self.counters = SocCounters(self.window["delta"], charge)
            elif self.methods == ["counter", "counter"]:
                self.counters = SocCounters(self.window["delta"], None)
        self.previous: Sample | None = None
        self.active: Interval | None = None
        self.charge: deque[ChargePoint] = deque()
        self.last: Result | None = None
        self.issue: str | None = None
        self.entity: str | None = None

    def snapshot(self) -> dict:
        return {
            "window": self.window,
            **(
                {"capacity": [list(point) for point in self.capacity]}
                if self.counters
                else {}
            ),
            **({"counters": self.counters.snapshot()} if self.counters else {}),
            "inputs": self.inputs,
            "previous": asdict(self.previous) if self.previous else None,
            "active": asdict(self.active) if self.active else None,
            "charge": [vars(point) for point in self.charge],
            "last": asdict(self.last) if self.last else None,
        }

    def restore(self, data: dict) -> None:
        if data.get("window") != self.window or data.get("inputs") != self.inputs:
            return
        saved = data.get("counters")
        if (
            self.counters
            and saved
            and self.counters.charge_index is not None
            and saved["charge_index"] != self.counters.charge_index
        ):
            return
        if last := data.get("last"):
            self.last = Result(**last)
        if self.counters:
            # Keep the last complete result on upgrade. An old peak trace
            # does not contain the separate directional point histories.
            if not saved:
                return
            self.counters.restore(saved)
            if "capacity" in data:
                self.capacity.extend((end, kwh) for end, kwh in data["capacity"])
            elif self.last and self.last.soc_points and self.last.discharge_steps:
                self._record_capacity(
                    self.last.end, self.last.discharge_steps, self.last.soc_points
                )
        if previous := data.get("previous"):
            self.previous = Sample(**previous)
            if active := data.get("active"):
                self.active = Interval(**active)
                self.charge = deque(ChargePoint(**p) for p in data.get("charge", ()))

    def status(self) -> dict:
        """Expose only display data, never the mutable accumulators."""
        return {
            "issue": self.issue,
            **({"counters": self.counters.status()} if self.counters else {}),
            "entity": self.entity,
            "started": self.active.start if self.active else None,
            "returning": bool(self.active and self.active.returning),
            "peak": self.active.peak if self.active else None,
            "lower_soc": self._lower_soc(),
            "last": asdict(self.last) if self.last else None,
        }

    def _read(self, hass: HomeAssistant, now: datetime) -> Sample | None:
        position = None
        reported = stamp = now.timestamp()
        if self.window["mode"] in ("soc", "soc_delta"):
            self.entity = self.window[CONF_BATTERY_SOC]
            state = reading(hass, self.entity, now)
            soc = number(state, PERCENT, minimum=0, maximum=100)
            if state is None or soc is None:
                return None
            reported = min(reported, state.last_reported.timestamp())
            position = soc
            if self.window["mode"] == "soc":
                # Both 40 -> 80 and 80 -> 40 run from position 0 to 1.
                start = self.window["start"]
                position = (soc - start) / (self.window["end"] - start)
                if not isfinite(position):
                    self.issue = "overflow"
                    return None

        values, units = [], []
        for token in self.inputs:
            self.entity = token["entity"]
            state = reading(hass, self.entity, now)
            if state is None or (value := finite_number(state.state)) is None:
                return None
            unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
            if unit is not None and not isinstance(unit, str):
                return None
            method = token["measurement"]
            if method in POWER_METHODS or method == "counter":
                factors = ENERGY_TO_KWH if method == "counter" else POWER_TO_WATTS
                value = number(state, factors) if unit else None
                if value is None:
                    self.issue = "counter_unit" if method == "counter" else "power_unit"
                    return None
                if method == "positive":
                    value = max(0, value)
                elif method == "negative":
                    value = max(0, -value)
                unit = "kWh"
            reported = min(reported, state.last_reported.timestamp())
            values.append(value)
            units.append(unit)
        self.entity = None
        return Sample(stamp, reported, values, units, position)

    def update(self, hass: HomeAssistant, now: datetime) -> None:
        """Reject gaps without dropping completed directional contributions."""
        self.issue = None
        previous = self.previous
        current = self.previous = self._read(hass, now)
        if current is None:
            self.charge.clear()
            self.active = None
            self.issue = self.issue or "missing"
            if self.counters:
                self.counters.interrupt(self.issue)
            return
        if previous:
            if not 0 <= current.time - previous.time <= MAX_GAP:
                self.issue = "gap"
            elif previous.units != current.units:
                self.issue = "unit_change"
            elif any(
                method == "counter" and current.values[i] < previous.values[i]
                for i, method in enumerate(self.methods)
            ):
                self.issue = "reset"
            if self.issue:
                if self.counters:
                    self.counters.interrupt(self.issue)
                self.charge.clear()
                previous = self.active = None
        if current.position is None:
            if self.active is None or previous is None:
                self.active = Interval(current.time, current.values.copy())
                return
            stop = self.active.start + self.window["minutes"] * 60
            self._accumulate(previous, current, previous.time, min(current.time, stop))
            if current.time >= stop:
                # Split a refresh that straddles the boundary so subsequent
                # intervals stay aligned with the initial start time.
                self._finish(current, stop)
                self.active = Interval(stop, self._at(previous, current, stop))
                self._accumulate(previous, current, stop, current.time)
        elif previous is not None:
            if self.counters:
                self._count_points(previous, current)
            elif self.window["mode"] == "soc_delta":
                self._soc_delta(previous, current)
            else:
                self._soc(previous, current)
        if self.active and not all(map(isfinite, self.active.values)):
            self.charge.clear()
            self.active = None
            self.issue = "overflow"

    def _count_points(self, previous: Sample, current: Sample) -> None:
        assert (
            self.counters
            and current.position is not None
            and previous.position is not None
        )
        elapsed = current.time - previous.time
        energy = [
            current.values[i] - previous.values[i]
            if method == "counter"
            else previous.values[i] * (elapsed / 3_600_000)
            for i, method in enumerate(self.methods)
        ]
        completed = self.counters.add(
            current.position - previous.position, energy, previous.time, current.time
        )
        if not completed:
            return
        # One SOC jump may complete multiple pairs. Preserve each point for
        # the trend while the formula continues to use the newest pair.
        for charge, discharge in completed:
            self._record_capacity(
                max(charge.end, discharge.end), discharge.steps, self.counters.target
            )
        charge, discharge = completed[-1]
        values = [sum(charge.steps), sum(discharge.steps)]
        if self.counters.charge_index == 1:
            values.reverse()
        if not all(map(isfinite, values)):
            self.issue = "overflow"
            return
        end = max(charge.end, discharge.end)
        self.last = Result(
            min(charge.start, discharge.start),
            end,
            min(end, current.reported),
            values,
            current.units,
            soc_points=self.counters.target,
            charge_steps=charge.steps,
            discharge_steps=discharge.steps,
        )

    def _record_capacity(self, end: float, steps: list[float], points: float) -> None:
        """Extrapolate discharged kWh at the meter, independent of formula order."""
        kwh = sum(steps) / points * 100
        if isfinite(kwh) and kwh > 0:
            self.capacity.append((end, kwh))

    def _lower_soc(self) -> float | None:
        if not self.active or self.active.peak is None:
            return None
        lower = round(self.active.peak - self.window["delta"], 10)
        if self.active.returning or (self.charge and self.charge[0].soc <= lower):
            return lower
        return None

    def _remember_charge(self, sample: Sample) -> None:
        """Keep the first and latest point per tenth, including SOC plateaus."""
        assert self.active is not None and sample.position is not None
        points = self.charge
        if len(points) >= 2 and int(points[-2].soc * 10) == int(sample.position * 10):
            points.pop()
        # The initial value is a reading. Every other operand except the
        # end value needs a cumulative baseline to subtract at the turn.
        values = [
            sample.values[i]
            if method == "start"
            else self.active.values[i]
            if self.active.seconds
            else 0.0
            for i, method in enumerate(self.methods)
        ]
        points.append(ChargePoint(sample.position, sample.time, values))

    def _begin_return(self, lower: float, peak_time: float) -> None:
        """Remove the part charged before the final SOC band was crossed."""
        active = self.active
        assert active is not None
        first, second = self.charge[0], self.charge[1]
        fraction = (lower - first.soc) / (second.soc - first.soc)
        active.start = first.time + (second.time - first.time) * fraction
        active.seconds = peak_time - active.start
        for i, method in enumerate(self.methods):
            if method == "end":
                continue
            base = first.values[i] + (second.values[i] - first.values[i]) * fraction
            if method == "start":
                active.values[i] = base
            else:
                active.values[i] -= base
        active.returning = True
        self.charge.clear()

    def _soc_delta(self, previous: Sample, current: Sample) -> None:
        """Match the final part of a charge with its return over the same SOC."""
        a, b = previous.position, current.position
        assert a is not None and b is not None
        if b > a:
            # An interrupted return cannot be spliced into the next charge.
            if self.active is None or self.active.returning:
                self.active = Interval(previous.time, previous.values.copy())
                self.charge.clear()
            self.active.peak = b
            if not self.charge or self.charge[-1].time != previous.time:
                self._remember_charge(previous)
            self._accumulate(previous, current, previous.time, current.time)
            self._remember_charge(current)
            lower = round(b - self.window["delta"], 10)
            while len(self.charge) > 1 and self.charge[1].soc <= lower:
                self.charge.popleft()
            return
        if self.active is None:
            return
        if b == a:
            self._accumulate(previous, current, previous.time, current.time)
            return
        lower = self._lower_soc()
        if lower is None:
            self.active = None
            self.charge.clear()
            return
        if not self.active.returning:
            self._begin_return(lower, previous.time)
        end = current.time
        if b < lower:
            end = previous.time + (current.time - previous.time) * (a - lower) / (a - b)
        self._accumulate(previous, current, previous.time, end)
        if b <= lower:
            self._finish(current, end)

    def _soc(self, previous: Sample, current: Sample) -> None:
        a, b = previous.position, current.position
        assert a is not None and b is not None

        def crossing(limit: float) -> float:
            return previous.time + (current.time - previous.time) * (limit - a) / (
                b - a
            )

        if self.active is None:
            # Starting the integration inside the band is not a full pass.
            if not a <= 0 < b:
                return
            start = crossing(0)
            self.active = Interval(start, self._at(previous, current, start))
        # Only include the selected band, even if the battery charges past
        # the upper threshold before returning through it hours later.
        if a >= 1 and b >= 1:
            return
        start = crossing(0) if a < 0 else crossing(1) if a > 1 else previous.time
        end = crossing(0) if b < 0 else crossing(1) if b > 1 else current.time
        self._accumulate(previous, current, start, end)
        if b >= 1:
            if self.window.get("round_trip"):
                self.active.returning = True
            else:
                self._finish(current, end)
        elif b <= 0:
            if self.active.returning:
                self._finish(current, end)
            else:
                self.active = None

    @staticmethod
    def _at(previous: Sample, current: Sample, stamp: float) -> list[float]:
        if stamp <= previous.time:
            return previous.values.copy()
        if stamp >= current.time:
            return current.values.copy()
        fraction = (stamp - previous.time) / (current.time - previous.time)
        return [
            a + (b - a) * fraction
            for a, b in zip(previous.values, current.values, strict=True)
        ]

    def _accumulate(
        self, previous: Sample, current: Sample, start: float, end: float
    ) -> None:
        active = self.active
        assert active is not None
        dt = end - start
        if dt <= 0:
            return
        before = self._at(previous, current, start)
        after = self._at(previous, current, end)
        for i, method in enumerate(self.methods):
            # Power and averages use the last known reading until the next
            # sample. Counter differences interpolate at the exact limits.
            if method == "start":
                continue
            if method == "end":
                active.values[i] = after[i]
                continue
            if active.seconds == 0:
                active.values[i] = 0
            if method in POWER_METHODS:
                active.values[i] += previous.values[i] * dt / 3_600_000
            elif method == "average":
                active.values[i] += previous.values[i] * dt
            else:
                active.values[i] += after[i] - before[i]
        active.seconds += dt

    def _finish(self, current: Sample, end: float) -> None:
        lower = self._lower_soc()
        active, self.active = self.active, None
        if not active or not active.seconds:
            return
        values = [
            value / active.seconds if method == "average" else value
            for value, method in zip(active.values, self.methods, strict=True)
        ]
        if not all(map(isfinite, values)):
            self.issue = "overflow"
            return
        self.last = Result(
            active.start,
            end,
            min(end, current.reported),
            values,
            current.units,
            lower,
            active.peak,
        )


class FormulaMeasurements:
    """Persist completed windows and allow short configuration reloads."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        formulas: list[dict],
        *,
        positive_discharge: bool = True,
    ) -> None:
        self.hass = hass
        self.store = measurement_store(hass, entry_id)
        self._loaded = False
        self._next_save = 0.0
        self.windows = {
            f["id"]: FormulaMeasurement(f, positive_discharge=positive_discharge)
            for f in formulas
            if "window" in f
        }

    def capacity_series(self, formulas: list[dict]) -> list[dict]:
        """Keep independent SOC measurements separate, including their progress."""
        return [
            {
                "name": formula["name"],
                "points": list(window.capacity),
                **window.counters.progress(),
            }
            for formula in formulas
            if (window := self.windows.get(formula["id"])) and window.counters
        ]

    def _snapshot(self) -> dict:
        return {key: window.snapshot() for key, window in self.windows.items()}

    async def async_setup(self) -> None:
        if saved := await self.store.async_load():
            for key, window in self.windows.items():
                window.restore(saved.get(key, {}))
            if (snapshot := self._snapshot()) != saved:
                await self.store.async_save(snapshot)
        self._loaded = True

    def update(self, now: datetime) -> None:
        completed = False
        for window in self.windows.values():
            last = window.last
            window.update(self.hass, now)
            completed |= last is not window.last
        # Checkpoint partial points at most once a minute. A completed
        # result is saved immediately, even when a new batch has started.
        if completed or (
            now.timestamp() >= self._next_save
            and any(w.counters and w.counters.dirty for w in self.windows.values())
        ):
            for window in self.windows.values():
                if window.counters:
                    window.counters.dirty = False
            self._next_save = now.timestamp() + 60
            self.store.async_delay_save(self._snapshot, 1)

    async def async_close(self) -> None:
        # Setup can fail before our store has been read.
        if self._loaded and self.windows:
            await self.store.async_save(self._snapshot())
