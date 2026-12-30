"""Combine independently selected battery functions before commanding Fronius."""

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
    BatteryPlan,
    has_battery_control,
    plan_battery_rules,
)
from .const import DEFAULT_UPDATE_INTERVAL, DOMAIN
from .energy import SustainedCondition
from .morning_reserve import morning_reserve
from .readings import energy_readings, house_measurement, number, reading
from .solar_forecast import rule_age

if TYPE_CHECKING:
    from .load_controller import LoadController

_POWER_MAX_AGE = timedelta(seconds=30)
_RETRY_INTERVAL = timedelta(seconds=30)
_REQUIRED_MODES = {"charge_only", "hold"}


def fronius_profile_entities(
    hass, selector, direction: str = "discharge"
) -> tuple[str | None, str | None]:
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
            "number", entry.platform, f"{prefix}_{direction}_limit_watts"
        ),
        registry.async_get_entity_id(
            "binary_sensor", entry.platform, f"{prefix}_battery_control_active"
        ),
    )


def battery_outputs(hass: HomeAssistant, workspace: dict) -> tuple[str, ...]:
    if not has_battery_control(workspace):
        return ()
    hardware = workspace["battery_cycle"]
    mode = hardware.get("mode_entity")
    targets = [mode, hardware.get("grid_charge_switch")]
    active = {
        rule["action"] for rule in workspace.get("battery_rules", ()) if rule["enabled"]
    }
    if active & {"charge_power", "discharge_power"}:
        targets.extend(
            fronius_profile_entities(hass, mode, d)[0] for d in ("charge", "discharge")
        )
    elif "profile" in active:
        targets.append(fronius_profile_entities(hass, mode)[0])
    return tuple(target for target in targets if target)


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

    target_id: str | None = None
    gate_id: str | None = None

    def observe_soc(self, config: dict, soc: float | None) -> None:
        if soc is None:
            return
        if soc >= config["upper_soc"]:
            self.phase = "discharge"
        elif soc <= config.get("lower_soc", config["upper_soc"]) or self.phase is None:
            self.phase = "charge"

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
        direction: str | None = None,
        needs_soc: bool = True,
    ):
        if direction is None:
            self.observe_soc(config, soc)
            direction = (
                "charge_only"
                if self.phase == "charge"
                else config.get("after_upper_soc_mode", "discharge_only")
            )
        if blocked or (needs_soc and soc is None):
            self.stable.progress(False, now, 1, 1)
            return "hold", blocked or "battery_missing_measurement"
        mode = direction
        if "lower_soc" in config and soc is not None and soc <= config["lower_soc"]:
            mode = "charge_only" if mode in ("automatic", "charge_only") else "hold"
        if (
            self.phase == "discharge" and config.get("charge_phase_only", True)
        ) or mode in ("hold", "discharge_only"):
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
        self.plan = BatteryPlan()
        self.confirmed_limits: dict[str, float] = {}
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
        return has_battery_control(self.controller.workspace)

    @property
    def tariff_level(self) -> str | None:
        return self.plan.tariff

    @property
    def outputs(self) -> tuple[str, ...]:
        return battery_outputs(self.controller.hass, self.controller.workspace)

    async def async_setup(self) -> None:
        if (
            self.active
            and (stored := await self._store.async_load())
            and stored.get("entity") == self.mode
            and stored.get("phase") in {"charge", "discharge"}
        ):
            self.state.phase = stored["phase"]
            self.state.target_id = stored.get("target_id")

    def update(
        self,
        now: datetime,
        *,
        block_priority: int,
        grid_block: str | None,
        price: float | None = None,
        window: bool = False,
        reconfigured: bool = False,
    ) -> None:
        if not self.active:
            return
        workspace = self.controller.workspace
        old_phase = self.state.phase, self.state.target_id
        self.plan = plan = self.evaluate(
            workspace,
            self.entry.data,
            now,
            price=price,
            window=window,
            block_priority=block_priority,
            grid_block=grid_block,
            state=self.state,
            reconfigured=reconfigured,
        )
        self.surplus = plan.surplus
        self.mode_rule = (
            None if plan.block else plan.selected.get("mode", {}).get("name")
        )
        self.status = plan.status
        if (self.state.phase, self.state.target_id) != old_phase:
            self._phase_changed = True
            self._store.async_delay_save(self._stored_state, 1)
        self.profile = self.profile_rule = self.confirmed_watts = None
        self.confirmed_limits = {}
        if "discharge" in plan.power:
            rule = plan.selected["discharge_power"]
            self.profile_rule = rule["name"]
            self.profile = next(
                (
                    p
                    for p in self.config.get("discharge_profiles", ())
                    if p["id"] == rule.get("target")
                ),
                rule,
            )
        self.requested_mode = plan.mode
        self.command_status = None
        change = self._next_change(plan.mode, now, plan.power)
        self.confirmed_watts = self.confirmed_limits.get("discharge")
        if self._task is not None and not self._task.done():
            self.command_status = "battery_applying"
        elif change is None:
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

        self.controller.log.battery(now, self)

    def evaluate(
        self,
        workspace: dict,
        core: dict,
        now: datetime,
        *,
        price: float | None,
        window: bool,
        block_priority: int,
        grid_block: str | None,
        state: CycleState | None = None,
        reconfigured: bool = False,
    ) -> BatteryPlan:
        """Use a copy for previews so reading a draft cannot advance a timer."""
        hardware = workspace.get("battery_cycle", {})
        if state is None:
            state = (
                deepcopy(self.state)
                if self.mode == hardware.get("mode_entity")
                else CycleState()
            )
        workspace = self.controller.morning_context(workspace, now)
        result = plan_battery_rules(
            self.controller.hass,
            workspace,
            now,
            price=price,
            window=window,
            block_priority=block_priority,
            grid_block=grid_block,
        )
        selected = result.selected
        pv, grid, battery, soc = energy_readings(
            self.controller.hass, core, now, _POWER_MAX_AGE
        )
        result.soc, result.battery_w = soc, battery
        release = selected.get("release", {"pv_release": "none"})
        target = selected.get("charge_limit", {})
        reserve = selected.get("reserve", {})
        config = {
            **release,
            **{
                k: v
                for k, v in (
                    ("upper_soc", target.get("upper_soc")),
                    ("lower_soc", reserve.get("lower_soc")),
                )
                if v is not None
            },
        }
        if target and reserve and config["lower_soc"] >= config["upper_soc"]:
            result.block = result.block or "battery_limits_conflict"
        if target:
            if state.target_id is not None and state.target_id != target["id"]:
                state.phase = None
            state.target_id = target["id"]
            state.observe_soc(config, soc)
            result.phase = state.phase
        elif not result.block:
            state.phase = state.target_id = None
        if release.get("pv_release") == "thresholds" and "min_surplus_w" in release:
            result.surplus = pv_surplus(pv, grid, battery)
        last_sample = state.stable.last_sample
        keep = (
            reconfigured
            and state.gate_id == release.get("id")
            and (
                self.status == "battery_charging"
                and self.controller._state(self.mode) == "charge_only"
                and last_sample is not None
                and 0 <= now.timestamp() - last_sample <= DEFAULT_UPDATE_INTERVAL * 3
            )
        )
        if reconfigured or state.gate_id != release.get("id"):
            state.stable = SustainedCondition()
        state.gate_id = release.get("id")
        direction = result.direction(workspace, result.phase)
        mode = selected.get("mode", {})
        if not result.block and "morning_start" in mode:
            # This is a temporary discharge constraint. Do not feed it back
            # into charge-cycle hysteresis or change the configured SOC target.
            dispatch = self.controller.pv_dispatch
            # The coordinator refreshes the baseload filter after control. Reject
            # a newly invalid house balance even if the previous sample is fresh.
            valid_balance = (
                pv is not None
                and grid is not None
                and battery is not None
                and house_measurement(
                    self.controller.hass, workspace, now, _POWER_MAX_AGE
                ).demand(pv, grid, battery)
                is not None
            )
            morning = result.morning = morning_reserve(
                now,
                result.tariff_peak
                if mode["morning_start"] == "tariff"
                else mode["morning_start"],
                base_w=dispatch.base if valid_balance else None,
                base_updated=dispatch.base_updated,
                hourly=dispatch.hourly,
                updated=dispatch.updated,
                max_age=rule_age(workspace),
                capacity_kwh=hardware.get("capacity_kwh")
                or workspace.get("island", {}).get("capacity_kwh"),
                minimum_soc=reserve.get("lower_soc"),
                soc=soc,
            )
            if morning.limit_soc is not None:
                config["lower_soc"] = morning.limit_soc
            else:
                # Missing planning data may inhibit discharge, never request it.
                direction = "charge_only" if direction == "automatic" else "hold"
        needs_soc = bool(
            result.morning
            or selected.keys()
            & {"reserve", "charge_limit", "release", "pv_priority", "dispatch"}
        )
        result.mode, result.status = state.step(
            config,
            now.timestamp(),
            soc=soc,
            needs_soc=needs_soc,
            pv=pv,
            surplus=result.surplus,
            blocked=result.block,
            keep_charging=keep,
            direction=direction,
        )
        if not result.block and needs_soc and soc is None:
            result.block = "battery_missing_measurement"
        result.at_reserve = bool(
            reserve and soc is not None and soc <= reserve["lower_soc"]
        )
        if (
            not result.block
            and result.at_reserve
            and direction in ("automatic", "discharge_only")
        ):
            result.constrained_by = reserve["name"]
        elif not result.block and result.morning and result.morning.stop:
            result.status = result.morning.reason or "morning_reserved"
        elif not result.block and result.mode != direction:
            result.constrained_by = release.get("name")
        result.select_power(hardware)
        return result

    def _stored_state(self) -> dict:
        return {
            "entity": self.mode,
            "phase": self.state.phase,
            "target_id": self.state.target_id,
        }

    def _next_change(
        self, mode: str, now: datetime | None = None, power: dict | None = None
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

        if mode in ("charge_only", "automatic"):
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
        if power and mode != "hold":
            return self._power_change(now, selector.state, mode, power)
        if mode != selector.state:
            return self.mode, "select_option", mode
        return None

    def _power_change(
        self, now: datetime, current: str, mode: str, power: dict[str, float]
    ) -> tuple | None:
        """Build a non-forcing window, one confirmed ceiling per update.

        Fronius preserves the opposite ceiling when setting a watt limit. Start
        at Hold if either direction could otherwise exceed its new ceiling.
        """
        hass = self.controller.hass
        hold = (self.mode, "select_option", "hold") if current != "hold" else None
        self.status = "battery_profile_unavailable"
        # A single ceiling in automatic mode still needs to allow the other
        # direction after Hold. Set that ceiling to the rated maximum last.
        limits = dict(power)
        if mode == "automatic" and len(power) == 1:
            limits["discharge" if "charge" in power else "charge"] = None
        change = None
        for direction, requested in limits.items():
            entity, feedback = fronius_profile_entities(hass, self.mode, direction)
            limit = reading(hass, entity, now, _POWER_MAX_AGE)
            storage = reading(hass, feedback, now, _POWER_MAX_AGE)
            if limit is None or storage is None or storage.state not in {"on", "off"}:
                return hold
            maximum, step = (limit.attributes.get(k) for k in ("max", "device_step"))
            if not all(
                isinstance(v, (float, int)) and isfinite(v) and v > 0
                for v in (maximum, step)
            ):
                return hold
            watts = requested if requested is not None else maximum
            if not step <= watts <= maximum:
                self.status = "battery_profile_invalid"
                return hold
            registers = storage.attributes
            if storage.state != "on" or registers.get("storage_control_mode") != 3:
                return hold
            if mode != "automatic":
                other = "charge" if direction == "discharge" else "discharge"
                if registers.get(other + "_limit_percent") != 0:
                    return hold
            actual = number(limit, {"W": 1.0}, minimum=0)
            if (
                actual is None
                or limit.attributes.get("limit_active") is not True
                or actual > watts + 1e-6
            ):
                return hold
            if actual > 0 and watts - actual < step + 1e-6:
                if requested is not None:
                    self.confirmed_limits[direction] = actual
            else:
                change = change or (entity, "set_value", watts)
        self.status = "battery_profile_pending" if change else "battery_profile_active"
        return change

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
        self.plan = BatteryPlan(block="island_paused")
        self.confirmed_limits = {}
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
