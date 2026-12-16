"""Use a separate island budget. A user decision permits evaluation, never a direct start."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .load_management import WALLBOX_RULE_TARGET
from .managed_loads import SAMPLE_SKEW, LoadPlan, ManagedLoads
from .readings import number, reading
from .workspace import VOLTAGE_UNITS, Decision, blocking_permissions, matches_conditions

if TYPE_CHECKING:
    from .load_controller import LoadController


class IslandLoads:
    """Keep authorisations tied to one demand and confirmed switch-off."""

    def __init__(self, control: LoadController) -> None:
        self.control = control
        self.confirmed: set[str] = set()
        self.cfg = cfg = control.supply.cfg
        self.grid = {
            **cfg.get("currents", {}),
            "fuse_a": cfg.get("limit_a", 0),
            "reserve_a": 0,
        }
        self.manager = ManagedLoads(
            control, {**control.workspace, "voltage": cfg.get("voltage", {})}, self.grid
        )
        self.loads = (
            {row["id"]: row for row in control.managed.active}
            if control.grid.get("import_positive")
            else {}
        )
        if control.ev_switch and control.grid.get("import_positive"):
            self.loads[WALLBOX_RULE_TARGET] = {
                "id": WALLBOX_RULE_TARGET,
                "name": "Ladestation",
                "switch": control.ev_switch,
                "request": control.wallbox.get("request"),
            }
        self.extra = (
            set(control.shed_switches) if control.grid.get("import_positive") else set()
        )
        # Only switch outputs actually used to start a device are interruptible.
        self.extra.update(
            step["entity"]
            for rule in control.workspace.get("device_rules", ())
            if rule["enabled"]
            for step in (*rule["start"], *rule.get("stop", ()))
            if step["service"] == "turn_on"
        )
        self.extra.discard(
            control.workspace.get("battery_cycle", {}).get("grid_charge_switch")
        )
        self.extra.difference_update(row["switch"] for row in self.loads.values())
        self.switches = self.extra | {row["switch"] for row in self.loads.values()}

    def reset(self, now: datetime) -> None:
        self.confirmed.clear()
        self.control.notifications.reset(now)

    def _blocked(self, row: dict, now: datetime) -> bool:
        c = self.control
        if any(blocking_permissions(c.hass, c.workspace, now)):
            return True
        if row.get("override") == "off" and now < datetime.fromisoformat(
            row["override_until"]
        ):
            return True
        local = dt_util.as_local(now)
        return any(
            rule["enabled"]
            and rule["action"] == "off"
            and rule["load"] == row["id"]
            and matches_conditions(c.hass, c.workspace, rule, now, local, None, None)
            for rule in c.workspace.get("rules", ())
        )

    def plan(self, row: dict, now: datetime) -> LoadPlan:
        c = self.control
        key = row["id"]
        off = LoadPlan("off", "island_paused")
        if (
            not c.supply.island
            or not c.notifications.allowed(key)
            or key not in self.confirmed
        ):
            return off
        if self._blocked(row, now):
            return LoadPlan("off", "input_permission")
        house = c.supply.house(now)
        amps = c.supply.currents(now)
        phases = set(c.phases)
        if (
            not c.supply.permits(now, backup=True)
            or house is None
            or not self.cfg.get("limit_w")
            or not self.cfg.get("limit_a")
            or not phases
            or amps.keys() != phases
        ):
            return LoadPlan("off", "island_measurement")
        if house > self.cfg["limit_w"] or max(amps.values()) > self.cfg["limit_a"]:
            return LoadPlan("off", "phase_limit")
        stamps = [c.hass.states.get(self.grid[p]).last_reported for p in phases]
        stamps.append(c.hass.states.get(self.cfg["house_power"]).last_reported)
        if max(stamps) - min(stamps) > SAMPLE_SKEW:
            return LoadPlan("off", "measurement_skew")
        increase = c._can_increase(now, min(stamps))
        decision = Decision("on", 0, "island_approved")
        if key == WALLBOX_RULE_TARGET:
            plan = c._plan_wallbox(
                now,
                self.grid,
                c.wallbox,
                c.workspace,
                amps,
                decision,
                -10002,
                increase,
                None,
            )
        else:
            plan = self.manager.evaluate(row, decision, now, amps, increase)
        if plan.increase or plan.writes:
            # Bound the step even when the load has no power telemetry. For an
            # adjustable load already running, count only the increase in current.
            extra = 0.0
            targets = plan.targets or {p["phase"]: p["maximum"] for p in row["phases"]}
            for phase, current in targets.items():
                voltage = reading(
                    c.hass,
                    self.cfg.get("voltage", {}).get(phase),
                    now,
                    timedelta(seconds=15),
                )
                volts = number(voltage, VOLTAGE_UNITS, minimum=1)
                if (
                    volts is None
                    or abs(voltage.last_reported - min(stamps)) > SAMPLE_SKEW
                ):
                    return LoadPlan("off", "island_measurement")
                if c._state(row["switch"]) == "on":
                    entity = (
                        c.wallbox.get("ev_" + phase)
                        if key == WALLBOX_RULE_TARGET
                        else next(
                            p["current"] for p in row["phases"] if p["phase"] == phase
                        )
                    )
                    actual = number(
                        reading(c.hass, entity, now, timedelta(seconds=15)),
                        {"A": 1, "mA": 0.001},
                        minimum=0,
                    )
                    if actual is None:
                        return LoadPlan("off", "island_measurement")
                    current = max(0, current - actual)
                extra += current * volts
            if house + extra > self.cfg["limit_w"]:
                return LoadPlan("off", "phase_limit")
        return plan

    async def update(self, now: datetime) -> None:
        c = self.control
        approved = set()
        stop = set(self.extra)
        for key, row in self.loads.items():
            if c.supply.island and c.notifications.check(
                key, row["name"], row.get("request"), now
            ):
                approved.add(key)
            else:
                self.confirmed.discard(key)
                stop.add(row["switch"])
        await c._switch_group(sorted(stop), enable=False)
        for key, row in self.loads.items():
            switch = row["switch"]
            if c._state(switch) == "off":
                self.confirmed.add(key)
            at = max(now, dt_util.utcnow())
            plan = self.plan(row, at)
            if key in approved:
                if plan.increase or plan.writes:
                    for entity, target in plan.writes.items():
                        if not await c._command(
                            entity, "set_value", backup_key=key, value=target
                        ):
                            plan = LoadPlan("off", "command_failed")
                            break
                    if (
                        plan.increase
                        and not plan.writes
                        and plan.action == "on"
                        and not await c._command(switch, "turn_on", backup_key=key)
                    ):
                        plan = LoadPlan("off", "command_failed")
                    if plan.increase:
                        c._last_increase = dt_util.utcnow()
                if plan.action == "off":
                    await c._switch(switch, enable=False)
            if key == WALLBOX_RULE_TARGET:
                c.wallbox_plan = plan
            else:
                c.managed._report(row, plan.action, plan.reason, now, plan.targets)
