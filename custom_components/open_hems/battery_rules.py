"""Resolve mode and discharge-profile rules independently for one battery."""

from homeassistant.util import dt as dt_util

from .workspace import matches_conditions

AUTOMATIC_BATTERY_PRIORITY = 10001


def has_battery_mode_rule(workspace):
    return any(
        rule["enabled"] and rule["action"] == "mode"
        for rule in workspace.get("battery_rules", ())
    )


def plan_battery_rules(
    hass, workspace, now, *, price, window, block_priority, grid_block
):
    """Select the highest-priority matching rule per action."""
    local = dt_util.as_local(now)
    time = local.strftime("%H:%M")
    occupied = set()
    if workspace.get("battery_cycle", {}).get("enabled"):
        occupied.add("mode")
    for rule in sorted(
        workspace.get("battery_rules", ()), key=lambda rule: -rule["priority"]
    ):
        action = rule["action"]
        start, end = rule.get("start_time"), rule.get("end_time")
        in_time = start is None or (
            start <= time < end if start < end else time >= start or time < end
        )
        if not rule["enabled"]:
            reason = "device_rule_disabled"
        elif not in_time or not matches_conditions(
            hass, workspace, rule, now, local, price, window
        ):
            reason = "device_rule_no_match"
        elif grid_block:
            reason = grid_block
        elif rule["priority"] <= block_priority:
            reason = "input_permission"
        elif action in occupied:
            reason = (
                "battery_cycle_priority"
                if action == "mode"
                and workspace.get("battery_cycle", {}).get("enabled")
                else "device_rule_priority"
            )
        else:
            occupied.add(action)
            reason = None
        yield rule, reason
