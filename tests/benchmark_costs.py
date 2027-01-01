"""Linux benchmark. See docs/KOSTENSPEICHER.md. Run separately from unit tests."""

from __future__ import annotations

import argparse
import asyncio
import gc
import hashlib
import json
import math
import statistics
import tempfile
import time
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from custom_components.open_hems.battery_rules import BatteryPlan
from custom_components.open_hems.energy_costs import EnergyCosts
from custom_components.open_hems.rule_replay import options, simulate, snapshot
from tests.test_battery_rules import rule


def written() -> int:
    return int(Path("/proc/self/io").read_text().split("wchar: ")[1].split()[0])


def plant(load: bool) -> SimpleNamespace:
    rules = [
        rule("Auto", "mode", 80, target="automatic"),
        rule("Reserve", "reserve", 50, lower_soc=25),
        rule(
            "Ziel",
            "charge_limit",
            15,
            upper_soc=80,
            before_upper_soc_mode="unchanged",
            after_upper_soc_mode="unchanged",
        ),
        rule(
            "Gate",
            "release",
            10,
            min_surplus_w=300,
            pv_release="thresholds",
            combination="all",
            charge_phase_only=False,
            stability_seconds=30,
        ),
    ]
    cfg = {
        "energy_costs": {
            "enabled": True,
            "comparison_mode": "on",
            "fixed_buy_price": 0.29,
            "feed_price": 0.09,
            "comparison_value": 0.20,
        },
        "island": {"capacity_kwh": 15.8, "reserve_soc": 10},
        "battery_rules": rules,
    }
    device = {
        "id": "ev",
        "cost_energy": "sensor.energy",
        "switch": "switch.ev",
        "cost_reference_time": "12:00",
    }
    plan = BatteryPlan(reasons={r["id"]: None for r in rules}, phase="charge")
    return SimpleNamespace(
        workspace=cfg,
        managed=SimpleNamespace(active=[device] if load else [], status={}),
        battery_cycle=SimpleNamespace(active=True, plan=plan, command_status=None),
        vse=None,
        commands={},
    )


async def run(directory: str, load: bool) -> None:
    hass = HomeAssistant(directory)
    entry = SimpleNamespace(entry_id="bench")
    model = plant(load)
    origin = datetime(2027, 1, 1, tzinfo=UTC)
    day = 86400
    hass.states.async_set("switch.ev", "off")
    hass.states.async_set("sensor.energy", 0, {"unit_of_measurement": "kWh"})
    ledger = EnergyCosts(hass, entry, model)

    def tick(t: int) -> None:
        ledger.config["fixed_buy_price"] = 0.29 if 7 <= t % day // 3600 < 21 else 0.19
        sun = max(0, math.sin(math.pi * (t % day / 43200 - 0.5)))
        pv = 1800 * sun + 1500 * sun
        house = 640 + 165 * math.sin(t * 0.009)
        ledger.update(
            origin + timedelta(seconds=t),
            house,
            UTC,
            grid_power=house - pv,
            pv_power=pv,
            soc=55 + 20 * math.sin(t / 13751),
            battery_efficiency=0.94,
            inverter_efficiency=0.969,
        )

    # Preload fourteen days at one minute resolution, plus 386 daily totals.
    if hasattr(ledger, "_next_save"):
        ledger._next_save = math.inf
    for t in range(0, 14 * day + 1, 60):
        tick(t)
    sample = next(iter(ledger.data["days"].values()))
    for i in range(386):
        ledger.data["days"][(origin.date() - timedelta(days=i + 1)).isoformat()] = (
            sample.copy()
        )
    legacy = Store(hass, 1, "open_hems.bench.energy_costs", atomic_writes=True)
    await legacy.async_save(ledger.data)
    ledger = EnergyCosts(hass, entry, model)
    before = written()
    await ledger.async_setup()
    migration = written() - before
    if hasattr(ledger, "_next_save"):
        ledger._next_save = math.inf
    tick(14 * day)
    cpu, latency, stalls = [], [], []
    total = 0
    for t in range(14 * day + 5, 15 * day + 1, 5):
        a = time.thread_time_ns()
        tick(t)
        ledger.lifetime_values()
        cpu.append((time.thread_time_ns() - a) / 1e6)
        if t % 300 == 0:
            before = written()
            wall = time.perf_counter()
            a = time.thread_time_ns()
            if hasattr(ledger.store, "async_flush"):
                assert await ledger.store.async_flush(ledger.data)
            else:
                await ledger.store.async_save(ledger.data)
            stalls.append((time.thread_time_ns() - a) / 1e6)
            latency.append(1000 * (time.perf_counter() - wall))
            total += written() - before
    end = origin + timedelta(days=15)
    expected = ledger.export_history()
    await ledger.async_close()
    gc.collect()
    tracemalloc.start()
    ledger = EnergyCosts(hass, entry, model)
    await ledger.async_setup()
    gc.collect()
    mem, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert ledger.export_history() == expected
    results = {
        "load": load,
        "migration_bytes": migration,
        "bytes": total,
        "cpu_ms": statistics.mean(cpu),
        "p95_ms": sorted(cpu)[int(0.95 * len(cpu))],
        "save_ms": statistics.mean(latency),
        "main_save_ms": statistics.mean(stalls),
        "ram_mib": mem / 2**20,
        "peak_mib": peak / 2**20,
    }
    for n in (1, 14):
        start = (end - timedelta(days=n)).date()
        finish = (end - timedelta(days=1)).date()
        wall = time.perf_counter()
        if hasattr(ledger, "async_replay_inputs"):
            frames, shifts = await ledger.async_replay_inputs(start, finish, end, UTC)
        else:
            frames, shifts = snapshot(ledger.diagnostics.rows, start, finish, end, UTC)
        key = next(
            r["id"] for r in options(frames, shifts, {}) if r["action"] == "reserve"
        )
        result = await hass.async_add_executor_job(simulate, frames, shifts, key, UTC)
        assert result["seconds"] == n * day
        results[f"simulation_{n}_s"] = time.perf_counter() - wall
        results[f"saving_{n}"] = result["saving"]
    results["lifetime"] = ledger.lifetime_values()
    # Include the exact accounting export, diagnostics and every control frame
    # in the equivalence check, independently of SQLite storage order.
    if hasattr(ledger, "async_savings"):
        months = await ledger.async_savings(end, UTC)
        intervals = await ledger.store.async_rows(
            ledger.data,
            int((end - timedelta(days=14)).timestamp()),
            int(end.timestamp()),
            True,
        )
    else:
        months = ledger.savings_details(end, UTC)
        intervals = ledger.diagnostics.rows
    results["history"] = hashlib.sha256(
        json.dumps([expected, months, intervals], sort_keys=True).encode()
    ).hexdigest()
    print(json.dumps(results), flush=True)
    await ledger.async_close()


def check(before: Path, after: Path) -> None:
    old, new = (
        [json.loads(s) for s in p.read_text().splitlines()] for p in (before, after)
    )
    assert len(old) == len(new) == 2
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        assert a["load"] == b["load"] == bool(i)
        assert a["history"] == b["history"], "Cost history or replay inputs changed"
        for key in ("lifetime", "saving_1", "saving_14"):
            assert a[key] == b[key], key
        assert 0 < b["bytes"] <= 0.05 * a["bytes"]
        print(
            f"load={bool(i)}: {100 * (1 - b['bytes'] / a['bytes']):.2f}% less written"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", nargs=2, type=Path)
    args = parser.parse_args()
    if args.check:
        check(*args.check)
    else:
        for with_load in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                asyncio.run(run(tmp, with_load))
