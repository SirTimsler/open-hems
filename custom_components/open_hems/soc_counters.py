"""Count measured SOC travel independently in each direction."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from math import isfinite


@dataclass
class Batch:
    """One target distance, with kWh per accumulated percentage point."""

    start: float
    end: float
    points: float = 0
    steps: list[float] = field(default_factory=list)

    def add(self, points: float, energy: float, end: float) -> None:
        remaining = points
        while remaining > 0:
            if self.points == len(self.steps):
                self.steps.append(0.0)
            take = min(remaining, len(self.steps) - self.points)
            self.steps[-1] += energy * (take / points)
            self.points = round(self.points + take, 9)
            remaining = round(remaining - take, 9)
        self.end = end


class SocCounters:
    """Pair equal amounts of charge and discharge, oldest measured points first."""

    def __init__(self, target: float, charge_index: int | None) -> None:
        self.target = round(target, 9)
        # Signed power has a known polarity. Two separate energy meters keep
        # their own formula order, regardless of which meter appears first.
        self.charge_index = charge_index
        self.charge: deque[Batch] = deque()
        self.discharge: deque[Batch] = deque()
        self.pending = [0.0, 0.0]
        self.since: list[float | None] = [None, None]
        self.interruption: str | None = None
        self.dirty = False

    def snapshot(self) -> dict:
        return {
            "charge_index": self.charge_index,
            "charge": [asdict(batch) for batch in self.charge],
            "discharge": [asdict(batch) for batch in self.discharge],
            "pending": self.pending.copy(),
            "since": self.since.copy(),
            "interruption": self.interruption,
        }

    def restore(self, data: dict) -> None:
        self.charge = deque(Batch(**item) for item in data["charge"])
        self.discharge = deque(Batch(**item) for item in data["discharge"])
        self.pending = data["pending"].copy()
        self.since = data["since"].copy()
        self.charge_index = data["charge_index"]
        self.interruption = data["interruption"]

    def interrupt(self, reason: str) -> None:
        """Never bridge an unmeasured interval or discard measured steps."""
        self.pending = [0.0, 0.0]
        self.since = [None, None]
        self.interruption = reason

    def progress(self) -> dict[str, float]:
        return {
            "target": self.target,
            "charge": self.charge[0].points if self.charge else 0,
            "discharge": self.discharge[0].points if self.discharge else 0,
        }

    def status(self) -> dict:
        result = {**self.progress(), "interruption": self.interruption}
        for key, queue in (("charge", self.charge), ("discharge", self.discharge)):
            result[key + "_steps"] = queue[0].steps.copy() if queue else []
            result[key + "_extra"] = round(
                sum(b.points for b in queue) - result[key], 9
            )
        return result

    def add(
        self, change: float, energy: list[float], start: float, end: float
    ) -> list[tuple[Batch, Batch]] | None:
        """Hold energy during an SOC plateau until the next measured change."""
        if end <= start:
            return None
        for i, amount in enumerate(energy):
            if amount > 0 and self.since[i] is None:
                self.since[i] = start
            self.pending[i] += amount
            if not isfinite(self.pending[i]):
                self.interrupt("overflow")
                return None
        distance = round(abs(change), 9)
        if not distance:
            return None

        if self.charge_index is None:
            # Assign two independent kWh meters on the first unambiguous
            # movement. Never combine energy from both into one SOC point.
            moving = [i for i, amount in enumerate(self.pending) if amount > 0]
            if len(moving) != 1:
                self.interrupt("ambiguous" if moving else "no_energy")
                return None
            self.charge_index = moving[0] if change > 0 else 1 - moving[0]
        index = self.charge_index if change > 0 else 1 - self.charge_index
        total = self.pending[index]
        since = self.since[index]
        if not total or since is None:
            self.interruption = "no_energy"
            return None
        # A reversal at constant SOC must not erase the other channel.
        self.since[index] = None
        self.pending[index] = 0.0
        start = since
        queue = self.charge if change > 0 else self.discharge
        # In a continuous trace the two totals differ by at most 100 points.
        # Bound the backlog even with repeated gaps in only one direction.
        available = round(100 + self.target - sum(b.points for b in queue), 9)
        offset = 0.0
        while offset < distance and offset < available:
            if not queue or queue[-1].points == self.target:
                queue.append(Batch(start + (end - start) * offset / distance, end))
            batch = queue[-1]
            size = round(
                min(distance - offset, available - offset, self.target - batch.points),
                9,
            )
            if not isfinite(sum(batch.steps) + total):
                self.interrupt("overflow")
                break
            offset = round(offset + size, 9)
            batch.add(
                size,
                total * (size / distance),
                start + (end - start) * (offset / distance),
            )
            self.dirty = True
        if offset < distance and offset >= available:
            self.interrupt("backlog")
        completed = []
        while (
            self.charge
            and self.discharge
            and self.charge[0].points == self.discharge[0].points == self.target
        ):
            completed.append((self.charge.popleft(), self.discharge.popleft()))
            self.interruption = None
        return completed
