"""Read-only paired replay of measured load profiles and historical battery decisions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from hashlib import sha256
from json import dumps
from typing import TYPE_CHECKING, Any

from .battery_comparison import BatteryModel
from .const import LOG_RETENTION

if TYPE_CHECKING:
    from .battery_cycle import CycleState
    from .load_controller import LoadController

_FIELDS = (
    "action",
    "priority",
    "lower_soc",
    "upper_soc",
    "before_upper_soc_mode",
    "after_upper_soc_mode",
    "watts",
    "min_pv_w",
    "min_surplus_w",
    "pv_release",
    "combination",
    "charge_phase_only",
    "stability_seconds",
)
_MATCHED = (None, "device_rule_priority", "battery_profile_idle")
_MAX_PARTS = 60


def _key(kind: str, rule: dict) -> str:
    """Do not apply today's name or priority to an edited historical rule."""
    return sha256(dumps([kind, rule], sort_keys=True).encode()).hexdigest()[:24]


class ReplayInputs:
    """Keep the small set of parameters needed to resolve a different winner."""

    def __init__(self, workspace: dict) -> None:
        self.labels: dict[str, str] = {}
        self.loads: dict[str, dict] = {}
        self.battery: dict[str, dict] = {}
        profiles = {
            p["id"]: p["watts"]
            for p in workspace.get("battery_cycle", {}).get("discharge_profiles", [])
        }
        for group in ("battery_rules", "rules"):
            rules = sorted(workspace.get(group, ()), key=lambda r: -r["priority"])
            for position, rule in enumerate(rules, 1):
                if not rule.get("enabled"):
                    continue
                token = _key(group, rule)
                self.labels[token] = rule["name"]
                cfg = {"id": token, "position": position, "priority": rule["priority"]}
                if group == "rules":
                    self.loads[rule["id"]] = {**cfg, "action": "load"}
                    continue
                action = rule["action"]
                cfg.update({k: rule[k] for k in _FIELDS if k in rule})
                if action == "mode":
                    cfg["target"] = rule["target"]
                    if "morning_start" in rule:
                        cfg["morning"] = True
                if action == "profile":
                    cfg["watts"] = profiles.get(rule["target"])
                if rule.get("conditions"):
                    cfg["conditional"] = True
                self.battery[rule["id"]] = cfg

    def capture(self, load: LoadController) -> dict | None:
        cycle = getattr(load, "battery_cycle", None)
        if not self.battery or not cycle or not cycle.active:
            return {}
        plan = getattr(cycle, "plan", None)
        if plan is None or not plan.reasons:
            return None
        candidates = []
        guards = []
        for rid, rule in self.battery.items():
            if rid in plan.night_rules:
                guards.append(rule["id"])
            if rid in plan.reasons and plan.reasons[rid] in _MATCHED:
                candidates.append(rule)
        morning = plan.morning
        return {
            "rules": candidates,
            "guards": guards,
            "phase": plan.phase,
            "blocked": bool(plan.block),
            "uncertain": bool(
                plan.issues
                or cycle.command_status
                in ("battery_unconfirmed", "battery_controls_unavailable")
            ),
            "tariff": load.workspace.get("current_tariff_level"),
            "missing_tariff": plan.mode_source == "missing_tariff",
            "extra": morning.limit_soc - morning.minimum_soc
            if morning
            and morning.limit_soc is not None
            and morning.minimum_soc is not None
            else None,
        }


def record_frame(
    row: dict,
    sample: dict,
    before: float,
    after: float,
    control: dict | None,
    model: BatteryModel,
    actual: float,
) -> None:
    """Coalesce only within one five-minute slot, tariff and decision."""
    if control is None or row.get("_overflow"):
        return
    frames = row.setdefault("_frames", [])
    prev = frames[-1] if frames else None
    start, end = sample["start"], sample["end"]
    basis = [
        model.capacity,
        model.reserve,
        model.charge_w,
        model.discharge_w,
        sample["buy"],
        sample["sell"],
        sample["price"],
    ]
    if (
        prev
        and prev["end"] == start
        and prev["start"] // 300 == start // 300
        and prev["basis"] == basis
        and prev["control"] == control
    ):
        part = prev
    else:
        if len(frames) >= _MAX_PARTS:
            # A rapidly oscillating control must not grow the HA store unbounded.
            row.pop("_frames")
            row["_overflow"] = True
            return
        part = {
            "start": start,
            "before": before,
            "basis": basis,
            "control": control,
            "house": 0.0,
            "solar": 0.0,
            "eta": 0.0,
            "inverter": 0.0,
            "actual": 0.0,
        }
        frames.append(part)
    part.update(end=end, after=after)
    part["actual"] += actual
    for key in ("house", "solar"):
        part[key] += sample[key]
    for key in ("eta", "inverter"):
        part[key] += (sample[key] - part[key]) * (end - start) / (end - part["start"])


def replay_bounds(
    start: date, end: date, now: datetime, zone: tzinfo
) -> tuple[float, float]:
    if (
        end < start
        or (end - start).days > LOG_RETENTION.days
        or end > now.astimezone(zone).date()
    ):
        raise ValueError("period")
    left = max(
        (now - LOG_RETENTION).timestamp(),
        datetime.combine(start, time.min, zone).timestamp(),
    )
    right = min(
        now.timestamp(),
        datetime.combine(end + timedelta(days=1), time.min, zone).timestamp(),
    )
    return left, right


def snapshot(
    rows: dict,
    start: date,
    end: date,
    now: datetime,
    zone: tzinfo,
) -> tuple[list[dict], list[dict]]:
    """Copy mutable numeric accumulators. Control records are immutable after capture."""
    left, right = replay_bounds(start, end, now, zone)
    frames, shifts = [], []
    for at, row in rows.items():
        if not left <= int(at) < right:
            continue
        frames.extend(dict(f) for f in row.get("_frames", ()) if f["end"] <= right)
        shifts.extend(s for s in row.get("_shifts", ()) if s["at"] + 60 <= right)
    return sorted(frames, key=lambda f: f["start"]), shifts


def options(
    frames: list[dict], shifts: list[dict], labels: dict[str, str]
) -> list[dict]:
    found = {}
    for rule in [r for f in frames for r in f["control"].get("rules", ())] + [
        s["rule"] for s in shifts
    ]:
        if rule["action"] in ("pv_priority", "dispatch"):
            continue
        key = rule["id"]
        found[key] = {k: rule[k] for k in ("id", "position", "action", "priority")}
        found[key]["name"] = labels.get(key)
    return list(found.values())


@dataclass
class Trajectory:
    cycle: CycleState
    energy: float
    cost: float = 0
    imports: float = 0
    credits: float = 0

    def step(
        self, frame: dict, disabled: str | None, adjustment: float, warnings: set[str]
    ) -> tuple:
        from .battery_rules import BatteryPlan
        from .energy import SustainedCondition

        cap, floor, charge, discharge, buy, sell, _ = frame["basis"]
        control = frame["control"]
        plan = BatteryPlan()
        plan.night_guard = any(k != disabled for k in control.get("guards", ()))
        profiles = []
        for candidate in control.get("rules", ()):
            if candidate["id"] == disabled:
                continue
            action = candidate["action"]
            if action in ("dispatch", "pv_priority"):
                warnings.add("fixed_loads")
                continue
            if candidate.get("conditional"):
                warnings.add("conditions")
            # Historical matches, including losing candidates, are already in
            # priority order. Re-evaluate conflicts across different functions.
            rule = dict(candidate, conditions=[])
            plan.reasons[rule["id"]] = None
            if action == "profile":
                if rule["watts"] is None:
                    raise ValueError("incomplete")
                rule["target"] = rule["id"]
                profiles.append(rule)
            plan.selected.setdefault(action, rule)
        target = plan.selected.get("charge_limit")
        reserve = plan.selected.get("reserve", {})
        gate = plan.selected.get("release", {"pv_release": "none"})
        cfg = dict(gate)
        if "lower_soc" in reserve:
            cfg["lower_soc"] = reserve["lower_soc"]
        soc = self.energy * 100 / cap
        state = self.cycle
        if target:
            if state.target_id and target["id"] != state.target_id:
                state.phase = None
            state.target_id = target["id"]
            cfg["upper_soc"] = target["upper_soc"]
            state.observe_soc(cfg, soc)
        else:
            state.phase = state.target_id = None
        if state.gate_id != gate.get("id"):
            state.gate_id = gate.get("id")
            state.stable = SustainedCondition()
        direction = plan.direction(
            {"current_tariff_level": control.get("tariff")}, state.phase
        )
        mode_rule = plan.selected.get("mode", {})
        if mode_rule.get("morning"):
            if control.get("extra") is None or "lower_soc" not in cfg:
                warnings.add("morning")
                direction = "charge_only" if direction == "automatic" else "hold"
            else:
                cfg["lower_soc"] = min(100, cfg["lower_soc"] + control["extra"])
        if (
            control.get("blocked")
            or control.get("missing_tariff")
            or (target and reserve and reserve["lower_soc"] >= target["upper_soc"])
        ):
            warnings.add("protected")
            direction = "hold"
        if control.get("uncertain"):
            warnings.add("feedback")
        duration = frame["end"] - frame["start"]
        pv = frame["solar"] * 3600000 / duration
        house = (frame["house"] + adjustment) * 3600000 / duration
        plan.mode, _ = state.step(
            cfg,
            frame["start"],
            soc=soc,
            pv=pv,
            surplus=max(0, pv - house),
            direction=direction,
        )
        plan.select_power({"discharge_profiles": profiles})

        def limit(
            which: str, configured: float | None, permitted: bool
        ) -> float | None:
            if not permitted:
                return 0.0
            if which not in plan.power:
                return configured
            return (
                min(configured, plan.power[which])
                if configured is not None
                else plan.power[which]
            )

        minimum = max(floor, cap * cfg.get("lower_soc", 0) / 100)
        charge = limit("charge", charge, plan.mode in ("automatic", "charge_only"))
        discharge = limit(
            "discharge", discharge, plan.mode in ("automatic", "discharge_only")
        )
        model = BatteryModel(cap, minimum, charge, discharge, None, True)
        self.energy, cost, _, net = model.balance(frame, self.energy, adjustment)
        self.cost += cost
        self.imports += max(net, 0) * buy
        self.credits += max(-net, 0) * sell
        return plan.mode, minimum, charge, discharge


def simulate(
    frames: list[dict], shifts: list[dict], token: str, zone: tzinfo
) -> dict[str, Any]:
    """Evaluate two independent paths without reading HA or touching any live state."""
    from .battery_cycle import CycleState

    if not any(r["id"] == token for r in options(frames, shifts, {})):
        raise ValueError("no_history")
    warnings = set()
    moves = [s for s in shifts if s["rule"]["id"] == token]
    changes: dict[int, float] = {}
    fixed: dict[int, dict] = {}
    by_run: dict[float, float] = {}
    counts: dict[float, int] = {}
    for item in moves:
        at = item["at"]
        by_run[item["start"]] = by_run.get(item["start"], 0) + item["delta"]
        counts[item["start"]] = counts.get(item["start"], 0) + 1
        changes[at] = changes.get(at, 0) + item["delta"]
        if not item["modeled"]:
            fixed[at] = item
    if any(counts[item["start"]] != item["count"] for item in moves) or any(
        abs(v) > 1e-7 for v in by_run.values()
    ):
        raise ValueError("incomplete")
    if moves:
        warnings.add("usual")
    paired = [Trajectory(CycleState(), 0) for _ in range(2)]
    first = last = first_change = None
    previous = None
    stock = actual = seconds = changed = 0.0
    seconds_by_minute: dict[int, float] = {}
    for frame in frames:
        cap, _, _, _, buy, sell, price = frame["basis"]
        begin, end = frame["start"], frame["end"]
        if previous is None or previous["end"] != begin or previous["basis"][0] != cap:
            if previous:
                warnings.add("gaps")
            for path in paired:
                path.energy = cap * frame["before"] / 100
                path.cycle = CycleState(phase=frame["control"].get("phase"))
        previous = frame
        first = begin if first is None else first
        last = end
        actual += frame["actual"]
        seconds += end - begin
        adjustment = 0.0
        if changes:
            for at in range(int(begin // 60) * 60, int(end) + 1, 60):
                if at not in changes or at in fixed:
                    continue
                overlap = max(0, min(end, at + 60) - max(begin, at))
                seconds_by_minute[at] = seconds_by_minute.get(at, 0) + overlap
                adjustment += changes[at] * overlap / 60
            if frame["house"] + adjustment < -1e-7:
                raise ValueError("incomplete")
        # Run time-dependent gates and charge-cycle hysteresis at short
        # intervals even when five minutes have exactly the same input state.
        step = (
            10
            if any(
                rule["action"] in ("release", "charge_limit")
                for rule in frame["control"].get("rules", ())
            )
            else end - begin
        )
        cursor = begin
        while cursor < end:
            until = min(end, cursor + step)
            fraction = (until - cursor) / (end - begin)
            old_gap = paired[0].energy - paired[1].energy
            sample = dict(
                frame,
                start=cursor,
                end=until,
                buy=buy,
                sell=sell,
                price=price,
                actual_delta=0,
                house=frame["house"] * fraction,
                solar=frame["solar"] * fraction,
            )
            baseline = paired[0].step(sample, None, 0, warnings)
            alternative = paired[1].step(sample, token, adjustment * fraction, warnings)
            if baseline != alternative or adjustment:
                changed += until - cursor
                if first_change is None:
                    first_change = {
                        "at": datetime.fromtimestamp(cursor, zone).isoformat(),
                        "with_rule": baseline,
                        "without_rule": alternative,
                    }
            stock += (paired[0].energy - paired[1].energy - old_gap) * price
            cursor = until
    for at, delta in changes.items():
        if at not in fixed:
            if abs(seconds_by_minute.get(at, 0) - 60) > 0.01:
                raise ValueError("incomplete")
            continue
        item = fixed[at]
        for path, net in zip(paired, (item["net"], item["net"] + delta), strict=True):
            path.imports += max(net, 0) * item["buy"]
            path.credits += max(-net, 0) * item["sell"]
            path.cost = path.imports - path.credits
        actual += item["actual"]
        first = min(first, at) if first is not None else at
        last = max(last, at + 60) if last is not None else at + 60
        seconds += 60
        changed += 60
        warnings.add("grid_only")
    if first is None:
        raise ValueError("incomplete")
    original, alternative = paired
    if abs(original.cost - actual) >= 0.005:
        warnings.add("model")
    effect = alternative.cost - original.cost + stock
    parts = {
        "imports": alternative.imports - original.imports,
        "credits": original.credits - alternative.credits,
        "stock": stock,
    }
    return {
        "start": datetime.fromtimestamp(first, zone).isoformat(),
        "end": datetime.fromtimestamp(last, zone).isoformat(),
        "seconds": seconds,
        "changed": changed,
        "first_change": first_change,
        "actual": actual,
        "with_rule": original.cost,
        "without_rule": alternative.cost,
        "saving": effect if abs(effect) > 1e-9 else 0.0,
        "parts": parts,
        "driver": max(parts, key=parts.get)
        if effect > 1e-9
        else min(parts, key=parts.get)
        if effect < -1e-9
        else None,
        "warnings": sorted(warnings),
        "soc": [path.energy * 100 / frames[-1]["basis"][0] for path in paired]
        if frames
        else None,
    }
