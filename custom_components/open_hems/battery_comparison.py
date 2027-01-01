"""Read-only self-consumption reference for the energy cost ledger."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isclose, isfinite
from typing import TYPE_CHECKING

import voluptuous as vol

if TYPE_CHECKING:
    from .energy_costs import EnergyCosts


def validate_checkpoint(value: dict) -> dict:
    """Only resume a bounded simulation, never restore an actuator setting."""
    limits = {
        "capacity": (0.1, 10000),
        "energy": (0, 10000),
        "price": (-10, 100),
        "end": (0, 253402214399),
    }
    if (
        not isinstance(value, dict)
        or set(value) != set(limits)
        or any(
            type(value[key]) not in (int, float) or not lo <= value[key] <= hi
            for key, (lo, hi) in limits.items()
        )
        or value["energy"] > value["capacity"]
    ):
        raise vol.Invalid("Ungültiger Stand der Vergleichsbatterie")
    return value


@dataclass(frozen=True)
class BatteryModel:
    capacity: float
    reserve: float
    charge_w: float | None
    discharge_w: float | None
    price: float | None
    pv_ac: bool

    @classmethod
    def from_workspace(cls, workspace: dict) -> BatteryModel | None:
        costs = workspace.get("energy_costs", {})
        runtime = workspace.get("island", {})
        cycle = workspace.get("battery_cycle", {})
        capacity = runtime.get("capacity_kwh") or cycle.get("capacity_kwh")
        if not capacity:
            return None
        floor = costs.get("comparison_min_soc", runtime.get("reserve_soc", 10))
        return cls(
            capacity,
            capacity * floor / 100,
            costs.get(
                "comparison_charge_w",
                cycle.get("charge_w") or runtime.get("charge_w") or None,
            ),
            costs.get("comparison_discharge_w"),
            costs.get("comparison_value"),
            runtime.get("live_pv_side") == "ac",
        )

    def balance(
        self, row: dict, opening: float, adjustment: float
    ) -> tuple[float, float, float, float]:
        """DC storage, AC house and signed net cost. PV serves the house first."""
        hours = (row["end"] - row["start"]) / 3600
        eta, inverter = row["eta"], row["inverter"]
        # Load shifts are measured on the AC side. A confirmed load profile
        # can never remove more than the whole measured household demand.
        net = max(0.0, row["house"] + adjustment) - row["solar"]
        energy = opening
        if net > 0:
            output = min(net / inverter, max(0.0, opening - self.reserve) * eta)
            if self.discharge_w is not None:
                output = min(output, self.discharge_w * hours / 1000)
            energy -= output / eta
            net -= output * inverter
        elif net < 0:
            charge = min(-net / inverter, (self.capacity - opening) / eta)
            if self.charge_w is not None:
                charge = min(charge, self.charge_w * hours / 1000)
            energy += charge * eta
            net += charge * inverter
        energy = min(self.capacity, max(0.0, energy))
        cost = net * (row["buy"] if net >= 0 else row["sell"])
        # Book just the change in the real-minus-virtual energy gap. A fixed
        # value avoids generating profits when tariffs change at equal SOC.
        stock = (row["actual_delta"] - (energy - opening)) * row["price"]
        return energy, cost, stock, net


class PlantComparison:
    """Reprice affected minutes in chronological order after a delayed load start."""

    def __init__(self, ledger: EnergyCosts) -> None:
        self.ledger = ledger
        self.model = BatteryModel.from_workspace(ledger.load.workspace)
        self.status = "waiting"

    @property
    def enabled(self) -> bool:
        mode = self.ledger.config.get("comparison_mode", "auto")
        cycle = getattr(self.ledger.load, "battery_cycle", None)
        return mode == "on" or (mode == "auto" and bool(cycle and cycle.active))

    def check_basis(self) -> None:
        """Do not apply newly configured limits retroactively to an old buffer."""
        data = self.ledger.data
        if data.get("simulation") and (
            self.model is None
            or data.get("simulation_model") != asdict(self.model)
            or not self.ledger.loads
        ):
            self.ledger.store.changes.reset_minutes = True
            data.pop("simulation", None)
            data.pop("simulation_model", None)
            data["pending"] = []
            data["flows"] = {}
            self.ledger.dirty = True

    def interrupt(self, reason: str) -> None:
        self.status = reason
        if self.ledger.data.pop("comparison", None) is not None:
            self.ledger.dirty = True

    def _book(self, row: dict, opening: float, adjustment: float) -> float:
        assert self.model
        energy, cost, stock, net = self.model.balance(row, opening, adjustment)
        self.ledger.diagnostics.simulated(
            row, opening, energy, self.model.capacity, net, stock
        )
        day = self.ledger._day(row["start"])
        for key, value in (("virtual_cost", cost), ("stock", stock)):
            self.ledger._increase(day, key, value - row.get(key, 0))
            row[key] = value
        row["opening"] = opening
        return energy

    def record(
        self,
        start: float,
        end: float,
        house: float,
        solar: float | None,
        before: float | None,
        after: float | None,
        imported: float,
        exported: float,
        context: dict,
        buy: float,
        sell: float,
        eta: float,
        inverter: float,
    ) -> None:
        model = self.model
        if model is None:
            self.interrupt("capacity")
            return
        if (
            before is None
            or after is None
            or solar is None
            or not (0 <= before <= 100 and 0 <= after <= 100)
            or not (0 < eta <= 1 and 0 < inverter <= 1)
            or not all(isfinite(x) and 0 <= x <= 1e10 for x in (house, solar))
        ):
            self.interrupt("missing")
            return
        ledger = self.ledger
        state = ledger.data.get("comparison")
        resume = (
            state
            and state["capacity"] == model.capacity
            and 0 <= start - state["end"] <= 120
        )
        opening = state["energy"] if resume else model.capacity * before / 100
        price = model.price
        if price is None:
            price = state["price"] if resume else buy * eta * inverter
        day = ledger._day(start)
        if not day.get("model_seconds"):
            ledger._record_start(start, "comparison")
        ledger._increase(day, "model_seconds", end - start)
        ledger._increase(day, "model_net", imported * buy - exported * sell)
        row = {
            "start": start,
            "end": end,
            "buy": buy,
            "sell": sell,
            "price": price,
            "eta": eta,
            "inverter": inverter,
            "house": house,
            "solar": solar if model.pv_ac else solar * inverter,
            "diagnosed": True,
            "actual_delta": model.capacity * (after - before) / 100,
        }
        ledger.diagnostics.measured(row, before, after, imported, exported, context)
        # Only installations with load comparisons need a short replay buffer.
        if ledger.loads:
            if "simulation_model" not in ledger.data:
                ledger.data["simulation_model"] = asdict(model)
            slots = ledger.data.setdefault("simulation", {})
            minute = str(int(start // 60))
            ledger.store.changes.minutes.add(minute)
            bucket = slots.setdefault(minute, [])
            prev = bucket[-1] if bucket else None
            if (
                resume
                and prev
                and prev.get("diagnosed")
                and prev["end"] == start
                and prev["buy"] == buy
                and prev["sell"] == sell
            ):
                # As with measured load profiles use minute resolution, retaining
                # tariff boundaries and the time-weighted conversion factors.
                for key in ("eta", "inverter"):
                    prev[key] += (
                        (row[key] - prev[key]) * (end - start) / (end - prev["start"])
                    )
                for key in ("house", "solar", "actual_delta"):
                    prev[key] += row[key]
                prev["end"] = end
                row = prev
                opening = row["opening"]
            else:
                row["continuation"] = bool(resume and state["end"] == start)
                bucket.append(row)
        energy = self._book(row, opening, 0)
        ledger.data["comparison"] = {
            "energy": energy,
            "capacity": model.capacity,
            "price": price,
            "end": end,
        }
        self.status = "active"

    def replay(self, changes: dict[int, float]) -> bool:
        """Check both windows before mutating the comparison or the load ledger."""
        data = self.ledger.data
        slots = data.get("simulation", {})
        flows = data["flows"]
        if not slots or not self.model:
            return False
        for minute, delta in changes.items():
            if not delta:
                continue
            bucket = slots.get(str(minute), [])
            if not isclose(
                sum(r["end"] - r["start"] for r in bucket), 60, abs_tol=0.01
            ):
                return False
            adjustment = flows[str(minute)][4] + delta
            if sum(r["house"] for r in bucket) + adjustment < -1e-7:
                return False
        energy = None
        last = None
        earliest = min(changes)
        for minute in sorted(int(s) for s in slots if int(s) >= earliest):
            self.ledger.store.changes.minutes.add(str(minute))
            bucket = slots[str(minute)]
            adjustment = flows[str(minute)][4] + changes.get(minute, 0)
            for row in bucket:
                if last != row["start"] or not row["continuation"]:
                    energy = row["opening"]
                assert energy is not None
                energy = self._book(
                    row, energy, adjustment * (row["end"] - row["start"]) / 60
                )
                last = row["end"]
        state = data.get("comparison")
        if state and last == state["end"]:
            state["energy"] = energy
        return True
