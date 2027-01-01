"""Historical rule effects must not mutate the actual plant or the billing ledger."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from inspect import unwrap
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

from homeassistant.exceptions import Unauthorized
from homeassistant.util import dt as dt_util

from custom_components.open_hems.battery_rules import BatteryPlan
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.rule_replay import (
    ReplayInputs,
    options,
    simulate,
    snapshot,
)
from custom_components.open_hems.settings import websocket_replay
from tests.test_battery_rules import rule
from tests.test_open_hems import HomeAssistantTestCase


def frame(at, rules, *, demand=1, solar=0, buy=0.2, before=20):
    return {
        "start": at,
        "end": at + 3600,
        "before": before,
        "after": before,
        "actual": buy * demand,
        "basis": [10, 1, None, None, buy, 0.05, 0.20],
        "control": {"rules": rules},
        "house": demand,
        "solar": solar,
        "eta": 1,
        "inverter": 1,
    }


def setting(name, kind, priority=1, **params):
    return dict(rule(name, kind, priority, **params), position=1)


class ReplayTest(TestCase):
    def test_shift_from_low_to_high_and_reverse(self):
        hold = setting("night", "mode", target="hold")
        for later, expected in ((0.30, 0.10), (0.20, 0), (0.10, -0.10)):
            frames = [frame(0, [hold]), frame(3600, [], buy=later)]
            saved = deepcopy(frames)
            result = simulate(frames, [], "night", UTC)
            self.assertAlmostEqual(result["saving"], expected)
            self.assertAlmostEqual(result["with_rule"], 0.2)
            self.assertAlmostEqual(result["without_rule"], later)
            self.assertAlmostEqual(result["parts"]["stock"], 0)
            self.assertEqual(result["changed"], 3600)
            self.assertEqual(result["first_change"]["without_rule"][0], "automatic")
            self.assertEqual(saved, frames)

    def test_saved_energy_is_not_an_extra_profit(self):
        reserve = setting("reserve", "reserve", lower_soc=20)
        result = simulate([frame(0, [reserve])], [], "reserve", UTC)
        self.assertAlmostEqual(result["parts"]["stock"], 0.20)
        self.assertEqual(result["saving"], 0)
        self.assertEqual(result["soc"], [20, 10])

    def test_lower_priority_rule_takes_over(self):
        top = setting("top", "mode", 90, target="hold")
        other = setting("other", "mode", 80, target="charge_only")
        frames = [frame(0, [top, other]), frame(3600, [], buy=0.35)]
        result = simulate(frames, [], "top", UTC)
        self.assertEqual(result["first_change"]["without_rule"][0], "charge_only")
        self.assertEqual(result["saving"], 0)
        self.assertEqual(simulate(frames, [], "other", UTC)["changed"], 0)

    def test_limits_reserve_and_missing_confirmation(self):
        cap = setting("power", "discharge_power", watts=500)
        low = frame(0, [cap])
        low["control"]["uncertain"] = True
        result = simulate([low, frame(3600, [], buy=0.4)], [], "power", UTC)
        self.assertAlmostEqual(result["saving"], 0.10)
        self.assertIn("feedback", result["warnings"])
        low["control"]["blocked"] = True
        result = simulate([low], [], "power", UTC)
        self.assertEqual(result["saving"], 0)
        self.assertIn("protected", result["warnings"])

    def test_pv_gate_keeps_continuous_stability_time(self):
        gate = setting(
            "gate",
            "release",
            pv_release="thresholds",
            min_pv_w=500,
            combination="all",
            stability_seconds=60,
            charge_phase_only=False,
        )
        row = frame(0, [gate], demand=0, solar=1)
        result = simulate([row], [], "gate", UTC)
        self.assertAlmostEqual(result["changed"], 60)
        self.assertAlmostEqual(result["saving"], -(0.20 - 0.05) / 60)
        self.assertAlmostEqual(result["soc"][0], 30 - 10 / 60)

    def test_charge_target_and_priority(self):
        target = setting(
            "target",
            "charge_limit",
            5,
            upper_soc=25,
            before_upper_soc_mode="charge_only",
            after_upper_soc_mode="discharge_only",
        )
        mode = setting("auto", "mode", 1, target="automatic")
        result = simulate(
            [frame(0, [target, mode], demand=0, solar=1)], [], "target", UTC
        )
        self.assertAlmostEqual(result["soc"][0], 25, delta=0.03)
        self.assertAlmostEqual(result["soc"][1], 30)
        self.assertLess(result["saving"], 0)

    def test_gap_restarts_both_trajectories(self):
        rows = [
            frame(0, [setting("night", "mode", target="hold")]),
            frame(7200, [], buy=0.4, before=10),
        ]
        result = simulate(rows, [], "night", UTC)
        self.assertIn("gaps", result["warnings"])
        self.assertEqual(result["saving"], 0)
        self.assertEqual(result["seconds"], 7200)

    def test_stored_matches_are_private_and_versioned(self):
        rules = [
            rule(
                "private",
                "mode",
                90,
                target="hold",
                conditions=[{"source": "entity", "entity": "sensor.private"}],
            ),
            rule("next", "mode", 80, target="automatic"),
        ]
        cfg = {"battery_rules": rules}
        inputs = ReplayInputs(cfg)
        plan = BatteryPlan(reasons={"private": None, "next": "device_rule_priority"})
        load = SimpleNamespace(
            battery_cycle=SimpleNamespace(active=True, plan=plan, command_status=None),
            workspace=cfg,
        )
        control = inputs.capture(load)
        self.assertNotIn("private", json.dumps(control))
        rows = [{"control": control}]
        self.assertEqual(
            [r["name"] for r in options(rows, [], inputs.labels)], ["private", "next"]
        )
        rules[0]["target"] = "automatic"
        self.assertIsNone(options(rows, [], ReplayInputs(cfg).labels)[0]["name"])
        with self.assertRaisesRegex(ValueError, "no_history"):
            simulate(rows, [], "missing", UTC)

    def test_load_shift_does_not_double_count_and_requires_full_profile(self):
        data = {
            "rule": setting("ev", "load"),
            "start": 0,
            "count": 2,
            "net": 1,
            "sell": 0.05,
            "modeled": False,
        }
        shifts = [
            dict(data, at=0, buy=0.3, delta=-1, actual=0.3),
            dict(data, at=60, buy=0.2, delta=1, net=0, actual=0),
        ]
        result = simulate([], shifts, "ev", UTC)
        self.assertAlmostEqual(result["saving"], -0.1)
        self.assertIn("grid_only", result["warnings"])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            simulate([], shifts[:1], "ev", UTC)

    def test_local_days_and_retention(self):
        zone = ZoneInfo("Europe/Zurich")
        now = datetime(2026, 10, 26, 12, tzinfo=UTC)
        day = (now - timedelta(days=1)).date()
        stamps = [
            int(datetime(2026, 10, 25, 2, tzinfo=zone, fold=fold).timestamp())
            for fold in (0, 1)
        ]
        rows = {str(t): {"_frames": [frame(t, [])]} for t in stamps}
        self.assertEqual(len(snapshot(rows, day, day, now, zone)[0]), 2)
        self.assertEqual(
            snapshot(rows, day, day, now + timedelta(days=15), zone), ([], [])
        )
        with self.assertRaises(ValueError):
            snapshot(rows, day, day - timedelta(days=1), now, zone)


class ReplayService(HomeAssistantTestCase):
    async def test_admin_scope_immutable_ledger_and_unknown_rule(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        costs = coordinator.energy_costs
        stamp = int(dt_util.utcnow().timestamp()) - 7200
        key = "b" * 24
        day = dt_util.as_local(datetime.fromtimestamp(stamp, UTC)).date().isoformat()
        costs.data["cost_intervals"] = {
            str(stamp): {
                "_frames": [frame(stamp, [setting(key, "mode", target="hold")])]
            }
        }
        original = deepcopy(costs.data)
        connection = MagicMock()
        msg = {
            "entry": entry.entry_id,
            "id": 3,
            "start": day,
            "end": dt_util.now().date().isoformat(),
        }
        connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            websocket_replay(self.hass, connection, msg)
        connection.user.is_admin = True
        run = unwrap(websocket_replay)
        for extra, code in (
            ({"entry": "other"}, "not_found"),
            ({"start": "2027-02-29"}, "invalid_period"),
            ({"rule": "a" * 24}, "no_history"),
        ):
            await run(self.hass, connection, msg | extra)
            self.assertEqual(connection.send_error.call_args.args[1], code)
        await run(self.hass, connection, msg)
        self.assertEqual(connection.send_result.call_args.args[1][0]["id"], key)
        await run(self.hass, connection, msg | {"rule": key})
        self.assertEqual(connection.send_result.call_args.args[1]["saving"], 0)
        self.assertIn("partial", connection.send_result.call_args.args[1]["warnings"])
        self.assertEqual(costs.data, original)
