"""Run configured load decisions through the shared service-entrance limits."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .load_management import DEFAULT_FUSE, DEFAULT_RESERVE, PHASES
from .readings import number, oldest_report, reading
from .workspace import VOLTAGE_UNITS, Decision, decide

if TYPE_CHECKING:
    from .island_limits import InverterReserve
    from .load_controller import LoadController

_SAMPLE_AGE = timedelta(seconds=15)
SAMPLE_SKEW = timedelta(seconds=5)
_AMPS = {"A": 1.0, "mA": 0.001}


def asymmetric_targets(
    mains: dict[str, float],
    actual: dict[str, float],
    capacities: dict[str, float],
    volts: dict[str, float],
    limit: float,
    imbalance: float,
) -> dict[str, float] | None:
    """Raise lower-loaded phases while respecting all phase and VA limits."""
    base = {phase: mains[phase] - actual.get(phase, 0) for phase in PHASES}
    headroom = {
        phase: max(0, min(capacities.get(phase, 0), limit - max(0, base[phase])))
        for phase in PHASES
    }
    ceiling = min((base[p] + headroom[p]) * volts[p] for p in PHASES) + imbalance
    target = {
        phase: max(0, min(headroom[phase], ceiling / volts[phase] - base[phase]))
        for phase in capacities
    }
    return target if permissible_imbalance(base, target, volts, imbalance) else None


def permissible_imbalance(
    base: dict[str, float],
    target: dict[str, float],
    volts: dict[str, float],
    imbalance: float,
    previous: dict[str, float] | None = None,
) -> bool:
    """Consider each possible pair of old and new phase loads during adjustment."""
    previous = target if previous is None else previous
    return all(
        (base[high] + max(target.get(high, 0), previous.get(high, 0))) * volts[high]
        - (base[low] + min(target.get(low, 0), previous.get(low, 0))) * volts[low]
        <= imbalance + 0.001
        for high in PHASES
        for low in PHASES
        if high != low
    )


@dataclass
class LoadPlan:
    """A read-only decision until the controller applies it."""

    action: str
    reason: str
    targets: dict[str, float] = field(default_factory=dict)
    writes: dict[str, float] = field(default_factory=dict)
    increase: bool = False
    rule_id: str | None = None


class ManagedLoads:
    def __init__(
        self, controller: LoadController, config: dict, grid: dict | None = None
    ) -> None:
        self.controller = controller
        self.hass = controller.hass
        self.config = config
        self.grid = controller.grid if grid is None else grid
        self.limit = self.grid.get("fuse_a", DEFAULT_FUSE) - self.grid.get(
            "reserve_a", DEFAULT_RESERVE
        )
        self.loads = config.get("loads", [])
        self.active = [
            load for load in self.loads if load["enabled"] and load["mode"] != "pv"
        ]
        self.history: deque[dict] = deque(maxlen=100)
        self.status: dict[str, dict] = {}

    def plan(
        self,
        now: datetime,
        price: float | None,
        window: bool | None,
        block_priority: int,
    ) -> list[tuple[dict, Decision]]:
        local = dt_util.as_local(now)
        plan = []
        for load in self.active:
            decision = decide(self.hass, self.config, load, now, local, price, window)
            if decision.priority <= block_priority:
                decision = Decision("off", decision.priority, "input_permission")
            plan.append((load, decision))
        return sorted(plan, key=lambda row: (row[1].action == "on", -row[1].priority))

    def _report(
        self,
        load: dict,
        action: str,
        reason: str,
        now: datetime,
        targets: dict | None = None,
        *,
        rule_id: str | None = None,
        blocked_rule: str | None = None,
    ) -> None:
        targets = targets or {}
        limits = {row["phase"]: row["maximum"] for row in load["phases"]}
        limited = {
            phase: limits[phase]
            for phase, target in targets.items()
            if target < limits[phase]
        }
        result = {
            "action": action,
            "reason": reason,
            "targets": targets,
            "limited": limited,
        }
        if rule_id is not None:
            result["rule_id"] = rule_id
        elif blocked_rule is not None:
            # A matched rule may be held back by an interlock. It must not
            # start a new cost comparison until its action is permitted.
            result["blocked_rule"] = blocked_rule
        if self.status.get(load["id"]) != result:
            self.status[load["id"]] = result
            self.history.appendleft(
                {"load": load["id"], "at": now.isoformat(), **result}
            )

    def _asymmetric_input(
        self,
        now: datetime,
        actual: dict,
        amps: dict,
        caps: dict,
    ) -> tuple[dict, dict, dict] | None:
        voltages = {}
        for phase in PHASES:
            state = reading(
                self.hass, self.config.get("voltage", {}).get(phase), now, _SAMPLE_AGE
            )
            value = number(state, VOLTAGE_UNITS, minimum=1)
            current = reading(self.hass, self.grid[phase], now, _SAMPLE_AGE)
            if (
                value is None
                or state is None
                or current is None
                or abs(state.last_reported - current.last_reported) > SAMPLE_SKEW
            ):
                return None
            voltages[phase] = value
        limit = self.config.get("imbalance_va")
        if not limit:
            return None
        target = asymmetric_targets(amps, actual, caps, voltages, self.limit, limit)
        if target is None:
            return None
        return (
            target,
            voltages,
            {phase: amps[phase] - actual.get(phase, 0) for phase in PHASES},
        )

    def _adjust(
        self,
        load: dict,
        now: datetime,
        amps: dict,
        can_increase: bool,
        on: bool,
        reserve: InverterReserve | None = None,
    ) -> tuple[str, dict, dict]:
        controller = self.controller
        caps = {row["phase"]: row["maximum"] for row in load["phases"]}
        actual = dict.fromkeys(caps, 0.0)
        if on:
            for row in load["phases"]:
                phase = row["phase"]
                state = reading(self.hass, row["current"], now, _SAMPLE_AGE)
                mains = reading(self.hass, self.grid[phase], now, _SAMPLE_AGE)
                value = number(state, _AMPS, minimum=0, maximum=row["maximum"])
                if (
                    value is None
                    or state is None
                    or mains is None
                    or abs(state.last_reported - mains.last_reported) > SAMPLE_SKEW
                ):
                    return "missing_measurement", {}, {}
                if reserve and (
                    value > amps[phase]
                    or not reserve.include_sample(oldest_report(state, now))
                ):
                    return "island_measurement", {}, {}
                actual[phase] = value

        asymmetric = load["mode"] == "asymmetric"
        if asymmetric:
            if not load.get("phase_confirmed"):
                return "phase_confirmation", {}, {}
            inputs = self._asymmetric_input(now, actual, amps, caps)
            if inputs is None:
                return "imbalance_or_voltage", {}, {}
            limits, volts, base = inputs
            if reserve:
                limits = reserve.cap(limits, actual)
            desired = {}
            setpoints = {}
            for row in load["phases"]:
                phase = row["phase"]
                output = row["output"]
                target = controller._number_setpoint(
                    output, limits[phase], load["minimum"], allow_zero=True
                )
                if target is None:
                    return "unavailable_output", {}, {}
                setpoints[output] = target
                maximum = target[1] if can_increase or not on else min(target)
                desired[phase] = maximum
            if not any(desired.values()) or not permissible_imbalance(
                base,
                desired,
                volts,
                self.config["imbalance_va"],
                actual,
            ):
                return "imbalance_or_voltage", desired, {}
        else:
            budget = min(
                min(caps[phase], self.limit - max(0, amps[phase] - actual[phase]))
                for phase in caps
            )
            if reserve:
                capped = min(reserve.cap(dict.fromkeys(caps, budget), actual).values())
                if capped < budget and (capped <= 0 or capped < load["minimum"]):
                    return "island_power_limit", {}, {}
                budget = capped
            output = load["common_output"]
            target = controller._number_setpoint(output, budget, load["minimum"])
            if target is None or target[1] <= 0:
                return "phase_limit", {}, {}
            setpoints = {output: target}
            desired = dict.fromkeys(caps, target[1])

        return "ready", desired, setpoints

    def evaluate(
        self,
        load: dict,
        decision: Decision,
        now: datetime,
        amps: dict,
        can_increase: bool,
        *,
        reserve: InverterReserve | None = None,
    ) -> LoadPlan:
        """Apply the same interlocks in a draft and in the live controller."""
        state = self.hass.states.get(load["switch"])
        if decision.rule_id is None and decision.reason == "input_permission":
            return LoadPlan("off", "input_permission")
        if state is None or state.state not in {"on", "off"}:
            return LoadPlan("off", "unavailable_output")
        on = state.state == "on"
        age = now - state.last_changed
        reason, rule_id = decision.reason, decision.rule_id
        if decision.action == "off":
            if (
                not on
                or age >= timedelta(minutes=load["min_on"])
                or (rule_id is None and reason == "missing_request")
            ):
                return LoadPlan("off", reason, rule_id=rule_id)
            reason, rule_id = "minimum_on", None
        if not on and age < timedelta(minutes=load["min_off"]):
            return LoadPlan("off", "minimum_off")
        targets, writes = {}, {}
        increase = False
        if load["mode"] == "switch":
            if any(
                max(0, amps[row["phase"]]) + (0 if on else row["maximum"]) > self.limit
                for row in load["phases"]
            ):
                return LoadPlan("off", "phase_limit")
        else:
            status, targets, setpoints = self._adjust(
                load, now, amps, can_increase, on, reserve
            )
            if status != "ready":
                return LoadPlan("off", status, targets)
            for entity, (current, requested) in setpoints.items():
                if current > requested or (can_increase and requested > current):
                    writes[entity] = requested
                    increase |= requested > current
            if not on and any(a != b for a, b in setpoints.values()):
                return LoadPlan("off", "waiting_setpoints", targets, writes, increase)
        if not on and not can_increase:
            return LoadPlan("off", "waiting_current", targets)
        return LoadPlan("on", reason, targets, writes, increase or not on, rule_id)

    def decisions(
        self,
        now: datetime,
        price: float | None,
        window: bool | None,
        block_priority: int,
        amps: dict,
        can_increase: bool,
    ) -> list[tuple[dict, Decision, LoadPlan]]:
        result = []
        for load, decision in self.plan(now, price, window, block_priority):
            plan = self.evaluate(load, decision, now, amps, can_increase)
            if plan.increase:
                can_increase = False
            result.append((load, decision, plan))
        return result

    async def async_update(
        self,
        now: datetime,
        price: float | None,
        window: bool | None,
        block_priority: int,
        amps: dict,
        complete: bool,
        service_overload: bool,
        can_increase: bool,
    ) -> None:
        controller = self.controller
        if service_overload or not complete:
            await controller._switch_group(
                [load["switch"] for load in self.active], enable=False
            )
            for load in self.active:
                self._report(
                    load,
                    "off",
                    "service_overload" if service_overload else "missing_measurement",
                    now,
                )
            return
        for load, decision, plan in self.decisions(
            now, price, window, block_priority, amps, can_increase
        ):
            if plan.increase:
                controller._last_increase = now
            for entity, value in plan.writes.items():
                if not await controller._command(entity, "set_value", value=value):
                    plan = LoadPlan("off", "command_failed", plan.targets)
                    break
            if plan.action == "off" or (plan.increase and not plan.writes):
                await controller._switch(load["switch"], enable=plan.action == "on")
            self._report(
                load,
                plan.action,
                plan.reason,
                now,
                plan.targets,
                rule_id=plan.rule_id,
                blocked_rule=decision.reason if decision.rule_id is not None else None,
            )
