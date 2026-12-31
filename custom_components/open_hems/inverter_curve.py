"""Bounded, read-only diagnostics for measured DC-to-AC efficiency."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import asdict, dataclass
from datetime import datetime
from math import isfinite

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .runtime_efficiency import InverterSample

LOWER_W = (0, 500, 1000, 2000, 4000, 6000, 8000)


def curve_store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.inverter_curve", atomic_writes=True)


@dataclass
class Bucket:
    ac: float = 0
    dc: float = 0
    count: int = 0

    def summary(self) -> dict:
        return {
            "percent": round(self.ac / self.dc * 100, 2) if self.dc else None,
            "count": self.count,
        }


class InverterCurve:
    """Count each synchronised pair once, even across configuration reloads."""

    def __init__(self, hass: HomeAssistant, entry_id: str, flow: dict) -> None:
        self.store = curve_store(hass, entry_id)
        self.sources = [
            flow.get("inverter_ac"),
            flow.get("inverter_dc"),
            flow.get("invert_inverter_ac", False),
        ]
        self.buckets = {
            mode: [Bucket() for _ in LOWER_W] for mode in ("grid", "island")
        }
        self.last = [0.0, 0.0]
        self._next_save = 0.0
        self._dirty = False

    def _snapshot(self) -> dict:
        return {
            "sources": self.sources,
            "last": self.last.copy(),
            "lower_w": list(LOWER_W),
            "buckets": {
                mode: [asdict(b) for b in rows] for mode, rows in self.buckets.items()
            },
        }

    async def async_setup(self) -> None:
        saved = await self.store.async_load()
        if not saved:
            return
        if saved.get("sources") != self.sources or saved.get("lower_w") != list(
            LOWER_W
        ):
            await self.store.async_remove()
            return
        self.last = saved["last"]
        for mode in self.buckets:
            self.buckets[mode] = [Bucket(**row) for row in saved["buckets"][mode]]

    async def async_close(self) -> None:
        if self._dirty:
            await self.store.async_save(self._snapshot())

    def update(self, now: datetime, mode: str, pair: InverterSample | None) -> None:
        if pair is None:
            return
        if pair.ac_time <= self.last[0] or pair.dc_time <= self.last[1]:
            return
        self.last = [pair.ac_time, pair.dc_time]
        if mode == "disabled":
            mode = "grid"
        # Never reuse readings from an uncertain transition after confirmation.
        if mode not in self.buckets:
            return
        bucket = self.buckets[mode][bisect_right(LOWER_W, pair.ac) - 1]
        if not isfinite(bucket.dc + pair.dc):
            return
        bucket.ac += pair.ac
        bucket.dc += pair.dc
        bucket.count += 1
        self._dirty = True
        if now.timestamp() >= self._next_save:
            self._next_save = now.timestamp() + 300
            self.store.async_delay_save(self._snapshot, 1)

    def mark_dirty(self) -> None:
        """Checkpoint an explicit history restore even without live power."""
        self._dirty = True
        self.store.async_delay_save(self._snapshot, 1)

    def summary(self) -> dict:
        return {
            "configured": all(self.sources[:2]),
            "lower_w": list(LOWER_W),
            **{
                mode: [b.summary() for b in rows] for mode, rows in self.buckets.items()
            },
        }
