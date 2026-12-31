"""Use a separate island budget. A user decision permits evaluation, never a direct start."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .island_limits import measure_reserve
from .load_management import PHASES, WALLBOX_RULE_TARGET
from .managed_loads import LoadPlan, ManagedLoads
from .workspace import Decision, blocking_permissions, matches_conditions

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
        if not c.phases:
            return LoadPlan("off", "island_measurement")
        if key == WALLBOX_RULE_TARGET:
            required = set(c.charging_phases)
        elif row["mode"] == "asymmetric":
            required = set(PHASES)
        else:
            required = {p["phase"] for p in row["phases"]}
        reserve = measure_reserve(c.supply, now, required)
        if reserve.reason:
            return LoadPlan("off", reserve.reason)
        amps = reserve.amps
        increase = c._can_increase(now, reserve.oldest)
        decision = Decision("on", 0, "island_approved")
        if key == WALLBOX_RULE_TARGET:
            return c._plan_wallbox(
                now,
                self.grid,
                c.wallbox,
                c.workspace,
                amps,
                decision,
                -10002,
                increase,
                None,
                reserve=reserve,
            )
        if row["mode"] == "switch" and c._state(row["switch"]) != "on":
            extra = sum(p["maximum"] * reserve.volts[p["phase"]] for p in row["phases"])
            if reserve.remaining_w is None or extra > reserve.remaining_w:
                return LoadPlan("off", "island_power_limit")
        return self.manager.evaluate(
            row, decision, now, amps, increase, reserve=reserve
        )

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
