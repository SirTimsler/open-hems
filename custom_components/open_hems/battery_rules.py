"""Resolve mode and discharge-profile rules independently for one battery."""

from homeassistant.util import dt as dt_util

from .workspace import AUTOMATIC_BATTERY_PRIORITY, evaluate_conditions


def has_battery_mode_rule(workspace):
    return any(
        rule["enabled"] and rule["action"] == "mode"
        for rule in workspace.get("battery_rules", ())
    )


def plan_battery_rules(
    hass, workspace, now, *, price, window, block_priority, grid_block, diagnostics=None
):
    """Select the highest-priority matching rule per action."""
    local = dt_util.as_local(now)
    time = local.strftime("%H:%M")
    cycle = workspace.get("battery_cycle", {})
    cycle_enabled = cycle.get("enabled")
    cycle_priority = cycle.get("rule_priority", AUTOMATIC_BATTERY_PRIORITY)
    occupied = set()
    for rule in sorted(
        workspace.get("battery_rules", ()), key=lambda rule: -rule["priority"]
    ):
        action = rule["action"]
        start, end = rule.get("start_time"), rule.get("end_time")
        in_time = start is None or (
            start <= time < end if start < end else time >= start or time < end
        )
        issues = [] if diagnostics is not None else None
        if not rule["enabled"]:
            reason = "device_rule_disabled"
        elif not in_time:
            reason = "battery_rule_outside_time"
        elif (
            matches := evaluate_conditions(
                hass, workspace, rule, now, local, price, window, issues
            )
        ) is not True:
            reason = (
                "rule_inputs_invalid" if matches is None else "device_rule_no_match"
            )
            if matches is None and diagnostics is not None and issues:
                diagnostics[rule["id"]] = issues
        elif grid_block:
            reason = grid_block
        elif rule["priority"] <= block_priority or (
            action == "mode"
            and cycle_enabled
            and cycle.get("priority", 0) <= block_priority
        ):
            reason = "input_permission"
        elif action in occupied:
            reason = "device_rule_priority"
        elif action == "mode" and cycle_enabled and rule["priority"] <= cycle_priority:
            reason = "battery_cycle_priority"
        else:
            occupied.add(action)
            reason = None
        yield rule, reason
