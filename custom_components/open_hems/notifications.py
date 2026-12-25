"""Per-entry rule notifications and single-use island load decisions."""

from __future__ import annotations

import logging
from asyncio import Task, gather, timeout
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from secrets import token_hex
from typing import TYPE_CHECKING

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .readings import input_state
from .workspace import evaluate_conditions

if TYPE_CHECKING:
    from .load_controller import LoadController

_LOGGER = logging.getLogger(__name__)


@dataclass
class Request:
    name: str
    entity: str
    changed: datetime
    expires: datetime
    nonce: str = field(default_factory=lambda: token_hex(16))
    state: str = "pending"
    mobile_nonce: str = field(default_factory=lambda: token_hex(16))


class Notifications:
    """Never execute a load command inside a notification callback."""

    def __init__(self, controller: LoadController, entry: ConfigEntry) -> None:
        self.controller = controller
        self.hass = controller.hass
        self.entry = entry
        self.cfg = controller.workspace.get("notifications", {})
        self.requests: dict[str, Request] = {}
        self.history: deque[dict] = deque(maxlen=30)
        self._sent: dict[str, datetime] = {}
        self._unsubscribe = None
        self._jobs: set[Task] = set()

    def start(self) -> None:
        if self.controller.supply.active and self.cfg.get("recipients"):
            self._unsubscribe = self.hass.bus.async_listen(
                "mobile_app_notification_action", self._action
            )

    def _log(self, name: str, state: str, now: datetime) -> None:
        self.history.appendleft({"name": name, "state": state, "at": now.isoformat()})

    def _id(self, key: str) -> str:
        return f"open_hems_{self.entry.entry_id}_{key}"

    async def _send(self, target: str, payload: dict) -> None:
        try:
            async with timeout(8):
                await self.hass.services.async_call(
                    "notify", target.split(".", 1)[1], payload, blocking=True
                )
        except (HomeAssistantError, TimeoutError, ValueError, OSError) as exc:
            self._log(target, "failed", dt_util.utcnow())
            _LOGGER.warning(
                "Notification delivery failed for %s (%s)", target, type(exc).__name__
            )

    def _notify(
        self, key: str, title: str, message: str, request: Request | None = None
    ) -> None:
        persistent_notification.async_create(
            self.hass, message, title=title, notification_id=self._id(key)
        )
        for target in self.cfg.get("recipients", []):
            payload = {"title": title, "message": message}
            if request:
                payload["data"] = {
                    "tag": self._id(key),
                    "actions": [
                        {
                            "action": f"OPEN_HEMS_{request.mobile_nonce}_{choice}",
                            "title": label,
                        }
                        for choice, label in (("yes", "Freigeben"), ("no", "Ablehnen"))
                    ],
                }
            job = self.entry.async_create_background_task(
                self.hass, self._send(target, payload), "Open HEMS notification"
            )
            self._jobs.add(job)
            job.add_done_callback(self._jobs.discard)

    def _demand(self, entity: str) -> State | None:
        state = self.hass.states.get(entity)
        polarities = self.controller.workspace["input_polarities"]
        return (
            state
            if state and input_state(state.state, polarities.get(entity, True)) == "on"
            else None
        )

    def _same(self, request: Request) -> bool:
        state = self._demand(request.entity)
        return state is not None and state.last_changed == request.changed

    def _finish(self, key: str, request: Request, status: str, now: datetime) -> None:
        request.state = status
        self._log(request.name, status, now)
        persistent_notification.async_dismiss(self.hass, self._id("load_" + key))

    def reset(self, now: datetime) -> None:
        for key, request in self.requests.items():
            if request.state in {"pending", "approved"}:
                self._finish(key, request, "ended", now)
        self.requests.clear()

    def check(self, key: str, name: str, entity: str | None, now: datetime) -> bool:
        """A held request can prompt only once, including after decline or timeout."""
        if not entity:
            return False
        state = self._demand(entity)
        old = self.requests.get(key)
        if old and not self._same(old):
            self._finish(key, old, "ended", now)
            del self.requests[key]
            old = None
        if state is None:
            return False
        if not old:
            request = Request(
                name,
                entity,
                state.last_changed,
                now + timedelta(seconds=self.cfg.get("timeout", 300)),
            )
            self.requests[key] = request
            self._log(name, "pending", now)
            self._notify(
                "load_" + key,
                "Open HEMS · Inselbetrieb",
                f"{name} fordert Strom an. In Open HEMS bis {dt_util.as_local(request.expires):%H:%M:%S} entscheiden. Ohne Freigabe bleibt die Last aus.",
                request,
            )
            return False
        if old.state == "pending" and now >= old.expires:
            self._finish(key, old, "expired", now)
        return old.state == "approved"

    def allowed(self, key: str) -> bool:
        request = self.requests.get(key)
        return bool(request and request.state == "approved" and self._same(request))

    @callback
    def _action(self, event: Event) -> None:
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith("OPEN_HEMS_"):
            return
        for request in self.requests.values():
            prefix = f"OPEN_HEMS_{request.mobile_nonce}_"
            if action in (prefix + "yes", prefix + "no"):
                self.respond(request.nonce, action == prefix + "yes", dt_util.utcnow())
                return

    def respond(self, nonce: str, accept: bool, now: datetime) -> bool:
        for key, request in self.requests.items():
            if request.nonce != nonce or request.state != "pending":
                continue
            if (
                now >= request.expires
                or not self.controller.supply.permits(now, backup=True)
                or not self._same(request)
            ):
                self._finish(key, request, "expired", now)
                return False
            self._finish(key, request, "approved" if accept else "declined", now)
            return True
        return False

    def snapshot(self) -> dict:
        return {
            "history": list(self.history),
            "requests": [
                {
                    "name": r.name,
                    "state": r.state,
                    "id": r.nonce,
                    "expires": r.expires.isoformat(),
                }
                for r in self.requests.values()
            ],
        }

    def rules(self, now: datetime) -> None:
        control = self.controller
        cfg = control.workspace
        if not self.cfg.get("rules"):
            return
        cfg = control.morning_context(cfg, now)
        local = dt_util.as_local(now)
        rules = {
            f"{kind}:{r['id']}": r
            for kind in ("rules", "device_rules", "battery_rules")
            for r in cfg.get(kind, ())
        }
        active = {f"permissions:{r['id']}" for r in control.active_permissions}
        active.add("supply:" + control.supply.state)
        for notice in self.cfg["rules"]:
            trigger = notice["trigger"]
            match = trigger in active
            if (rule := rules.get(trigger)) and rule["enabled"]:
                start, end = rule.get("start_time"), rule.get("end_time")
                clock = local.strftime("%H:%M")
                in_time = not start or (
                    start <= clock < end
                    if start < end
                    else clock >= start or clock < end
                )
                match = (
                    in_time
                    and evaluate_conditions(
                        self.hass,
                        cfg,
                        rule,
                        now,
                        local,
                        control.current_price,
                        control.current_window,
                    )
                    is True
                )
            key = notice["id"]
            if not notice["enabled"] or not match:
                self._sent.pop(key, None)
                continue
            repeat = notice.get("repeat_minutes", 0)
            if key in self._sent and (
                not repeat or now - self._sent[key] < timedelta(minutes=repeat)
            ):
                continue
            self._sent[key] = now
            title = (
                ("Warnung" if notice.get("level") == "warning" else "Open HEMS")
                + " · "
                + notice["name"]
            )
            self._notify(
                "rule_" + key,
                title,
                notice.get("message") or "Die ausgewählte Bedingung ist erfüllt.",
            )
            self._log(notice["name"], notice.get("level", "info"), now)

    async def close(self) -> None:
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None
        self.reset(dt_util.utcnow())
        for task in self._jobs:
            task.cancel()
        await gather(*self._jobs, return_exceptions=True)
