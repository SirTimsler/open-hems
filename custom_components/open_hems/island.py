"""Infer supply mode from independent, fresh measurements on the house side."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant

from .const import CONF_BATTERY_POWER, CONF_BATTERY_SOC, CONF_GRID_POWER, CONF_PV_POWER
from .load_management import PHASES
from .readings import (
    POWER_TO_WATTS,
    EnergyReadings,
    energy_readings,
    number,
    oldest_report,
    reading,
)
from .workspace import FREQUENCY_UNITS

AMPS = {"A": 1.0, "mA": 0.001}


class Supply:
    """No contactor control. Require new samples across each confirmation period."""

    def __init__(
        self, hass: HomeAssistant, config: dict, core: dict, phases: dict
    ) -> None:
        self.hass = hass
        self.cfg = config
        self.core = core
        self.phases = phases
        self.enabled = config.get("mode", "off") != "off"
        self.active = config.get("mode") == "active"
        self.state = "uncertain" if self.enabled else "disabled"
        self.hz: float | None = None
        self.max_age = timedelta(seconds=config.get("max_age", 15))
        self._since: datetime | None = None
        self._last: datetime | None = None
        self._candidate: str | None = None
        self.count = 0
        self._checked: datetime | None = None
        self.remaining = 0.0
        self.grid_ready = False
        self.conflict = False

    @property
    def paused(self) -> bool:
        return self.active and self.state != "grid"

    @property
    def island(self) -> bool:
        return self.active and self.state == "island"

    def _signal(self, now: datetime) -> tuple[str | None, datetime | None]:
        value = reading(self.hass, self.cfg.get("frequency"), now, self.max_age)
        self.hz = number(value, FREQUENCY_UNITS)
        meters = (
            [(self.core.get(CONF_GRID_POWER), POWER_TO_WATTS)]
            if self.core.get(CONF_GRID_POWER)
            else []
        )
        meters.extend((entity, AMPS) for entity in self.phases.values())
        stamps = []
        for entity, units in meters:
            state = reading(self.hass, entity, now, self.max_age)
            if state is not None and number(state, units) is not None:
                stamps.append(state.last_reported)
        self.grid_ready = bool(stamps) and len(stamps) == len(meters)
        self.conflict = False
        if self.hz is None or value is None:
            return None, None
        stamp = value.last_reported
        if oldest := value.attributes.get("open_hems_oldest_source"):
            stamp = min(stamp, datetime.fromisoformat(oldest))
        island = abs(self.hz - self.cfg.get("hz", 51)) <= (
            0.300001 if self.state == "island" else 0.200001
        )
        grid = abs(self.hz - 50) <= 0.200001
        if contact := self.cfg.get("contact"):
            position = self.hass.states.get(contact)
            self.conflict = not position or position.state != (
                "on" if island else "off"
            )
        if self.conflict:
            return None, None
        if island:
            return "island", stamp
        if grid and self.grid_ready:
            return "grid", min(stamp, *stamps)
        return None, None

    def update(self, now: datetime) -> None:
        if not self.enabled:
            return
        candidate, stamp = self._signal(now)
        gap = (
            self._checked is not None
            and not timedelta() <= now - self._checked <= self.max_age
        )
        self._checked = now
        if (
            not candidate
            or candidate != self._candidate
            or gap
            or (
                stamp
                and self._last
                and not timedelta() <= stamp - self._last <= self.max_age
            )
        ):
            self._candidate = candidate
            self._since = self._last = None
            self.count = 0
        self.state = "uncertain"
        self.remaining = 0
        if candidate and stamp:
            if self._last is None or stamp > self._last:
                self.count += 1
                self._last = stamp
                if self._since is None:
                    self._since = now
            delay = (
                self.cfg.get("enter_seconds", 10)
                if candidate == "island"
                else self.cfg.get("return_seconds", 60)
            )
            self.remaining = max(0, delay - (stamp - self._since).total_seconds())
            if self.count >= 3 and not self.remaining:
                self.state = candidate
            else:
                self.state = "confirming" if candidate == "island" else "returning"

    def permits(self, now: datetime, *, backup: bool = False) -> bool:
        """Re-read before any delayed write, without advancing confirmation."""
        if not self.active:
            return not backup
        target = "island" if backup else "grid"
        if (
            self.state != target
            or self._last is None
            or now - self._last > self.max_age
        ):
            return False
        candidate, stamp = self._signal(now)
        return candidate == target and stamp is not None and stamp >= self._last

    @property
    def sources(self) -> dict:
        """Empty backup selections inherit the existing production and battery sources."""
        config = self.core
        if self.island:
            config = {
                **config,
                **{
                    key: self.cfg[key]
                    for key in (CONF_PV_POWER, CONF_BATTERY_POWER, CONF_BATTERY_SOC)
                    if self.cfg.get(key)
                },
            }
        return config

    def readings(self, now: datetime) -> EnergyReadings:
        values = energy_readings(self.hass, self.sources, now)
        return values._replace(grid=None) if self.paused else values

    def house_sample(self, now: datetime) -> tuple[datetime, float] | None:
        """Return the report time as well as the demand on the backed-up side."""
        if not self.island:
            return None
        state = reading(self.hass, self.cfg.get("house_power"), now, self.max_age)
        value = number(state, POWER_TO_WATTS)
        if state is None or value is None:
            return None
        if self.cfg.get("invert"):
            value = -value
        return (state.last_reported, value) if value >= 0 else None

    def house(self, now: datetime) -> float | None:
        sample = self.house_sample(now)
        return sample[1] if sample else None

    def currents(
        self, now: datetime, *, stamps: list[datetime] | None = None
    ) -> dict[str, float]:
        result = {}
        for phase in PHASES:
            if entity := self.cfg.get("currents", {}).get(phase):
                state = reading(
                    self.hass, entity, now, min(self.max_age, timedelta(seconds=15))
                )
                value = number(state, AMPS)
                if (
                    state is not None
                    and value is not None
                    and (stamp := oldest_report(state, now)) is not None
                ):
                    result[phase] = abs(value)
                    if stamps is not None:
                        stamps.append(stamp)
        return result
