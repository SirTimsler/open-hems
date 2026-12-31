"""Home Assistant control for flexible loads and charging."""

from __future__ import annotations

import logging
from asyncio import Lock, gather, timeout
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from math import floor, isfinite
from time import monotonic
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .battery_cycle import BatteryCycle, battery_outputs
from .const import DOMAIN
from .decision_log import DecisionLog
from .device_rules import DeviceRules, device_targets, plan_device_rules
from .island import Supply
from .island_limits import InverterReserve
from .island_loads import IslandLoads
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
    next_peak_start,
    tariff_plan,
    two_rate_level,
    wallbox_budget,
)
from .managed_loads import SAMPLE_SKEW, LoadPlan, ManagedLoads
from .notifications import Notifications
from .outputs import claim_command_target
from .pv_dispatch import PVDispatch
from .readings import input_state, number, oldest_report, reading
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
    confirmation_logged: bool = False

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
        self._entry_id = entry.entry_id
        self._entry = entry
        self.log = DecisionLog(hass, entry.entry_id)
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
            if self.tariff_mode == "vse"
            else None
        )
        self._weekly_day = None
        self._weekly_slots = ()
        self.current_price: float | None = None
        self.current_window: bool | None = None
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
        self.wallbox_plan: LoadPlan | None = None
        self.shed_switches: list[str] = self.grid.get("shed_switches", [])
        self.ev_switch = self.wallbox.get("enable_switch")
        self.commands: dict[str, LoadCommand] = {}
        self._notification_id = f"{DOMAIN}_load_{entry.entry_id}"
        self._alert: str | None = None
        self._plan_key: tuple | None = None
        self._complete_day = False
        self._window: tuple[datetime, datetime] | None = None
        self._last_increase: datetime | None = None
        self._lock = Lock()
        self._closed = False
        self.supply = Supply(
            hass, self.workspace.get("island", {}), entry.data, self.phases
        )
        self.notifications = Notifications(self, entry)
        self.pv_dispatch = PVDispatch(self)
        self.backup = IslandLoads(self)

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
        price, window = self._evaluate_tariff(
            slots, self.tariff, now, local, cache=cache
        )
        if self.vse and price is None:
            price = self.vse.fallback()
        return price, window

    def _evaluate_tariff(
        self,
        slots: tuple[PriceSlot, ...],
        tariff: dict,
        now: datetime,
        local: datetime,
        *,
        cache: bool = False,
    ) -> tuple[float | None, bool | None]:
        current = next(
            (slot.price for slot in slots if slot.start <= now < slot.end), None
        )
        duration = timedelta(
            minutes=tariff.get("duration_minutes", DEFAULT_TARIFF_MINUTES)
        )
        maximum = tariff.get("maximum_price")
        key = (local.date(), slots, duration, maximum)
        if key == self._plan_key:
            complete, window = self._complete_day, self._window
        else:
            complete, window = tariff_plan(
                slots, local.date(), local.tzinfo, duration, maximum
            )
            if cache:
                self._plan_key, self._complete_day, self._window = key, complete, window
        if current is None or not complete:
            return current, None
        return current, window is not None and window[0] <= now < window[1]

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
        self.log.command(self, entity_id, command)
        return command

    async def _command(
        self,
        entity_id: str,
        service: str,
        *,
        wait_seconds: int = 3,
        rounds_down: bool = False,
        backup_key: str | None = None,
        **data: Any,
    ) -> bool:
        if self.supply.active:
            now = dt_util.utcnow()
            if backup_key is not None:
                # Check the live demand and all limits again after awaited writes.
                row = self.backup.loads[backup_key]
                plan = self.backup.plan(row, now)
                if self._closed or not (
                    (
                        service == "turn_on"
                        and plan.action == "on"
                        and plan.increase
                        and not plan.writes
                        and row["switch"] == entity_id
                    )
                    or (
                        service == "set_value"
                        and plan.writes.get(entity_id) == data.get("value")
                    )
                ):
                    return False
            elif not (
                (service == "turn_off" and entity_id in self.backup.switches)
                or self.pv_dispatch.safe_command(entity_id, service, data.get("value"))
            ) and not self.supply.permits(now):
                return False
        domain = entity_id.split(".", 1)[0]
        if service == "set_value":
            target = float(data["value"])
        elif service == "select_option":
            target = data["option"]
        else:
            target = service.removeprefix("turn_")
        if not claim_command_target(self.hass, self._entry_id, entity_id):
            self.record_command(entity_id, target, result="failed")
            _LOGGER.warning("Open HEMS: another active entry controls %s", entity_id)
            return False
        command = self.record_command(entity_id, target)
        command.rounds_down = rounds_down
        try:
            async with timeout(wait_seconds):
                await self.hass.services.async_call(
                    domain, service, {"entity_id": entity_id, **data}, blocking=True
                )
        except (HomeAssistantError, TimeoutError, OSError, ValueError) as err:
            command.result = "failed"
            self.log.command(self, entity_id, command)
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
        self.log.command(self, entity_id, command)
        return True

    async def _switch(self, entity_id: str, *, enable: bool) -> None:
        target = "on" if enable else "off"
        if self._state(entity_id) != target:
            await self._command(entity_id, "turn_on" if enable else "turn_off")

    async def _switch_group(self, entities: list[str], *, enable: bool) -> None:
        await gather(*(self._switch(entity, enable=enable) for entity in entities))

    def _can_increase(self, now: datetime, oldest: datetime | None) -> bool:
        return oldest is not None and (
            self._last_increase is None
            or (
                oldest > self._last_increase
                and now - self._last_increase >= _RESTART_DELAY
            )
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
        if min(budget, maximum) < max(minimum, operating_minimum):
            return (current, 0.0) if allow_zero and minimum == 0 else None
        target = round(
            minimum + floor((min(budget, maximum) - minimum) / step) * step, 6
        )
        if target < operating_minimum or target > budget + 1e-6:
            return (current, 0.0) if allow_zero and minimum == 0 else None
        return current, target

    def _plan_wallbox(
        self,
        now: datetime,
        grid: dict,
        wallbox: dict,
        workspace: dict,
        amps: dict[str, float],
        decision: Decision,
        block_priority: int,
        can_increase: bool,
        guard: str | None,
        *,
        reserve: InverterReserve | None = None,
    ) -> LoadPlan:
        """Derive an effective enable state separately from the rule request."""
        if guard:
            return LoadPlan("off", guard)
        if decision.priority <= block_priority:
            return LoadPlan("off", "input_permission")
        if decision.action != "on":
            return LoadPlan("off", decision.reason)
        request = wallbox.get("request")
        if (
            input_state(
                self._state(request), workspace["input_polarities"].get(request, True)
            )
            != "on"
        ):
            return LoadPlan("off", "missing_request")
        switch = self._state(wallbox.get("enable_switch"))
        if switch not in {"on", "off"}:
            return LoadPlan("off", "unavailable_output")
        maximum = wallbox.get("maximum_a", DEFAULT_CHARGE_MAX)
        charging = {}
        for phase in PHASES:
            if not (entity := wallbox.get(f"ev_{phase}")):
                continue
            mains = reading(self.hass, grid.get(phase), now, CURRENT_SOURCE_AGE)
            ev = reading(self.hass, entity, now, CURRENT_SOURCE_AGE)
            value = number(ev, CURRENT_UNITS, minimum=0, maximum=maximum)
            if value is None or mains is None or ev is None:
                return LoadPlan("off", "missing_measurement")
            if abs(ev.last_reported - mains.last_reported) > SAMPLE_SKEW:
                return LoadPlan("off", "measurement_skew")
            if reserve and (
                not reserve.include_sample(oldest_report(ev, now))
                or (switch == "on" and value > amps[phase])
            ):
                return LoadPlan("off", "island_measurement")
            charging[phase] = value if switch == "on" else 0.0
        if not charging or not charging.keys() <= amps.keys():
            return LoadPlan("off", "missing_measurement")
        limit = grid.get("fuse_a", DEFAULT_FUSE) - grid.get(
            "reserve_a", DEFAULT_RESERVE
        )
        budget = wallbox_budget(limit, amps, charging, maximum)
        minimum = wallbox.get("minimum_a", DEFAULT_CHARGE_MIN)
        if reserve:
            capped = min(
                reserve.cap(dict.fromkeys(charging, budget), charging).values()
            )
            if capped < minimum <= budget:
                return LoadPlan("off", "island_power_limit")
            budget = capped
        output = wallbox["current_number"]
        target = self._number_setpoint(output, budget, minimum)
        if target is None:
            return LoadPlan(
                "off", "phase_limit" if budget < minimum else "unavailable_output"
            )
        current, requested = target
        targets = dict.fromkeys(charging, requested)
        if requested != current:
            if requested > current and not can_increase:
                return LoadPlan(switch, "waiting_current", targets)
            reason = "waiting_setpoints" if switch == "off" else decision.reason
            return LoadPlan(
                switch, reason, targets, {output: requested}, requested > current
            )
        if switch == "off" and not can_increase:
            return LoadPlan("off", "waiting_current", targets)
        return LoadPlan("on", decision.reason, targets, increase=switch == "off")

    async def _apply_wallbox(self, now: datetime, plan: LoadPlan) -> float:
        if plan.increase:
            self._last_increase = now
        for entity, target in plan.writes.items():
            if not await self._command(entity, "set_value", value=target):
                plan = LoadPlan("off", "command_failed")
        if not plan.writes and (plan.action == "off" or plan.increase):
            await self._switch(self.ev_switch, enable=plan.action == "on")
        self.wallbox_plan = plan
        return next(iter(plan.targets.values()), 0.0)

    async def async_update(self, now: datetime) -> dict[str, Any]:
        async with self._lock:
            if self._closed:
                return {}
            for entity_id, command in self.commands.items():
                command.observe(self._state(entity_id))
                if command.confirmed and not command.confirmation_logged:
                    self.log.command(self, entity_id, command)
            previous = self.supply.state
            self.supply.update(now)
            self.workspace.update(
                supply=self.supply.state, tariff_paused=self.supply.paused
            )
            if self.supply.active and previous != self.supply.state:
                self.backup.reset(now)
                self._last_increase = now
            if self.supply.paused:
                self.current_price = self.current_window = None
                self.workspace["current_tariff_level"] = None
                self.wallbox_decision = self.wallbox_plan = None
                self.device_rules.pause()
                self.battery_cycle.pause()
                self._input_block_priority(now)
                if self._alert:
                    persistent_notification.async_dismiss(
                        self.hass, self._notification_id
                    )
                    self._alert = None
                if self.hass.is_running:
                    await gather(
                        self.backup.update(now),
                        self.pv_dispatch.stop(now, "island_paused"),
                    )
                    self.notifications.rules(now)
                return {
                    "service_max_current": None,
                    "service_margin": None,
                    "service_overload": None,
                    "wallbox_current_limit": None,
                    "current_tariff": None,
                    "tariff_window_start": None,
                    "tariff_window_end": None,
                    "tariff_window_active": None,
                    "tariff_next_change": None,
                    "tariff_source_status": None,
                    "current_feed_tariff": None,
                }
            started = monotonic()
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
            self.wallbox_decision = self.wallbox_plan = None
            self._alert_grid(highest, amps)
            block_priority = self._input_block_priority(now)
            measured_overload = any(
                abs(current) > self.fuse for current in amps.values()
            )
            over_fuse = measured_overload if measured_overload or complete else None
            import_overload = any(current > self.fuse for current in amps.values())
            current_target = None

            if self.hass.is_running and self.grid.get("import_positive"):
                can_increase = self._can_increase(now, oldest)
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
                if import_overload:
                    targets = list(self.shed_switches)
                    if self.ev_switch:
                        targets = [*targets, self.ev_switch]
                        current_target = 0.0
                        self.wallbox_plan = LoadPlan("off", "service_overload")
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
                    if self.wallbox_decision:
                        # Commands can take time. Read phase pairs together again.
                        at = now + timedelta(seconds=monotonic() - started)
                        latest, oldest = self._read_currents(at)
                        guard = self._load_guard(latest, self.phases, self.fuse)
                        plan = self._plan_wallbox(
                            at,
                            self.grid,
                            self.wallbox,
                            self.workspace,
                            latest,
                            self.wallbox_decision,
                            self._input_block_priority(at),
                            self._can_increase(at, oldest),
                            guard,
                        )
                        current_target = await self._apply_wallbox(at, plan)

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
                await self.pv_dispatch.update(decision_time, grid_block)

            if self.hass.is_running:
                self.notifications.rules(now)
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
                "tariff_next_change": datetime.fromisoformat(next_tariff)
                if next_tariff
                else None,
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

    async def async_apply_battery_rules(self, rules: list[dict]) -> bool:
        """Re-evaluate cycle settings without restarting the battery cycle."""
        async with self._lock:
            if self._closed or not self.hass.is_running:
                return False
            self.workspace["battery_rules"] = rules
            if self.supply.paused:
                return True
            now = dt_util.utcnow()
            priority, grid_block = self._battery_and_rule_guards(now)
            self.battery_cycle.update(
                now,
                block_priority=priority,
                grid_block=grid_block,
                reconfigured=True,
                price=self.current_price,
                window=self.current_window,
            )
            return True

    @staticmethod
    def _load_guard(amps: dict, phases: dict, fuse: float) -> str | None:
        if any(value is not None and value > fuse for value in amps.values()):
            return "service_overload"
        if not phases or len(amps) != len(phases) or None in amps.values():
            return "missing_measurement"
        return None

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

    def _next_peak(self, config: dict, now: datetime) -> datetime | None:
        """Find the next actual HT boundary using the same source as this rule."""
        if config.get("tariff_paused") or config.get("current_tariff_level") != "low":
            return None
        if config.get("tariff_mode") == "vse":
            if not self.vse or self.vse.config != config.get("vse"):
                return None
            revision = self.vse.latest
            if not revision or not revision.book.complete:
                return None
            book = revision.book
            return next_peak_start(
                now, book.slots(now, now + timedelta(days=8)), book.tariff_level
            )
        if config.get("tariff_mode") == "weekly":
            local = dt_util.as_local(now)
            rates = {row["price"] for row in config["weekly"]}
            slots = (
                slot
                for offset in range(8)
                for slot in weekly_slots(
                    config["weekly"],
                    local.date() + timedelta(days=offset),
                    local.tzinfo,
                )
            )
            return next_peak_start(
                now, slots, lambda _, price: two_rate_level(price, rates)
            )
        return None

    def morning_context(self, config: dict, now: datetime) -> dict:
        """Keep the date used by PV conditions and the reserve in sync."""
        starts = {
            rule["morning_start"]
            for rule in config.get("battery_rules", ())
            if "morning_start" in rule
        }
        if not starts:
            return config
        peak = self._next_peak(config, now) if "tariff" in starts else None
        result = {**config, "tariff_peak": dt_util.as_local(peak) if peak else None}
        result["morning_values"] = self.pv_dispatch.morning_values(now, result)
        return result

    def preview_tariff(
        self, config: dict, tariff: dict, now: datetime, local: datetime
    ) -> tuple[float | None, bool | None, str | None]:
        """Evaluate tariff conditions against the draft tariff configuration."""
        config.update(supply=self.supply.state, tariff_paused=self.supply.paused)
        if self.supply.paused:
            return None, None, None
        mode = config["tariff_mode"]
        if mode == "vse":
            if not self.vse or self.vse.config != config.get("vse"):
                return config.get("vse", {}).get("fallback"), None, None
            price, window = self._evaluate_tariff(
                self.vse.planning(now), tariff, now, now.astimezone(ZONE)
            )
            return (
                self.vse.fallback() if price is None else price,
                window,
                self.vse.status(now)["tariff_level"],
            )
        if mode == "weekly":
            slots = weekly_slots(config["weekly"], local.date(), local.tzinfo)
        elif mode == "off":
            return None, None, None
        elif mode == self.tariff_mode and all(
            tariff.get(key) == self.tariff.get(key)
            for key in ("price_source", "price_url")
        ):
            slots = self.tariff_source.read(now, poll=False)
        elif mode in ("sensor", "legacy") and tariff.get("price_source"):
            slots = TariffSource(self.hass, self.tariff_source.entry, tariff).read(
                now, poll=False
            )
        else:
            return None, None, None
        price, window = self._evaluate_tariff(slots, tariff, now, local)
        return price, window, self._weekly_tariff_level(config, price)

    def preview(
        self, config: dict, options: dict, now: datetime, *, core: dict | None = None
    ) -> list[dict]:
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
        guard = self._load_guard(amps, amps, grid["fuse_a"])
        oldest = (
            min(
                (self.hass.states.get(grid[p]).last_reported for p in amps),
                default=None,
            )
            if not guard
            else None
        )
        can_increase = self._can_increase(now, oldest)
        managed = ManagedLoads(self, config, grid)
        evaluations = {}
        if not guard:
            for load, decision, result in managed.decisions(
                now, price, window, block_priority, amps, can_increase
            ):
                evaluations[load["id"]] = (decision, result)
                if result.increase:
                    can_increase = False
        for load in config["loads"]:
            if load["mode"] == "pv":
                continue
            if load["id"] in evaluations:
                decision, result = evaluations[load["id"]]
            else:
                decision = decide(self.hass, config, load, now, local, price, window)
                result = LoadPlan("off", guard if load["enabled"] else "load_disabled")
            plan.append(
                {
                    "name": load["name"],
                    "action": result.action,
                    "reason": result.reason,
                    "priority": decision.priority,
                    "targets": result.targets,
                }
            )
        if options[WALLBOX].get("enable_switch"):
            decision = decide(
                self.hass,
                config,
                {"id": WALLBOX_RULE_TARGET},
                now,
                local,
                price,
                window,
            )
            result = self._plan_wallbox(
                now,
                grid,
                options[WALLBOX],
                config,
                amps,
                decision,
                block_priority,
                can_increase,
                guard,
            )
            plan.append(
                {
                    "name": "Ladestation",
                    "action": result.action,
                    "reason": result.reason,
                    "priority": decision.priority,
                    "targets": result.targets,
                }
            )
        cycle = config.get("battery_cycle", {})
        grid_block = self._device_grid_block(amps, amps, grid["fuse_a"])
        inputs = core if core is not None else self._entry.data
        battery = self.battery_cycle.evaluate(
            config,
            inputs,
            now,
            price=price,
            window=window,
            block_priority=block_priority,
            grid_block=grid_block,
        )
        overridden = battery.overridden
        profiles = {p["id"]: p for p in cycle.get("discharge_profiles", ())}
        for rule in sorted(
            config.get("battery_rules", ()), key=lambda r: -r["priority"]
        ):
            key = rule["id"]
            action = rule["action"]
            reason = battery.reasons[key] or battery.block
            target = rule.get("target")
            watts = rule.get("watts")
            if action == "profile":
                profile = profiles[target]
                target, watts = profile["name"], profile["watts"]
            if action in ("reserve", "charge_limit"):
                target = f"{rule.get('upper_soc', rule.get('lower_soc')):g} %"
            if action in ("charge_power", "discharge_power"):
                target = f"{watts:g} W"
                watts = None
            item = {
                "id": key,
                "name": rule["name"],
                "action": "blocked" if reason else f"battery_{action}",
                "reason": reason or "device_rule_matches",
                "priority": rule["priority"],
                "battery_target": target,
                "battery_watts": watts,
                "effective_mode": battery.mode if not reason else None,
                "tariff_level": battery.tariff,
                "overridden_by": overridden.get(key),
                "constrained_by": battery.constrained_by
                if action == "mode" and not reason
                else None,
                "condition_issues": battery.issues.get(key, []),
            }
            if rule.get("morning_start") == "tariff" and battery.tariff_peak:
                item["tariff_peak"] = battery.tariff_peak.isoformat()
            if (
                action == "mode"
                and battery.morning
                and battery.selected.get("mode") is rule
            ):
                item["morning"] = asdict(battery.morning)
            if action == "dispatch" and not reason:
                preview = self.pv_dispatch.plan(
                    config,
                    grid,
                    inputs,
                    now,
                    amps,
                    block=None,
                    can_increase=can_increase,
                    preview=battery,
                )
                item["dispatch"] = preview.summary()
            plan.append(item)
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
                    battery_outputs(self.hass, config),
                ),
            )
        )
        if self.supply.paused:
            for item in plan:
                item.update(action="blocked", reason="island_paused")
                item.pop("targets", None)
                item.pop("dispatch", None)
        return plan

    async def async_close(self) -> None:
        """Stop issuing commands and pause managed tariff loads on a normal unload."""
        if self.vse:
            await self.vse.async_close()
        async with self._lock:
            self._closed = True
            # A settings reload may be enabling island protection for the first
            # time. Do not send a final battery hold from the former configuration.
            new_settings = self._entry.options.get(WORKSPACE, {}).get("island", {})
            enabling = (
                new_settings.get("mode") == "active" and new_settings != self.supply.cfg
            )
            if enabling or (
                self.supply.active and not self.supply.permits(dt_util.utcnow())
            ):
                self.supply.active = True
                self.supply.state = "uncertain"
                self.device_rules.pause()
            await self.notifications.close()
            if self.grid.get("import_positive"):
                targets = [load["switch"] for load in self.managed.active]
                if self.ev_switch:
                    targets.append(self.ev_switch)
                await gather(
                    self._switch_group(targets, enable=False),
                    self.pv_dispatch.stop(dt_util.utcnow(), "load_disabled"),
                )
            await self.device_rules.close()
            await self.battery_cycle.close()
            persistent_notification.async_dismiss(self.hass, self._notification_id)
