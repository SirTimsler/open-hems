"""Home Assistant control for flexible loads and charging."""

from __future__ import annotations

import logging
from asyncio import Lock, gather, timeout
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import floor, isfinite
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .battery_cycle import BatteryCycle
from .battery_rules import (
    AUTOMATIC_BATTERY_PRIORITY,
    has_battery_mode_rule,
    plan_battery_rules,
)
from .const import DOMAIN
from .device_rules import DeviceRules, device_targets, plan_device_rules
from .load_management import (
    DEFAULT_CHARGE_MAX,
    DEFAULT_CHARGE_MIN,
    DEFAULT_FUSE,
    DEFAULT_RESERVE,
    DEFAULT_TARIFF_MINUTES,
    GRID_LIMITS,
    PHASES,
    TARIFF,
    WALLBOX,
    WALLBOX_RULE_TARGET,
    PriceSlot,
    cheapest_window,
    two_rate_level,
    wallbox_budget,
)
from .managed_loads import ManagedLoads
from .readings import input_state, number, reading
from .tariff_source import TariffSource
from .vse_source import VseSource
from .vse_tariffs import ZONE
from .workspace import (
    WORKSPACE,
    Decision,
    blocked_priority,
    blocking_permissions,
    decide,
    weekly_slots,
    with_input_polarities,
)

_LOGGER = logging.getLogger(__name__)
CURRENT_SOURCE_AGE = timedelta(seconds=15)
_RESTART_DELAY = timedelta(seconds=15)
CURRENT_UNITS = {"A": 1.0, "mA": 0.001}


@dataclass
class LoadCommand:
    """A service request and whether its target state has been observed."""

    target: str | float
    sent_at: datetime
    waiting_since: datetime
    result: str = "sending"
    confirmed: bool = False
    tolerance: float = 1e-6
    rounds_down: bool = False

    def observe(self, state: str | None) -> bool:
        matches = state == self.target
        if isinstance(self.target, float) and state is not None:
            try:
                difference = self.target - float(state)
                matches = (
                    -1e-6 <= difference <= self.tolerance
                    if self.rounds_down
                    else abs(difference) <= self.tolerance
                )
            except ValueError:
                matches = False
        self.confirmed |= self.result == "accepted" and matches
        return matches


class LoadController:
    """Apply a shared current limit to tariff loads and one wallbox."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.grid = entry.options.get(GRID_LIMITS, {})
        self.wallbox = entry.options.get(WALLBOX, {})
        self.tariff = entry.options.get(TARIFF, {})
        self.workspace = with_input_polarities(entry.options.get(WORKSPACE, {}))
        self.managed = ManagedLoads(self, self.workspace)
        self.device_rules = DeviceRules(self, entry)
        self.battery_cycle = BatteryCycle(self, entry)
        self.tariff_mode = self.workspace.get("tariff_mode", "legacy")
        self.vse = (
            VseSource(hass, entry, self.workspace.get("vse", {}))
            if self.tariff_mode == "vse" else None
        )
        self._weekly_day = None
        self._weekly_slots = ()
        self.current_price: float | None = None
        self.current_window = False
        self.active_permissions: tuple[dict, ...] = ()
        self.phases = {
            phase: self.grid[phase] for phase in PHASES if self.grid.get(phase)
        }
        self.charging_phases = {
            phase: self.wallbox[f"ev_{phase}"]
            for phase in PHASES
            if self.wallbox.get(f"ev_{phase}")
        }
        self.fuse = self.grid.get("fuse_a", DEFAULT_FUSE)
        self.limit = self.fuse - self.grid.get("reserve_a", DEFAULT_RESERVE)
        self.tariff_source = TariffSource(
            hass,
            entry,
            self.tariff if self.tariff_mode in {"legacy", "api", "sensor"} else {},
        )
        self.wallbox_decision: Decision | None = None
        self.shed_switches: list[str] = self.grid.get("shed_switches", [])
        self.ev_switch = self.wallbox.get("enable_switch")
        self.commands: dict[str, LoadCommand] = {}
        self._notification_id = f"{DOMAIN}_load_{entry.entry_id}"
        self._alert: str | None = None
        self._plan_key: tuple[Any, tuple[PriceSlot, ...]] | None = None
        self._window: tuple[datetime, datetime] | None = None
        self._last_increase: datetime | None = None
        self._lock = Lock()
        self._closed = False

    def _read_currents(self, now: datetime) -> tuple[dict[str, float], datetime | None]:
        amps = {}
        oldest = None
        for phase, entity_id in self.phases.items():
            state = reading(self.hass, entity_id, now, CURRENT_SOURCE_AGE)
            value = number(state, CURRENT_UNITS)
            if value is None or state is None:
                continue
            amps[phase] = value
            oldest = (
                state.last_reported
                if oldest is None
                else min(oldest, state.last_reported)
            )
        return amps, oldest

    def _alert_grid(self, highest: float | None, amps: dict[str, float]) -> None:
        if not self.phases or not self.grid.get("notify", True):
            return
        alert = None
        if any(abs(value) > self.fuse for value in amps.values()):
            alert = "overload"
        elif highest is None:
            alert = "missing"
        if alert == self._alert:
            return
        self._alert = alert
        if alert is None:
            persistent_notification.async_dismiss(self.hass, self._notification_id)
            return
        if alert == "missing":
            message = "Hausanschluss: Mindestens ein konfigurierter Phasenstrom fehlt oder ist veraltet."
        else:
            measured = ", ".join(
                f"{phase.upper()} {abs(value):.1f} A" for phase, value in amps.items()
            )
            message = f"Hausanschluss: {measured}. Eingestellte Hauptsicherung: {self.fuse:g} A."
        persistent_notification.async_create(
            self.hass,
            message,
            title="Open HEMS – Hausanschluss",
            notification_id=self._notification_id,
        )

    def _current_price_slots(self, now: datetime) -> tuple[PriceSlot, ...]:
        if self.vse:
            return self.vse.planning(now)
        local = dt_util.as_local(now)
        if self.tariff_mode != "weekly":
            return self.tariff_source.read(now)
        if self._weekly_day != local.date():
            self._weekly_day = local.date()
            self._weekly_slots = weekly_slots(
                self.workspace["weekly"], local.date(), local.tzinfo
            )
        return self._weekly_slots

    def accounting_prices(
        self, start: datetime, end: datetime
    ) -> tuple[PriceSlot, ...]:
        """Retrieve each price interval overlapping the latest meter sample."""
        if self.vse:
            return self.vse.accounting(start, end)
        slots = self._current_price_slots(end)
        if self.tariff_mode == "weekly":
            earlier, later = dt_util.as_local(start), dt_util.as_local(end)
            if earlier.date() != later.date():
                return (
                    weekly_slots(
                        self.workspace["weekly"], earlier.date(), earlier.tzinfo
                    )
                    + slots
                )
        return slots

    def _tariff_values(
        self, now: datetime, *, cache: bool = True
    ) -> tuple[float | None, bool | None]:
        local = now.astimezone(ZONE) if self.vse else dt_util.as_local(now)
        slots = self._current_price_slots(now)
        current = next(
            (slot.price for slot in slots if slot.start <= now < slot.end), None
        )
        key = (local.date(), slots)
        window = self._window
        if key != self._plan_key:
            window = cheapest_window(
                slots,
                local.date(),
                local.tzinfo,
                timedelta(
                    minutes=self.tariff.get("duration_minutes", DEFAULT_TARIFF_MINUTES)
                ),
                self.tariff.get("maximum_price"),
            )
            if cache:
                self._plan_key, self._window = key, window
        active = window is not None and window[0] <= now < window[1]
        if self.vse:
            if current is None:
                return self.vse.fallback(), None
            if window is None:
                return current, None
        return current, active

    def _state(self, entity_id: str | None) -> str | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        return state.state if state is not None else None

    def record_command(
        self, entity_id: str, target: str | float, *, result: str = "sending"
    ) -> LoadCommand:
        now = dt_util.utcnow()
        previous = self.commands.get(entity_id)
        waiting_since = (
            previous.waiting_since
            if previous and previous.target == target and not previous.confirmed
            else now
        )
        command = LoadCommand(target, now, waiting_since, result=result)
        self.commands[entity_id] = command
        return command

    async def _command(
        self,
        entity_id: str,
        service: str,
        *,
        wait_seconds: int = 3,
        rounds_down: bool = False,
        **data: Any,
    ) -> bool:
        domain = entity_id.split(".", 1)[0]
        if service == "set_value":
            target = float(data["value"])
        elif service == "select_option":
            target = data["option"]
        else:
            target = service.removeprefix("turn_")
        command = self.record_command(entity_id, target)
        command.rounds_down = rounds_down
        try:
            async with timeout(wait_seconds):
                await self.hass.services.async_call(
                    domain, service, {"entity_id": entity_id, **data}, blocking=True
                )
        except (HomeAssistantError, TimeoutError, OSError, ValueError) as err:
            command.result = "failed"
            _LOGGER.warning(
                "Open HEMS: %s for %s failed (%s)",
                service,
                entity_id,
                type(err).__name__,
            )
            return False
        command.result = "issued" if service == "press" else "accepted"
        state = self.hass.states.get(entity_id)
        if state is not None:
            resolution = state.attributes.get("device_step")
            if (
                isinstance(resolution, (int, float))
                and isfinite(resolution)
                and resolution > 0
            ):
                command.tolerance = (
                    resolution if rounds_down else resolution / 2
                ) + 1e-6
            command.observe(state.state)
        return True

    async def _switch(self, entity_id: str, *, enable: bool) -> None:
        target = "on" if enable else "off"
        if self._state(entity_id) != target:
            await self._command(entity_id, "turn_on" if enable else "turn_off")

    async def _switch_group(self, entities: list[str], *, enable: bool) -> None:
        await gather(*(self._switch(entity, enable=enable) for entity in entities))

    def _charging_currents(self, now: datetime) -> dict[str, float]:
        if self._state(self.ev_switch) == "off":
            return dict.fromkeys(self.charging_phases, 0.0)
        currents = {}
        for phase, entity_id in self.charging_phases.items():
            value = number(
                reading(self.hass, entity_id, now, CURRENT_SOURCE_AGE),
                CURRENT_UNITS,
                minimum=0,
                maximum=self.wallbox.get("maximum_a", DEFAULT_CHARGE_MAX),
            )
            if value is None:
                return {}
            currents[phase] = value
        return currents

    def _setpoint(self, budget: float) -> tuple[float, float] | None:
        entity_id = self.wallbox.get("current_number")
        return self._number_setpoint(
            entity_id, budget, self.wallbox.get("minimum_a", DEFAULT_CHARGE_MIN)
        )

    def _number_setpoint(
        self,
        entity_id: str | None,
        budget: float,
        operating_minimum: float,
        *,
        allow_zero: bool = False,
    ) -> tuple[float, float] | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        current = number(state, {"A": 1.0}, minimum=0)
        if current is None:
            return None
        try:
            minimum, maximum, step = (
                float(state.attributes[key]) for key in ("min", "max", "step")
            )
        except (KeyError, TypeError, ValueError):
            return None
        if not (0 <= minimum <= maximum <= 1000 and 0 < step <= 1000):
            return None
        if budget < max(minimum, operating_minimum):
            return (current, 0.0) if allow_zero and minimum == 0 else None
        target = round(
            minimum + floor((min(budget, maximum) - minimum) / step) * step, 6
        )
        if target < operating_minimum:
            return (current, 0.0) if allow_zero and minimum == 0 else None
        return current, target

    async def _wallbox_control(
        self, now: datetime, amps: dict[str, float], permitted: bool, can_increase: bool
    ) -> float | None:
        if not self.ev_switch:
            return None
        request = self.wallbox.get("request")
        connected = (
            input_state(
                self._state(request),
                self.workspace["input_polarities"].get(request, True),
            )
            == "on"
        )
        if not permitted or not connected:
            await self._switch(self.ev_switch, enable=False)
            return 0.0
        charging = self._charging_currents(now)
        budget = (
            wallbox_budget(
                self.limit,
                amps,
                charging,
                self.wallbox.get("maximum_a", DEFAULT_CHARGE_MAX),
            )
            if charging
            else 0.0
        )
        target = self._setpoint(budget)
        if target is None:
            await self._switch(self.ev_switch, enable=False)
            return 0.0
        current, requested = target
        if requested < current:
            if not await self._command(
                self.wallbox["current_number"], "set_value", value=requested
            ):
                await self._switch(self.ev_switch, enable=False)
        elif can_increase and self._state(self.ev_switch) in {"on", "off"}:
            if requested > current:
                self._last_increase = now
                await self._command(
                    self.wallbox["current_number"], "set_value", value=requested
                )
            elif self._state(self.ev_switch) == "off":
                self._last_increase = now
                await self._switch(self.ev_switch, enable=True)
        return requested

    async def async_update(self, now: datetime) -> dict[str, Any]:
        async with self._lock:
            if self._closed:
                return {}
            for entity_id, command in self.commands.items():
                command.observe(self._state(entity_id))
            amps, oldest = self._read_currents(now)
            complete = bool(amps) and len(amps) == len(self.phases)
            highest = max(map(abs, amps.values())) if complete else None
            price, planned = self._tariff_values(now)
            self.current_price, self.current_window = price, planned
            vse_state = self.vse.status(now) if self.vse else {}
            self.workspace["current_tariff_level"] = (
                vse_state.get("tariff_level")
                if self.vse
                else self._weekly_tariff_level(self.workspace, price)
            )
            self.wallbox_decision = None
            self._alert_grid(highest, amps)
            block_priority = self._input_block_priority(now)
            measured_overload = any(
                abs(current) > self.fuse for current in amps.values()
            )
            over_fuse = measured_overload if measured_overload or complete else None
            import_overload = any(current > self.fuse for current in amps.values())
            current_target = None

            if self.hass.is_running and self.grid.get("import_positive"):
                can_increase = oldest is not None and (
                    self._last_increase is None
                    or (
                        oldest > self._last_increase
                        and now - self._last_increase >= _RESTART_DELAY
                    )
                )
                if import_overload:
                    targets = list(self.shed_switches)
                    if self.ev_switch:
                        targets = [*targets, self.ev_switch]
                        current_target = 0.0
                    await gather(
                        self._switch_group(targets, enable=False),
                        self.managed.async_update(
                            now,
                            price,
                            planned,
                            block_priority,
                            amps,
                            complete,
                            True,
                            False,
                        ),
                    )
                else:
                    await self.managed.async_update(
                        now,
                        price,
                        planned,
                        block_priority,
                        amps,
                        complete,
                        False,
                        can_increase,
                    )
                    can_increase = can_increase and self._last_increase != now
                    if self.ev_switch:
                        self.wallbox_decision = decide(
                            self.hass,
                            self.workspace,
                            {"id": WALLBOX_RULE_TARGET},
                            now,
                            dt_util.as_local(now),
                            price,
                            planned,
                        )
                        current_target = await self._wallbox_control(
                            now,
                            amps,
                            complete
                            and self.wallbox_decision.action == "on"
                            and self.wallbox_decision.priority > block_priority,
                            can_increase,
                        )

            if self.hass.is_running and (
                self.battery_cycle.active or self.workspace.get("device_rules")
            ):
                # Measurements and inputs can change while load commands are awaited.
                decision_time = max(now, dt_util.utcnow())
                device_block_priority, grid_block = self._battery_and_rule_guards(
                    decision_time
                )
                self.battery_cycle.update(
                    decision_time,
                    block_priority=device_block_priority,
                    grid_block=grid_block,
                    price=price,
                    window=planned,
                )
                if self.workspace.get("device_rules"):
                    self.device_rules.update(
                        decision_time,
                        price=price,
                        window=planned,
                        block_priority=device_block_priority,
                        grid_block=grid_block,
                        reserved=device_targets(self.hass, self.battery_cycle.outputs),
                    )

            next_tariff = vse_state.get("next")
            return {
                "service_max_current": highest,
                "service_margin": None if highest is None else self.fuse - highest,
                "service_overload": over_fuse,
                "wallbox_current_limit": current_target,
                "current_tariff": price,
                "tariff_window_start": self._window[0] if self._window else None,
                "tariff_window_end": self._window[1] if self._window else None,
                "tariff_window_active": planned,
                "tariff_next_change": datetime.fromisoformat(next_tariff) if next_tariff else None,
                "tariff_source_status": vse_state.get("state"),
                "current_feed_tariff": self.vse.feed_price(now) if self.vse else None,
            }

    def _input_block_priority(self, now: datetime) -> int:
        rules = tuple(blocking_permissions(self.hass, self.workspace, now))
        self.active_permissions = rules if self.hass.is_running else ()
        return max((rule["priority"] for rule in rules), default=-10002)

    def _battery_and_rule_guards(self, now: datetime) -> tuple[int, str | None]:
        amps, _ = self._read_currents(now)
        return (
            self._input_block_priority(now),
            self._device_grid_block(amps, self.phases, self.fuse),
        )

    async def async_apply_battery_cycle_config(self, config: dict) -> bool:
        """Re-evaluate cycle settings without restarting the battery cycle."""
        async with self._lock:
            if self._closed or not self.hass.is_running:
                return False
            self.workspace["battery_cycle"] = config
            now = dt_util.utcnow()
            priority, grid_block = self._battery_and_rule_guards(now)
            self.battery_cycle.update(
                now,
                block_priority=priority,
                grid_block=grid_block,
                cycle_config=config,
                price=self.current_price,
                window=self.current_window,
            )
            return True

    @staticmethod
    def _device_grid_block(amps, phases, fuse):
        if any(
            current is not None and abs(current) > fuse for current in amps.values()
        ):
            return "service_overload"
        if phases and (
            len(amps) != len(phases)
            or any(current is None for current in amps.values())
        ):
            return "missing_measurement"
        return None

    @staticmethod
    def _weekly_tariff_level(config, price):
        if config.get("tariff_mode") == "weekly":
            return two_rate_level(price, {row["price"] for row in config["weekly"]})
        return None

    def preview_tariff(
        self, config: dict, tariff: dict, now: datetime, local: datetime
    ) -> tuple[float | None, bool | None, str | None]:
        """Evaluate tariff conditions against the draft tariff configuration."""
        price, window = self.current_price, self.current_window
        level = None
        mode = config["tariff_mode"]
        if mode == "vse":
            if self.vse and self.vse.config == config.get("vse"):
                price, window = self._tariff_values(now, cache=False)
                level = self.vse.status(now)["tariff_level"]
            else:
                price, window = config.get("vse", {}).get("fallback"), None
        elif mode == "weekly":
            slots = weekly_slots(config["weekly"], local.date(), local.tzinfo)
            price = next(
                (slot.price for slot in slots if slot.start <= now < slot.end), None
            )
            planned = cheapest_window(
                slots,
                local.date(),
                local.tzinfo,
                timedelta(
                    minutes=tariff.get("duration_minutes", DEFAULT_TARIFF_MINUTES)
                ),
                tariff.get("maximum_price"),
            )
            window = planned is not None and planned[0] <= now < planned[1]
            level = self._weekly_tariff_level(config, price)
        elif mode == "off":
            price, window = None, False
        elif (
            mode != self.tariff_mode
            or any(
                tariff.get(key) != self.tariff.get(key)
                for key in ("price_source", "price_url", "maximum_price")
            )
            or (
                tariff.get("duration_minutes", DEFAULT_TARIFF_MINUTES)
                != self.tariff.get("duration_minutes", DEFAULT_TARIFF_MINUTES)
            )
        ):
            price, window = None, None
        return price, window, level

    def preview(self, config: dict, options: dict, now: datetime) -> list[dict]:
        """Calculate rule intent using current inputs without issuing commands."""
        local = dt_util.as_local(now)
        config = with_input_polarities(config)
        block_priority = blocked_priority(self.hass, config, now)
        grid = options[GRID_LIMITS]
        amps = {
            phase: number(
                reading(self.hass, grid.get(phase), now, CURRENT_SOURCE_AGE),
                CURRENT_UNITS,
            )
            for phase in PHASES
            if grid.get(phase)
        }
        price, window, config["current_tariff_level"] = self.preview_tariff(
            config, options[TARIFF], now, local
        )
        plan = []
        loads = list(config["loads"])
        if options[WALLBOX].get("enable_switch"):
            loads.append(
                {"id": WALLBOX_RULE_TARGET, "name": "Ladestation", "enabled": True}
            )
        for load in loads:
            decision = decide(self.hass, config, load, now, local, price, window)
            action, reason = decision.action, decision.reason
            if not load["enabled"]:
                plan.append(
                    {
                        "name": load["name"],
                        "action": "off",
                        "reason": "load_disabled",
                        "priority": decision.priority,
                    }
                )
                continue
            if not amps or any(current is None for current in amps.values()):
                action, reason = "off", "missing_measurement"
            elif any(current > grid["fuse_a"] for current in amps.values()):
                action, reason = "off", "service_overload"
            elif decision.priority <= block_priority:
                action, reason = "off", "input_permission"
            plan.append(
                {
                    "name": load["name"],
                    "action": action,
                    "reason": reason,
                    "priority": decision.priority,
                }
            )
        cycle = config.get("battery_cycle", {})
        grid_block = self._device_grid_block(amps, amps, grid["fuse_a"])
        diagnostics = {}
        battery_plan = list(
            plan_battery_rules(
                self.hass,
                config,
                now,
                price=price,
                window=window,
                block_priority=block_priority,
                grid_block=grid_block,
                diagnostics=diagnostics,
            )
        )
        if cycle.get("enabled"):
            mode_rule = next(
                (
                    rule["name"]
                    for rule, reason in battery_plan
                    if rule["action"] == "mode" and reason is None
                ),
                None,
            )
            plan.append(
                {
                    "name": "Batteriezyklus nach Ladezustand",
                    "action": "blocked" if mode_rule else "battery_cycle",
                    "reason": grid_block
                    or (
                        "input_permission"
                        if cycle["priority"] <= block_priority
                        else "battery_rule_priority"
                        if mode_rule
                        else "battery_cycle_selected"
                    ),
                    "priority": cycle.get("rule_priority", AUTOMATIC_BATTERY_PRIORITY),
                    "overridden_by": mode_rule,
                }
            )
        profiles = {
            profile["id"]: profile for profile in cycle.get("discharge_profiles", ())
        }
        for rule, reason in battery_plan:
            profile = (
                profiles.get(rule["target"]) if rule["action"] == "profile" else None
            )
            plan.append(
                {
                    "name": rule["name"],
                    "action": "blocked" if reason else f"battery_{rule['action']}",
                    "reason": reason or "device_rule_matches",
                    "priority": rule["priority"],
                    "battery_target": rule["target"]
                    if profile is None
                    else profile["name"],
                    "battery_watts": profile["watts"] if profile else None,
                    "condition_issues": diagnostics.get(rule["id"], []),
                }
            )
        plan.extend(
            {
                "name": rule["name"],
                "action": "blocked" if reason else "sequence",
                "reason": reason or "device_rule_matches",
                "priority": rule["priority"],
                "steps": rule["start"],
                "stop_steps": rule["stop"],
            }
            for rule, _, reason in plan_device_rules(
                self.hass,
                config,
                now,
                price=price,
                window=window,
                block_priority=block_priority,
                grid_block=grid_block,
                reserved=device_targets(
                    self.hass,
                    (cycle["mode_entity"], cycle["grid_charge_switch"])
                    if cycle.get("enabled") or has_battery_mode_rule(config)
                    else (),
                ),
            )
        )
        return plan

    async def async_close(self) -> None:
        """Stop issuing commands and pause managed tariff loads on a normal unload."""
        if self.vse:
            await self.vse.async_close()
        async with self._lock:
            self._closed = True
            if self.grid.get("import_positive"):
                targets = [load["switch"] for load in self.managed.active]
                if self.ev_switch:
                    targets.append(self.ev_switch)
                await self._switch_group(targets, enable=False)
            await self.device_rules.close()
            await self.battery_cycle.close()
            persistent_notification.async_dismiss(self.hass, self._notification_id)
