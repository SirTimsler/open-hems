"""Swiss Solar Forecast sensors, model age and hourly planning in Open HEMS."""

from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from unittest.mock import patch
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.open_hems import settings
from custom_components.open_hems.autonomy import solar_intervals
from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.const import DOMAIN
from custom_components.open_hems.overview import overview_snapshot
from custom_components.open_hems.settings import _snapshot, _validated
from custom_components.open_hems.solar_forecast import (
    FORECAST_SOLAR,
    SWISS_SOLAR,
    SolarForecast,
    _swiss_periods,
)
from custom_components.open_hems.workspace import evaluate_conditions
from tests.test_open_hems import HomeAssistantTestCase


async def add_provider(hass: HomeAssistant, domain: str = SWISS_SOLAR) -> ConfigEntry:
    """Register a real config entry without installing or contacting the provider."""
    entry = ConfigEntry(
        domain=domain,
        title="Hausdach",
        version=1,
        minor_version=1,
        source="user",
        data={"address": "private"},
        options={},
        unique_id=None,
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )
    with patch.object(type(hass.config_entries), "async_setup", return_value=True):
        await hass.config_entries.async_add(entry)
    return entry


def curve(hour: datetime, watts: float) -> dict:
    return {
        "start": hour.isoformat(),
        "end": (hour.astimezone(UTC) + timedelta(hours=1)).isoformat(),
        "value": watts,
    }


class SolarForecastTest(HomeAssistantTestCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.set_measurements()
        self.hems = await self.add_open_hems()
        self.swiss = await add_provider(self.hass)
        self.source = {"id": "plant", "name": "Dach", "entry": self.swiss.entry_id}
        self.today = dt_util.now().replace(hour=12, minute=0, second=0, microsecond=0)
        self.tomorrow = self.today + timedelta(days=1)
        self.registry = er.async_get(self.hass)
        self.power = self.register("power_now", 1.75, "kW")
        self.energy = self.register(
            "energy_today", 8, "kWh", forecast=[curve(self.today, 1700)]
        )
        self.remaining = self.register("energy_remaining_today", 0, "kWh")
        self.next_day = self.register(
            "energy_tomorrow", 3400, "Wh", forecast=[curve(self.tomorrow, 3400)]
        )
        self.plane1 = self.register("plane1_energy_today", 5, "kWh")
        self.register("plane2_energy_today", 3, "kWh")

    def register(self, key, value, unit=None, *, provider=None, **attrs):
        entry = provider or self.swiss
        sensor = self.registry.async_get_or_create(
            "sensor",
            entry.domain,
            f"{entry.entry_id}_{key}",
            config_entry=entry,
            suggested_object_id="custom_" + key,
        )
        if unit:
            attrs["unit_of_measurement"] = unit
        self.hass.states.async_set(sensor.entity_id, value, attrs)
        return sensor.entity_id

    async def test_old_run_is_visible_but_not_used_until_limit_changes(self):
        run = self.register("run", (dt_util.utcnow() - timedelta(hours=3)).isoformat())
        draft = _snapshot(self.hems, self.hass)
        workspace = draft["options"]["workspace"] = {"forecasts": [self.source]}
        condition = {
            "entity": self.next_day,
            "source": "entity",
            "op": "gt",
            "value": 0,
        }
        for limit in (2, 4):
            if limit != 2:
                workspace["forecast_rule_hours"] = limit
            data, options = _validated(self.hems, draft, [], self.hass)
            self.hass.config_entries.async_update_entry(
                self.hems, data=data, options=options
            )
            self.assertTrue(
                await self.hass.config_entries.async_reload(self.hems.entry_id)
            )
            coordinator = self.hass.data[DOMAIN][self.hems.entry_id]
            now = dt_util.utcnow()
            view = overview_snapshot(coordinator, now)["pv_forecast"]
            self.assertEqual(view["today"], 8)
            self.assertEqual(view["tomorrow"], 3.4)
            for day in ("today", "tomorrow"):
                warning = view[day + "_warning"]
                self.assertGreaterEqual(warning["age_seconds"], 10800)
                self.assertEqual(warning["excluded"], limit == 2)
            self.assertEqual(
                coordinator.data["forecast_tomorrow"], None if limit == 2 else 3.4
            )
            self.assertEqual(bool(coordinator.forecast.hourly), limit == 4)
            self.assertEqual(
                _snapshot(self.hems, self.hass)["rule_forecast_age_seconds"],
                limit * 3600,
            )
            self.assertIs(
                evaluate_conditions(
                    self.hass,
                    workspace,
                    {"conditions": [condition]},
                    now,
                    now,
                    None,
                    None,
                ),
                None if limit == 2 else True,
            )
            log = await coordinator.load.log.page("", "", 0)
            event = [e for e in log["events"] if e["event"] == "forecast"][-1]
            self.assertEqual(event["rule_limit_seconds"], limit * 3600)
            self.assertEqual(
                {i["reason"] for i in event["issues"]},
                {"run_too_old"} if limit == 2 else set(),
            )
            self.assertNotIn(run, str(event))
        self.hass.states.async_set(run, dt_util.utcnow().isoformat())
        await coordinator.async_refresh()
        self.assertEqual(coordinator.forecast.display, {"today": 8, "tomorrow": 3.4})

    async def test_display_boundaries_and_invalid_sources(self):
        now = dt_util.utcnow()
        model = SolarForecast(self.hass, {}, [self.source])
        run = self.register("run", now.isoformat())
        now = dt_util.utcnow()
        for age, visible in ((2, True), (11, True), (12, False), (13, False)):
            self.hass.states.async_set(run, (now - timedelta(hours=age)).isoformat())
            model.update(dt_util.utcnow(), self.hems)
            self.assertEqual(model.display["tomorrow"], 3.4 if visible else None)
        self.hass.states.async_set(run, "unknown")
        model.update(dt_util.utcnow(), self.hems)
        self.assertIsNone(model.display["today"])
        self.assertEqual(model.issues[0]["reason"], "invalid_run")
        self.hass.states.async_set(run, (now - timedelta(hours=3)).isoformat())
        self.hass.states.async_set(self.next_day, "unavailable")
        model.update(dt_util.utcnow(), self.hems)
        self.assertEqual(model.display["today"], 8)
        self.assertIsNone(model.display["tomorrow"])
        self.assertNotIn("tomorrow_warning", model.display)

    async def test_manual_sources_are_combined_only_for_the_correct_day(self):
        start = self.today.replace(hour=20)
        model = SolarForecast(
            self.hass, {}, [{"today": "sensor.east"}, {"today": "sensor.west"}]
        )
        for entity, value in (("sensor.east", 0), ("sensor.west", 3)):
            self.hass.states.async_set(entity, value, timestamp=start.timestamp())
        self.assertEqual(
            model.update(start + timedelta(hours=2), self.hems)["today"], 3
        )
        self.assertNotIn("today_warning", model.display)
        self.assertIsNone(model.update(start + timedelta(hours=3), self.hems)["today"])
        self.assertEqual(model.display["today"], 3)
        self.assertEqual(model.display["today_warning"]["age_seconds"], 10800)
        model.update(start + timedelta(hours=4), self.hems)
        self.assertIsNone(model.display["today"])
        self.assertEqual(model.issues[0]["reason"], "previous_day")

    async def test_invalid_forecast_limit_is_rejected(self):
        draft = _snapshot(self.hems, self.hass)
        for value in (0, 13, 1.5, True, "2"):
            draft["options"]["workspace"] = {"forecast_rule_hours": value}
            with self.assertRaises(vol.Invalid):
                _validated(self.hems, draft, [], self.hass)

    async def test_choose_save_reload_plant_and_use_curves_without_service(self):
        self.registry.async_update_entity(self.power, new_entity_id="sensor.renamed_pv")
        self.hass.states.async_set(
            "sensor.renamed_pv", 1750, {"unit_of_measurement": "W"}
        )
        draft = _snapshot(self.hems, self.hass)
        self.assertEqual(
            draft["forecast_solar_entries"],
            [
                {
                    "id": self.swiss.entry_id,
                    "title": "Hausdach",
                    "domain": SWISS_SOLAR,
                    "run_entity": None,
                }
            ],
        )
        self.assertIn("sensor.renamed_pv", draft["rule_forecast_entities"])
        draft["options"]["workspace"] = {"forecasts": [self.source]}
        data, options = _validated(self.hems, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(
            self.hems, data=data, options=options
        )
        self.assertTrue(await self.hass.config_entries.async_reload(self.hems.entry_id))
        coordinator = self.hass.data[DOMAIN][self.hems.entry_id]
        self.assertEqual(coordinator.data["forecast_power_now"], 1750)
        self.assertEqual(coordinator.data["forecast_remaining_today"], 0)
        self.assertEqual(
            overview_snapshot(coordinator, dt_util.utcnow())["pv_forecast"],
            {"today": 8, "tomorrow": 3.4},
        )
        forecast = coordinator.forecast
        self.assertIsNone(forecast._task)
        self.assertEqual(forecast.hourly[self.today.astimezone(UTC)], 1700)
        self.assertEqual(
            forecast.hourly_tomorrow,
            [{"start": self.tomorrow.isoformat(), "power_w": 3400}],
        )
        self.assertEqual(coordinator.load.pv_dispatch.hourly, forecast.hourly)
        _, method = solar_intervals(
            self.hass,
            dt_util.utcnow(),
            None,
            {"tomorrow": 3.4},
            forecast.hourly,
            forecast.hourly_updated_at,
        )
        self.assertEqual(method, "hourly")
        entity = self.registry.async_get_entity_id(
            "sensor", DOMAIN, f"{self.hems.entry_id}_forecast_tomorrow"
        )
        self.assertEqual(
            self.hass.states.get(entity).attributes["hourly_forecast"],
            forecast.hourly_tomorrow,
        )
        self.hass.states.async_set(self.next_day, "unavailable")
        await coordinator.async_refresh()
        self.assertIsNone(coordinator.data["forecast_tomorrow"])
        self.assertEqual(forecast.hourly, {})
        self.assertIsNone(forecast.hourly_updated_at)

    async def test_model_timestamp_applies_to_totals_rules_and_manually_assigned_sensors(
        self,
    ):
        forecast = SolarForecast(self.hass, {}, [self.source])
        manual = SolarForecast(self.hass, {}, [{"tomorrow": self.next_day}])
        run = self.register("run", (dt_util.utcnow() - timedelta(hours=3)).isoformat())
        snapshot = _snapshot(self.hems, self.hass)
        self.assertEqual(snapshot["rule_forecast_runs"][self.next_day], run)
        self.assertEqual(snapshot["forecast_solar_entries"][0]["run_entity"], run)
        rule = {
            "conditions": [
                {"entity": self.next_day, "source": "entity", "op": "gt", "value": 0}
            ]
        }
        for value in (
            "unavailable",
            "bad",
            "2026-04-04T12:00:00",
            (dt_util.utcnow() + timedelta(hours=1)).isoformat(),
            (dt_util.utcnow() - timedelta(hours=3)).isoformat(),
        ):
            self.hass.states.async_set(run, value)
            now = dt_util.utcnow()
            self.assertTrue(
                all(v is None for v in forecast.update(now, self.hems).values())
            )
            self.assertFalse(forecast.hourly)
            self.assertIsNone(manual.update(now, self.hems)["tomorrow"])
            self.assertIsNone(
                evaluate_conditions(self.hass, {}, rule, now, now, None, None)
            )
        stamp = dt_util.utcnow() - timedelta(minutes=50)
        self.hass.states.async_set(run, stamp.isoformat())
        now = dt_util.utcnow()
        self.assertEqual(forecast.update(now, self.hems)["tomorrow"], 3.4)
        self.assertEqual(forecast.hourly_updated_at, stamp)
        self.assertTrue(evaluate_conditions(self.hass, {}, rule, now, now, None, None))
        self.assertIsNone(
            forecast.update(now + timedelta(minutes=71), self.hems)["power"]
        )
        self.assertFalse(forecast.hourly)
        self.registry.async_update_entity(
            run, disabled_by=er.RegistryEntryDisabler.INTEGRATION
        )
        self.assertEqual(forecast.update(dt_util.utcnow(), self.hems)["power"], 1750)

    async def test_mixed_providers_only_query_forecast_solar_and_skip_incomplete_days(
        self,
    ):
        solar = await add_provider(self.hass, FORECAST_SOLAR)
        self.register("energy_production_tomorrow", 2, "kWh", provider=solar)
        self.register("energy_production_today", 1, "kWh", provider=solar)
        called = []

        async def service(call):
            called.append(call.data["config_entry"])
            return {
                "wh_period": {
                    self.today.isoformat(): 1000,
                    self.tomorrow.isoformat(): 2000,
                }
            }

        self.hass.services.async_register(
            FORECAST_SOLAR,
            "get_forecast",
            service,
            supports_response=SupportsResponse.ONLY,
        )
        forecast = SolarForecast(
            self.hass, {}, [self.source, {"entry": solar.entry_id}]
        )
        self.assertEqual(forecast.update(dt_util.utcnow(), self.hems)["tomorrow"], 5.4)
        self.assertEqual(forecast.hourly, {})
        await forecast._task
        self.assertEqual(called, [solar.entry_id])
        self.assertEqual(forecast.hourly[self.tomorrow.astimezone(UTC)], 5400)
        self.assertEqual(forecast.hourly[self.today.astimezone(UTC)], 2700)
        self.hass.states.async_set(
            self.next_day,
            2,
            {"unit_of_measurement": "kWh", "forecast": [curve(self.tomorrow, -1)]},
        )
        self.assertEqual(forecast.update(dt_util.utcnow(), self.hems)["tomorrow"], 4)
        self.assertEqual(forecast.hourly_tomorrow, [])
        self.assertEqual(forecast.hourly[self.today.astimezone(UTC)], 2700)
        await forecast.async_close()

    async def test_existing_hourly_mapping_and_dst_repeated_hour(self):
        self.hass.states.async_set(
            self.energy,
            8,
            {"hourly": {self.today.isoformat(): 0, self.tomorrow.isoformat(): 3400}},
        )
        self.hass.states.async_set(self.next_day, 3.4)
        forecast = SolarForecast(self.hass, {}, [self.source])
        forecast.update(dt_util.utcnow(), self.hems)
        self.assertEqual(
            forecast.hourly,
            {self.today.astimezone(UTC): 0, self.tomorrow.astimezone(UTC): 3400},
        )
        zone = ZoneInfo("Europe/Zurich")
        first = datetime(2026, 10, 25, 2, tzinfo=zone)
        second = first.replace(fold=1)
        self.hass.states.async_set(
            self.energy, 1, {"forecast": [curve(first, 0), curve(second, 3)]}
        )
        hours = _swiss_periods(self.hass.states.get(self.energy), first.date(), None)
        self.assertEqual(hours, {first.astimezone(UTC): 0, second.astimezone(UTC): 3})
        for bad in [
            {"value": 500},
            curve(first, True),
            curve(first, float("inf")),
            curve(first, -50),
            curve(first, 3) | {"end": first.isoformat()},
        ]:
            self.hass.states.async_set(self.energy, 1, {"forecast": [bad]})
            self.assertFalse(
                _swiss_periods(self.hass.states.get(self.energy), first.date(), None)
            )

    async def test_duplicate_source_rejected_and_portable_entry_reassigned(self):
        draft = _snapshot(self.hems, self.hass)
        workspace = draft["options"]["workspace"] = {
            "forecasts": [
                self.source,
                {"id": "extra", "name": "Manual", "today": self.energy},
            ]
        }
        with self.assertRaisesRegex(settings.vol.Invalid, "mehreren Quellen"):
            _validated(self.hems, draft, [], self.hass)
        workspace["forecasts"][1]["today"] = self.plane1
        with self.assertRaisesRegex(settings.vol.Invalid, "Dachflächen"):
            _validated(self.hems, draft, [], self.hass)
        workspace["forecasts"] = [dict(self.source, entry=self.hems.entry_id)]
        with self.assertRaisesRegex(settings.vol.Invalid, "Prognoseeintrag"):
            _validated(self.hems, draft, [], self.hass)
        workspace["forecasts"] = [dict(self.source, entry="other-system")]
        backup = portable_configuration(
            {"data": {}, "options": {"workspace": workspace}}
        )
        field = portable_settings(backup)[0]["fields"][0]
        updated, omitted = resolve_portable(
            backup,
            {field["slot"]: self.swiss.entry_id},
            [],
            {item["id"] for item in draft["forecast_solar_entries"]},
        )
        self.assertFalse(omitted)
        self.assertEqual(updated["options"]["workspace"]["forecasts"], [self.source])
