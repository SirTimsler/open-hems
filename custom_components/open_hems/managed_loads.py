"""Run configured load decisions through the shared service-entrance limits."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .load_management import PHASES
from .readings import number, reading
from .workspace import VOLTAGE_UNITS, Decision, decide

if TYPE_CHECKING:
    from .load_controller import LoadController

_SAMPLE_AGE = timedelta(seconds=15)
_SAMPLE_SKEW = timedelta(seconds=5)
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


class ManagedLoads:
    def __init__(self, controller: LoadController, config: dict) -> None:
        self.controller = controller
        self.hass = controller.hass
        self.config = config
        self.loads = config.get("loads", [])
        self.active = [load for load in self.loads if load["enabled"]]
        self.history: deque[dict] = deque(maxlen=100)
        self.status: dict[str, dict] = {}

    def plan(
        self, now: datetime, price: float | None, window: bool, block_priority: int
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
            current = reading(
                self.hass, self.controller.phases[phase], now, _SAMPLE_AGE
            )
            if (
                value is None
                or state is None
                or current is None
                or abs(state.last_reported - current.last_reported) > _SAMPLE_SKEW
            ):
                return None
            voltages[phase] = value
        limit = self.config.get("imbalance_va")
        if not limit:
            return None
        target = asymmetric_targets(
            amps, actual, caps, voltages, self.controller.limit, limit
        )
        if target is None:
            return None
        return (
            target,
            voltages,
            {phase: amps[phase] - actual.get(phase, 0) for phase in PHASES},
        )

    async def _adjust(
        self,
        load: dict,
        now: datetime,
        amps: dict,
        can_increase: bool,
        on: bool,
    ) -> tuple[str, dict, bool]:
        controller = self.controller
        caps = {row["phase"]: row["maximum"] for row in load["phases"]}
        actual = dict.fromkeys(caps, 0.0)
        if on:
            for row in load["phases"]:
                phase = row["phase"]
                state = reading(self.hass, row["current"], now, _SAMPLE_AGE)
                mains = reading(self.hass, controller.phases[phase], now, _SAMPLE_AGE)
                value = number(state, _AMPS, minimum=0)
                if (
                    value is None
                    or state is None
                    or mains is None
                    or abs(state.last_reported - mains.last_reported) > _SAMPLE_SKEW
                ):
                    return "missing_measurement", {}, False
                actual[phase] = value

        asymmetric = load["mode"] == "asymmetric"
        if asymmetric:
            if not load.get("phase_confirmed"):
                return "phase_confirmation", {}, False
            inputs = self._asymmetric_input(now, actual, amps, caps)
            if inputs is None:
                return "imbalance_or_voltage", {}, False
            limits, volts, base = inputs
            desired = {}
            setpoints = {}
            for row in load["phases"]:
                phase = row["phase"]
                output = row["output"]
                target = controller._number_setpoint(
                    output, limits[phase], load["minimum"], allow_zero=True
                )
                if target is None:
                    return "unavailable_output", {}, False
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
                return "imbalance_or_voltage", desired, False
        else:
            budget = min(
                min(caps[phase], controller.limit - max(0, amps[phase] - actual[phase]))
                for phase in caps
            )
            output = load["common_output"]
            target = controller._number_setpoint(output, budget, load["minimum"])
            if target is None or target[1] <= 0:
                return "phase_limit", {}, False
            setpoints = {output: target}
            desired = dict.fromkeys(caps, target[1])

        for entity, (current, requested) in setpoints.items():
            if current > requested:
                if not await controller._command(entity, "set_value", value=requested):
                    return "command_failed", desired, False
            elif can_increase and requested > current:
                controller._last_increase = now
                if not await controller._command(entity, "set_value", value=requested):
                    return "command_failed", desired, False
        if not on and any(current != target for current, target in setpoints.values()):
            return "waiting_setpoints", desired, False
        return "ready", desired, True

    async def async_update(
        self,
        now: datetime,
        price: float | None,
        window: bool,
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
        for load, decision in self.plan(now, price, window, block_priority):
            action, reason, rule_id = decision.action, decision.reason, decision.rule_id
            switch = load["switch"]
            state = self.hass.states.get(switch)
            on = state is not None and state.state == "on"
            if rule_id is None and reason == "input_permission":
                await controller._switch(switch, enable=False)
                self._report(load, "off", reason, now)
                continue
            if state is None or state.state not in {"on", "off"}:
                await controller._switch(switch, enable=False)
                self._report(load, "off", "unavailable_output", now)
                continue
            age = now - state.last_changed
            if (
                action == "off"
                and on
                and age < timedelta(minutes=load["min_on"])
                and (rule_id is not None or reason != "missing_request")
            ):
                action, reason, rule_id = "on", "minimum_on", None
            if action == "off":
                await controller._switch(switch, enable=False)
                self._report(load, "off", reason, now, rule_id=rule_id)
                continue

            allow_increase = can_increase and controller._last_increase != now
            if not on and age < timedelta(minutes=load["min_off"]):
                self._report(load, "off", "minimum_off", now)
                continue

            if load["mode"] == "switch":
                if any(
                    max(0, amps[row["phase"]]) + (0 if on else row["maximum"])
                    > controller.limit
                    for row in load["phases"]
                ):
                    await controller._switch(switch, enable=False)
                    self._report(load, "off", "phase_limit", now)
                    continue
                targets = {}
            else:
                status, targets, ready = await self._adjust(
                    load, now, amps, allow_increase, on
                )
                if not ready:
                    await controller._switch(switch, enable=False)
                    self._report(load, "off", status, now, targets)
                    continue

            if not on:
                if not allow_increase:
                    self._report(load, "off", "waiting_current", now, targets)
                    continue
                controller._last_increase = now
                await controller._switch(switch, enable=True)
            self._report(load, "on", reason, now, targets, rule_id=rule_id)
