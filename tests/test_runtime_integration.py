"""Runtime sensors, conditions, protocol and opt-in restore across entry reloads."""

import json
from copy import deepcopy
from datetime import timedelta
from inspect import unwrap
from unittest.mock import MagicMock

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.load_profile import Block
from custom_components.open_hems.settings import (
    _snapshot,
    _validated,
    websocket_export,
    websocket_import,
    websocket_save,
)
from custom_components.open_hems.workspace import evaluate_draft_condition
from tests.test_formula_measurements import battery_formula
from tests.test_open_hems import HomeAssistantTestCase


class RuntimeIntegration(HomeAssistantTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.set_measurements(grid=0)
        for name, value, unit in (
            ("soc", 50, "%"),
            ("ac", 500, "W"),
            ("dc", 625, "W"),
            ("test_pv", 0, "W"),
        ):
            self.hass.states.async_set(
                "sensor." + name, value, {"unit_of_measurement": unit}
            )
        entry = self.entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "island": {"capacity_kwh": 10, "efficiency": 100, "reserve_soc": 10},
            "energy_flow": {
                "method": "ac",
                "inverter_ac": "sensor.ac",
                "inverter_dc": "sensor.dc",
            },
            "formulas": [
                {
                    **battery_formula(5, False),
                    "name": "Private measurement",
                    "unit": "%",
                }
            ],
        }
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        self.coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.connection = MagicMock()
        self.msg = {
            "entry": entry.entry_id,
            "id": 3,
            "revision": _snapshot(entry)["revision"],
        }

    def seed(self):
        c = self.coordinator
        c.profile.week.days[dt_util.now().date() - timedelta(days=1)] = [
            Block(300000, 300) for _ in range(12)
        ]
        c.measurements.windows["eff"].capacity.append(
            (dt_util.utcnow().timestamp() - 300, 9.6)
        )

    def export(self, **kwargs):
        unwrap(websocket_export)(
            self.hass, self.connection, {**self.msg, "include_entities": True, **kwargs}
        )
        return json.loads(json.dumps(self.connection.send_result.call_args.args[1]))

    async def test_registered_entities_match_load_models_and_rule_preview(self):
        c = self.coordinator
        keys = _snapshot(self.entry, self.hass)["rule_estimate_entities"]

        def state(key):
            return self.hass.states.get(keys[key])

        self.assertEqual(state("runtime_dynamic").attributes["model"], "base")
        self.assertEqual(float(state("runtime_dynamic").state), 8)
        self.assertEqual(float(state("inverter_loss").state), 125)
        self.assertEqual(float(state("inverter_measured_efficiency").state), 80)
        self.assertEqual(float(state("inverter_efficiency").state), 100)
        self.assertEqual(float(state("battery_energy").state), 4)
        self.assertEqual(float(state("profile_progress").state), 0)
        self.assertEqual(state("learned_capacity").state, "unavailable")
        self.seed()
        await c.async_refresh()
        self.assertEqual(float(state("learned_capacity").state), 9.6)
        self.assertEqual(float(state("profile_progress").state), 100)
        self.assertEqual(float(state("runtime_dynamic").state), 4)
        self.assertEqual(float(state("runtime_current").state), 8)
        self.assertEqual(state("runtime_dynamic").attributes["model"], "profile")
        entity = er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, self.entry.entry_id + "_runtime_until"
        )
        self.assertEqual(
            self.hass.states.get(entity).attributes["device_class"], "timestamp"
        )
        self.assertEqual(
            c.data["runtime_until"].isoformat(), c.runtime_details["profile"]["until"]
        )
        condition = {
            "source": "entity",
            "entity": keys["runtime_dynamic"],
            "op": "gt",
            "value": 3,
        }

        def check():
            now = dt_util.utcnow()
            return evaluate_draft_condition(
                self.hass, {}, condition, now, dt_util.as_local(now), None, False
            )

        self.assertTrue(check())
        self.hass.states.async_set("sensor.soc", "unknown")
        self.hass.states.async_set("sensor.dc", "unavailable")
        await c.async_refresh()
        self.assertEqual(state("inverter_loss").state, "unavailable")
        self.assertEqual(state("runtime_dynamic").state, "unavailable")
        self.assertEqual(self.hass.states.get(entity).state, "unavailable")
        self.assertFalse(check())
        rows = (await c.load.log.page("", "", 0))["events"]
        events = [r for r in rows if r["event"] == "runtime"]
        self.assertTrue(
            any(e["model"] == "profile" and e["runtime_dynamic"] for e in events)
        )
        self.assertIn("battery_soc", events[-1]["missing"])
        self.assertEqual(events[-1]["inverter_pair"], "missing")
        self.assertNotIn("sensor.", json.dumps(events))
        self.assertNotIn("Private measurement", json.dumps(events))

    async def test_older_capacity_is_history_only(self):
        c = self.coordinator
        end = dt_util.utcnow() - timedelta(days=31)
        c.measurements.windows["eff"].capacity.append((end.timestamp(), 9.5))
        await c.async_refresh()
        self.assertIsNone(c.data["learned_capacity"])
        self.assertEqual(
            self.export(include_learning=True)["learning"]["capacity"]["eff"]["points"],
            [[end.timestamp(), 9.5]],
        )

    async def test_learning_roundtrip_separate_from_live_data_and_costs(self):
        self.seed()
        self.assertNotIn("learning", self.export())
        full = self.export(include_learning=True)
        portable = self.export(include_entities=False, include_learning=True)
        self.assertEqual(full["learning"], portable["learning"])
        self.assertNotIn("sensor.", json.dumps(portable["learning"]))
        self.assertNotIn("cost_history", full)
        c = self.coordinator
        c.profile.week.days.clear()
        c.measurements.windows["eff"].capacity.clear()
        c.curve.buckets["grid"][1].count = 0
        unwrap(websocket_import)(
            self.hass, self.connection, {**self.msg, "backup": full}
        )
        draft = self.connection.send_result.call_args.args[1]
        self.assertFalse(c.profile.week.days)
        self.assertFalse(c.measurements.windows["eff"].capacity)
        self.assertEqual(draft["learning"], full["learning"])
        await unwrap(websocket_save)(
            self.hass,
            self.connection,
            {
                **self.msg,
                "configuration": {key: draft[key] for key in ("data", "options")},
                "learning": draft["learning"],
                "confirmations": [],
            },
        )
        self.connection.send_error.assert_not_called()
        self.assertTrue(
            await self.hass.config_entries.async_reload(self.entry.entry_id)
        )
        active = self.hass.data[DOMAIN][self.entry.entry_id]
        self.assertEqual(active.data["profile_progress"], 100)
        self.assertEqual(active.data["learned_capacity"], 9.6)
        self.assertEqual(active.curve.summary()["grid"][1], {"count": 1, "percent": 80})
        self.assertIsNone(active.measurements.windows["eff"].last)
        self.assertNotIn("learning", self.entry.options)

    async def test_invalid_history_rejected_before_changes_on_import_and_save(self):
        self.seed()
        full = self.export(include_learning=True)
        for change in (
            "curve",
            "capacity",
            "date",
            "seconds",
            "target",
            "layout",
            "nan",
        ):
            with self.subTest(change=change):
                backup = deepcopy(full)
                learning = backup["learning"]
                if change == "curve":
                    learning["curve"]["grid"][1]["count"] = -1
                elif change == "capacity":
                    learning["capacity"]["eff"]["points"] *= 31
                elif change == "target":
                    learning["capacity"]["eff"]["target"] = 3
                elif change == "layout":
                    learning["layout"]["method"] = "dc"
                elif change == "date":
                    learning["days"]["2099-01-01"] = [[0, 0]] * 12
                else:
                    next(iter(learning["days"].values()))[0] = [
                        10,
                        0 if change == "seconds" else float("nan"),
                    ]
                self.connection.reset_mock()
                unwrap(websocket_import)(
                    self.hass, self.connection, {**self.msg, "backup": backup}
                )
                self.assertEqual(
                    self.connection.send_error.call_args.args[1], "invalid_config"
                )
                self.connection.reset_mock()
                await unwrap(websocket_save)(
                    self.hass,
                    self.connection,
                    {
                        **self.msg,
                        "configuration": backup["configuration"],
                        "learning": learning,
                        "confirmations": [],
                    },
                )
                self.assertEqual(
                    self.connection.send_error.call_args.args[1], "invalid_config"
                )
                self.assertEqual(
                    self.export(include_learning=True)["learning"], full["learning"]
                )
