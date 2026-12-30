"""Shared PV rule evaluation, read-only preview and confirmed load handover."""

from __future__ import annotations

from asyncio import gather
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from math import ceil, isclose, isfinite
from typing import TYPE_CHECKING

from homeassistant.core import State
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from .autonomy import solar_intervals
from .battery_rules import BatteryPlan
from .const import CONF_BATTERY_POWER, CONF_GRID_POWER
from .load_management import DEFAULT_FUSE, DEFAULT_RESERVE
from .managed_loads import SAMPLE_SKEW
from .morning_reserve import peak_start
from .outputs import dispatch_loads
from .pv_planning import Allocation, ChargePlan, allocate, charge_plan
from .readings import (
    POWER_TO_WATTS,
    energy_readings,
    house_measurement,
    number,
    pv_sources,
    reading,
)
from .solar_forecast import rule_age
from .workspace import decide

if TYPE_CHECKING:
    from .load_controller import LoadController

_AGE = timedelta(seconds=15)
_REFRESH = timedelta(seconds=30)


@dataclass(frozen=True)
class DispatchPlan:
    reason: str
    selected: Allocation | None = None
    charge: ChargePlan | None = None
    budget: float | None = None

    def summary(self) -> dict:
        result = {"reason": self.reason, "budget_w": self.budget}
        if choice := self.selected:
            result.update(
                load=choice.load["id"],
                name=choice.load["name"],
                watts=choice.watts,
                signal=choice.signal if choice.load.get("output") else None,
                unit="A" if choice.load["control"] == "amps" else "W",
            )
        if plan := self.charge:
            result.update(
                needed_kwh=round(plan.required_wh / 1000, 2),
                available_kwh=round(plan.available_wh / 1000, 2)
                if plan.available_wh is not None
                else None,
                earliest=dt_util.as_local(plan.earliest).strftime("%H:%M")
                if plan.earliest
                else None,
            )
        return result


def _stop_value(load: dict) -> float:
    # A balanced meter (zero) can maintain a running heater. Simulate
    # import of the full nameplate rating to remove all requested steps.
    return ceil(load["max_power_w"]) if load["control"] == "feed_in" else 0


def _setpoint(state: State | None, load: dict, value: float) -> float | None:
    """Check the actual HA entity range, resolution and engineering unit."""
    if state is None or state.state in ("unknown", "unavailable"):
        return None
    attrs = state.attributes
    unit = "A" if load["control"] == "amps" else "W"
    if attrs.get("unit_of_measurement") != unit:
        return None
    try:
        low, high, step = (float(attrs[key]) for key in ("min", "max", "step"))
    except (KeyError, ValueError, TypeError):
        return None
    if not all(map(isfinite, (low, high, step))) or step <= 0 or high < low:
        return None
    if load["control"] == "feed_in":
        if low > -load["min_power_w"] or high < _stop_value(load):
            return None
        if value != _stop_value(load):
            value = low + ceil((max(low, value) - low) / step - 1e-9) * step
    if not low <= value <= high or not isclose(
        (value - low) / step, round((value - low) / step), abs_tol=1e-6
    ):
        return None
    return value


class PVDispatch:
    def __init__(self, controller: LoadController) -> None:
        self.controller = controller
        self.hass = controller.hass
        self.loads = dispatch_loads(controller.workspace)
        self.running: str | None = None
        self.started: datetime | None = None
        self.stopped: dict[str, datetime] = {}
        self.status: dict | None = None
        self.forecast: dict = {}
        self.forecast_at: datetime | None = None
        self.hourly: dict[datetime, float] = {}
        self.updated: datetime | None = None
        self.base: float | None = None
        self.base_updated: datetime | None = None
        self.last_watts = 0.0
        self.early = False
        self.no_draw_since: datetime | None = None
        self.retry_after: dict[str, datetime] = {}
        self.pending_off: set[str] = set()

    def morning_values(
        self, now: datetime, workspace: dict
    ) -> dict[str, dict[str, float]]:
        """Expose date-aligned conditions for opted-in rules, never modify a sensor."""
        result = {}
        max_age = rule_age(workspace)
        for start in {
            r["morning_start"]
            for r in workspace.get("battery_rules", ())
            if "morning_start" in r
        }:
            peak = (
                workspace.get("tariff_peak")
                if start == "tariff"
                else peak_start(now, start)
            )
            if peak is None:
                continue
            day = peak.date()
            values: dict[str, float] = {}
            if self.updated and timedelta() <= now - self.updated <= max_age:
                powers = [
                    w
                    for ts, w in self.hourly.items()
                    if dt_util.as_local(ts).date() == day
                ]
                if powers:
                    values["morning_peak_kw"] = max(powers) / 1000
            if self.forecast_at and timedelta() <= now - self.forecast_at <= max_age:
                offset = (day - dt_util.as_local(self.forecast_at).date()).days
                if offset in (0, 1):
                    energy = self.forecast.get(("today", "tomorrow")[offset])
                    if energy is not None:
                        values["morning_kwh"] = energy
            result[start] = values
        return result

    def safe_command(self, entity: str, service: str, value: float | None) -> bool:
        return any(
            (service == "turn_off" and load.get("switch") == entity)
            or (
                service == "set_value"
                and load.get("output") == entity
                and value == _stop_value(load)
            )
            for load in self.loads
        )

    def _power(self, load: dict, now: datetime) -> float | None:
        return number(
            reading(self.hass, load["power"], now, _AGE), POWER_TO_WATTS, minimum=0
        )

    def _candidate(
        self, load: dict, now: datetime, grid: dict, amps: dict, limit: float
    ) -> dict | str:
        """Return a feasible profile or the interlock that excluded it."""
        if load["control"] == "profile":
            return load
        if not load["enabled"]:
            return "load_disabled"
        if (switch := load.get("switch")) and self.controller._state(switch) not in {
            "off",
            "on",
        }:
            return "unavailable_output"
        if load["id"] in self.pending_off:
            return "pv_handover"
        if now < self.retry_after.get(load["id"], now):
            return "pv_no_draw"
        maximum = load.get("max_power_w", load["min_power_w"])
        per_amp = 230 * len(load["phases"]) if load["control"] == "amps" else 1
        if output := load.get("output"):
            state = self.hass.states.get(output)
            minimum = load["min_power_w"] / per_amp
            if load["control"] == "feed_in":
                minimum = -minimum
            if _setpoint(state, load, minimum) is None or (
                (not switch or load["control"] == "feed_in")
                and _setpoint(state, load, _stop_value(load)) is None
            ):
                return "unavailable_output"
            if load["control"] != "feed_in":
                maximum = min(maximum, float(state.attributes["max"]) * per_amp)
                step = load["step_w"] / per_amp
                if (
                    maximum >= (minimum + step) * per_amp
                    and _setpoint(state, load, minimum + step) is None
                ):
                    return "unavailable_output"
        if self._power(load, now) is None:
            return "missing_measurement"
        if (last := self.stopped.get(load["id"])) and now - last < timedelta(
            minutes=load["min_off"]
        ):
            return "minimum_off"
        for row in load["phases"]:
            phase = row["phase"]
            if amps.get(phase) is None:
                return "missing_measurement"
            actual = 0
            if entity := row.get("current"):
                sample = reading(self.hass, entity, now, _AGE)
                actual = number(
                    sample, {"A": 1, "mA": 0.001}, minimum=0, maximum=row["maximum"]
                )
                mains = reading(self.hass, grid.get(phase), now, _AGE)
                if (
                    actual is None
                    or not mains
                    or abs(mains.last_reported - sample.last_reported) > SAMPLE_SKEW
                ):
                    return "missing_measurement"
            # Only a symmetric current command guarantees a per-phase limit.
            headroom = limit - max(0, amps[phase] - actual)
            if load["control"] == "amps":
                maximum = min(maximum, headroom * per_amp)
            elif headroom < row["maximum"]:
                return "phase_limit"
        if maximum < load["min_power_w"]:
            return "phase_limit"
        return {**load, "max_power_w": maximum}

    def _forecast(
        self,
        cycle: dict,
        now: datetime,
        soc: float,
        pv: float,
        base: float,
        minimum: float,
    ) -> ChargePlan:
        local = dt_util.as_local(now)
        end = cycle["dispatch"]["deadline"]
        if end == "sunset":
            deadline = get_astral_event_date(self.hass, "sunset", local.date())
        else:
            deadline = datetime.combine(
                local.date(), time.fromisoformat(end), local.tzinfo
            ).astimezone(UTC)
        intervals = []
        if self.forecast or self.hourly:
            intervals, method = solar_intervals(
                self.hass,
                now,
                pv,
                self.forecast,
                self.hourly,
                self.updated,
                rule_age(self.controller.workspace),
            )
            if method in ("live", "none"):
                intervals = []
        return charge_plan(
            cycle,
            now,
            deadline,
            intervals,
            soc=soc,
            baseline_w=base,
            smallest_w=minimum,
        )

    def plan(
        self,
        config: dict,
        grid: dict,
        core: dict,
        now: datetime,
        amps: dict,
        *,
        block: str | None,
        can_increase: bool,
        preview: BatteryPlan | None = None,
    ) -> DispatchPlan:
        """Evaluate the selected cycle against one coherent set of meter readings."""
        state = self.controller.battery_cycle
        battery_plan = preview or state.plan
        cycle = battery_plan.dispatch_config(config["battery_cycle"])
        if not cycle:
            return DispatchPlan(battery_plan.block or "load_disabled")
        policy = cycle["dispatch"]
        mode = battery_plan.mode
        charging = cycle["charging"]
        pv, net, battery, soc = energy_readings(self.hass, core, now, _AGE)
        if None in (pv, net, battery, soc):
            return DispatchPlan("missing_measurement")
        house = house_measurement(self.hass, config, now, _AGE)
        demand_w = house.demand(pv, net, battery)
        if demand_w is None:
            if house.method != "dc":
                return DispatchPlan("missing_measurement")
            # Preserve the legacy dispatch floor for a negative DC balance
            # during a load change. All three meters were checked above.
            demand_w = 0
        active = next((row for row in self.loads if row["id"] == self.running), None)
        own = self._power(active, now) if active else 0
        if own is None:
            return DispatchPlan("missing_measurement")
        sources = [core[CONF_GRID_POWER], core[CONF_BATTERY_POWER], *pv_sources(core)]
        if house.entity:
            sources.append(house.entity)
        if active:
            sources.append(active["power"])
        samples = [self.hass.states.get(entity).last_reported for entity in sources]
        if max(samples) - min(samples) > SAMPLE_SKEW:
            return DispatchPlan("missing_measurement")
        refs = {item["load"]: item["priority"] for item in policy["loads"]}
        limit = grid.get("fuse_a", DEFAULT_FUSE) - grid.get(
            "reserve_a", DEFAULT_RESERVE
        )
        eligible, profiles = [], []
        excluded = "load_disabled"
        for row in config["loads"]:
            if row["id"] not in refs:
                continue
            demand = decide(
                self.hass, config, row, now, dt_util.as_local(now), None, None
            )
            if demand.reason != "no_rule":
                excluded = demand.reason
                continue
            candidate = self._candidate(row, now, grid, amps, limit)
            if isinstance(candidate, str):
                excluded = candidate
                continue
            (profiles if row["control"] == "profile" else eligible).append(candidate)
        rows = eligible or profiles
        # Compute the household demand without the load that we ourselves
        # turned on. Never count private generation from battery discharge.
        free = max(0, min(pv, own - net - battery))
        base = max(0, demand_w - own, (self.base or 0) - own)
        minimum = min((row["min_power_w"] for row in rows), default=0)
        charge = (
            self._forecast(cycle, now, soc, pv, base, minimum)
            if (
                cycle.get("upper_soc") is not None
                and "strategy" in policy
                and policy.get("capacity_kwh")
                and policy.get("charge_w")
            )
            else ChargePlan(0)
        )
        if block:
            return DispatchPlan(block, charge=charge)
        if mode not in ("automatic", "charge_only"):
            return DispatchPlan("pv_mode_blocked", charge=charge)
        if not rows:
            return DispatchPlan(excluded, charge=charge)
        # Recover running power only for the total allocation. During charge
        # priority reclaim a previous early release if the forecast worsens.
        export = max(0, own - net)
        if charging and active and self.early and "charge_w" in policy:
            export = max(-net, min(export, max(0, free - policy["charge_w"])))
        if net > policy["margin_w"] or battery > policy["margin_w"]:
            return DispatchPlan("pv_import", charge=charge, budget=free)
        locked = bool(
            active
            and self.started
            and now - self.started < timedelta(minutes=active["min_on"])
        )
        choice = allocate(
            rows,
            refs,
            charge,
            free_w=free,
            export_w=export,
            charging=charging,
            margin_w=policy["margin_w"],
            running=self.running,
            measured_w=own,
            locked=locked,
        )
        if not choice:
            return DispatchPlan(
                "pv_charging" if charging else "pv_insufficient",
                charge=charge,
                budget=free,
            )
        if not eligible:
            return DispatchPlan("pv_profile", choice, charge, free)
        if (
            self.controller._state(cycle["mode_entity"])
            != ("custom_limits" if battery_plan.power else mode)
            or (
                battery_plan.power
                and (
                    state.status != "battery_profile_active"
                    or state.plan.mode != mode
                    or state.plan.power != battery_plan.power
                )
            )
            or self.controller._state(cycle["grid_charge_switch"]) != "off"
            or (not preview and state.command_status)
        ):
            return DispatchPlan("pv_waiting_mode", choice, charge, free)
        if not can_increase and (not choice.running or choice.watts > self.last_watts):
            return DispatchPlan("waiting_current", choice, charge, free)
        if charging and choice.watts > export:
            return DispatchPlan("pv_early", choice, charge, free)
        return DispatchPlan("pv_selected", choice, charge, free)

    async def _write(
        self, load: dict, signal: float, now: datetime, refresh: bool = False
    ) -> bool:
        entity = load["output"]
        state = self.hass.states.get(entity)
        target = _setpoint(state, load, signal)
        if target is None:
            return False
        command = self.controller.commands.get(entity)
        matched = number(state, {"W": 1, "A": 1}) == target
        if matched and (not refresh or (command and now - command.sent_at < _REFRESH)):
            return True
        if not await self.controller._command(entity, "set_value", value=target):
            return False
        return self.controller.commands[entity].observe(self.controller._state(entity))

    async def _stop(self, load: dict, now: datetime) -> bool:
        """Wait for physical release before allowing another device to start."""
        switch = load.get("switch")
        output = load.get("output")
        # An unplugged, idle device may withdraw its number entity. It has
        # no pending release if we never activated it and power is zero.
        if (
            output
            and self.running != load["id"]
            and load["id"] not in self.pending_off
            and self.controller._state(output) in (None, "unknown", "unavailable")
            and (not switch or self.controller._state(switch) == "off")
            and self._power(load, now) == 0
        ):
            return True
        changed = bool(switch and self.controller._state(switch) != "off")
        if switch:
            await self.controller._switch(switch, enable=False)
        released = not switch or self.controller._state(switch) == "off"
        if output:
            value = _stop_value(load)
            if (
                not switch
                or _setpoint(self.hass.states.get(output), load, value) is not None
            ):
                changed |= (
                    number(self.hass.states.get(output), {"W": 1, "A": 1}) != value
                )
                released &= await self._write(load, value, now)
        power = self._power(load, now)
        if (
            not released
            or (power is not None and power >= load["min_power_w"] / 2)
            or (power is None and self.running == load["id"])
        ):
            self.pending_off.add(load["id"])
            return False
        self.pending_off.discard(load["id"])
        if self.running == load["id"]:
            self.stopped[self.running] = now
            self.running = self.started = None
            self.last_watts = 0
            self.early = False
            self.no_draw_since = None
            self.controller._last_increase = now
            return False
        # Re-read all meters and permissions after any awaited write.
        return not changed

    async def stop(self, now: datetime, reason: str) -> None:
        if self.status or self.loads:
            self.status = {"reason": reason}
            await gather(*(self._stop(load, now) for load in self.loads))

    async def update(self, now: datetime, block: str | None) -> None:
        control = self.controller
        battery = control.battery_cycle.plan
        if battery.block or "dispatch" not in battery.selected:
            if self.loads:
                await self.stop(now, battery.block or "load_disabled")
            else:
                self.status = None
            return
        amps, oldest = control._read_currents(now)
        # A full car or satisfied thermostat must not monopolise a slot
        # indefinitely when its request signal remains asserted.
        if self.running:
            active = next(row for row in self.loads if row["id"] == self.running)
            measured = self._power(active, now)
            if measured is not None and measured < active["min_power_w"] / 2:
                self.no_draw_since = self.no_draw_since or now
                if now - self.no_draw_since >= timedelta(minutes=3):
                    self.retry_after[self.running] = now + timedelta(minutes=5)
            else:
                self.no_draw_since = None
        plan = self.plan(
            control.workspace,
            control.grid,
            control._entry.data,
            now,
            amps,
            block=block,
            can_increase=control._can_increase(now, oldest),
        )
        choice = plan.selected
        self.status = plan.summary()
        if plan.reason == "waiting_current" and choice and choice.running:
            return
        run = plan.reason in ("pv_selected", "pv_early")
        release = [
            load
            for load in self.loads
            if not run or not choice or load["id"] != choice.load["id"]
        ]
        released = await gather(*(self._stop(load, now) for load in release))
        if not run or not choice:
            return
        if not all(released):
            if choice.running:
                await self._stop(choice.load, now)
            self.status["reason"] = "pv_handover"
            return
        row = choice.load
        self.pending_off.discard(row["id"])
        if self.running != row["id"]:
            self.running = row["id"]
            self.started = now
        if choice.watts > self.last_watts:
            control._last_increase = now
        self.last_watts = choice.watts
        self.early = plan.reason == "pv_early"
        if output := row.get("output"):
            previous = control.commands.get(output)
            confirmed = await self._write(
                row, choice.signal, now, row["control"] == "feed_in"
            )
            if not confirmed:
                self.status["reason"] = "waiting_setpoints"
                return
            if (
                row.get("switch")
                and control._state(row["switch"]) != "on"
                and previous is not control.commands.get(output)
            ):
                # A changing meter signal may need writing every cycle. Check
                # the limit again now instead of waiting for identical readings.
                at = max(now, dt_util.utcnow())
                priority, guard = control._battery_and_rule_guards(at)
                amps, _ = control._read_currents(at)
                fresh = control.battery_cycle.evaluate(
                    control.workspace,
                    control._entry.data,
                    at,
                    price=control.current_price,
                    window=control.current_window,
                    block_priority=priority,
                    grid_block=guard,
                )
                check = self.plan(
                    control.workspace,
                    control.grid,
                    control._entry.data,
                    at,
                    amps,
                    block=guard,
                    preview=fresh,
                    can_increase=False,
                )
                if (
                    check.reason not in ("pv_selected", "pv_early")
                    or not check.selected
                    or check.selected.load["id"] != row["id"]
                    or check.selected.watts < choice.watts
                ):
                    self.status["reason"] = "waiting_setpoints"
                    return
        if switch := row.get("switch"):
            await control._switch(switch, enable=True)
            if control._state(switch) != "on":
                self.status["reason"] = "unavailable_output"
