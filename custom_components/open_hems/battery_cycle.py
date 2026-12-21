"""Control PV charging and self-consumption using two SoC thresholds."""

from __future__ import annotations

from asyncio import Task, gather
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import isfinite
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry
from homeassistant.helpers.storage import Store

from .battery_rules import (
    battery_cycle_block,
    has_battery_mode_rule,
    plan_battery_rules,
)
from .const import CONF_BATTERY_SOC, DEFAULT_UPDATE_INTERVAL, DOMAIN
from .energy import SustainedCondition
from .readings import PERCENT, energy_readings, number, reading

if TYPE_CHECKING:
    from .load_controller import LoadController

_POWER_MAX_AGE = timedelta(seconds=30)
_RETRY_INTERVAL = timedelta(seconds=30)
_REQUIRED_MODES = {"charge_only", "hold"}


def fronius_profile_entities(hass, selector) -> tuple[str | None, str | None]:
    """Find the watt limit and register feedback on the selected Fronius battery."""
    registry = entity_registry.async_get(hass)
    entry = registry.async_get(selector) if selector else None
    if (
        entry is None
        or entry.platform != "fronius_modbus"
        or not entry.unique_id.endswith("_battery_battery_mode")
    ):
        return None, None
    prefix = entry.unique_id.removesuffix("_battery_mode")
    return (
        registry.async_get_entity_id(
            "number", entry.platform, f"{prefix}_discharge_limit_watts"
        ),
        registry.async_get_entity_id(
            "binary_sensor", entry.platform, f"{prefix}_battery_control_active"
        ),
    )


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

    def observe_soc(self, config: dict, soc: float | None) -> None:
        if soc is not None:
            if soc >= config["upper_soc"]:
                self.phase = "discharge"
            elif soc <= config["lower_soc"] or self.phase is None:
                self.phase = "charge"

    def _target(self, config: dict, soc: float, level: str | None) -> str:
        """Tariffs govern direction. The stored phase still governs PV priority."""
        if not (modes := config.get("tariff_modes")):
            if self.phase == "charge":
                return "charge_only"
            return config.get("after_upper_soc_mode", "discharge_only")
        if level not in modes:
            # With no reliable tariff, allow only PV charging common to both.
            if all(value in ("automatic", "charge_only") for value in modes.values()):
                return "charge_only"
            return "hold"
        mode = modes[level]
        if soc <= config["lower_soc"]:
            return "charge_only" if mode in ("automatic", "charge_only") else "hold"
        return mode

    def step(
        self,
        config,
        now,
        *,
        soc,
        pv,
        surplus,
        blocked=None,
        keep_charging=False,
        tariff_level: str | None = None,
    ):
        self.observe_soc(config, soc)
        if blocked or soc is None:
            self.stable.progress(False, now, 1, 1)
            return "hold", blocked or "battery_missing_measurement"
        mode = self._target(config, soc, tariff_level)
        if self.phase == "discharge" or mode in ("hold", "discharge_only"):
            self.stable.progress(False, now, 1, 1)
            return mode, (
                "battery_discharging"
                if mode == "discharge_only"
                else f"battery_mode_{mode}"
            )

        checks = [
            None if value is None else value >= config[key]
            for key, value in (("min_pv_w", pv), ("min_surplus_w", surplus))
            if key in config
        ]
        use_thresholds = config.get("pv_release") != "none"
        qualifies = not use_thresholds or bool(
            pv is not None
            and pv > 0
            and checks
            and (all(checks) if config["combination"] == "all" else any(checks))
        )
        duration = config["stability_seconds"] if use_thresholds else 0
        if qualifies and keep_charging:
            self.stable = SustainedCondition(since=now - duration, last_sample=now)
        progress = self.stable.progress(
            qualifies, now, max(1, duration), DEFAULT_UPDATE_INTERVAL * 3
        )
        if qualifies and (duration == 0 or progress >= 1):
            if mode == "automatic":
                return mode, "battery_mode_automatic"
            return "charge_only", "battery_charging"
        # The PV gate applies to charging only. In automatic mode the battery can
        # supply the house even before the PV target has been reached.
        if mode == "automatic" and pv is not None and None not in checks:
            return "discharge_only", "battery_discharging"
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
        self.command_status: str | None = None
        self.surplus: float | None = None
        self.mode_rule: str | None = None
        self.requested_mode: str | None = None
        self.profile_rule: str | None = None
        self.profile: dict | None = None
        self.confirmed_watts: float | None = None
        self._store = cycle_store(controller.hass, entry.entry_id)
        self._task: Task | None = None
        self._phase_changed = False
        self._previous: tuple | None = None
        self._retry_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.enabled or has_battery_mode_rule(self.controller.workspace)

    @property
    def tariff_level(self) -> str | None:
        """Show a tariff only when the cycle itself controls the direction."""
        if not self.enabled or self.mode_rule or not self.config.get("tariff_modes"):
            return None
        if self.controller.workspace.get("tariff_paused"):
            return None
        return self.controller.workspace.get("current_tariff_level") or "unknown"

    @property
    def outputs(self) -> tuple[str, ...]:
        if not self.active:
            return ()
        limit, _ = (
            fronius_profile_entities(self.controller.hass, self.mode)
            if self.config.get("discharge_profiles")
            else (None, None)
        )
        return tuple(
            entity for entity in (self.mode, self.grid_charge, limit) if entity
        )

    async def async_setup(self) -> None:
        if (
            self.enabled
            and (stored := await self._store.async_load())
            and stored.get("entity") == self.mode
            and stored.get("phase") in {"charge", "discharge"}
        ):
            self.state.phase = stored["phase"]

    def update(
        self,
        now: datetime,
        *,
        block_priority: int,
        grid_block: str | None,
        price: float | None = None,
        window: bool = False,
        cycle_config: dict | None = None,
    ) -> None:
        if not self.active:
            return
        workspace = self.controller.workspace
        plan = list(
            plan_battery_rules(
                self.controller.hass,
                workspace,
                now,
                price=price,
                window=window,
                block_priority=block_priority,
                grid_block=grid_block,
            )
        )
        selected = {rule["action"]: rule for rule, reason in plan if reason is None}
        self.profile = self.profile_rule = self.confirmed_watts = None
        previous_rule, self.mode_rule = self.mode_rule, None
        old_phase = self.state.phase
        if rule := selected.get("mode"):
            if self.enabled:
                if previous_rule is None or cycle_config is not None:
                    self.state.stable = SustainedCondition()
                if cycle_config is not None:
                    self.config = cycle_config
                self.surplus = None
                self.state.observe_soc(self.config, self._soc(now))
            self.mode_rule = rule["name"]
            mode = rule["target"]
            self.status = f"battery_mode_{mode}"
        elif self.enabled:
            mode = self._cycle_mode(now, block_priority, grid_block, cycle_config)
        else:
            reason = grid_block or next(
                (
                    reason
                    for rule, reason in plan
                    if rule["action"] == "mode" and reason == "input_permission"
                ),
                None,
            )
            mode = "hold" if reason else "automatic"
            self.status = reason or "battery_mode_automatic"

        if self.state.phase != old_phase:
            self._phase_changed = True
            self._store.async_delay_save(self._stored_state, 1)
        if mode == "discharge_only" and (rule := selected.get("profile")):
            self.profile = next(
                profile
                for profile in self.config["discharge_profiles"]
                if profile["id"] == rule["target"]
            )
            self.profile_rule = rule["name"]
        self.requested_mode = mode
        self.command_status = None
        change = self._next_change(
            mode,
            now,
            self.profile,
            cycle_automatic=mode == "automatic" and self.enabled,
        )
        if self._task is not None and not self._task.done():
            self.command_status = "battery_applying"
            return
        if change is None:
            self._previous = self._retry_at = None
        elif change == self._previous and self._retry_at and now < self._retry_at:
            self.command_status = "battery_unconfirmed"
        else:
            self._previous = change
            self._retry_at = now + _RETRY_INTERVAL
            self.command_status = "battery_applying"
            self._task = self.entry.async_create_background_task(
                self.controller.hass, self._apply(change), "Open HEMS battery cycle"
            )

    def preview_mode(self, workspace: dict, core: dict, now: datetime) -> str:
        """Evaluate the draft without changing the live phase or stability timer."""
        cycle = workspace["battery_cycle"]
        state = (
            deepcopy(self.state) if self.mode == cycle["mode_entity"] else CycleState()
        )
        if cycle != self.config:
            state.stable = SustainedCondition()
        mode, _, _ = self._evaluate(
            state, cycle, core, now, workspace.get("current_tariff_level")
        )
        return mode

    def _evaluate(
        self,
        state: CycleState,
        config: dict,
        core: dict,
        now: datetime,
        level: str | None,
        *,
        blocked: str | None = None,
        keep_charging: bool = False,
    ) -> tuple[str, str, float | None]:
        pv, grid, battery, soc = energy_readings(
            self.controller.hass, core, now, _POWER_MAX_AGE
        )
        surplus = None
        if config.get("pv_release") != "none" and "min_surplus_w" in config:
            surplus = pv_surplus(pv, grid, battery)
        mode, status = state.step(
            config,
            now.timestamp(),
            soc=soc,
            pv=pv,
            surplus=surplus,
            tariff_level=level,
            blocked=blocked,
            keep_charging=keep_charging,
        )
        return mode, status, surplus

    def _cycle_mode(self, now, block_priority, grid_block, cycle_config):
        keep_charging = False
        if cycle_config is not None:
            last_sample = self.state.stable.last_sample
            keep_charging = (
                self.status == "battery_charging"
                and self.controller._state(self.mode) == "charge_only"
                and last_sample is not None
                and 0 <= now.timestamp() - last_sample <= DEFAULT_UPDATE_INTERVAL * 3
            )
            self.config = cycle_config
            self.state.stable = SustainedCondition()
        blocked = (
            "battery_grid_measurement_missing"
            if grid_block == "missing_measurement"
            else grid_block
        )
        blocked = battery_cycle_block(self.config, block_priority, blocked)
        mode, self.status, self.surplus = self._evaluate(
            self.state,
            self.config,
            self.entry.data,
            now,
            self.controller.workspace.get("current_tariff_level"),
            blocked=blocked,
            keep_charging=keep_charging,
        )
        return mode

    def _soc(self, now: datetime) -> float | None:
        return number(
            reading(self.controller.hass, self.entry.data.get(CONF_BATTERY_SOC), now),
            PERCENT,
            minimum=0,
            maximum=100,
        )

    def _stored_state(self) -> dict:
        return {"entity": self.mode, "phase": self.state.phase}

    def _next_change(
        self, mode: str, now=None, profile=None, *, cycle_automatic=False
    ) -> tuple | None:
        hass = self.controller.hass
        selector = hass.states.get(self.mode)
        if selector is None or selector.state == "unavailable":
            self.command_status = "battery_controls_unavailable"
            return None
        options = selector.attributes.get("options", ())
        if not isinstance(options, (list, tuple)) or "hold" not in options:
            self.command_status = "battery_controls_unavailable"
            return None
        if not (_REQUIRED_MODES | {mode}) <= set(options):
            self.command_status = "battery_controls_unavailable"
            return (
                (self.mode, "select_option", "hold")
                if selector.state != "hold"
                else None
            )

        if mode == "charge_only" or cycle_automatic:
            grid_charge = hass.states.get(self.grid_charge)
            if grid_charge is None or grid_charge.state not in {"off", "on"}:
                self.status = "battery_grid_charge_unavailable"
                mode = "hold"
            elif grid_charge.state == "on":
                # Suspend any active charging before removing the grid
                # permission. Resume only after it is confirmed off.
                self.status = "battery_disabling_grid_charge"
                if selector.state == "hold":
                    return self.grid_charge, "turn_off", None
                mode = "hold"
        if profile:
            return self._profile_change(now, selector.state, profile["watts"])
        if mode != selector.state:
            return self.mode, "select_option", mode
        return None

    def _profile_change(self, now, mode, watts):
        hass = self.controller.hass
        limit, feedback = fronius_profile_entities(hass, self.mode)
        limit_state = reading(hass, limit, now, _POWER_MAX_AGE)
        storage = reading(hass, feedback, now, _POWER_MAX_AGE)
        hold = (self.mode, "select_option", "hold") if mode != "hold" else None
        if (
            limit_state is None
            or limit_state.state == "unavailable"
            or storage is None
            or storage.state not in {"on", "off"}
        ):
            self.status = "battery_profile_unavailable"
            return hold
        maximum = limit_state.attributes.get("max")
        if (
            not isinstance(maximum, (int, float))
            or not isfinite(maximum)
            or watts > maximum
        ):
            self.status = "battery_profile_invalid"
            return hold
        registers = storage.attributes
        charge_blocked = (
            registers.get("storage_control_mode") == 3
            and registers.get("charge_limit_percent") == 0
        )
        actual = number(limit_state, {"W": 1.0}, minimum=0)
        step = limit_state.attributes.get("device_step")
        if not isinstance(step, (int, float)) or not isfinite(step) or step <= 0:
            self.status = "battery_profile_unavailable"
            return hold
        self.status = "battery_profile_pending"
        if (
            charge_blocked
            and actual is not None
            and limit_state.attributes.get("limit_active") is True
        ):
            if -1e-6 <= watts - actual <= step + 1e-6:
                self.confirmed_watts = actual
                self.status = "battery_profile_active"
                return None
            if actual <= watts:
                return limit, "set_value", watts
        if mode == "hold":
            self.status = "battery_profile_unavailable"
        return hold

    async def _apply(self, change: tuple) -> None:
        entity, service, option = change
        data = (
            {"value" if service == "set_value" else "option": option}
            if option is not None
            else {}
        )
        applied = await self.controller._command(
            entity, service, wait_seconds=90, rounds_down=service == "set_value", **data
        )
        if service == "set_value" and not applied:
            # A failed Fronius write may already have released its previous window.
            await self.controller._command(
                self.mode, "select_option", wait_seconds=90, option="hold"
            )

    def pause(self) -> None:
        """Do not turn loss of the meter into a forced battery mode."""
        self.mode_rule = self.profile_rule = self.profile = None
        self.requested_mode = None
        self.confirmed_watts = self.surplus = self.command_status = None
        self._retry_at = self._previous = None
        self.state.stable = SustainedCondition()
        self.status = "island_paused"

    async def close(self) -> None:
        if not self.active:
            return
        if self._task:
            await gather(self._task, return_exceptions=True)
        if not self.controller.supply.paused and (change := self._next_change("hold")):
            await self._apply(change)
        if self._phase_changed:
            await self._store.async_save(self._stored_state())
