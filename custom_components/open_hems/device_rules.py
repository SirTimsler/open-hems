"""Run ordered Home Assistant device actions when a HEMS rule matches."""

from __future__ import annotations

from asyncio import Task, gather
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import entity_registry
from homeassistant.util import dt as dt_util

from .workspace import matches_conditions

if TYPE_CHECKING:
    from .load_controller import LoadController

_COMMAND_TIMEOUT = 90


def device_targets(hass, entities) -> set[tuple[str, str]]:
    """Collect explicit entities and their physical device identities."""
    targets = set()
    registry = entity_registry.async_get(hass)
    for entity in entities:
        targets.add(("entity", entity))
        registered = registry.async_get(entity)
        if registered is not None and registered.device_id:
            targets.add(("device", registered.device_id))
    return targets


def plan_device_rules(
    hass,
    config,
    now,
    *,
    price,
    window,
    block_priority,
    grid_block,
    reserved=(),
):
    """Choose the highest-priority rule for each controlled device or entity."""
    rules = sorted(config.get("device_rules", ()), key=lambda rule: -rule["priority"])
    local = dt_util.as_local(now)
    occupied = set()
    for rule in rules:
        targets = device_targets(
            hass, (step["entity"] for step in (*rule["start"], *rule["stop"]))
        )
        if not rule["enabled"]:
            reason = "device_rule_disabled"
        elif not matches_conditions(hass, config, rule, now, local, price, window):
            reason = "device_rule_no_match"
        elif grid_block:
            reason = grid_block
        elif rule["priority"] <= block_priority:
            reason = "input_permission"
        elif targets.intersection(reserved):
            reason = "battery_cycle_priority"
        elif occupied.intersection(targets):
            reason = "device_rule_priority"
        else:
            reason = None
            occupied.update(targets)
        yield rule, targets, reason


def requested_target(step: dict) -> str | float:
    """Return the target value rendered alongside the reported entity state."""
    service = step["service"]
    if service == "set_value":
        return float(step["value"])
    if service == "select_option":
        return step["value"]
    return service.removeprefix("turn_")


@dataclass
class DeviceRun:
    rule: dict
    targets: set[tuple[str, str]]
    task: Task | None = None
    attempted: bool = False
    stop_requested: bool = False
    stopping: bool = False
    interrupted: bool = False


class DeviceRules:
    """Keep device I/O separate from the time-sensitive load management loop."""

    def __init__(self, controller: LoadController, entry: ConfigEntry) -> None:
        self.controller = controller
        self.entry = entry
        self._runs: dict[str, DeviceRun] = {}
        self._triggered: set[str] = set()

    @property
    def active_runs(self) -> tuple[DeviceRun, ...]:
        """Expose runs that are starting or controlling a device."""
        return tuple(
            run
            for run in self._runs.values()
            if not run.stop_requested and not run.stopping
        )

    def update(self, now: datetime, **conditions) -> None:
        """Schedule starts and ends without blocking the coordinator."""
        plan = list(
            plan_device_rules(
                self.controller.hass, self.controller.workspace, now, **conditions
            )
        )
        matches = {
            rule["id"]
            for rule, _, reason in plan
            if reason not in {"device_rule_disabled", "device_rule_no_match"}
        }
        self._triggered.intersection_update(matches)
        selected = {
            rule["id"]: (rule, targets)
            for rule, targets, reason in plan
            if reason is None
        }
        for key, run in list(self._runs.items()):
            if key not in selected:
                run.stop_requested = True
            if run.task and not run.task.done():
                continue
            if run.stopping:
                del self._runs[key]
            elif run.stop_requested:
                self._stop(run)
        occupied = set().union(*(run.targets for run in self._runs.values()))
        for key, (rule, targets) in selected.items():
            if key in self._triggered or key in self._runs or occupied & targets:
                continue
            self._triggered.add(key)
            occupied.update(targets)
            run = self._runs[key] = DeviceRun(rule, targets)
            self._schedule(run, self._start(run))

    def _schedule(self, run: DeviceRun, task) -> None:
        run.task = self.entry.async_create_background_task(
            self.controller.hass, task, f"Open HEMS device rule {run.rule['id']}"
        )

    def _stop(self, run: DeviceRun) -> None:
        run.stopping = True
        if run.attempted and run.rule["stop"]:
            self._schedule(run, self._end(run))

    def pause(self) -> None:
        """Drop queued steps, including cleanup, while the supply is uncertain."""
        for run in self._runs.values():
            run.stop_requested = True
            run.stopping = True
            run.interrupted = True
        self._triggered.clear()

    async def close(self) -> None:
        """Finish any in-flight step and execute the configured end sequences."""
        runs = tuple(self._runs.values())
        for run in runs:
            run.stop_requested = True
        await gather(*(run.task for run in runs if run.task), return_exceptions=True)
        for run in runs:
            if not run.stopping:
                self._stop(run)
        await gather(*(run.task for run in runs if run.task), return_exceptions=True)
        self._runs.clear()

    async def _start(self, run: DeviceRun) -> None:
        # Validate the complete sequence first to avoid partial writes caused by
        # a missing entity, invalid target, or unsupported mode later in the list.
        for step in run.rule["start"]:
            if not self._valid(step):
                run.stop_requested = True
                return
        completed = False
        try:
            for step in run.rule["start"]:
                if run.stop_requested or not self._valid(step):
                    return
                run.attempted = True
                if not await self._call(step):
                    return
            completed = True
        finally:
            if not completed:
                run.stop_requested = True

    async def _end(self, run: DeviceRun) -> None:
        # A failed cleanup action should not suppress the remaining cleanup.
        for step in run.rule["stop"]:
            if run.interrupted or self.controller.supply.paused:
                return
            if self._valid(step):
                await self._call(step)

    def _valid(self, step: dict) -> bool:
        entity = step["entity"]
        service = step["service"]
        hass = self.controller.hass
        state = hass.states.get(entity)
        domain = entity.split(".", 1)[0]
        valid = (
            state is not None
            and state.state != STATE_UNAVAILABLE
            and (
                service == "press" or state.state != STATE_UNKNOWN or domain == "number"
            )
            and hass.services.has_service(domain, service)
        )
        if valid and service == "set_value":
            try:
                low, high = (float(state.attributes[key]) for key in ("min", "max"))
                valid = (
                    isfinite(low) and isfinite(high) and low <= step["value"] <= high
                )
            except (KeyError, TypeError, ValueError):
                valid = False
        elif valid and service == "select_option":
            options = state.attributes.get("options")
            valid = isinstance(options, (list, tuple)) and step["value"] in options
        if not valid:
            self.controller.record_command(
                entity, requested_target(step), result="failed"
            )
        return valid

    async def _call(self, step: dict) -> bool:
        entity, service = step["entity"], step["service"]
        data = {}
        if service == "set_value":
            data["value"] = step["value"]
        elif service == "select_option":
            data["option"] = step["value"]
        return await self.controller._command(
            entity, service, wait_seconds=_COMMAND_TIMEOUT, **data
        )
