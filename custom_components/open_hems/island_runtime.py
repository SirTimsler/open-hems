"""Measured AC demand during a single confirmed backup session."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta
from math import ceil, isfinite

from .island import Supply
from .readings import POWER_TO_WATTS, number, oldest_report, reading

_WINDOW = timedelta(hours=1)
_REQUIRED = 300


class IslandDemand:
    """Time-weighted, unfiltered demand. Never persist or seed from grid history."""

    def __init__(self) -> None:
        self.started: datetime | None = None
        self._previous: tuple[datetime, float] | None = None
        self._segments: deque[tuple[datetime, datetime, float]] = deque()
        self.entity: str | None = None
        self.estimated = False
        self.current: float | None = None
        self.average: float | None = None
        self.remaining = _REQUIRED
        self.rolling = False

    def update(self, now: datetime, supply: Supply, flow: dict) -> None:
        """Use inverter AC only for this estimate, never for load permissions."""
        house = supply.cfg.get("house_power")
        inverter = flow.get("inverter_ac")
        sources = (
            (house, supply.cfg.get("invert"), supply.cfg.get("ac_estimate", False)),
            (
                inverter if inverter != house else None,
                flow.get("invert_inverter_ac"),
                True,
            ),
        )
        for entity, invert, estimated in sources:
            state = reading(supply.hass, entity, now, supply.max_age)
            watts = number(state, POWER_TO_WATTS)
            if state is None or watts is None:
                continue
            stamp = oldest_report(state, now)
            watts = -watts if invert else watts
            if stamp is not None and isfinite(watts) and watts >= 0:
                if self.entity != entity:
                    self._previous = None
                self.entity, self.estimated = entity, estimated
                self.sample(now, (stamp, watts), supply.max_age)
                return
        self.entity, self.estimated = None, False
        self.sample(now, None, supply.max_age)

    def sample(
        self, now: datetime, point: tuple[datetime, float] | None, max_gap: timedelta
    ) -> None:
        """Hold each reading until the next distinct report, excluding gaps."""
        if self.started is None:
            self.started = now
        if point and point[0] < self.started:
            # A still-fresh report may belong to the previous supply mode.
            point = None
        cutoff = now - _WINDOW
        self.rolling = cutoff >= self.started
        previous = self._previous
        self._previous = point
        self.current = point[1] if point else None
        # Different sensors (or a delayed formula) may report out of order.
        # Never cover the same seconds twice, even across a source change.
        covered = self._segments[-1][1] if self._segments else self.started
        if point and previous:
            start, watts = previous
            end = point[0]
            if timedelta() < end - start <= max_gap and end > covered:
                self._segments.append((max(start, covered), end, watts))
        while self._segments and self._segments[0][1] <= cutoff:
            self._segments.popleft()
        duration = timedelta()
        area = 0.0
        for start, end, watts in self._segments:
            interval = end - max(cutoff, start)
            duration += interval
            area += watts * interval.total_seconds()
        seconds = duration.total_seconds()
        self.remaining = max(0, ceil(_REQUIRED - seconds))
        self.average = area / seconds if point and not self.remaining else None
