"""Replay grid, outage and recovery through real Open HEMS coordinator updates."""

from datetime import UTC, timedelta
from unittest.mock import patch

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.load_management import PHASES
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.settings import _snapshot, _validated
from custom_components.open_hems.workspace import evaluate_draft_condition
from tests.test_open_hems import HomeAssistantTestCase
from tests.test_solar_forecast import add_provider, curve


class OutageReplay(HomeAssistantTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.set_measurements()
        entry = self.entry = await self.add_open_hems()
        provider = await add_provider(self.hass)
        self.forecast = {
            key: er.async_get(self.hass)
            .async_get_or_create(
                "sensor",
                provider.domain,
                f"{provider.entry_id}_{key}",
                config_entry=provider,
                suggested_object_id="roof_" + key,
            )
            .entity_id
            for key in (
                "energy_today",
                "energy_tomorrow",
                "energy_remaining_today",
                "power_now",
                "run",
            )
        }
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "forecasts": [{"id": "roof", "name": "PV", "entry": provider.entry_id}],
            "profile_exclusions": ["sensor.ev"],
            "energy_flow": {
                "method": "ac",
                "inverter_ac": "sensor.ac",
                "inverter_dc": "sensor.dc",
            },
            "island": {
                "mode": "active",
                "frequency": "sensor.hz",
                "house_power": "sensor.house",
                "capacity_kwh": 10,
                "reserve_soc": 10,
                "efficiency": 90,
                "inverter_efficiency_mode": "ac_dc",
                "inverter_efficiency": 80,
                "limit_w": 8000,
                "limit_a": 16,
                "currents": {p: "sensor.i_" + p for p in PHASES},
                "voltage": {p: "sensor.u_" + p for p in PHASES},
                "available_power": ["sensor.bms"],
                "source_percent": 90,
            },
        }
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        self.c = self.hass.data[DOMAIN][entry.entry_id]
        self.ids = _snapshot(entry, self.hass)["rule_estimate_entities"]
        self.start = (
            (dt_util.now() - timedelta(days=1))
            .replace(hour=6, minute=0, second=0, microsecond=0)
            .astimezone(UTC)
        )

    def publish_forecast(self, *, age=0):
        """No network. The first hour covering a 400 W load starts at 09:00."""
        for key, value, unit, rows in (
            (
                "energy_today",
                0.7,
                "kWh",
                [
                    curve(self.start + timedelta(hours=2), 200),
                    curve(self.start + timedelta(hours=3), 500),
                ],
            ),
            ("energy_remaining_today", 0.7, "kWh", []),
            ("energy_tomorrow", 0, "kWh", []),
            ("power_now", 0, "W", []),
        ):
            self.hass.states.async_set(
                self.forecast[key],
                value,
                {"unit_of_measurement": unit, "forecast": rows},
                timestamp=self.start.timestamp(),
            )
        self.hass.states.async_set(
            self.forecast["run"],
            (self.start - timedelta(hours=age)).isoformat(),
            timestamp=self.start.timestamp(),
        )

    async def step(
        self,
        second,
        *,
        hz=51,
        grid="unavailable",
        house=400,
        ac=400,
        soc=20,
        bms=6000,
        l1=1,
    ):
        now = self.start + timedelta(seconds=second)

        def report(key, value, unit):
            self.hass.states.async_set(
                "sensor." + key,
                value,
                {"unit_of_measurement": unit},
                timestamp=now.timestamp(),
            )

        report("hz", hz, "Hz")
        report("test_grid", grid, "W")
        report("house", house, "W")
        report("ac", ac, "W")
        report("dc", ac / 0.8 if isinstance(ac, int) else ac, "W")
        report("test_battery", -ac / 0.8 if isinstance(ac, int) else ac, "W")
        report("test_pv", 0, "W")
        report("soc", soc, "%")
        report("ev", 200, "W")
        report("bms", bms, "W")
        for phase in PHASES:
            report("i_" + phase, l1 if phase == "l1" else 1, "A")
            report("u_" + phase, 230, "V")
        with patch.object(dt_util, "utcnow", return_value=now):
            await self.c.async_refresh()
        self.assertTrue(self.c.last_update_success)
        view = overview_snapshot(self.c, now)["supply"]
        self.assertEqual(self.c.data["supply_mode"], view["mode"])
        for key in (
            "island_average",
            "island_current",
            "island_margin",
            "island_budget",
            "runtime_profile",
            "runtime_island",
        ):
            self.assertEqual(self.c.data[key], view[key])
        model = view["runtime_details"]["model"]
        hours = view["runtime_details"].get(model, {}).get("hours")
        self.assertEqual(self.c.data["runtime_dynamic"], hours)
        sensor = self.hass.states.get(self.ids["runtime_dynamic"])
        if hours is None:
            self.assertEqual(sensor.state, "unavailable")
        else:
            self.assertEqual(float(sensor.state), round(hours, 2))
            self.assertEqual(sensor.attributes["model"], model)
        return view

    def longer_than(self, hours):
        # HA timestamps its own sensor publications on the real test clock.
        now = dt_util.utcnow()
        return evaluate_draft_condition(
            self.hass,
            {},
            {
                "source": "entity",
                "entity": self.ids["runtime_dynamic"],
                "op": "gt",
                "value": hours,
            },
            now,
            dt_util.as_local(now),
            None,
            None,
        )

    async def test_learn_outage_grid_bounce_and_return(self):
        for t in range(0, 361, 10):
            view = await self.step(t, hz=50, grid=0, ac=600)
            if t == 60:
                self.assertEqual(view["mode"], "grid")
                self.assertAlmostEqual(self.c.data["runtime_dynamic"], 1.2)
                self.assertIs(self.longer_than(1.5), False)
        # 600 W less a separately measured 200 W load. 720 usable Wh.
        self.assertEqual(self.c.data["load_profile"], 400)
        self.assertAlmostEqual(view["runtime_profile"], 1.8)
        self.assertIs(self.longer_than(1.5), True)
        history = self.c.profile.week.dump()
        view = await self.step(370)
        self.assertEqual(view["mode"], "confirming")
        self.assertIsNone(self.longer_than(1.5))
        for t in range(380, 690, 10):
            view = await self.step(t)
            self.assertIsNone(view["runtime_island"])
        self.assertEqual(view["island_remaining"], 10)
        view = await self.step(690, house=800, ac=800)
        self.assertEqual(view["island_average"], 400)
        self.assertAlmostEqual(view["runtime_island"], 1.8)
        self.assertAlmostEqual(self.c.data["runtime_current"], 0.9)
        self.assertIs(self.longer_than(1.5), True)
        # A live grid meter alone must not end backup operation.
        view = await self.step(700, grid=0)
        self.assertEqual(view["mode"], "island")
        self.assertAlmostEqual(view["island_average"], (300 * 400 + 10 * 800) / 310)
        view = await self.step(710, hz=50)
        self.assertEqual(view["mode"], "uncertain")
        self.assertIsNone(self.longer_than(1.5))
        for t in range(720, 780, 10):
            view = await self.step(t, hz=50, grid=0, ac=600)
            self.assertEqual(view["mode"], "returning")
            self.assertIsNone(self.c.data["runtime_dynamic"])
            self.assertIsNone(self.c.data["island_remaining_w"])
        view = await self.step(780, hz=50, grid=0, ac=600)
        self.assertEqual(view["mode"], "grid")
        self.assertEqual(history, self.c.profile.week.dump())
        # At 06:13 only 107 minutes of the learned block remain. From 08:00
        # the 600 W baseload consumes the last 6 2/3 Wh in 40 seconds.
        self.assertTrue(view["profile_used_baseload"])
        self.assertAlmostEqual(view["runtime_profile"], 107 / 60 + 40 / 3600)
        self.assertIsNone(self.c.data["island_progress"])
        rows = (await self.c.load.log.page("", "", 0))["events"]
        events = [e for e in rows if e["event"] == "runtime"]
        self.assertTrue(
            any(e["model"] == "island" and e["runtime_dynamic"] == 1.8 for e in events)
        )
        self.assertEqual(events[-1]["model"], "profile")
        self.assertTrue(
            any(
                e["supply"] == "returning" and "runtime_dynamic" in e["missing"]
                for e in events
            )
        )

    async def test_budget_forecast_expiry_and_measurement_failures(self):
        self.publish_forecast()
        for t in range(0, 321, 10):
            view = await self.step(t)
        self.assertEqual(
            view["island_budget_until"], (self.start + timedelta(hours=3)).isoformat()
        )
        self.assertEqual(view["island_budget"], 247)
        self.assertEqual(view["island_margin"], -153)
        self.assertEqual(self.c.data["island_remaining_w"], 5000)
        self.assertEqual(view["pv_method"], "hourly")
        # Reserve reached before the first 200 W. No bridging to later sun.
        self.assertAlmostEqual(view["runtime_island"], 1.8)
        view = await self.step(330, l1=17, house=3600, ac=3600)
        self.assertEqual(view["inverter_reserve"]["reason"], "phase_limit")
        self.assertEqual(self.c.data["island_symmetric_a"], 0)
        self.assertEqual(self.c.data["island_remaining_l1"], -1)
        self.assertGreater(view["island_budget"], 0)
        view = await self.step(340, bms="unavailable")
        self.assertEqual(view["inverter_reserve"]["reason"], "island_source_missing")
        self.assertIsNone(self.c.data["island_remaining_w"])
        self.assertGreater(view["island_budget"], 0)
        self.publish_forecast(age=4)
        view = await self.step(350, house="unavailable")
        self.assertTrue(view["estimated"])
        self.assertEqual(view["island_budget_status"], "no_forecast")
        self.assertIsNone(view["island_budget"])
        self.assertIsNone(self.c.data["island_remaining_w"])
        # The ten-second peak is included. Switching to AC must not
        # bridge the interval between two different meters.
        self.assertEqual(view["island_average"], 500)
        self.assertAlmostEqual(view["runtime_island"], 720 / 500)
        view = await self.step(360, house="unavailable", ac="unavailable")
        self.assertIsNone(view["runtime_island"])
        self.assertIsNone(self.longer_than(0))
        self.assertEqual(self.c.data["battery_energy"], 1)
        self.publish_forecast()
        view = await self.step(370, soc=10)
        self.assertEqual(view["runtime_island"], 0)
        self.assertEqual(view["island_budget"], 0)
        self.assertIs(self.longer_than(0), False)

    async def test_reload_discards_backup_window_and_rechecks_solar(self):
        self.publish_forecast()
        for t in range(0, 321, 10):
            view = await self.step(t, soc=30)
        # 1440 Wh available on AC. 200 Wh covers part of the load. In the
        # next hour 400 Wh is used directly and the extra 100 Wh is curtailed.
        self.assertAlmostEqual(view["runtime_island"], (1440 + 200 + 400) / 400)
        self.assertAlmostEqual(self.c.data["runtime_pv_energy"], 0.7 / 0.8)
        self.assertEqual(view["island_budget"], 494)
        self.assertEqual(view["island_margin"], 94)
        self.assertIs(self.longer_than(5), True)
        entries = self.hass.config_entries
        self.assertTrue(await entries.async_reload(self.entry.entry_id))
        self.c = self.hass.data[DOMAIN][self.entry.entry_id]
        self.assertEqual(
            self.ids, _snapshot(self.entry, self.hass)["rule_estimate_entities"]
        )
        self.assertIsNone(self.longer_than(5))
        for t in (330, 340, 350):
            view = await self.step(t, soc=30)
        self.assertEqual(view["mode"], "island")
        self.assertEqual(view["island_remaining"], 300)
        self.assertIsNone(view["island_budget"])
        self.assertIsNone(view["runtime_island"])
        self.assertEqual(self.c.data["battery_energy"], 2)
        self.assertEqual(self.c.data["island_progress"], 0)
