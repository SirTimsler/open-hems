"""Resolve one winner per battery function. No actor writes in the planner."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .morning_reserve import MorningReserve
from .workspace import evaluate_conditions


def has_battery_control(workspace: dict) -> bool:
    """Legacy discharge profiles alone must never take over an inverter."""
    return any(
        rule["enabled"] and rule["action"] != "profile"
        for rule in workspace.get("battery_rules", ())
    )


def uses_tariff(rule: dict) -> bool:
    return "tariff_window" in rule or any(
        part["source"] == "tariff_level"
        for condition in rule["conditions"]
        for part in condition.get("conditions", [condition])
    )


@dataclass
class BatteryPlan:
    """One evaluation, shared by the preview, inverter and surplus allocator."""

    selected: dict[str, dict] = field(default_factory=dict)
    reasons: dict[str, str | None] = field(default_factory=dict)
    winners: dict[str, dict] = field(default_factory=dict)
    checks: dict[str, list[dict]] = field(default_factory=dict)
    morning_values: dict[str, dict[str, float]] = field(default_factory=dict)
    soc: float | None = None
    battery_w: float | None = None
    issues: dict[str, list] = field(default_factory=dict)
    block: str | None = None
    tariff: str | None = None
    mode_source: str = "default"
    mode: str = "hold"
    status: str = "battery_mode_hold"
    phase: str | None = None
    at_reserve: bool = False
    morning: MorningReserve | None = None
    tariff_peak: datetime | None = None
    night_guard: bool = False
    night_rules: set[str] = field(default_factory=set)
    constrained_by: str | None = None
    surplus: float | None = None
    power: dict[str, float] = field(default_factory=dict)

    @property
    def overridden(self) -> dict[str, str]:
        return {key: rule["name"] for key, rule in self.winners.items()}

    def precedes(self, first: dict, second: dict) -> bool:
        """The evaluation order also breaks ties for migrated rules."""
        order = list(self.reasons)
        return order.index(first["id"]) < order.index(second["id"])

    def override(self, rule: dict, winner: dict) -> None:
        self.reasons[rule["id"]] = "device_rule_priority"
        self.winners[rule["id"]] = winner

    def replace_winner(self, rule: dict, winner: dict) -> None:
        for key, old in self.winners.items():
            if old is rule:
                self.winners[key] = winner
        self.override(rule, winner)

    def direction(self, workspace: dict, phase: str | None) -> str:
        """A target may request a mode, while the SOC floor always constrains it."""
        mode = self.selected.get("mode")
        target = self.selected.get("charge_limit")
        if target:
            key = (
                "after_upper_soc_mode"
                if phase == "discharge"
                else "before_upper_soc_mode"
            )
            request = target[key]
            if request != "unchanged" and (not mode or self.precedes(target, mode)):
                if mode:
                    self.replace_winner(mode, target)
                    del self.selected["mode"]
                self.mode_source = "charge_limit"
                return request
        if mode:
            self.mode_source = "mode_rule"
            if uses_tariff(mode):
                self.tariff = workspace.get("current_tariff_level") or "unknown"
            return mode["target"]
        # Gaps in a two-level schedule must not silently enable discharge.
        if not workspace.get("current_tariff_level") or workspace.get("tariff_paused"):
            modes = [
                r["target"]
                for r in workspace.get("battery_rules", ())
                if r["enabled"] and r["action"] == "mode" and uses_tariff(r)
            ]
            if modes:
                self.mode_source = "missing_tariff"
                self.tariff = "unknown"
                return (
                    "charge_only"
                    if all(m in ("automatic", "charge_only") for m in modes)
                    else "hold"
                )
        # The implicit automatic mode must not drain a protected battery
        # between the end of the night permission and the start of peak hours.
        self.mode_source = "night_guard" if self.night_guard else "default"
        return "charge_only" if self.night_guard else "automatic"

    def select_power(self, hardware: dict) -> None:
        """Profiles apply only in discharge-only mode. Direct caps also apply in Auto."""
        if "charge_power" in self.selected and self.mode in (
            "automatic",
            "charge_only",
        ):
            self.power["charge"] = self.selected["charge_power"]["watts"]
        profile = self.selected.pop("profile", None)
        direct = self.selected.get("discharge_power")
        if profile and self.mode == "discharge_only":
            if direct:
                if self.precedes(direct, profile):
                    self.replace_winner(profile, direct)
                else:
                    self.replace_winner(direct, profile)
                    direct = None
            if not direct:
                self.selected["discharge_power"] = profile
                self.power["discharge"] = next(
                    p["watts"]
                    for p in hardware["discharge_profiles"]
                    if p["id"] == profile["target"]
                )
        elif profile:
            self.reasons[profile["id"]] = "battery_profile_idle"
        if direct and self.mode in ("automatic", "discharge_only"):
            self.power["discharge"] = direct["watts"]

    def dispatch_config(self, hardware: dict) -> dict | None:
        """Build a transient allocation input from the independently chosen rules."""
        if self.block or not (row := self.selected.get("dispatch")):
            return None
        priority = self.selected.get("pv_priority", {})
        plan = {
            "loads": row["loads"],
            "margin_w": row["margin_w"],
            **{
                key: priority[key]
                for key in ("deadline", "efficiency", "strategy", "reserve_pct")
                if key in priority
            },
            **{
                key: hardware[key]
                for key in ("capacity_kwh", "charge_w")
                if key in hardware
            },
        }
        if "charge" in self.power and "charge_w" in plan:
            plan["charge_w"] = min(plan["charge_w"], self.power["charge"])
        return {
            **hardware,
            "dispatch": plan,
            "upper_soc": self.selected.get("charge_limit", {}).get("upper_soc"),
            "charging": bool(priority) and self.phase != "discharge",
        }


def plan_battery_rules(
    hass: HomeAssistant,
    workspace: dict,
    now: datetime,
    *,
    price: float | None,
    window: bool,
    block_priority: int,
    grid_block: str | None,
) -> BatteryPlan:
    """A lower-ranked match can never suppress a different function."""
    local = dt_util.as_local(now)
    time = local.strftime("%H:%M")
    result = BatteryPlan(
        tariff_peak=workspace.get("tariff_peak"),
        morning_values=workspace.get("morning_values", {}),
        block="battery_grid_measurement_missing"
        if grid_block == "missing_measurement"
        else grid_block,
    )
    uncertain = set()
    for rule in sorted(
        workspace.get("battery_rules", ()), key=lambda r: -r["priority"]
    ):
        action = rule["action"]
        start, end = rule.get("start_time"), rule.get("end_time")
        in_time = start is None or (
            start <= time < end if start < end else time >= start or time < end
        )
        if rule["enabled"] and "morning_start" in rule:
            if rule["morning_start"] == "tariff":
                guard = workspace.get("current_tariff_level") != "high"
            else:
                guard = time >= start or time < rule["morning_start"]
            if guard:
                result.night_rules.add(rule["id"])
                result.night_guard = True
        issues = []
        reason = None
        if not rule["enabled"]:
            reason = "device_rule_disabled"
        elif not in_time:
            reason = "battery_rule_outside_time"
        elif (
            "tariff_window" in rule
            and not workspace.get("tariff_paused")
            and workspace.get("current_tariff_level") in ("low", "high")
            and workspace["current_tariff_level"] != rule["tariff_window"]
        ):
            reason = "battery_rule_outside_tariff"
        elif (
            matches := evaluate_conditions(
                hass,
                workspace,
                rule,
                now,
                local,
                price,
                window,
                issues,
                result.checks.setdefault(rule["id"], []),
            )
        ) is not True:
            reason = (
                "rule_inputs_invalid" if matches is None else "device_rule_no_match"
            )
            if matches is None:
                result.issues[rule["id"]] = issues
                if action not in result.selected and action in (
                    "reserve",
                    "charge_limit",
                    "release",
                    "charge_power",
                    "discharge_power",
                    "pv_priority",
                ):
                    uncertain.add(action)
        elif grid_block:
            reason = result.block
        elif action in result.selected:
            result.override(rule, result.selected[action])
            continue
        elif rule["priority"] <= block_priority:
            reason = "input_permission"
            # Never let a missing permission release a protected battery direction.
            if action not in ("profile", "dispatch"):
                result.block = result.block or reason
        else:
            result.selected[action] = rule
        result.reasons[rule["id"]] = reason
    if uncertain - result.selected.keys():
        result.block = result.block or "rule_inputs_invalid"
    return result
