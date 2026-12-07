"""Control PV charging and self-consumption using two SoC thresholds."""

from __future__ import annotations

from asyncio import Task, gather
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import (
    CONF_BATTERY_POWER,
    CONF_BATTERY_SIGN,
    CONF_BATTERY_SOC,
    CONF_GRID_POWER,
    CONF_GRID_SIGN,
    CONF_PV_POWER,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)
from .energy import SustainedCondition
from .readings import PERCENT, POWER_TO_WATTS, number, reading
from .workspace import utility_blocks

if TYPE_CHECKING:
    from .load_controller import LoadController

_POWER_MAX_AGE = timedelta(seconds=30)
_RETRY_INTERVAL = timedelta(seconds=30)
_REQUIRED_MODES = {"charge_only", "discharge_only", "hold"}


def cycle_store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.battery_cycle", atomic_writes=True)


def pv_surplus(
    pv: float | None, grid: float | None, battery: float | None
) -> float | None:
    """Estimate PV available to the battery, adding back its own consumption."""
    if pv is None or grid is None or battery is None:
        return None
    # Grid import and battery discharge are positive. Limit estimated
    # surplus to actual PV generation and exclude battery-fed exports.
    return min(pv, max(0.0, -grid - battery))


@dataclass
class CycleState:
    """Keep the direction through temporary gaps in PV or consumption."""

    phase: str | None = None
    stable: SustainedCondition = field(default_factory=SustainedCondition)

    def step(self, config, now, *, soc, pv, surplus, blocked=None):
        if soc is not None:
            if soc >= config["upper_soc"]:
                self.phase = "discharge"
            elif soc <= config["lower_soc"] or self.phase is None:
                self.phase = "charge"

        if blocked or soc is None or self.phase == "discharge":
            self.stable.progress(False, now, 1, 1)
            if blocked or soc is None:
                return "hold", blocked or "battery_missing_measurement"
            return "discharge_only", "battery_discharging"

        checks = [
            None if value is None else value >= config[key]
            for key, value in (("min_pv_w", pv), ("min_surplus_w", surplus))
            if key in config
        ]
        qualifies = bool(
            pv is not None
            and pv > 0
            and checks
            and (all(checks) if config["combination"] == "all" else any(checks))
        )
        duration = config["stability_seconds"]
        progress = self.stable.progress(
            qualifies, now, max(1, duration), DEFAULT_UPDATE_INTERVAL * 3
        )
        if qualifies and (duration == 0 or progress >= 1):
            return "charge_only", "battery_charging"
        if qualifies:
            return "hold", "battery_pv_stabilizing"
        if pv is None or None in checks:
            return "hold", "battery_missing_measurement"
        return "hold", "battery_waiting_pv"


class BatteryCycle:
    """Apply direction changes through the configured Fronius entities."""

    def __init__(self, controller: LoadController, entry: ConfigEntry) -> None:
        self.controller = controller
        self.entry = entry
        self.config = controller.workspace.get("battery_cycle", {})
        self.enabled = self.config.get("enabled", False)
        self.mode = self.config.get("mode_entity")
        self.grid_charge = self.config.get("grid_charge_switch")
        self.state = CycleState()
        self.status: str | None = None
        self.surplus: float | None = None
        self._store = cycle_store(controller.hass, entry.entry_id)
        self._task: Task | None = None
        self._previous: tuple | None = None
        self._retry_at: datetime | None = None

    @property
    def outputs(self) -> tuple[str, ...]:
        return (
            (self.mode, self.grid_charge)
            if self.enabled and self.mode and self.grid_charge
            else ()
        )

    async def async_setup(self) -> None:
        if (
            self.enabled
            and (stored := await self._store.async_load())
            and stored.get("entity") == self.mode
            and stored.get("phase") in {"charge", "discharge"}
        ):
            self.state.phase = stored["phase"]

    def update(self, now: datetime, *, ew_lock, grid_block) -> None:
        if not self.enabled:
            return
        hass = self.controller.hass
        core = self.entry.data
        readings = {}
        for key in (CONF_PV_POWER, CONF_GRID_POWER, CONF_BATTERY_POWER):
            readings[key] = number(
                reading(hass, core.get(key), now, _POWER_MAX_AGE), POWER_TO_WATTS
            )
        soc = number(
            reading(hass, core.get(CONF_BATTERY_SOC), now),
            PERCENT,
            minimum=0,
            maximum=100,
        )
        pv = readings[CONF_PV_POWER]
        self.surplus = pv_surplus(
            pv if pv is not None and pv >= 0 else None,
            self._signed(readings[CONF_GRID_POWER], core.get(CONF_GRID_SIGN, True)),
            self._signed(
                readings[CONF_BATTERY_POWER], core.get(CONF_BATTERY_SIGN, True)
            ),
        )
        blocked = grid_block
        if utility_blocks(
            self.controller.workspace,
            self.config["priority"],
            bool(self.controller.electrical_lock),
            ew_lock,
        ):
            blocked = blocked or "ew_lock"
        old_phase = self.state.phase
        mode, self.status = self.state.step(
            self.config,
            now.timestamp(),
            soc=soc,
            pv=pv,
            surplus=self.surplus,
            blocked=blocked,
        )
        if self.state.phase != old_phase:
            self._store.async_delay_save(self._stored_state, 1)
        if self._task is not None and not self._task.done():
            self.status = "battery_applying"
            return
        change = self._next_change(mode)
        if change is None:
            self._previous = self._retry_at = None
        elif change == self._previous and self._retry_at and now < self._retry_at:
            self.status = "battery_unconfirmed"
        else:
            self._previous = change
            self._retry_at = now + _RETRY_INTERVAL
            self.status = "battery_applying"
            self._task = self.entry.async_create_background_task(
                hass, self._apply(change), "Open HEMS battery cycle"
            )

    def _stored_state(self) -> dict:
        return {"entity": self.mode, "phase": self.state.phase}

    @staticmethod
    def _signed(value, positive):
        return -value if value is not None and not positive else value

    def _next_change(self, mode: str) -> tuple | None:
        hass = self.controller.hass
        selector = hass.states.get(self.mode)
        if selector is None or selector.state == "unavailable":
            self.status = "battery_controls_unavailable"
            return None
        options = selector.attributes.get("options", ())
        if not isinstance(options, (list, tuple)) or not _REQUIRED_MODES <= set(
            options
        ):
            self.status = "battery_controls_unavailable"
            return None

        if mode == "charge_only":
            grid_charge = hass.states.get(self.grid_charge)
            if grid_charge is None or grid_charge.state not in {"off", "on"}:
                self.status = "battery_controls_unavailable"
                mode = "hold"
            elif grid_charge.state == "on":
                # Suspend any active charging before removing the grid
                # permission. Enable charging only after it is confirmed off.
                if selector.state == "hold":
                    return self.grid_charge, "turn_off", None
                mode = "hold"
        if mode != selector.state:
            return self.mode, "select_option", mode
        return None

    async def _apply(self, change: tuple) -> None:
        entity, service, option = change
        data = {"option": option} if option is not None else {}
        await self.controller._command(entity, service, wait_seconds=90, **data)

    async def close(self) -> None:
        if not self.enabled:
            return
        if self._task:
            await gather(self._task, return_exceptions=True)
        if change := self._next_change("hold"):
            await self._apply(change)
