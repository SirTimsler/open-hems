"""Regression tests for Open HEMS using Home Assistant Core."""

import json
import unittest
from asyncio import Event, timeout
from datetime import UTC, date, datetime, timedelta
from inspect import unwrap
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType
from unittest.mock import MagicMock, PropertyMock, patch
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant import bootstrap, loader
from homeassistant.components import frontend, persistent_notification
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from custom_components.open_hems import coordinator as coordinator_module
from custom_components.open_hems.backup import (
    portable_configuration,
    portable_settings,
    resolve_portable,
)
from custom_components.open_hems.battery_cycle import CycleState, pv_surplus
from custom_components.open_hems.const import DOMAIN, EVENT_ADVISORY
from custom_components.open_hems.energy import SustainedCondition, energy_balance
from custom_components.open_hems.load_management import WALLBOX_RULE_TARGET
from custom_components.open_hems.load_profile import Block
from custom_components.open_hems.managed_loads import asymmetric_targets
from custom_components.open_hems.overview import (
    overview_snapshot,
    websocket_overview,
)
from custom_components.open_hems.settings import (
    _snapshot,
    _validated,
    websocket_export,
    websocket_get,
    websocket_import,
    websocket_preview,
    websocket_save,
    websocket_savings,
    websocket_supply_response,
    websocket_vse_status,
    websocket_vse_test,
)
from custom_components.open_hems.tariff_source import TariffSource
from custom_components.open_hems.workspace import (
    blocked_priority,
    decide,
    evaluate_conditions,
    upgrade_battery_order,
    weekly_slots,
)

_BASE_DATA = {
    "pv_power_entity": ["sensor.test_pv"],
    "grid_power_entity": "sensor.test_grid",
    "battery_power_entity": "sensor.test_battery",
    "grid_positive_is_import": False,
    "battery_positive_is_discharge": False,
    "export_limit_w": 2000,
}
_LEGACY_DATA = {
    **_BASE_DATA,
    "forecast_power_entity": "sensor.test_forecast",
    "forecast_remaining_entity": "sensor.test_remaining",
    "washer_power_w": 2100,
    "washer_min_window_min": 5,
}


class EnergyCalculationsTest(unittest.TestCase):
    def test_portable_forecast_entry_uses_target_config_entry(self):
        backup = portable_configuration(
            {
                "data": {},
                "options": {
                    "workspace": {
                        "forecasts": [
                            {
                                "id": "roof",
                                "name": "Dach",
                                "entry": "old-installation-id",
                            },
                        ]
                    }
                },
            }
        )
        self.assertNotIn("old-installation-id", json.dumps(backup))
        field = portable_settings(backup)[0]["fields"][0]
        self.assertEqual(field["domain"], "forecast_solar_entry")
        assignments = {field["slot"]: "target-installation-id"}
        with self.assertRaisesRegex(vol.Invalid, "Entitätszuordnung"):
            resolve_portable(backup, assignments, [], set())
        restored, omitted = resolve_portable(
            backup, assignments, [], {"target-installation-id"}
        )
        self.assertEqual(
            restored["options"]["workspace"]["forecasts"][0]["entry"],
            "target-installation-id",
        )
        self.assertEqual(omitted, [])

    def test_battery_direction_and_pv_thresholds(self):
        cycle = CycleState()
        config = {
            "upper_soc": 80,
            "lower_soc": 35,
            "min_pv_w": 1000,
            "min_surplus_w": 250,
            "combination": "all",
            "stability_seconds": 10,
        }

        def step(now, soc, pv=1500, surplus=500):
            return cycle.step(config, now, soc=soc, pv=pv, surplus=surplus)[0]

        self.assertEqual(step(0, 50), "hold")
        self.assertEqual(step(5, 50, surplus=100), "hold")
        self.assertEqual(step(10, 50), "hold")
        self.assertEqual(step(20, 50), "charge_only")
        self.assertEqual(step(25, 67, pv=100, surplus=0), "hold")
        self.assertEqual(cycle.phase, "charge")
        self.assertEqual(step(26, 80, pv=100, surplus=0), "discharge_only")
        self.assertEqual(step(30, 79), "discharge_only")
        self.assertEqual(step(35, None), "hold")
        self.assertEqual(step(40, 36), "discharge_only")
        self.assertEqual(step(45, 35, surplus=0), "hold")
        config.update(combination="any", stability_seconds=0)
        self.assertEqual(step(50, 35, surplus=0), "charge_only")
        self.assertEqual(step(55, 40, pv=700, surplus=500), "charge_only")
        self.assertEqual(step(60, 40, pv=None, surplus=None), "hold")
        self.assertEqual(step(65, 80), "discharge_only")
        self.assertEqual(step(70, 35), "charge_only")
        self.assertEqual(step(75, 80), "discharge_only")

    def test_battery_cycle_uses_configured_mode_until_lower_threshold(self):
        config = {"upper_soc": 80, "lower_soc": 35, "pv_release": "none"}
        for mode in ("automatic", "hold", "charge_only", "discharge_only"):
            with self.subTest(mode=mode):
                cycle = CycleState()
                settings = {**config, "after_upper_soc_mode": mode}

                for now, soc, blocked, expected in (
                    (0, 79, None, "charge_only"),
                    (5, 80, None, mode),
                    (10, 60, None, mode),
                    (15, 50, "input_permission", "hold"),
                    (20, 36, None, mode),
                    (25, 35, None, "charge_only"),
                ):
                    result = cycle.step(
                        settings, now, soc=soc, pv=None, surplus=None, blocked=blocked
                    )
                    self.assertEqual(result[0], expected)
                self.assertEqual(cycle.phase, "charge")

    def test_battery_surplus_counts_its_own_charging_and_excludes_its_export(self):
        self.assertEqual(pv_surplus(2500, 0, -700), 700)
        self.assertEqual(pv_surplus(1000, -300, 300), 0)
        self.assertEqual(pv_surplus(1000, 100, -500), 400)
        self.assertEqual(pv_surplus(1000, -1300, 0), 1000)
        self.assertIsNone(pv_surplus(1000, 0, None))

    def test_at_export_limit_estimate_does_not_increase_measured_surplus(self):
        result = energy_balance(
            pv=3000,
            grid=-2000,
            battery=500,
            has_battery=True,
            forecast=6000,
            export_limit=2000,
        )
        self.assertEqual(result["house_load"], 1500)
        self.assertTrue(result["at_export_limit"])
        self.assertEqual(result["estimated_curtailed_power"], 3000)
        self.assertEqual(result["available_power"], 4500)
        self.assertEqual(result["measured_pv_surplus"], 1500)

    def test_missing_configured_battery_and_small_export_limit(self):
        result = energy_balance(
            pv=3000,
            grid=0,
            battery=None,
            has_battery=True,
            forecast=6000,
            export_limit=100,
        )
        self.assertFalse(result["at_export_limit"])
        self.assertIsNone(result["house_load"])
        self.assertIsNone(result["measured_pv_surplus"])

    def test_window_counts_elapsed_time_and_resets_after_gap_or_bad_sample(self):
        window = SustainedCondition()
        self.assertEqual(window.progress(True, 100, 10, 15), 0)
        self.assertEqual(window.progress(True, 100, 10, 15), 0)
        self.assertEqual(window.progress(True, 105, 10, 15), 0.5)
        self.assertEqual(window.progress(True, 110, 10, 15), 1)
        self.assertEqual(window.progress(True, 140, 10, 15), 0)
        self.assertEqual(window.progress(False, 145, 10, 15), 0)
        self.assertEqual(window.progress(True, 150, 10, 15), 0)


def battery_rule(workspace, action):
    return next(rule for rule in workspace["battery_rules"] if rule["action"] == action)


class HomeAssistantTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        config = Path(self.directory.name)
        source = Path(__file__).resolve().parents[1] / "custom_components"
        (config / "custom_components").symlink_to(source, target_is_directory=True)
        self.hass = HomeAssistant(str(config))
        loader.async_setup(self.hass)
        # Each test owns a separate loop. The HTTP resolver also requests
        # the process-wide mDNS instance independently of discovery setup.
        self.enterContext(
            patch("homeassistant.components.zeroconf.async_get_async_zeroconf")
        )
        self.addAsyncCleanup(self.hass.async_stop, force=True)
        with (
            patch("ifaddr.get_adapters", return_value=[]),
            patch("homeassistant.components.zeroconf.async_setup", return_value=True),
        ):
            self.assertIsNotNone(await bootstrap.async_from_config_dict({}, self.hass))

    def set_measurements(self, *, grid=2.4):
        self.hass.states.async_set("sensor.test_pv", 4.0, {"unit_of_measurement": "kW"})
        self.hass.states.async_set(
            "sensor.test_grid", grid, {"unit_of_measurement": "kW"}
        )
        self.hass.states.async_set(
            "sensor.test_battery", -0.2, {"unit_of_measurement": "kW"}
        )
        self.hass.states.async_set(
            "sensor.test_forecast", 7000, {"unit_of_measurement": "W"}
        )
        self.hass.states.async_set(
            "sensor.test_remaining", 12500, {"unit_of_measurement": "Wh"}
        )
        self.hass.states.async_set("binary_sensor.test_lock", "on")

    async def add_open_hems(self, *, legacy=False):
        flow = self.hass.config_entries.flow
        form = await flow.async_init(DOMAIN, context={"source": "user"})
        self.assertFalse(
            any(key.schema.startswith("ew_") for key in form["data_schema"].schema)
        )
        legacy_fields = _LEGACY_DATA.keys() - _BASE_DATA.keys()
        self.assertTrue(legacy_fields.isdisjoint(form["data_schema"].schema))
        result = await flow.async_configure(form["flow_id"], _BASE_DATA)
        self.assertEqual(result["type"], "create_entry")
        entry = result["result"]
        self.assertEqual(entry.state, ConfigEntryState.LOADED)
        if legacy:
            self.hass.config_entries.async_update_entry(entry, data=_LEGACY_DATA)
            self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        return entry


class HomeAssistantIntegrationTest(HomeAssistantTestCase):
    async def test_fresh_setup_does_not_enable_legacy_washer_advisory(self):
        self.set_measurements()
        with patch.object(coordinator_module, "SustainedCondition") as washer:
            entry = await self.add_open_hems()
            core, options = _validated(entry, _snapshot(entry), [], self.hass)
            self.hass.config_entries.async_update_entry(
                entry, data=core, options=options
            )
            self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        washer.assert_not_called()
        self.assertTrue(
            (_LEGACY_DATA.keys() - _BASE_DATA.keys()).isdisjoint(entry.data)
        )
        registry = entity_registry.async_get(self.hass)
        self.assertIsNone(
            registry.async_get_entity_id(
                "binary_sensor", DOMAIN, f"{entry.entry_id}_washing_machine_recommended"
            )
        )
        self.assertIsNone(
            registry.async_get_entity_id(
                "sensor", DOMAIN, f"{entry.entry_id}_washing_machine_window_progress"
            )
        )

    async def test_live_rule_checks_evaluate_incomplete_drafts_without_saving(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        saved = _snapshot(entry)
        draft = _snapshot(entry)
        work = draft["options"].setdefault("workspace", {})
        work.update(
            tariff_mode="weekly",
            weekly=[
                {"day": day, "start": "00:00", "end": "24:00", "price": 0.2}
                for day in range(7)
            ],
            points=[
                {
                    "id": "enable",
                    "name": "Freigabe",
                    "kind": "input",
                    "entity": "binary_sensor.test_lock",
                    "active_on": False,
                }
            ],
        )
        pv = {"source": "entity", "entity": "sensor.test_pv", "op": "ge", "value": 3}
        higher = {**pv, "value": 5}
        group = {"source": "group", "logic": "any", "conditions": [pv, higher]}
        permission = {
            "source": "permission",
            "entity": "binary_sensor.test_lock",
            "state": "off",
        }
        work["rules"] = [
            {
                "id": "draft",
                "name": "",
                "action": "on",
                "enabled": False,
                "conditions": [group],
            }
        ]
        msg = {
            "id": 1,
            "entry": entry.entry_id,
            "confirmations": [],
            "configuration": {key: draft[key] for key in ("data", "options")},
            "condition_checks": [
                pv,
                higher,
                group,
                {**pv, "value": ""},
                {**pv, "entity": "sensor.missing"},
                {"source": "price", "op": "eq", "value": 0.2},
                permission,
            ],
        }
        connection = MagicMock()
        check = unwrap(websocket_preview)
        check(self.hass, connection, msg)
        result = connection.send_result.call_args.args[1]
        self.assertEqual(
            result["conditions"], [True, False, True, None, None, True, True]
        )
        self.assertTrue(result["error"])

        self.hass.states.async_set("sensor.test_pv", 2, {"unit_of_measurement": "kW"})
        self.hass.states.async_set("binary_sensor.test_lock", "unavailable")
        work["rules"] = []
        check(self.hass, connection, msg)
        result = connection.send_result.call_args.args[1]
        self.assertEqual(
            result["conditions"], [False, False, False, None, None, True, None]
        )
        self.assertIsNone(result["error"])
        self.assertEqual(_snapshot(entry), saved)
        connection.send_error.assert_not_called()

    async def test_vse_uses_the_settings_entry_and_updates_the_tariff_entity(self):
        source_path = Path(__file__).parent / "fixtures" / "tbw_wilstrom_basis.json"
        document = json.loads(source_path.read_bytes())
        entry = await self.add_open_hems()
        connection = MagicMock()
        now = datetime(2026, 12, 14, 19, 59, 59, tzinfo=UTC)
        with (
            patch("custom_components.open_hems.vse_source.async_public_document", return_value=document),
            patch.object(dt_util, "utcnow", return_value=now) as clock,
        ):
            url = "https://provider.example.org/tariffs.json"
            await unwrap(websocket_vse_test)(
                self.hass, connection, {"id": 1, "entry": entry.entry_id, "configuration": {"url": url}}
            )
            connection.send_error.assert_not_called()
            discovery = connection.send_result.call_args.args[1]
            option = next(item for item in discovery["products"] if item["type"] == "electricity")
            draft = _snapshot(entry, self.hass)
            draft["options"].setdefault("grid_limits", {}).update(l1="sensor.test_tariff_mains", import_positive=True)
            draft["options"]["workspace"] = {
                "tariff_mode": "vse",
                "loads": [{
                    "id": "tariff-load", "name": "Tariflast", "switch": "switch.tariff_load",
                    "enabled": True, "mode": "switch", "phases": [{"phase": "l1", "maximum": 2}],
                }],
                "rules": [{
                    "id": "tariff-rule", "name": "Bei Niedertarif", "load": "tariff-load",
                    "enabled": True, "action": "on",
                    "conditions": [{"source": "tariff_level", "op": "eq", "value": "low"}],
                }],
                "weekly": [{"day": 0, "start": "00:00", "end": "24:00", "price": 0.23}],
                "vse": {
                    "url": url, "operator": discovery["number"], "vat": "gross",
                    "product": option["id"], "components": option["suggestions"],
                },
            }
            await unwrap(websocket_save)(
                self.hass, connection, {"id": 2, "entry": entry.entry_id,
                "revision": draft["revision"], "configuration": draft, "confirmations": []}
            )
            connection.send_error.assert_not_called()
            coordinator = self.hass.data[DOMAIN][entry.entry_id]
            await coordinator.load.vse.async_refresh(force=True)
            self.assertEqual(self.get_state(entry, "sensor", "current_tariff"), "0.3518")
            self.assertEqual(coordinator.data["tariff_next_change"], now + timedelta(seconds=1))
            self.assertEqual(coordinator.load.workspace["current_tariff_level"], "high")
            self.hass.states.async_set(
                "sensor.test_tariff_mains", 5, {"unit_of_measurement": "A"}, timestamp=now.timestamp()
            )
            self.hass.states.async_set(
                "switch.tariff_load", "off", timestamp=now.timestamp()
            )
            preview = coordinator.load.preview
            self.assertEqual(preview(entry.options["workspace"], entry.options, now)[0]["action"], "off")
            clock.return_value = now + timedelta(seconds=1)
            await coordinator.async_refresh()
            self.assertEqual(self.get_state(entry, "sensor", "current_tariff"), "0.3085")
            unwrap(websocket_vse_status)(self.hass, connection, {"id": 3, "entry": entry.entry_id})
            result = connection.send_result.call_args.args[1]
            self.assertEqual(result["price"], 0.3085)
            self.assertEqual(result["tariff_level"], "low")
            self.assertEqual(coordinator.load.workspace["current_tariff_level"], "low")
            self.assertEqual(preview(entry.options["workspace"], entry.options, clock.return_value)[0]["action"], "on")
            self.assertEqual(result["until"], "2027-12-31")
            self.assertEqual(entry.options["workspace"]["weekly"][0]["price"], 0.23)

    async def test_energy_costs_reuse_signed_net_power_from_settings(self):
        entry = await self.add_open_hems()
        draft = _snapshot(entry, self.hass)
        draft["options"]["workspace"] = {"energy_costs": {
            "enabled": True, "feed_price": 0.10, "fixed_buy_price": 0.30,
        }}
        draft["data"].pop("grid_power_entity")
        with self.assertRaisesRegex(vol.Invalid, "Netzleistung"):
            _validated(entry, draft, [], self.hass)
        draft["data"]["grid_power_entity"] = "sensor.test_grid"
        self.assertFalse(draft["data"]["grid_positive_is_import"])
        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass, connection, {
                "id": 1, "entry": entry.entry_id, "revision": draft["revision"],
                "configuration": draft, "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()

        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        coordinator.energy_costs.previous = None
        start = datetime(2026, 12, 12, 12, tzinfo=UTC)
        with patch.object(dt_util, "utcnow") as clock:
            for seconds, value in ((0, 2), (60, 2), (120, -2), (180, -2)):
                now = start + timedelta(seconds=seconds)
                clock.return_value = now
                self.hass.states.async_set(
                    "sensor.test_grid", value, {"unit_of_measurement": "kW"},
                    timestamp=now.timestamp(),
                )
                await coordinator.async_refresh()
        day = coordinator.energy_costs.snapshot(now, UTC)["periods"]["today"]
        self.assertAlmostEqual(day["imported"], 1 / 24)
        self.assertAlmostEqual(day["exported"], 1 / 24)
        self.assertAlmostEqual(day["cost"], 0.20 / 24)
        self.assertTrue(day["estimated_grid"])

    async def test_cost_history_backup_restores_totals_to_a_new_installation(self):
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {
            "energy_costs": {
                "enabled": True,
                "fixed_buy_price": 0.3,
                "feed_price": 0.05,
            }
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        costs = self.hass.data[DOMAIN][entry.entry_id].energy_costs
        today = dt_util.now().date().isoformat()
        costs.data["days"][today] = {
            "priced": 60,
            "import_cost": 4,
            "feed_credit": 1,
            "reference_seconds": 60,
            "reference": 9,
            "reference_net": 3,
            "shift": 2,
            "comparisons": 1,
        }
        costs.data["archived"] = {"priced": 60, "import_cost": 8}
        costs.data["archived_months"] = {"2020-01": {"priced": 60, "import_cost": 8}}
        costs.data["first_archived_day"] = "2020-01-02"
        costs.data["starts"] = {
            today: {"measurement": today + "T00:00:00", "savings": today + "T00:01:00"}
        }
        stamp = dt_util.utcnow().timestamp()
        costs.data["events"] = [
            {
                "name": "Boiler",
                "actual": stamp,
                "reference": stamp,
                "energy": 1,
                "saved": 2,
            }
        ]
        connection = MagicMock()
        export = unwrap(websocket_export)
        msg = {"id": 1, "entry": entry.entry_id, "include_entities": True}
        export(self.hass, connection, msg)
        self.assertNotIn("cost_history", connection.send_result.call_args.args[1])
        export(self.hass, connection, {**msg, "include_cost_history": True})
        backup = connection.send_result.call_args.args[1]

        await self.hass.config_entries.async_remove(entry.entry_id)
        restored = await self.add_open_hems()
        revision = _snapshot(restored)["revision"]
        import_msg = {
            "id": 2,
            "entry": restored.entry_id,
            "revision": revision,
            "backup": backup,
        }
        unwrap(websocket_import)(self.hass, connection, import_msg)
        imported = connection.send_result.call_args.args[1]
        self.assertFalse(
            self.hass.data[DOMAIN][restored.entry_id].energy_costs.data["days"]
        )
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 3,
                "entry": restored.entry_id,
                "revision": revision,
                "confirmations": [],
                "configuration": {key: imported[key] for key in ("data", "options")},
                "cost_history": imported["cost_history"],
            },
        )
        connection.send_error.assert_not_called()
        self.assertEqual(self.get_state(restored, "sensor", "lifetime_cost"), "11.0")
        self.assertEqual(
            self.get_state(restored, "sensor", "lifetime_pv_saving"), "6.0"
        )
        self.assertEqual(
            self.get_state(restored, "sensor", "lifetime_shift_saving"), "2.0"
        )
        self.assertEqual(
            self.get_state(restored, "sensor", "lifetime_total_saving"), "unavailable"
        )
        self.assertTrue(await self.hass.config_entries.async_reload(restored.entry_id))
        restored_costs = self.hass.data[DOMAIN][restored.entry_id].energy_costs
        self.assertEqual(restored_costs.export_history(), backup["cost_history"])
        self.assertEqual(restored_costs.data["starts"], costs.data["starts"])

    async def test_energy_costs_are_configurable_persisted_and_visible(self):
        entry = await self.add_open_hems()
        draft = _snapshot(entry, self.hass)
        draft["options"]["workspace"] = {
            "energy_costs": {
                "enabled": True,
                "import_energy": "sensor.cost_import",
                "export_energy": "sensor.cost_export",
                "house_energy": "sensor.cost_house",
                "feed_price": 0.1,
                "fixed_buy_price": 0.25,
            }
        }
        config = draft["options"]["workspace"]["energy_costs"]
        config["export_energy"] = config["import_energy"]
        with self.assertRaisesRegex(vol.Invalid, "nur einmal"):
            _validated(entry, draft, [], self.hass)
        config["export_energy"] = "sensor.cost_export"

        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 1,
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": draft,
                "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        stamp = datetime(2026, 12, 12, 12, tzinfo=UTC)
        for index, meters in enumerate(((0, 0, 0), (2, 1, 4))):
            for key, value in zip(("import", "export", "house"), meters, strict=True):
                self.hass.states.async_set(
                    f"sensor.cost_{key}",
                    value,
                    {"unit_of_measurement": "kWh"},
                    timestamp=stamp.timestamp() + index * 30,
                )
            coordinator.energy_costs.update(
                stamp + timedelta(seconds=index * 30), None, UTC
            )
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        snapshot = overview_snapshot(coordinator, stamp + timedelta(seconds=30))
        self.assertAlmostEqual(
            snapshot["energy_costs"]["periods"]["today"]["cost"], 0.40
        )
        self.assertAlmostEqual(
            snapshot["energy_costs"]["periods"]["today"]["pv_saving"], 0.60
        )
        self.assertEqual(
            snapshot["energy_costs"]["periods"]["today"]["starts"]["savings"],
            "2026-12-12T12:00:00",
        )
        self.assertEqual(len(snapshot["groups"]["cost_meters"]), 3)

    async def test_contact_polarity_applies_to_input_rules_and_load_requests(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        request = "binary_sensor.test_request"
        self.hass.states.async_set(request, "off")
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {
            "points": [
                {
                    "id": "request",
                    "name": "Request",
                    "kind": "input",
                    "entity": request,
                    "active_on": False,
                },
            ],
            "permissions": [
                {
                    "id": "allow",
                    "name": "Enable",
                    "entity": request,
                    "state": "on",
                    "max_age": 120,
                },
            ],
        }
        core, options = _validated(entry, draft, [])
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        now = dt_util.utcnow()
        self.assertLess(blocked_priority(self.hass, coordinator.load.workspace, now), 0)
        self.assertEqual(
            blocked_priority(
                self.hass, coordinator.load.workspace, now + timedelta(minutes=3)
            ),
            10000,
        )
        workspace = {
            **coordinator.load.workspace,
            "rules": [
                {
                    "load": "heater",
                    "name": "Heat",
                    "enabled": True,
                    "priority": 1,
                    "action": "on",
                    "conditions": [
                        {
                            "source": "entity",
                            "entity": request,
                            "op": "eq",
                            "value": "on",
                        }
                    ],
                }
            ],
        }
        now = dt_util.utcnow()
        load = {"id": "heater", "request": request}
        self.assertEqual(
            decide(self.hass, workspace, load, now, now, None, False).action, "on"
        )
        snapshot = overview_snapshot(coordinator, now)
        rows = [row for group in snapshot["groups"].values() for row in group]
        self.assertEqual(
            next(row["value"] for row in rows if row.get("entity") == request), "on"
        )
        self.hass.states.async_set(request, "on")
        self.assertEqual(
            blocked_priority(self.hass, workspace, dt_util.utcnow()), 10000
        )
        self.assertEqual(
            decide(self.hass, workspace, load, now, now, None, False).reason,
            "missing_request",
        )
        self.hass.states.async_set(request, "unavailable")
        self.assertEqual(
            blocked_priority(self.hass, workspace, dt_util.utcnow()), 10000
        )
        self.assertEqual(
            decide(self.hass, workspace, load, now, now, None, False).reason,
            "missing_request",
        )

    async def test_forecast_solar_combines_existing_entries_and_tomorrow_hours(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        registry = entity_registry.async_get(self.hass)
        tomorrow = (dt_util.now() + timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        queries = []

        async def get_forecast(call):
            source = call.data["config_entry"]
            queries.append(source)
            wh = 1000 if source == "northeast" else 2200
            today = tomorrow - timedelta(days=1)
            return {"wh_period": {today.isoformat(): wh / 2, tomorrow.isoformat(): wh}}

        self.hass.services.async_register(
            "forecast_solar",
            "get_forecast",
            get_forecast,
            supports_response=SupportsResponse.ONLY,
        )
        forecasts = [
            {"id": "no", "name": "NO", "entry": "northeast"},
            {"id": "sw", "name": "SW", "entry": "southwest"},
        ]
        registered = {}
        for source, values in (
            ("northeast", (900, 12.5, 7000, 10000)),
            ("southwest", (1200, 19.25, 9000, 14000)),
        ):
            for key, value, unit in zip(
                (
                    "power_production_now",
                    "energy_production_today",
                    "energy_production_today_remaining",
                    "energy_production_tomorrow",
                ),
                values,
                ("W", "kWh", "Wh", "Wh"),
                strict=True,
            ):
                entity = registry.async_get_or_create(
                    "sensor",
                    "forecast_solar",
                    f"{source}_{key}",
                    suggested_object_id=f"{source}_{key}",
                ).entity_id
                registered[source, key] = entity
                self.hass.states.async_set(entity, value, {"unit_of_measurement": unit})

        draft = _snapshot(entry)
        draft["options"]["workspace"] = {
            "forecasts": forecasts,
            "points": [
                {
                    "id": "forecast-point",
                    "name": "Prognose NO",
                    "kind": "measurement",
                    "entity": registered["northeast", "power_production_now"],
                }
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.assertEqual(coordinator.data["forecast_power_now"], 2100)
        self.assertEqual(coordinator.data["forecast_remaining_today"], 16)
        self.assertEqual(coordinator.data["forecast_tomorrow"], 24)
        snapshot = overview_snapshot(coordinator, dt_util.utcnow())
        self.assertEqual(snapshot["pv_forecast"], {"today": 31.75, "tomorrow": 24})
        self.assertTrue(
            all(
                row.get("entity") not in registered.values()
                for rows in snapshot["groups"].values()
                for row in rows
            )
        )
        await coordinator.forecast._task
        self.assertEqual(
            coordinator.forecast.hourly_tomorrow,
            [{"start": tomorrow.isoformat(), "power_w": 3200}],
        )
        await coordinator.async_refresh()
        self.assertCountEqual(queries, ["northeast", "southwest"])
        self.assertEqual(
            coordinator.forecast.hourly[(tomorrow - timedelta(days=1)).astimezone(UTC)],
            1600,
        )
        previous_profile = list(coordinator.forecast.hourly_tomorrow)
        updated = coordinator.forecast.hourly_updated_at
        self.assertIsNotNone(updated)
        coordinator.forecast._refresh_at = None
        with patch.object(
            coordinator.forecast, "_get_hours", return_value={}
        ) as failed:
            await coordinator.async_refresh()
            await coordinator.forecast._task
            self.assertEqual(failed.await_count, 2)
        self.assertEqual(coordinator.forecast.hourly_tomorrow, previous_profile)
        self.assertEqual(coordinator.forecast.hourly_updated_at, updated)
        self.hass.states.async_set(
            registered["southwest", "energy_production_tomorrow"], "unavailable"
        )
        await coordinator.async_refresh()
        self.assertIsNone(coordinator.data["forecast_tomorrow"])
        self.assertEqual(
            overview_snapshot(coordinator, dt_util.utcnow())["pv_forecast"],
            {"today": 31.75, "tomorrow": None},
        )
        self.assertEqual(coordinator.forecast.hourly_tomorrow, [])

        forecasts.append(
            {
                "id": "duplicate",
                "name": "Duplicate",
                "power": registered["northeast", "power_production_now"],
            }
        )
        with self.assertRaisesRegex(vol.Invalid, "mehreren Quellen"):
            _validated(entry, draft, [], self.hass)

    async def test_manual_forecast_accepts_a_total_for_today_independently(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set(
            "sensor.custom_forecast_today", 0, {"unit_of_measurement": "kWh"}
        )
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {
            "forecasts": [
                {"id": "manual", "name": "PV", "today": "sensor.custom_forecast_today"}
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.assertEqual(
            overview_snapshot(coordinator, dt_util.utcnow())["pv_forecast"],
            {"today": 0, "tomorrow": None},
        )

    def get_state(self, entry, domain, key):
        registry = entity_registry.async_get(self.hass)
        entity_id = registry.async_get_entity_id(
            domain, DOMAIN, f"{entry.entry_id}_{key}"
        )
        return self.hass.states.get(entity_id).state

    async def refresh_at(self, entry, seconds):
        with patch.object(coordinator_module, "monotonic", return_value=seconds):
            await self.hass.data[DOMAIN][entry.entry_id].async_refresh()
        await self.hass.async_block_till_done()

    async def test_grid_baseload_runtime_and_registered_rule_sources(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        registry = entity_registry.async_get(self.hass)
        entities = _snapshot(entry, self.hass)["rule_estimate_entities"]
        self.assertEqual(
            set(entities), {"base_load", "load_profile", "profile_progress"}
        )
        registry.async_update_entity(
            entities["base_load"], new_entity_id="sensor.home_base"
        )
        await self.hass.async_block_till_done()
        states = self.hass.states
        for name, value in (("test_grid", -400), ("test_pv", 0), ("test_battery", 0)):
            states.async_set("sensor." + name, value, {"unit_of_measurement": "W"})
        states.async_set("sensor.soc", 55, {"unit_of_measurement": "%"})
        states.async_set(
            "select.mode", "hold", {"options": ["hold", "automatic", "charge_only"]}
        )
        states.async_set("switch.grid_charge", "off")
        workspace = {
            "island": {
                "mode": "off",
                "capacity_kwh": 10,
                "reserve_soc": 15,
                "efficiency": 100,
            },
            "battery_cycle": {
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.grid_charge",
            },
        }
        coordinator = await self.configure_review(
            entry, workspace, data={"battery_soc_entity": "sensor.soc"}
        )
        self.assertFalse(coordinator.load.supply.enabled)
        entities = _snapshot(entry, self.hass)["rule_estimate_entities"]
        self.assertEqual(entities["base_load"], "sensor.home_base")
        self.assertEqual(
            set(entities),
            {
                "base_load",
                "load_profile",
                "profile_progress",
                "runtime_base",
                "runtime_now",
                "runtime_profile",
                "runtime_dynamic",
                "runtime_current",
                "runtime_pv_energy",
                "runtime_reserve_soc",
                "battery_energy",
                "battery_efficiency",
                "inverter_efficiency",
            },
        )
        self.assertEqual(states.get(entities["runtime_profile"]).state, "unavailable")
        for key, value in (
            ("base_load", 400),
            ("runtime_base", 10),
            ("runtime_now", 10),
        ):
            self.assertAlmostEqual(float(states.get(entities[key]).state), value)
        view = overview_snapshot(coordinator, dt_util.utcnow())["supply"]
        self.assertEqual(view["runtime_reserve"], 15)
        self.assertEqual(view["base_load"], 400)
        self.assertAlmostEqual(view["runtime_base"], 10)
        workspace["battery_rules"] = [
            {
                "id": "base",
                "name": "Grundlast",
                "action": "mode",
                "target": "automatic",
                "enabled": True,
                "conditions": [
                    {
                        "source": "entity",
                        "entity": entities["base_load"],
                        "op": "lt",
                        "value": 450,
                    },
                    {
                        "source": "entity",
                        "entity": entities["runtime_base"],
                        "op": "gt",
                        "value": 8,
                    },
                ],
            }
        ]
        coordinator = await self.configure_review(entry, workspace)
        load = coordinator.load

        def preview():
            return load.preview(load.workspace, entry.options, dt_util.utcnow())[0]

        self.assertEqual(preview()["action"], "battery_mode")
        states.async_set("sensor.test_grid", "unavailable")
        await coordinator.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual(preview()["reason"], "rule_inputs_invalid")
        for key in (
            "base_load",
            "runtime_base",
            "runtime_now",
            "runtime_profile",
            "runtime_dynamic",
            "runtime_current",
            "runtime_pv_energy",
            "runtime_until",
        ):
            self.assertEqual(self.get_state(entry, "sensor", key), "unavailable")
        self.assertEqual(float(self.get_state(entry, "sensor", "profile_progress")), 0)
        self.assertEqual(float(self.get_state(entry, "sensor", "battery_energy")), 4)
        self.assertIsNone(
            overview_snapshot(coordinator, dt_util.utcnow())["supply"]["base_load"]
        )

    async def test_grid_runtime_needs_soc_and_keeps_zero_distinct_from_unknown(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        for key in ("test_grid", "test_battery", "test_pv"):
            self.hass.states.async_set("sensor." + key, 0, {"unit_of_measurement": "W"})
        coordinator = await self.configure_review(
            entry, {"island": {"capacity_kwh": 10}}
        )
        self.assertEqual(coordinator.data["base_load"], 0)
        self.assertIsNone(coordinator.data["runtime_now"])
        self.assertIsNone(coordinator.data["runtime_base"])
        self.assertEqual(float(self.get_state(entry, "sensor", "base_load")), 0)

    async def test_pv_sources_share_their_total_with_the_battery_and_overview(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, "pv_power_entity": "sensor.test_pv"}
        )
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        self.assertEqual(self.get_state(entry, "sensor", "pv_power"), "4000.0")
        pv2 = "sensor.test_pv2"
        self.hass.states.async_set(pv2, 1500, {"unit_of_measurement": "W"})
        self.hass.states.async_set(
            "sensor.total_kwh", 33, {"unit_of_measurement": "kWh"}
        )
        self.hass.states.async_set("sensor.test_soc", 55, {"unit_of_measurement": "%"})
        switch = "switch.fronius_grid_charge"
        mode = "select.fronius_mode"
        self.hass.states.async_set(switch, "off")
        self.hass.states.async_set(
            mode, "hold", {"options": ["hold", "charge_only", "discharge_only"]}
        )
        draft = _snapshot(entry)
        draft["data"].update(
            battery_soc_entity="sensor.test_soc", pv_power_entity=[pv2, pv2]
        )
        with self.assertRaisesRegex(vol.Invalid, "nur einmal"):
            _validated(entry, draft, [], self.hass)
        draft["data"]["pv_power_entity"] = ["sensor.total_kwh"]
        with self.assertRaisesRegex(vol.Invalid, "Leistungssensor"):
            _validated(entry, draft, [], self.hass)
        draft["data"]["pv_power_entity"] = ["sensor.test_pv", pv2]
        draft["options"] = {
            "workspace": {
                "battery_cycle": {
                    "enabled": True,
                    "mode_entity": mode,
                    "grid_charge_switch": switch,
                    "min_pv_w": 5000,
                    "stability_seconds": 0,
                }
            }
        }
        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 1,
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": draft,
                "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()
        self.assertEqual(self.get_state(entry, "sensor", "pv_power"), "5500.0")
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        snapshot = overview_snapshot(coordinator, dt_util.utcnow())
        summary = snapshot["summary"]
        self.assertEqual(summary["pv_power"], 5500)
        self.assertEqual(summary["pv_source_count"], 2)
        self.assertEqual(summary["grid_power"], -2400)
        self.assertEqual(summary["battery_power"], 200)
        self.assertEqual(summary["battery_soc"], 55)
        self.assertEqual(summary["house_load"], 3300)
        rows = snapshot["groups"]["pv"]
        self.assertEqual(
            [row["value"] for row in rows if row["role"] == "pv_power_total"], [5500.0]
        )
        self.assertCountEqual(
            [row["entity"] for row in rows if row["role"] == "pv_power"],
            ["sensor.test_pv", pv2],
        )

        @callback
        def select(call):
            self.hass.states.async_set(
                mode, call.data["option"], self.hass.states.get(mode).attributes
            )

        self.hass.services.async_register("select", "select_option", select)
        cycle = coordinator.load.battery_cycle
        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await self.refresh_at(entry, 5)
            await cycle._task
            self.assertEqual(self.hass.states.get(mode).state, "charge_only")
            self.hass.states.async_set(pv2, "unavailable")
            await self.refresh_at(entry, 10)
            await cycle._task
            self.assertEqual(self.get_state(entry, "sensor", "pv_power"), "unavailable")
            self.assertEqual(self.hass.states.get(mode).state, "hold")
            summary = overview_snapshot(coordinator, dt_util.utcnow())["summary"]
            self.assertIsNone(summary["pv_power"])
            self.assertIsNone(summary["house_load"])

    async def test_advisory_transitions(self):
        self.set_measurements(grid=2)
        events = []

        @callback
        def collect(event):
            events.append(event.data)

        self.hass.bus.async_listen(EVENT_ADVISORY, collect)
        entry = await self.add_open_hems(legacy=True)
        self.assertEqual(self.get_state(entry, "sensor", "available_power"), "4800.0")
        self.assertEqual(
            self.get_state(entry, "sensor", "forecast_remaining_today"), "12.5"
        )

        for seconds in range(0, 301, 5):
            await self.refresh_at(entry, seconds)
        self.assertEqual(
            self.get_state(entry, "binary_sensor", "washing_machine_recommended"), "off"
        )
        self.assertEqual(events, [])

        self.set_measurements(grid=2.4)
        with patch.object(
            persistent_notification,
            "async_create",
            wraps=persistent_notification.async_create,
        ) as create_notification:
            for seconds in range(305, 606, 5):
                await self.refresh_at(entry, seconds)
        create_notification.assert_called_once()
        notification_id = f"open_hems_washing_machine_{entry.entry_id}"
        self.assertEqual(
            create_notification.call_args.kwargs["notification_id"], notification_id
        )
        self.assertEqual(
            self.get_state(entry, "sensor", "measured_pv_surplus"), "2200.0"
        )
        self.assertEqual(
            self.get_state(entry, "binary_sensor", "washing_machine_recommended"), "on"
        )
        self.assertEqual([event["recommended"] for event in events], [True])

        self.hass.states.async_set("sensor.test_battery", "unavailable")
        with patch.object(
            persistent_notification,
            "async_dismiss",
            wraps=persistent_notification.async_dismiss,
        ) as dismiss_notification:
            await self.refresh_at(entry, 610)
        dismiss_notification.assert_called_once_with(self.hass, notification_id)
        self.assertEqual(
            self.get_state(entry, "sensor", "measured_pv_surplus"), "unavailable"
        )
        self.assertEqual(self.get_state(entry, "sensor", "house_load"), "unavailable")
        self.assertEqual(
            self.get_state(entry, "binary_sensor", "washing_machine_recommended"), "off"
        )
        self.assertEqual([event["recommended"] for event in events], [True, False])

    async def test_reconfigure_removes_optional_mapping_and_keeps_entity_ids(self):
        self.set_measurements()
        entry = await self.add_open_hems(legacy=True)
        flow = self.hass.config_entries.flow
        form = await flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
        )
        updated_data = {
            key: value
            for key, value in _BASE_DATA.items()
            if key != "battery_power_entity"
        }
        result = await flow.async_configure(form["flow_id"], updated_data)
        await self.hass.async_block_till_done()
        self.assertEqual(result["reason"], "reconfigure_successful")
        self.assertNotIn("battery_power_entity", entry.data)
        for key in set(_LEGACY_DATA) - set(_BASE_DATA):
            self.assertEqual(entry.data[key], _LEGACY_DATA[key])
        self.assertEqual(entry.state, ConfigEntryState.LOADED)
        self.assertEqual(
            self.get_state(entry, "sensor", "forecast_remaining_today"), "12.5"
        )

    async def test_upgrade_removes_legacy_switch_and_retires_old_notification(self):
        self.set_measurements()
        actuator = "input_boolean.test_legacy_override"
        self.hass.states.async_set(actuator, "on")
        legacy_data = {
            **_LEGACY_DATA,
            "ew_lock_entity": "binary_sensor.test_lock",
            "ew_active_on": False,
            "ew_load_power_w": 2000,
            "ew_auto_override": True,
            "ew_override_actuator_entity": actuator,
            "ew_release_grace_s": 20,
            "ew_max_grid_import_w": 200,
            "ew_max_battery_discharge_w": 200,
        }
        entry = ConfigEntry(
            domain=DOMAIN,
            title="Open HEMS",
            version=1,
            minor_version=1,
            source="user",
            data=legacy_data,
            options={},
            unique_id=None,
            discovery_keys=MappingProxyType({}),
            subentries_data=None,
        )
        registry = entity_registry.async_get(self.hass)
        diagnostic = registry.async_get_or_create(
            "sensor", DOMAIN, f"{entry.entry_id}_ew_override_window_progress"
        ).entity_id
        with patch.object(persistent_notification, "async_dismiss") as dismiss:
            await self.hass.config_entries.async_add(entry)
        dismiss.assert_any_call(self.hass, "open_hems_washing_machine")
        self.assertEqual(entry.state, ConfigEntryState.LOADED)
        self.assertEqual(entry.version, 7)
        self.assertEqual(entry.data, _LEGACY_DATA)
        self.assertEqual(self.hass.states.get(actuator).state, "on")
        self.assertIsNone(registry.async_get(diagnostic))
        workspace = self.hass.data[DOMAIN][entry.entry_id].load.workspace
        self.assertEqual(
            workspace["input_polarities"]["binary_sensor.test_lock"], False
        )
        self.assertEqual(workspace["permissions"][0]["state"], "off")
        self.assertLess(blocked_priority(self.hass, workspace, dt_util.utcnow()), 0)
        self.hass.states.async_set("binary_sensor.test_lock", "off")
        self.assertEqual(blocked_priority(self.hass, workspace, dt_util.utcnow()), 1000)

    async def test_adjacent_battery_priorities_survive_another_save(self):
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.grid_charge",
                "pv_release": "none",
                "priority": 1,
                "rule_priority": -1,
            },
            "permissions": [
                {
                    "id": "lower",
                    "name": "Unten",
                    "entity": "binary_sensor.missing",
                    "priority": 0,
                }
            ],
            "battery_rules": [
                {
                    "id": "mode",
                    "name": "Automatik",
                    "action": "mode",
                    "target": "automatic",
                    "priority": 1,
                    "enabled": True,
                }
            ],
        }
        _, draft["options"] = _validated(
            entry, draft, [], self.hass, preparing_import=True
        )
        _, options = _validated(entry, draft, [], self.hass)
        workspace = options["workspace"]
        self.assertEqual(battery_rule(workspace, "reserve")["priority"], 0.5)
        self.assertEqual(battery_rule(workspace, "charge_limit")["priority"], 0.5)
        load = self.hass.data[DOMAIN][entry.entry_id].load
        self.hass.states.async_set("sensor.soc", 45, {"unit_of_measurement": "%"})
        rows = load.preview(workspace, options, dt_util.utcnow(), core=draft["data"])
        self.assertEqual(rows[0]["action"], "battery_mode")
        self.assertEqual(rows[1]["action"], "battery_reserve")
        self.assertEqual(rows[2]["action"], "battery_charge_limit")
        self.assertEqual(rows[0]["effective_mode"], "automatic")

    async def test_battery_input_order_survives_migration_import_and_reload(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        states = self.hass.states
        states.async_set("sensor.soc", 40, {"unit_of_measurement": "%"})
        states.async_set("switch.grid_charge", "off")
        selector = {"options": ["hold", "charge_only", "automatic"]}
        states.async_set("select.mode", "hold", selector)

        @callback
        def select(call):
            states.async_set("select.mode", call.data["option"], selector)

        self.hass.services.async_register("select", "select_option", select)
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.grid_charge",
                "pv_release": "none",
            },
            "permissions": [
                {
                    "id": "upper",
                    "name": "Oben",
                    "entity": "binary_sensor.upper",
                    "priority": 1,
                    "max_age": 30,
                },
                {
                    "id": "lower",
                    "name": "Unten",
                    "entity": "binary_sensor.lower",
                    "priority": 0,
                },
            ],
            "battery_rules": [
                {
                    "id": "mode",
                    "name": "Automatik",
                    "action": "mode",
                    "target": "automatic",
                    "priority": 10,
                    "enabled": True,
                }
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        # Recreate a v5 save with no explicit cycle position and a threshold of 1.
        options["workspace"]["battery_cycle"] = {
            **draft["options"]["workspace"]["battery_cycle"],
            "priority": 1,
            "after_upper_soc_mode": "automatic",
        }
        options["workspace"]["battery_rules"] = [
            battery_rule(options["workspace"], "mode")
        ]
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
        self.hass.config_entries.async_update_entry(
            entry, version=5, data=core, options=options
        )
        self.assertTrue(await self.hass.config_entries.async_setup(entry.entry_id))
        self.assertEqual(entry.version, 7)
        saved = _snapshot(entry)["options"]["workspace"]
        self.assertNotIn("priority", saved["battery_cycle"])
        self.assertEqual(battery_rule(saved, "charge_limit")["priority"], 1)
        self.assertEqual(saved["permissions"], options["workspace"]["permissions"])
        self.assertEqual(battery_rule(saved, "mode")["priority"], 1)

        connection = MagicMock()
        unwrap(websocket_import)(
            self.hass,
            connection,
            {
                "id": 1,
                "entry": entry.entry_id,
                "revision": _snapshot(entry)["revision"],
                "backup": {
                    "format": "open_hems",
                    "version": 1,
                    "configuration": {"data": core, "options": options},
                },
            },
        )
        connection.send_error.assert_not_called()
        imported = connection.send_result.call_args.args[1]["options"]["workspace"]
        self.assertEqual(imported, saved)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        load = self.hass.data[DOMAIN][entry.entry_id].load
        cycle = load.battery_cycle

        async def check(now, blocked):
            row = load.preview(saved, entry.options, now)[0]
            self.assertEqual(row["priority"], 1)
            self.assertEqual(row["action"], "blocked" if blocked else "battery_reserve")
            cycle.update(
                now, block_priority=load._input_block_priority(now), grid_block=None
            )
            if cycle._task:
                await cycle._task
            self.assertIsNone(cycle.mode_rule)
            self.assertEqual(
                states.get("select.mode").state, "hold" if blocked else "charge_only"
            )
            if blocked:
                self.assertEqual(row["reason"], "input_permission")
                self.assertEqual(cycle.status, row["reason"])

        await check(dt_util.utcnow(), True)
        states.async_set("binary_sensor.upper", "on")
        await check(dt_util.utcnow(), False)  # The missing lower input has no effect.
        await check(dt_util.utcnow() + timedelta(seconds=31), True)

    async def test_migration_removes_legacy_efficiency_and_keeps_battery_settings(self):
        entry = await self.add_open_hems()
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
        workspace = {
            "profiles": [{"id": "old", "kind": "heating"}],
            "groups": [{"id": "heating", "name": "Heizung"}],
            "battery_cycle": {"upper_soc": 80, "after_upper_soc_mode": "automatic"},
        }
        self.hass.config_entries.async_update_entry(
            entry,
            version=3,
            options={
                "inverter": {"ac_power": "sensor.test_ac"},
                "battery": {"source": "signed_power"},
                "heating": {"room_temperature": "sensor.test_room"},
                "workspace": workspace,
            },
        )
        registry = entity_registry.async_get(self.hass)
        old = registry.async_get_or_create(
            "sensor", DOMAIN, f"{entry.entry_id}_heating_cop"
        ).entity_id
        stores = [
            Store(self.hass, 1, f"{DOMAIN}.{key}.efficiency")
            for key in (entry.entry_id, f"{entry.entry_id}.old")
        ]
        for store in stores:
            await store.async_save({"sample": 4})
        self.assertTrue(await self.hass.config_entries.async_setup(entry.entry_id))
        self.assertEqual(entry.version, 7)
        self.assertNotIn("inverter", entry.options)
        self.assertNotIn("battery", entry.options)
        self.assertNotIn("heating", entry.options)
        saved = entry.options["workspace"]
        self.assertNotIn("profiles", saved)
        self.assertEqual(saved["groups"], workspace["groups"])
        self.assertEqual(
            battery_rule(saved, "charge_limit")["after_upper_soc_mode"], "automatic"
        )
        self.assertFalse(any(rule["enabled"] for rule in saved["battery_rules"]))
        self.assertIsNone(registry.async_get(old))
        for store in stores:
            self.assertIsNone(await store.async_load())

    async def test_formula_saves_as_sensor_updates_and_becomes_unavailable(self):
        entry = await self.add_open_hems()
        self.hass.states.async_set(
            "sensor.room_end", 21.3, {"unit_of_measurement": "°C"}
        )
        self.hass.states.async_set(
            "sensor.room_start", 19.5, {"unit_of_measurement": "°C"}
        )
        self.hass.states.async_set(
            "sensor.heating_energy", 2.4, {"unit_of_measurement": "kWh"}
        )
        formula = {
            "id": "heat",
            "name": "Heizwirkung",
            "unit": "K/kWh",
            "decimals": 0,
            "tokens": [
                {"kind": "operator", "value": "("},
                {"kind": "entity", "entity": "sensor.room_end"},
                {"kind": "operator", "value": "-"},
                {"kind": "entity", "entity": "sensor.room_start"},
                {"kind": "operator", "value": ")"},
                {"kind": "operator", "value": "/"},
                {"kind": "entity", "entity": "sensor.heating_energy"},
            ],
        }
        draft = _snapshot(entry, self.hass)
        draft["options"]["workspace"] = {"formulas": [formula]}
        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 1,
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": draft,
                "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()
        await self.hass.async_block_till_done()
        self.assertAlmostEqual(
            float(self.get_state(entry, "sensor", "formula_heat")), 0.75
        )
        registry = entity_registry.async_get(self.hass)
        entity = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_formula_heat"
        )
        self.assertEqual(
            self.hass.states.get(entity).attributes["unit_of_measurement"], "K/kWh"
        )
        self.assertEqual(
            registry.async_get(entity).options["sensor"]["suggested_display_precision"],
            0,
        )
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        rows = overview_snapshot(coordinator, dt_util.utcnow())["groups"]["efficiency"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            (rows[0]["role"], rows[0]["name"], rows[0]["decimals"], rows[0]["unit"]),
            ("formula", "Heizwirkung", 0, "K/kWh"),
        )
        self.assertAlmostEqual(rows[0]["value"], 0.75)
        formula["tokens"][-1] = {"kind": "entity", "entity": entity}
        with self.assertRaisesRegex(vol.Invalid, "ursprünglichen Messentitäten"):
            _validated(entry, draft, [], self.hass)

        self.hass.states.async_set("sensor.heating_energy", 0)
        await self.hass.data[DOMAIN][entry.entry_id].async_refresh()
        self.assertEqual(self.get_state(entry, "sensor", "formula_heat"), "unavailable")
        rows = overview_snapshot(coordinator, dt_util.utcnow())["groups"]["efficiency"]
        self.assertIsNone(rows[0]["value"])
        self.assertEqual(rows[0]["status"], "formula_division_by_zero")
        self.hass.states.async_set("sensor.heating_energy", 3.6)
        await self.hass.data[DOMAIN][entry.entry_id].async_refresh()
        self.assertAlmostEqual(
            float(self.get_state(entry, "sensor", "formula_heat")), 0.5
        )

        updated = _snapshot(entry, self.hass)
        updated["options"]["workspace"]["formulas"] = []
        connection.reset_mock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 2,
                "entry": entry.entry_id,
                "revision": updated["revision"],
                "configuration": updated,
                "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()
        self.assertIsNone(registry.async_get(entity))

    async def test_grid_limit_takes_priority_over_tariff_and_wallbox(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        flow = self.hass.config_entries.options
        options = {
            "grid_limits": {
                "l1": "sensor.mains_l1",
                "l2": "sensor.mains_l2",
                "l3": "sensor.mains_l3",
                "fuse_a": 25,
                "shed_switches": ["switch.sheddable"],
            },
            "wallbox": {
                "enable_switch": "switch.ev",
                "current_number": "number.ev_limit",
                "request": "binary_sensor.ev_requested",
                "ev_l1": "sensor.ev_l1",
            },
            "tariff": {
                "price_source": "sensor.prices",
            },
        }
        form = await flow.async_init(entry.entry_id)
        result = await flow.async_configure(form["flow_id"], options)
        self.assertEqual(result["errors"], {"base": "grid_control"})
        options["grid_limits"]["import_positive"] = True
        result = await flow.async_configure(form["flow_id"], options)
        self.assertEqual(result["type"], "create_entry")
        await self.hass.async_block_till_done()
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
        previous = dict(entry.options)
        previous["tariff"] = {**previous["tariff"], "switches": ["switch.heater"], "start_current_a": 3}
        previous["wallbox"] = {**previous["wallbox"], "follow_tariff": True}
        self.hass.config_entries.async_update_entry(entry, options=previous, version=4)
        self.assertTrue(await self.hass.config_entries.async_setup(entry.entry_id))
        self.assertEqual(entry.version, 7)
        self.assertNotIn("switches", entry.options["tariff"])
        migrated = entry.options["workspace"]
        load, = migrated["loads"]
        self.assertEqual(load["switch"], "switch.heater")
        self.assertTrue(all(phase["maximum"] == 3 for phase in load["phases"]))
        heater, wallbox = migrated["rules"]
        self.assertEqual(heater["load"], load["id"])
        self.assertEqual(heater["conditions"], [{"source": "window", "op": "eq", "value": "on"}])
        self.assertEqual(wallbox["load"], WALLBOX_RULE_TARGET)
        self.assertEqual(wallbox["conditions"], heater["conditions"])
        self.assertNotIn("follow_tariff", entry.options["wallbox"])

        calls = []

        @callback
        def switch_on(call):
            entity = call.data["entity_id"]
            calls.append(("on", entity))
            self.hass.states.async_set(entity, "on")

        @callback
        def switch_off(call):
            entity = call.data["entity_id"]
            calls.append(("off", entity))
            self.hass.states.async_set(entity, "off")

        @callback
        def set_value(call):
            calls.append(("number", call.data["value"]))
            self.hass.states.async_set(
                "number.ev_limit",
                call.data["value"],
                {"unit_of_measurement": "A", "min": 6, "max": 16, "step": 1},
            )

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            self.hass.services.async_register("switch", "turn_on", switch_on)
            self.hass.services.async_register("switch", "turn_off", switch_off)
            self.hass.services.async_register("number", "set_value", set_value)
            self.hass.states.async_set("binary_sensor.test_lock", "off")
            self.hass.states.async_set("binary_sensor.ev_requested", "on")
            self.hass.states.async_set("switch.ev", "on")
            self.hass.states.async_set("switch.sheddable", "on")
            self.hass.states.async_set(
                "number.ev_limit",
                "16",
                {"unit_of_measurement": "A", "min": 6, "max": 16, "step": 1},
            )

            hour = timedelta(hours=1)
            first = dt_util.start_of_local_day()
            now = first + hour
            self.hass.states.async_set("switch.heater", "off", timestamp=now.timestamp())
            slots = [
                {
                    "start": (first + index * hour).isoformat(),
                    "end": (first + (index + 1) * hour).isoformat(),
                    "price": 0.12 if index < 2 else 0.30,
                }
                for index in range(24)
            ]

            def publish_currents(at, currents):
                for phase, current in zip(("l1", "l2", "l3"), currents, strict=True):
                    self.hass.states.async_set(
                        f"sensor.mains_{phase}",
                        current,
                        {"unit_of_measurement": "A"},
                        timestamp=at.timestamp(),
                    )
                self.hass.states.async_set(
                    "binary_sensor.test_lock", "off", timestamp=at.timestamp()
                )
                self.hass.states.async_set(
                    "sensor.prices",
                    "updated",
                    {"prices": slots},
                    timestamp=at.timestamp(),
                )
                self.hass.states.async_set(
                    "sensor.ev_l1",
                    10,
                    {"unit_of_measurement": "A"},
                    timestamp=at.timestamp(),
                )

            with patch.object(coordinator_module, "dt_util") as clock:
                clock.utcnow.return_value = now
                publish_currents(now, (22, 17, 11))
                await self.refresh_at(entry, 10)
                self.assertIn(("number", 11), calls)
                self.assertNotIn(("on", "switch.heater"), calls)

                later = now + timedelta(seconds=5)
                clock.utcnow.return_value = later
                publish_currents(later, (26, 16, 11))
                await self.refresh_at(entry, 15)
                self.assertEqual(
                    self.get_state(entry, "binary_sensor", "service_overload"), "on"
                )
                self.assertEqual(
                    self.get_state(entry, "sensor", "service_max_current"), "26.0"
                )
                self.assertIn(("off", "switch.ev"), calls)
                self.assertIn(("off", "switch.sheddable"), calls)
                self.assertEqual(
                    self.get_state(entry, "sensor", "current_tariff"), "0.12"
                )

                later += timedelta(seconds=5)
                clock.utcnow.return_value = later
                publish_currents(later, (17, 16, 11))
                await self.refresh_at(entry, 20)
                self.assertIn(("on", "switch.heater"), calls)
                self.assertNotIn(("on", "switch.ev"), calls)
                self.assertEqual(
                    self.get_state(entry, "binary_sensor", "tariff_window_active"), "on"
                )

                clock.utcnow.return_value = later + timedelta(seconds=30)
                self.hass.states.async_set(
                    "sensor.mains_l1",
                    27,
                    {"unit_of_measurement": "A"},
                    timestamp=clock.utcnow.return_value.timestamp(),
                )
                self.hass.states.async_set("switch.sheddable", "on")
                await self.refresh_at(entry, 50)
                self.assertEqual(
                    self.get_state(entry, "binary_sensor", "service_overload"), "on"
                )
                self.assertEqual(calls.count(("off", "switch.sheddable")), 2)
                self.assertIn(("off", "switch.heater"), calls)
                self.assertEqual(
                    self.get_state(entry, "sensor", "service_max_current"),
                    "unavailable",
                )

    async def test_tariff_api_reads_fresh_prices_and_expires_the_last_response(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        url = "https://example.test/tariff"
        source = TariffSource(self.hass, entry, {"price_url": url})
        start = dt_util.utcnow()
        end = start + timedelta(hours=1)
        payload = {
            "prices": [
                {"start": start.isoformat(), "end": end.isoformat(), "price": -0.015}
            ]
        }

        async def body():
            yield json.dumps(payload).encode()

        session = MagicMock()
        response = MagicMock(status=200)
        session.get.return_value.__aenter__.return_value = response
        response.content.iter_chunked.return_value = body()
        with (
            patch(
                "custom_components.open_hems.tariff_source.async_get_clientsession",
                return_value=session,
            ),
            patch.object(ConfigEntry, "async_create_background_task") as background,
        ):
            self.assertEqual(source.read(start), ())
            await background.call_args.args[1]
            session.get.assert_called_once()
            self.assertEqual(session.get.call_args.args, (url,))
            self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
            self.assertEqual(source.read(start + timedelta(minutes=1))[0].price, -0.015)

            response.status = 503
            with self.assertLogs(
                "custom_components.open_hems.tariff_source", "WARNING"
            ):
                self.assertEqual(
                    source.read(start + timedelta(minutes=6))[0].price, -0.015
                )
                await background.call_args.args[1]
            self.assertEqual(source.read(start + timedelta(minutes=31)), ())
            background.call_args.args[1].close()

    async def test_overview_reserve_uses_the_tightest_phase_and_current_rows(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        options = self.hass.config_entries.options
        form = await options.async_init(entry.entry_id)
        result = await options.async_configure(
            form["flow_id"],
            {
                "grid_limits": {
                    "l1": "sensor.mains_l1",
                    "l2": "sensor.mains_l2",
                    "l3": "sensor.mains_l3",
                    "fuse_a": 25,
                    "reserve_a": 2,
                    "import_positive": True,
                },
            },
        )
        self.assertEqual(result["type"], "create_entry")
        await self.hass.async_block_till_done()
        coordinator = self.hass.data[DOMAIN][entry.entry_id]

        for phase, current in (("l1", 25), ("l2", 0), ("l3", 0)):
            self.hass.states.async_set(
                f"sensor.mains_{phase}", current, {"unit_of_measurement": "A"}
            )
        summary = overview_snapshot(coordinator, dt_util.utcnow())["summary"]
        self.assertEqual(summary["reserve_percent"], 0)
        self.assertEqual(
            summary["phase_reserve_percent"], {"l1": 0, "l2": 100, "l3": 100}
        )
        self.assertEqual(coordinator.load.limit, 23)

        self.hass.states.async_set(
            "sensor.mains_l1", 0.873, {"unit_of_measurement": "A"}
        )
        self.hass.states.async_set(
            "sensor.mains_l2", 0.379, {"unit_of_measurement": "A"}
        )
        self.hass.states.async_set(
            "sensor.mains_l3", -2368, {"unit_of_measurement": "mA"}
        )
        summary = overview_snapshot(coordinator, dt_util.utcnow())["summary"]
        self.assertEqual(
            summary["phase_current_a"], {"l1": 0.873, "l2": 0.379, "l3": -2.368}
        )
        self.assertAlmostEqual(summary["reserve_percent"], 90.528)
        self.assertEqual(
            summary["reserve_percent"], summary["phase_reserve_percent"]["l3"]
        )

        now = dt_util.utcnow()
        self.hass.states.async_set(
            "sensor.mains_l3",
            -26000,
            {"unit_of_measurement": "mA"},
            timestamp=now.timestamp(),
        )
        self.assertEqual(
            overview_snapshot(coordinator, now)["summary"]["reserve_percent"], -4
        )
        incomplete = overview_snapshot(coordinator, now + timedelta(seconds=20))[
            "summary"
        ]
        self.assertIsNone(incomplete["reserve_percent"])
        self.assertIsNone(incomplete["phase_reserve_percent"]["l3"])
        self.assertIsNone(incomplete["phase_current_a"]["l3"])

    async def test_overview_lists_mapped_points_and_distinguishes_commands_from_feedback(
        self,
    ):
        self.set_measurements()
        entry = await self.add_open_hems()
        flow = self.hass.config_entries.options
        form = await flow.async_init(entry.entry_id)
        result = await flow.async_configure(
            form["flow_id"],
            {
                "grid_limits": {
                    "l1": "sensor.mains",
                    "import_positive": True,
                    "shed_switches": ["switch.sheddable"],
                },
            },
        )
        self.assertEqual(result["type"], "create_entry")
        await self.hass.async_block_till_done()

        self.hass.states.async_set("switch.sheddable", "on")
        self.hass.states.async_set(
            "sensor.mains",
            22,
            {"unit_of_measurement": "A"},
            timestamp=(dt_util.utcnow() - timedelta(seconds=35)).timestamp(),
        )

        @callback
        def turn_off(call):
            # A successful service request does not guarantee a state change.
            pass

        self.hass.services.async_register("switch", "turn_off", turn_off)
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        await coordinator.load._switch("switch.sheddable", enable=False)
        at = dt_util.utcnow()
        snapshot = overview_snapshot(coordinator, at)
        current, switch = snapshot["groups"]["mains"]
        self.assertEqual(current["status"], "stale")
        self.assertEqual(switch["value"], "on")
        self.assertEqual(switch["command"]["target"], "off")
        self.assertEqual(switch["command"]["status"], "pending")

        self.hass.states.async_set(
            "sensor.mains",
            -26000,
            {"unit_of_measurement": "mA"},
            timestamp=at.timestamp(),
        )
        snapshot = overview_snapshot(coordinator, at)
        self.assertEqual(snapshot["groups"]["mains"][0]["status"], "phase_overload")
        self.assertIn("overload", snapshot["notices"])

        at += timedelta(seconds=20)
        with patch(
            "custom_components.open_hems.load_controller.dt_util.utcnow",
            return_value=at,
        ):
            await coordinator.load._switch("switch.sheddable", enable=False)
        switch = overview_snapshot(coordinator, at)["groups"]["mains"][1]
        self.assertEqual(switch["command"]["status"], "unconfirmed")
        self.hass.states.async_set("switch.sheddable", "off")
        switch = overview_snapshot(coordinator, at)["groups"]["mains"][1]
        self.assertEqual(switch["command"]["status"], "confirmed")
        self.hass.states.async_set("switch.sheddable", "on")
        switch = overview_snapshot(coordinator, at)["groups"]["mains"][1]
        self.assertEqual(switch["command"]["status"], "changed")

        self.hass.services.async_remove("switch", "turn_off")
        with self.assertLogs("custom_components.open_hems.load_controller", "WARNING"):
            await coordinator.load._switch("switch.sheddable", enable=False)
        switch = overview_snapshot(coordinator, at)["groups"]["mains"][1]
        self.assertEqual(switch["command"]["status"], "command_failed")

        panels = self.hass.data[frontend.DATA_PANELS]
        self.assertTrue(panels["open-hems"].require_admin)
        connection = MagicMock()
        connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            websocket_overview(self.hass, connection, {"id": 29})
        connection.user.is_admin = True
        websocket_overview(self.hass, connection, {"id": 29})
        self.assertEqual(connection.send_result.call_args.args[0], 29)
        self.assertEqual(
            connection.send_result.call_args.args[1][0]["title"], "Open HEMS"
        )
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
        self.assertIn("open-hems", panels)
        await self.hass.config_entries.async_remove(entry.entry_id)
        self.assertNotIn("open-hems", panels)

    async def test_discharge_profile_errors_identify_the_field_and_preserve_settings(
        self,
    ):
        entry = await self.add_open_hems()
        saved = _snapshot(entry)
        draft = _snapshot(entry)
        profiles = [{"id": "night", "name": "Nacht", "watts": 300}]
        draft["options"]["workspace"] = {
            "battery_cycle": {"discharge_profiles": profiles}
        }
        msg = {
            "id": 1,
            "entry": entry.entry_id,
            "configuration": draft,
            "confirmations": [],
        }
        connection = MagicMock()
        for position, invalid, field in (
            (1, {"name": ""}, "name"),
            (2, {"name": "  ", "watts": 400}, "name"),
            (2, {"watts": 400}, "name"),
            (2, {"name": "x" * 101, "watts": 400}, "name"),
            (2, {"name": "Tag"}, "watts"),
            (2, {"name": "Tag", "watts": 0}, "watts"),
            (2, {"name": "Tag", "watts": 1000001}, "watts"),
        ):
            with self.subTest(position=position, invalid=invalid):
                profiles.insert(position - 1, {"id": "day", **invalid})
                connection.reset_mock()
                unwrap(websocket_preview)(
                    self.hass, connection, {**msg, "condition_checks": []}
                )
                preview = connection.send_result.call_args.args[1]
                self.assertIn(f"Entladeprofil {position}", preview["error"])
                self.assertNotIn("discharge_profiles", preview["error"])
                self.assertEqual(preview["rows"], [])
                await unwrap(websocket_save)(
                    self.hass, connection, {**msg, "revision": saved["revision"]}
                )
                connection.send_error.assert_called_once_with(
                    1,
                    "invalid_config",
                    preview["error"],
                    translation_domain=DOMAIN,
                    translation_key=f"discharge_profile_{field}",
                    translation_placeholders={"profile": str(position)},
                )
                self.assertEqual(
                    preview["translation_key"], f"discharge_profile_{field}"
                )
                self.assertEqual(
                    preview["translation_placeholders"], {"profile": str(position)}
                )
                self.assertEqual(_snapshot(entry), saved)
                profiles.pop(position - 1)

        profiles.append({"id": "day", "name": "Tag", "watts": 400})
        connection.reset_mock()
        await unwrap(websocket_save)(
            self.hass, connection, {**msg, "revision": saved["revision"]}
        )
        connection.send_error.assert_not_called()
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        unwrap(websocket_get)(self.hass, connection, {"id": 2, "entry": entry.entry_id})
        loaded = connection.send_result.call_args.args[1]
        self.assertEqual(
            loaded["options"]["workspace"]["battery_cycle"]["discharge_profiles"],
            profiles,
        )

    async def test_settings_backup_restores_saved_configuration_only_on_save(self):
        entry = await self.add_open_hems()
        initial = _snapshot(entry)
        draft = _snapshot(entry)
        draft["data"]["notify_enabled"] = False
        draft["options"] = {
            "grid_limits": {"fuse_a": 32},
            "workspace": {
                "groups": [{"id": "pv", "name": "PV-Anlage"}],
                "formulas": [
                    {
                        "id": "yield",
                        "name": "Ertrag",
                        "group": "pv",
                        "unit": "kWh",
                        "decimals": 3,
                        "tokens": [{"kind": "number", "value": 12.345}],
                    }
                ],
            },
        }
        save = unwrap(websocket_save)
        load_backup = unwrap(websocket_import)
        connection = MagicMock()

        async def save_draft(configuration, revision):
            connection.reset_mock()
            await save(
                self.hass,
                connection,
                {
                    "id": 1,
                    "entry": entry.entry_id,
                    "revision": revision,
                    "configuration": configuration,
                    "confirmations": [],
                },
            )
            connection.send_error.assert_not_called()
            return connection.send_result.call_args.args[1]

        saved = await save_draft(draft, initial["revision"])
        backup = {
            "format": "open_hems",
            "version": 1,
            "configuration": {key: saved[key] for key in ("data", "options")},
        }
        reset = await save_draft(initial, saved["revision"])
        self.assertNotIn("notify_enabled", reset["data"])
        self.assertEqual(reset["options"]["workspace"]["formulas"], [])

        msg = {
            "id": 2,
            "entry": entry.entry_id,
            "revision": saved["revision"],
            "backup": backup,
        }
        connection.reset_mock()
        load_backup(self.hass, connection, msg)
        self.assertEqual(connection.send_error.call_args.args[1], "conflict")

        msg["revision"] = reset["revision"]
        connection.reset_mock()
        load_backup(self.hass, connection, msg)
        connection.send_error.assert_not_called()
        imported = connection.send_result.call_args.args[1]
        self.assertEqual(imported["revision"], reset["revision"])
        self.assertEqual(_snapshot(entry, self.hass), reset)
        self.assertEqual(imported["options"], saved["options"])
        self.assertEqual(imported["data"], saved["data"])

        restored = await save_draft(imported, imported["revision"])
        self.assertEqual(restored["revision"], saved["revision"])
        self.assertAlmostEqual(
            float(self.get_state(entry, "sensor", "formula_yield")), 12.345
        )

        backup["configuration"]["options"] = {
            "workspace": {"groups": [{"name": "Missing ID"}]}
        }
        msg["revision"] = restored["revision"]
        connection.reset_mock()
        load_backup(self.hass, connection, msg)
        connection.send_result.assert_not_called()
        self.assertEqual(connection.send_error.call_args.args[1], "invalid_config")
        self.assertEqual(_snapshot(entry, self.hass), restored)

    async def test_portable_settings_rebind_shared_entities_and_discard_one_setting(
        self,
    ):
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["pv_power_entity"] = ["sensor.original_pv"]
        draft["options"] = {
            "grid_limits": {"l1": "sensor.original_grid", "import_positive": True},
            "workspace": {
                "loads": [
                    {
                        "id": "heat",
                        "name": "Boiler",
                        "switch": "switch.old_boiler",
                        "phases": [{"phase": "l1", "maximum": 6}],
                    },
                ],
                "rules": [
                    {
                        "id": "heat",
                        "name": "PV-Überschuss",
                        "load": "heat",
                        "action": "on",
                        "conditions": [
                            {
                                "source": "entity",
                                "entity": "sensor.original_pv",
                                "op": "ge",
                                "value": 1500,
                            }
                        ],
                    },
                ],
                "formulas": [
                    {
                        "id": "pv",
                        "name": "PV",
                        "tokens": [{"kind": "entity", "entity": "sensor.original_pv"}],
                    },
                ],
            },
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        saved = _snapshot(entry)

        connection = MagicMock()
        export = unwrap(websocket_export)
        export(
            self.hass,
            connection,
            {"id": 1, "entry": entry.entry_id, "include_entities": False},
        )
        backup = connection.send_result.call_args.args[1]
        self.assertEqual(backup["version"], 2)
        self.assertNotIn("sensor.original_pv", json.dumps(backup))
        self.assertNotIn("switch.old_boiler", json.dumps(backup))

        load_backup = unwrap(websocket_import)
        msg = {
            "id": 2,
            "entry": entry.entry_id,
            "revision": saved["revision"],
            "backup": backup,
        }
        load_backup(self.hass, connection, msg)
        plan = connection.send_result.call_args.args[1]
        by_kind = {item["kind"]: item for item in plan["settings"]}
        pv_slot = by_kind["pv_power_entity"]["fields"][0]["slot"]
        self.assertEqual(by_kind["rules"]["fields"][0]["slot"], pv_slot)
        self.assertEqual(by_kind["formulas"]["fields"][0]["slot"], pv_slot)

        full = {
            "format": DOMAIN,
            "version": 1,
            "configuration": {key: saved[key] for key in ("data", "options")},
        }
        load_backup(self.hass, connection, {**msg, "backup": full, "remap": True})
        self.assertEqual(connection.send_result.call_args.args[1]["backup"], backup)

        assignments = {
            field["slot"]: f"{field['domain']}.rebound_{field['slot'][4:]}"
            for item in plan["settings"]
            for field in item["fields"]
        }
        connection.reset_mock()
        load_backup(
            self.hass,
            connection,
            {
                **msg,
                "assignments": {**assignments, pv_slot: "switch.wrong"},
            },
        )
        self.assertEqual(connection.send_error.call_args.args[1], "invalid_config")
        connection.reset_mock()
        load_backup(
            self.hass,
            connection,
            {
                **msg,
                "assignments": assignments,
                "discarded": [by_kind["formulas"]["id"]],
            },
        )
        connection.send_error.assert_not_called()
        imported = connection.send_result.call_args.args[1]
        workspace = imported["options"]["workspace"]
        self.assertEqual(imported["data"]["pv_power_entity"], [assignments[pv_slot]])
        self.assertEqual(
            workspace["rules"][0]["conditions"][0]["entity"], assignments[pv_slot]
        )
        self.assertEqual(workspace["formulas"], [])
        self.assertEqual(imported["omitted"], [{"kind": "formulas", "name": "PV"}])
        self.assertEqual(_snapshot(entry), saved)

        connection.reset_mock()
        load_backup(
            self.hass,
            connection,
            {
                **msg,
                "assignments": assignments,
                "discarded": [by_kind["grid_limits"]["id"]],
            },
        )
        connection.send_error.assert_not_called()
        imported = connection.send_result.call_args.args[1]
        self.assertEqual(imported["options"]["workspace"]["rules"], [])
        self.assertEqual(imported["options"]["workspace"]["loads"], [])
        self.assertEqual(
            {row["kind"] for row in imported["omitted"]},
            {"grid_limits", "loads", "rules"},
        )

    async def test_settings_save_requires_confirmation_and_groups_actuators(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        grid = {
            "l1": "sensor.mains_l1",
            "l2": "sensor.mains_l2",
            "l3": "sensor.mains_l3",
            "fuse_a": 25,
            "reserve_a": 2,
            "import_positive": True,
        }
        draft["options"] = {
            "grid_limits": grid,
            "workspace": {
                "groups": [{"id": "car", "name": "Ladestation"}],
                "voltage": {
                    phase: f"sensor.voltage_{phase}" for phase in ("l1", "l2", "l3")
                },
                "frequency": "sensor.frequency",
                "imbalance_va": 3700,
                "permissions": [
                    {
                        "id": "permission",
                        "name": "Permit",
                        "entity": "binary_sensor.test_lock",
                        "state": "off",
                        "priority": -2,
                    }
                ],
                "loads": [
                    {
                        "id": "charger",
                        "name": "Wallbox",
                        "group": "car",
                        "mode": "asymmetric",
                        "switch": "switch.ev",
                        "phase_confirmed": False,
                        "minimum": 6,
                        "phases": [
                            {
                                "phase": phase,
                                "maximum": 16,
                                "current": f"sensor.car_{phase}",
                                "output": f"number.ev_{phase}",
                            }
                            for phase in ("l1", "l2", "l3")
                        ],
                    }
                ],
                "rules": [
                    {
                        "id": "always",
                        "name": "Laden",
                        "load": "charger",
                        "enabled": True,
                        "priority": 7,
                        "action": "on",
                    }
                ],
                "formulas": [
                    {
                        "id": "wr",
                        "name": "Wechselrichter",
                        "group": "car",
                        "unit": "%",
                        "tokens": [
                            {"kind": "entity", "entity": "sensor.test_pv"},
                            {"kind": "operator", "value": "/"},
                            {"kind": "entity", "entity": "sensor.test_dc"},
                            {"kind": "operator", "value": "*"},
                            {"kind": "number", "value": 100},
                        ],
                    }
                ],
                "tariff_mode": "weekly",
                "weekly": [
                    {
                        "day": dt_util.now().weekday(),
                        "start": "00:00",
                        "end": "24:00",
                        "price": 0.2,
                    }
                ],
            },
        }
        with self.assertRaisesRegex(vol.Invalid, "Aussenleiter"):
            _validated(entry, draft, [])
        draft["options"]["workspace"]["loads"][0]["phase_confirmed"] = True
        with self.assertRaisesRegex(vol.Invalid, "Aussenleiter"):
            _validated(entry, draft, [])

        self.hass.states.async_set("sensor.test_dc", 5, {"unit_of_measurement": "kW"})
        connection = MagicMock()
        msg = {
            "id": 3,
            "entry": entry.entry_id,
            "revision": draft["revision"],
            "configuration": draft,
            "confirmations": ["charger"],
        }
        await unwrap(websocket_save)(self.hass, connection, msg)
        connection.send_error.assert_not_called()
        connection.send_result.assert_called_once()
        await self.hass.async_block_till_done()
        active = self.hass.data[DOMAIN][entry.entry_id]
        result = overview_snapshot(active, dt_util.utcnow())
        self.assertEqual(result["group_names"]["group:car"], "Ladestation")
        grouped = result["groups"]["group:car"]
        self.assertTrue(
            any(
                row.get("entity") == "number.ev_l1" and row["actuator"]
                for row in grouped
            )
        )
        self.assertTrue(
            any(row["role"] == "formula" and row["value"] == 80 for row in grouped)
        )
        self.assertEqual(result["summary"]["price"], 0.2)
        self.assertEqual(
            blocked_priority(self.hass, active.load.workspace, dt_util.utcnow()), -2
        )

        new = _snapshot(entry)
        new["options"]["workspace"]["loads"][0]["phases"][0]["output"] = (
            "number.replacement"
        )
        with self.assertRaisesRegex(vol.Invalid, "Aussenleiter"):
            _validated(entry, new, [])
        _validated(entry, new, ["charger"])

        connection.reset_mock()
        unwrap(websocket_import)(
            self.hass,
            connection,
            {
                "id": 4,
                "entry": entry.entry_id,
                "revision": new["revision"],
                "backup": {
                    "format": "open_hems",
                    "version": 1,
                    "configuration": {key: new[key] for key in ("data", "options")},
                },
            },
        )
        connection.send_error.assert_not_called()
        imported = connection.send_result.call_args.args[1]
        load = imported["options"]["workspace"]["loads"][0]
        self.assertFalse(load["phase_confirmed"])
        self.assertEqual(load["phases"][0]["output"], "number.replacement")
        self.assertEqual(
            entry.options["workspace"]["loads"][0]["phases"][0]["output"],
            "number.ev_l1",
        )
        with self.assertRaisesRegex(vol.Invalid, "Aussenleiter"):
            _validated(entry, imported, [])
        load["phase_confirmed"] = True
        _validated(entry, imported, ["charger"])

    async def test_asymmetric_controller_sends_per_phase_targets_after_confirmation(
        self,
    ):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        phases = ("l1", "l2", "l3")
        draft["options"] = {
            "grid_limits": {
                **{p: f"sensor.mains_{p}" for p in phases},
                "fuse_a": 25,
                "reserve_a": 2,
                "import_positive": True,
            },
            "workspace": {
                "voltage": {p: f"sensor.voltage_{p}" for p in phases},
                "imbalance_va": 3700,
                "permissions": [
                    {
                        "id": "permission",
                        "name": "Permit",
                        "entity": "binary_sensor.test_lock",
                        "state": "off",
                        "priority": 10,
                    }
                ],
                "loads": [
                    {
                        "id": "car",
                        "name": "Wallbox",
                        "mode": "asymmetric",
                        "enabled": True,
                        "switch": "switch.ev",
                        "phase_confirmed": True,
                        "minimum": 6,
                        "phases": [
                            {
                                "phase": p,
                                "maximum": 16,
                                "current": f"sensor.ev_{p}",
                                "output": f"number.ev_{p}",
                            }
                            for p in phases
                        ],
                    },
                ],
                "rules": [
                    {
                        "id": "go",
                        "name": "Start",
                        "load": "car",
                        "action": "on",
                        "enabled": True,
                    }
                ],
            },
        }
        core, options = _validated(entry, draft, ["car"])
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        values = []

        @callback
        def set_value(call):
            values.append((call.data["entity_id"], call.data["value"]))
            self.hass.states.async_set(
                call.data["entity_id"], call.data["value"], attrs
            )

        @callback
        def turn_on(call):
            values.append((call.data["entity_id"], "on"))
            self.hass.states.async_set(call.data["entity_id"], "on")

        @callback
        def turn_off(call):
            values.append((call.data["entity_id"], "off"))
            self.hass.states.async_set(call.data["entity_id"], "off")

        def publish(now):
            for phase, amperes in zip(phases, (17, 9, 13), strict=True):
                self.hass.states.async_set(
                    f"sensor.mains_{phase}",
                    amperes,
                    {"unit_of_measurement": "A"},
                    timestamp=now.timestamp(),
                )
                self.hass.states.async_set(
                    f"sensor.voltage_{phase}",
                    230,
                    {"unit_of_measurement": "V"},
                    timestamp=now.timestamp(),
                )

        attrs = {"unit_of_measurement": "A", "min": 0, "max": 16, "step": 1}
        for phase in phases:
            self.hass.states.async_set(f"number.ev_{phase}", 0, attrs)
        self.hass.states.async_set("switch.ev", "off")
        self.hass.states.async_set("binary_sensor.test_lock", "off")
        self.hass.services.async_register("number", "set_value", set_value)
        self.hass.services.async_register("switch", "turn_on", turn_on)
        self.hass.services.async_register("switch", "turn_off", turn_off)
        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            start = dt_util.utcnow()
            publish(start)
            await coordinator.load.async_update(start)
            self.assertEqual(
                values,
                [("number.ev_l1", 6), ("number.ev_l2", 14), ("number.ev_l3", 10)],
            )
            later = start + timedelta(seconds=16)
            publish(later)
            await coordinator.load.async_update(later)
            self.assertEqual(values[-1], ("switch.ev", "on"))
            self.assertEqual(
                overview_snapshot(coordinator, later)["active_rules"],
                [
                    {
                        "kind": "load",
                        "name": "Start",
                        "target": "Wallbox",
                        "status": "on",
                        "command_status": "confirmed",
                    }
                ],
            )

            self.hass.states.async_set("binary_sensor.test_lock", "on")
            blocked_at = later + timedelta(seconds=16)
            publish(blocked_at)
            await coordinator.load.async_update(blocked_at)
            self.assertEqual(values[-1], ("switch.ev", "off"))
            active_rules = overview_snapshot(coordinator, blocked_at)["active_rules"]
            self.assertEqual(
                [(rule["kind"], rule["name"]) for rule in active_rules],
                [("permission", "Permit")],
            )

            self.hass.states.async_set("binary_sensor.test_lock", "off")
            await coordinator.load.async_update(blocked_at + timedelta(seconds=16))
            self.assertEqual(values[-1], ("switch.ev", "off"))
            self.assertEqual(
                overview_snapshot(coordinator, blocked_at + timedelta(seconds=16))[
                    "active_rules"
                ],
                [],
            )

    async def test_fronius_style_device_sequence_starts_once_and_ends(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        actions = [
            {"entity": "switch.fronius_grid_charge", "service": "turn_on"},
            {"entity": "number.fronius_target", "service": "set_value", "value": 50},
            {"entity": "number.fronius_power", "service": "set_value", "value": -200},
        ]
        stop = [
            {
                "entity": "select.fronius_mode",
                "service": "select_option",
                "value": "automatic",
            },
            {"entity": "switch.fronius_grid_charge", "service": "turn_off"},
            {"entity": "button.fronius_clear_limit", "service": "press"},
        ]
        rule = {
            "id": "fronius",
            "name": "Tariffenster",
            "priority": 1200,
            "enabled": True,
            "conditions": [{"source": "window", "op": "eq", "value": "on"}],
            "start": actions,
            "stop": stop,
        }
        draft = _snapshot(entry)
        draft["options"] = {
            "workspace": {
                "device_rules": [
                    rule,
                    {
                        **rule,
                        "id": "lower",
                        "name": "Nachrangiger Ablauf",
                        "priority": 1100,
                    },
                ]
            }
        }
        core, options = _validated(entry, draft, [])
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        load = coordinator.load
        calls = []
        switch, target, power, mode, button = (
            "switch.fronius_grid_charge",
            "number.fronius_target",
            "number.fronius_power",
            "select.fronius_mode",
            "button.fronius_clear_limit",
        )
        attrs_target = {"unit_of_measurement": "%", "min": 0, "max": 100, "step": 1}
        attrs_power = {
            "unit_of_measurement": "W",
            "min": -8000,
            "max": 8000,
            "step": 1,
            "device_step": 1.8176,
        }
        attrs_mode = {"options": ["automatic", "hold", "forced_charge"]}
        for entity, value, attrs in [
            (switch, "off", {}),
            (target, 65, attrs_target),
            (power, "unknown", attrs_power),
            (mode, "forced_charge", attrs_mode),
            (button, "unknown", {}),
        ]:
            self.hass.states.async_set(entity, value, attrs)

        @callback
        def service(call):
            entity = call.data["entity_id"]
            value = call.data.get("value", call.data.get("option", call.service))
            calls.append((entity, value))
            old = self.hass.states.get(entity)
            actual = (
                -199.936
                if entity == power
                else {
                    "turn_on": "on",
                    "turn_off": "off",
                }.get(value, value)
            )
            self.hass.states.async_set(entity, actual, old.attributes)

        for domain, action in [
            ("switch", "turn_on"),
            ("switch", "turn_off"),
            ("number", "set_value"),
            ("select", "select_option"),
            ("button", "press"),
        ]:
            self.hass.services.async_register(domain, action, service)

        now = dt_util.utcnow()
        with (
            patch.object(
                HomeAssistant,
                "is_running",
                new_callable=PropertyMock,
                return_value=True,
            ),
            patch.object(load, "_tariff_values", return_value=(0.15, True)) as tariff,
        ):
            await load.async_update(now)
            await load.device_rules._runs["fronius"].task
            await load.async_update(now + timedelta(seconds=5))
            self.assertEqual(calls, [(switch, "turn_on"), (target, 50), (power, -200)])
            self.assertTrue(load.commands[power].confirmed)
            self.assertEqual(
                overview_snapshot(coordinator, now)["active_rules"],
                [{"kind": "device", "name": "Tariffenster", "status": "rule_running"}],
            )

            tariff.return_value = (0.30, False)
            await load.async_update(now + timedelta(seconds=10))
            await load.device_rules._runs["fronius"].task
            self.assertEqual(
                calls[3:],
                [(mode, "automatic"), (switch, "turn_off"), (button, "press")],
            )
            self.assertEqual(load.commands[button].result, "issued")
            await load.async_update(now + timedelta(seconds=15))
            self.assertEqual(len(calls), 6)
            self.assertEqual(overview_snapshot(coordinator, now)["active_rules"], [])

    async def test_battery_cycle_confirms_grid_off_and_resumes_saved_direction(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        mode = "select.fronius_mode"
        grid_charge = "switch.fronius_grid_charge"
        draft = _snapshot(entry)
        draft["data"].update(
            battery_soc_entity="sensor.test_soc",
            grid_positive_is_import=True,
            battery_positive_is_discharge=True,
        )
        settings = {
            "enabled": True,
            "after_upper_soc_mode": "discharge_only",
            "mode_entity": mode,
            "grid_charge_switch": grid_charge,
            "min_surplus_w": 250,
            "stability_seconds": 0,
        }
        draft["options"] = {"workspace": {"battery_cycle": settings}}
        with self.assertRaisesRegex(vol.Invalid, "untere Ladezustandsgrenze"):
            settings["lower_soc"] = 80
            _validated(entry, draft, [])
        del settings["lower_soc"]
        core, options = _validated(entry, draft, [])
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        load = self.hass.data[DOMAIN][entry.entry_id].load
        calls = []
        self.hass.states.async_set(
            mode,
            "automatic",
            {"options": ["automatic", "hold", "charge_only", "discharge_only"]},
        )
        self.hass.states.async_set(grid_charge, "on")
        self.hass.states.async_set(
            "sensor.test_grid", -520, {"unit_of_measurement": "W"}
        )
        self.hass.states.async_set(
            "sensor.test_battery", 0, {"unit_of_measurement": "W"}
        )

        @callback
        def service(call):
            entity = call.data["entity_id"]
            new_state = call.data.get("option", "off")
            calls.append((entity, new_state))
            self.hass.states.async_set(
                entity, new_state, self.hass.states.get(entity).attributes
            )

        self.hass.services.async_register("select", "select_option", service)
        self.hass.services.async_register("switch", "turn_off", service)

        async def tick(soc):
            self.hass.states.async_set(
                "sensor.test_soc", soc, {"unit_of_measurement": "%"}
            )
            await load.async_update(dt_util.utcnow())
            if task := load.battery_cycle._task:
                await task

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await tick(55)
            self.assertEqual(load.battery_cycle.status, "battery_disabling_grid_charge")
            await tick(55)
            self.assertEqual(load.battery_cycle.status, "battery_disabling_grid_charge")
            await tick(55)
            self.assertEqual(
                calls, [(mode, "hold"), (grid_charge, "off"), (mode, "charge_only")]
            )
            self.hass.states.async_set(
                "sensor.test_grid", 0, {"unit_of_measurement": "W"}
            )
            self.hass.states.async_set(
                "sensor.test_battery", -520, {"unit_of_measurement": "W"}
            )
            await tick(75)
            self.assertEqual(len(calls), 3)
            self.assertEqual(load.battery_cycle.status, "battery_charging")
            await tick(80)
            await tick(72)
            self.assertEqual(calls[3:], [(mode, "discharge_only")])

        cycle = load.battery_cycle
        await cycle._store.async_save(cycle._stored_state())
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        load = self.hass.data[DOMAIN][entry.entry_id].load
        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await tick(72)
            self.assertEqual(calls[-1], (mode, "discharge_only"))
            self.hass.states.async_set(
                "sensor.test_battery", 0, {"unit_of_measurement": "W"}
            )
            await tick(35)
            self.assertEqual(calls[-1], (mode, "hold"))
            self.assertEqual(load.battery_cycle.state.phase, "charge")
            self.assertEqual(load.battery_cycle.status, "battery_waiting_pv")

            async def update_during_load_control(*args, **kwargs):
                self.hass.states.async_set(
                    "sensor.test_grid", -520, {"unit_of_measurement": "W"}
                )
                self.hass.states.async_set(
                    "sensor.test_l1", 8, {"unit_of_measurement": "A"}
                )

            load.phases = {"l1": "sensor.test_l1"}
            with (
                patch.dict(load.grid, {"import_positive": True, "notify": False}),
                patch.object(load.managed, "async_update", update_during_load_control),
            ):
                await tick(35)
            self.assertEqual(calls[-1], (mode, "charge_only"))
            self.assertEqual(load.battery_cycle.status, "battery_charging")

            self.hass.states.async_remove("sensor.test_l1")
            await tick(35)
            self.assertEqual(calls[-1], (mode, "hold"))
            self.assertEqual(
                load.battery_cycle.status, "battery_grid_measurement_missing"
            )

    async def test_battery_cycle_automatic_at_upper_limit_and_mode_changes_without_reload(
        self,
    ):
        entry = await self.add_open_hems()
        mode, grid_charge, soc = (
            "select.fronius_mode",
            "switch.fronius_grid",
            "sensor.battery_soc",
        )
        selector_attrs = {"options": ["automatic", "hold", "charge_only"]}
        self.hass.states.async_set(mode, "charge_only", selector_attrs)
        self.hass.states.async_set(grid_charge, "on")
        self.hass.states.async_set(soc, 80, {"unit_of_measurement": "%"})
        draft = _snapshot(entry, self.hass)
        self.assertTrue(draft["independent_battery_rules"])
        draft["data"]["battery_soc_entity"] = soc
        config = {
            "enabled": True,
            "mode_entity": mode,
            "grid_charge_switch": grid_charge,
            "pv_release": "none",
        }
        draft["options"]["workspace"] = {"battery_cycle": config}
        with self.assertRaisesRegex(vol.Invalid, "Betriebsart nach der Ladegrenze"):
            config["after_upper_soc_mode"] = "discharge_only"
            _validated(entry, draft, [], self.hass)
        del config["after_upper_soc_mode"]
        core, options = _validated(entry, draft, [], self.hass)
        self.assertEqual(
            battery_rule(options["workspace"], "charge_limit")["after_upper_soc_mode"],
            "automatic",
        )
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        cycle = coordinator.load.battery_cycle
        calls = []

        @callback
        def select(call):
            target = call.data["option"]
            calls.append(target)
            self.hass.states.async_set(mode, target, selector_attrs)

        @callback
        def disable_grid(_call):
            calls.append("grid off")
            self.hass.states.async_set(grid_charge, "off")

        self.hass.services.async_register("select", "select_option", select)
        self.hass.services.async_register("switch", "turn_off", disable_grid)

        async def tick(value):
            self.hass.states.async_set(soc, value, {"unit_of_measurement": "%"})
            await coordinator.load.async_update(dt_util.utcnow())
            if cycle._task:
                await cycle._task

        async def save(after_upper_soc_mode):
            current = _snapshot(entry, self.hass)
            battery_rule(current["options"]["workspace"], "charge_limit")[
                "after_upper_soc_mode"
            ] = after_upper_soc_mode
            connection = MagicMock()
            await unwrap(websocket_save)(
                self.hass,
                connection,
                {
                    "id": 2,
                    "entry": entry.entry_id,
                    "revision": current["revision"],
                    "configuration": {
                        "data": current["data"],
                        "options": current["options"],
                    },
                    "confirmations": [],
                },
            )
            connection.send_error.assert_not_called()
            self.assertIs(self.hass.data[DOMAIN][entry.entry_id], coordinator)
            self.assertIs(coordinator.load.battery_cycle, cycle)
            if cycle._task:
                await cycle._task

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await tick(80)
            await tick(80)
            await tick(80)
            await tick(70)
            self.assertEqual(calls, ["hold", "grid off", "automatic"])
            self.assertEqual(cycle.status, "battery_mode_automatic")
            await save("hold")
            self.assertEqual(calls[-1], "hold")
            await save("automatic")
            self.assertEqual(calls[-1], "automatic")
            await tick(35)
            self.assertEqual(calls[-1], "charge_only")
            self.assertEqual(cycle.state.phase, "charge")

    async def test_battery_rules_apply_a_verified_night_limit_without_overriding_the_cycle(
        self,
    ):
        entry = await self.add_open_hems()
        registry = entity_registry.async_get(self.hass)
        select_mode = registry.async_get_or_create(
            "select", "fronius_modbus", "test_battery_battery_mode"
        ).entity_id
        limit = registry.async_get_or_create(
            "number", "fronius_modbus", "test_battery_discharge_limit_watts"
        ).entity_id
        feedback = registry.async_get_or_create(
            "binary_sensor", "fronius_modbus", "test_battery_battery_control_active"
        ).entity_id
        grid_charge = "switch.test_grid_charge"
        soc = "sensor.test_soc"
        options = [
            "automatic",
            "hold",
            "discharge_only",
            "charge_only",
            "custom_limits",
        ]

        def report(mode, raw_mode, maximum):
            self.hass.states.async_set(select_mode, mode, {"options": options})
            self.hass.states.async_set(
                limit,
                maximum,
                {
                    "unit_of_measurement": "W",
                    "device_step": 2.0,
                    "max": 10000,
                    "limit_active": raw_mode == 3,
                },
            )
            self.hass.states.async_set(
                feedback,
                "on" if raw_mode else "off",
                {
                    "storage_control_mode": raw_mode,
                    "charge_limit_percent": 0,
                },
            )

        report("discharge_only", 1, 10000)
        self.hass.states.async_set(grid_charge, "off")
        self.hass.states.async_set(soc, 82, {"unit_of_measurement": "%"})
        calls = []

        @callback
        def select(call):
            mode = call.data["option"]
            calls.append(mode)
            report(
                mode,
                {"hold": 3, "discharge_only": 1, "charge_only": 2, "automatic": 0}[
                    mode
                ],
                0 if mode == "hold" else 10000,
            )

        @callback
        def set_limit(call):
            watts = call.data["value"]
            calls.append(watts)
            self.assertEqual(self.hass.states.get(select_mode).state, "hold")
            report("custom_limits", 3, int(watts // 2) * 2)

        self.hass.services.async_register("select", "select_option", select)
        self.hass.services.async_register("number", "set_value", set_limit)
        connection = MagicMock()
        unwrap(websocket_get)(self.hass, connection, {"id": 1, "entry": entry.entry_id})
        draft = connection.send_result.call_args.args[1]
        self.assertTrue(draft["battery_rules_supported"])
        draft["data"]["battery_soc_entity"] = soc
        draft["options"] = {
            "workspace": {
                "battery_cycle": {
                    "enabled": True,
                    "after_upper_soc_mode": "discharge_only",
                    "mode_entity": select_mode,
                    "grid_charge_switch": grid_charge,
                    "pv_release": "none",
                    "discharge_profiles": [
                        {"id": "night", "name": "Grundverbrauch", "watts": 299},
                        {"id": "evening", "name": "Reduziert", "watts": 600},
                    ],
                },
                "battery_rules": [
                    {
                        "id": "evening",
                        "name": "Abends",
                        "action": "profile",
                        "target": "evening",
                        "priority": 0,
                        "enabled": True,
                        "start_time": "20:00",
                        "end_time": "23:00",
                    },
                    {
                        "id": "night",
                        "name": "Nachtgrundverbrauch",
                        "action": "profile",
                        "target": "night",
                        "priority": 10,
                        "enabled": True,
                        "start_time": "22:00",
                        "end_time": "06:00",
                    },
                    {
                        "id": "manual",
                        "name": "Manuell halten",
                        "action": "mode",
                        "target": "hold",
                        "priority": 10000,
                        "enabled": True,
                        "start_time": "22:00",
                        "end_time": "06:00",
                    },
                ],
            }
        }
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 2,
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": {"data": draft["data"], "options": draft["options"]},
                "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()
        saved = connection.send_result.call_args.args[1]
        self.assertTrue(saved["battery_rules_supported"])
        self.assertEqual(
            next(
                r
                for r in saved["options"]["workspace"]["battery_rules"]
                if r["id"] == "manual"
            )["target"],
            "hold",
        )
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        load = coordinator.load
        cycle = load.battery_cycle

        async def tick(hour):
            with patch.object(
                dt_util,
                "as_local",
                return_value=datetime(2026, 12, 12, hour, 30, tzinfo=UTC),
            ):
                await load.async_update(dt_util.utcnow())
            if task := cycle._task:
                await task

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await tick(22)
            self.assertEqual(calls, ["hold"])
            await tick(22)
            await tick(2)
            self.assertEqual(calls, ["hold", 299])
            self.assertEqual(cycle.confirmed_watts, 298)
            self.assertEqual(cycle.profile_rule, "Nachtgrundverbrauch")
            self.assertTrue(load.commands[limit].confirmed)
            rows = overview_snapshot(coordinator, dt_util.utcnow())["groups"][
                "battery_cycle"
            ]
            self.assertTrue(
                any(row.get("rule_name") == "Nachtgrundverbrauch" for row in rows)
            )

            self.hass.states.async_set(feedback, "unavailable")
            await tick(2)
            self.assertEqual(cycle.status, "battery_profile_unavailable")
            self.assertEqual(calls[-1], "hold")
            await tick(2)
            self.assertEqual(calls[-1], 299)
            await tick(6)
            self.assertEqual(calls[-1], "discharge_only")
            self.assertIsNone(cycle.profile)
            self.hass.states.async_set(soc, 33, {"unit_of_measurement": "%"})
            await tick(22)
            self.assertEqual(
                calls, ["hold", 299, "hold", 299, "discharge_only", "charge_only"]
            )

        draft = _snapshot(entry)
        for rule in draft["options"]["workspace"]["battery_rules"]:
            if rule["action"] in ("charge_limit", "reserve", "release"):
                rule["enabled"] = False
        core, settings = _validated(entry, draft, [])
        self.hass.config_entries.async_update_entry(entry, data=core, options=settings)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        load = self.hass.data[DOMAIN][entry.entry_id].load
        cycle = load.battery_cycle
        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await tick(22)
            self.assertEqual(cycle.mode_rule, "Manuell halten")
            self.assertIsNone(cycle.profile)
            await tick(6)
            self.assertEqual(calls[-1], "automatic")

    async def test_tariff_cycle_save_reload_transition_and_forecast_exception(self):
        entry = await self.add_open_hems()
        draft = _snapshot(entry, self.hass)
        self.assertTrue(draft["independent_battery_rules"])
        states = self.hass.states
        modes = {"high": "automatic", "low": "charge_only"}
        selector = {"options": ["automatic", "hold", "charge_only", "discharge_only"]}
        start = dt_util.as_local(dt_util.utcnow()).replace(
            hour=6, minute=59, second=0, microsecond=0
        )
        states.async_set("select.mode", "charge_only", selector)
        states.async_set("switch.grid_charge", "off")
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "tariff_mode": "weekly",
            "weekly": [
                {
                    "day": start.weekday(),
                    "start": "00:00",
                    "end": "07:00",
                    "price": 0.2,
                },
                {
                    "day": start.weekday(),
                    "start": "07:00",
                    "end": "21:00",
                    "price": 0.3,
                },
            ],
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.grid_charge",
                "pv_release": "none",
                "rule_priority": 5,
                "tariff_modes": modes,
            },
            "battery_rules": [
                {
                    "id": "forecast",
                    "name": "Sonne",
                    "action": "mode",
                    "enabled": True,
                    "priority": 10,
                    "target": "automatic",
                    "conditions": [
                        {"source": "tariff_level", "op": "eq", "value": "low"},
                        {
                            "source": "entity",
                            "entity": "sensor.tomorrow",
                            "op": "gt",
                            "value": 15,
                        },
                    ],
                }
            ],
        }
        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "id": 1,
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": draft,
                "confirmations": [],
            },
        )
        connection.send_error.assert_not_called()
        stored = _snapshot(entry, self.hass)["options"]["workspace"]
        self.assertNotIn("tariff_modes", stored["battery_cycle"])
        self.assertEqual(
            {
                r["conditions"][0]["value"]: r["target"]
                for r in stored["battery_rules"]
                if r["action"] == "mode" and r["id"] != "forecast"
            },
            modes,
        )
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        load = coordinator.load
        cycle = load.battery_cycle
        calls = []

        @callback
        def select(call):
            calls.append(call.data["option"])
            states.async_set("select.mode", calls[-1], selector)

        @callback
        def disable_grid(_call):
            calls.append("grid off")
            states.async_set("switch.grid_charge", "off")

        self.hass.services.async_register("select", "select_option", select)
        self.hass.services.async_register("switch", "turn_off", disable_grid)

        async def tick(seconds, forecast, soc=60):
            at = (start + timedelta(seconds=seconds)).astimezone(UTC)
            with patch.object(dt_util, "utcnow", return_value=at):
                states.async_set(
                    "sensor.soc",
                    soc,
                    {"unit_of_measurement": "%"},
                    timestamp=at.timestamp(),
                )
                states.async_set(
                    "sensor.tomorrow",
                    forecast,
                    {"unit_of_measurement": "kWh"},
                    timestamp=at.timestamp(),
                )
                before = (cycle.state.phase, len(calls))
                preview = load.preview(stored, entry.options, at)
                row = next(r for r in preview if r["name"] == "Niedertarif")
                self.assertEqual((cycle.state.phase, len(calls)), before)
                await load.async_update(at)
                if cycle._task:
                    await cycle._task
                reserve = next(r for r in preview if r["name"] == "Entladegrenze")
                self.assertEqual(reserve["effective_mode"], cycle.requested_mode)
                self.assertEqual(row["tariff_level"], cycle.tariff_level)
                return row

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            self.assertEqual((await tick(0, 2))["tariff_level"], "low")
            self.assertFalse(calls)
            states.async_set("switch.grid_charge", "on")
            for second in (5, 10, 15):
                self.assertEqual((await tick(second, 18))["overridden_by"], "Sonne")
            self.assertEqual(calls, ["hold", "grid off", "automatic"])
            await tick(20, "unavailable")
            self.assertEqual(calls[-1], "charge_only")
            self.assertEqual((await tick(60, 18))["tariff_level"], "high")
            self.assertEqual(calls[-1], "automatic")
            self.assertEqual(cycle.state.phase, "charge")
            await tick(65, 18, soc=35)
            self.assertEqual(calls[-1], "charge_only")
            await tick(70, 18, soc=90)
            self.assertEqual(calls[-1], "automatic")
            self.assertEqual((await tick(15 * 3600, 18))["tariff_level"], "unknown")
            self.assertEqual(calls[-1], "charge_only")
            snapshot = overview_snapshot(coordinator, dt_util.utcnow())
            self.assertTrue(
                any(
                    r.get("tariff_level") == "unknown" for r in snapshot["active_rules"]
                )
            )

    async def test_higher_battery_mode_rule_temporarily_overrides_cycle(self):
        entry = await self.add_open_hems()
        mode, grid_charge, soc = (
            "select.fronius_mode",
            "switch.grid_charge",
            "sensor.soc",
        )
        forecast = (
            entity_registry.async_get(self.hass)
            .async_get_or_create("sensor", "forecast_solar", "roof_south_tomorrow")
            .entity_id
        )
        modes = ["automatic", "hold", "charge_only", "discharge_only"]
        self.hass.states.async_set(mode, "charge_only", {"options": modes})
        self.hass.states.async_set(grid_charge, "off")
        self.hass.states.async_set(soc, 40, {"unit_of_measurement": "%"})
        self.hass.states.async_set(forecast, 5.021, {"unit_of_measurement": "kWh"})

        @callback
        def select(call):
            self.hass.states.async_set(mode, call.data["option"], {"options": modes})

        self.hass.services.async_register("select", "select_option", select)
        draft = _snapshot(entry, self.hass)
        self.assertIn(forecast, draft["rule_forecast_entities"])
        self.assertTrue(draft["battery_rule_priorities_supported"])
        draft["data"]["battery_soc_entity"] = soc
        draft["options"]["workspace"] = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": mode,
                "grid_charge_switch": grid_charge,
                "pv_release": "none",
                "rule_priority": 5,
            },
            "battery_rules": [
                {
                    "id": "tomorrow",
                    "name": "Gute Prognose",
                    "enabled": True,
                    "action": "mode",
                    "target": "automatic",
                    "priority": 10,
                    "start_time": "22:00",
                    "end_time": "06:00",
                    "conditions": [
                        {
                            "source": "entity",
                            "entity": forecast,
                            "op": "ge",
                            "value": 3,
                        }
                    ],
                }
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        load = coordinator.load
        cycle = load.battery_cycle

        def overview_cycle():
            rows = overview_snapshot(coordinator, dt_util.utcnow())["groups"][
                "battery_cycle"
            ]
            return next(row for row in rows if row["role"] == "battery_cycle")

        async def tick(hour, block_priority=-10002, grid_block=None):
            local = datetime(2026, 12, 12, hour, 35, tzinfo=ZoneInfo("Europe/Zurich"))
            now = dt_util.utcnow()
            with patch.object(dt_util, "as_local", return_value=local):
                preview = load.preview(load.workspace, options, now)
                cycle.update(now, block_priority=block_priority, grid_block=grid_block)
            if cycle._task:
                await cycle._task
            return {row["name"]: row for row in preview}

        await tick(6)
        self.assertTrue(overview_cycle()["cycle_selected"])
        self.assertEqual(overview_cycle()["value"], "battery_phase_charge")
        self.assertEqual(
            overview_snapshot(coordinator, dt_util.utcnow())["active_rules"][0]["kind"],
            "battery_reserve",
        )
        snapshot = overview_snapshot(coordinator, dt_util.utcnow())
        self.assertNotIn(
            forecast,
            [row.get("entity") for row in snapshot["groups"].get("input", [])],
        )
        preview = await tick(0)
        self.assertEqual(preview["Gute Prognose"]["action"], "battery_mode")
        self.assertEqual(overview_cycle()["rule_name"], "Gute Prognose")
        active_rules = overview_snapshot(coordinator, dt_util.utcnow())["active_rules"]
        self.assertEqual(
            [(rule["kind"], rule["name"]) for rule in active_rules],
            [
                ("battery_mode", "Gute Prognose"),
                ("battery_reserve", "Entladegrenze"),
                ("battery_charge_limit", "Ladegrenze"),
            ],
        )
        self.assertIsNone(overview_cycle()["value"])
        self.assertFalse(overview_cycle()["cycle_selected"])
        self.assertEqual(preview["Entladegrenze"]["action"], "battery_reserve")
        self.assertEqual(preview["Ladegrenze"]["effective_mode"], "automatic")
        self.assertEqual(cycle.mode_rule, "Gute Prognose")
        self.assertEqual(self.hass.states.get(mode).state, "automatic")

        await tick(0, block_priority=4)
        self.assertEqual(cycle.mode_rule, "Gute Prognose")
        self.assertEqual(self.hass.states.get(mode).state, "automatic")
        await tick(0, block_priority=6)
        self.assertIsNone(cycle.mode_rule)
        self.assertEqual(self.hass.states.get(mode).state, "hold")
        await tick(0, grid_block="service_overload")
        self.assertIsNone(cycle.mode_rule)

        preview = await tick(6)
        self.assertEqual(
            preview["Gute Prognose"]["reason"], "battery_rule_outside_time"
        )
        self.assertEqual(self.hass.states.get(mode).state, "charge_only")
        self.assertIsNone(cycle.mode_rule)

        self.hass.states.async_set(forecast, "unavailable")
        preview = await tick(0)
        self.assertEqual(
            preview["Gute Prognose"]["condition_issues"],
            [
                {"entity": forecast, "reason": "rule_input_unavailable"},
            ],
        )
        self.assertIsNone(cycle.mode_rule)

    async def test_saving_pv_thresholds_while_charging_rechecks_without_reload(self):
        self.set_measurements(grid=-0.5)
        pv_unit = {"unit_of_measurement": "W"}
        self.hass.states.async_set("sensor.test_battery", -500, pv_unit)
        self.hass.states.async_set("sensor.test_soc", 55, {"unit_of_measurement": "%"})
        entry = await self.add_open_hems()
        mode, grid_charge = "select.fronius_mode", "switch.fronius_grid_charge"
        self.hass.states.async_set(
            mode, "charge_only", {"options": ["hold", "charge_only", "discharge_only"]}
        )
        self.hass.states.async_set(grid_charge, "off")
        draft = _snapshot(entry)
        draft["data"].update(
            battery_soc_entity="sensor.test_soc",
            grid_positive_is_import=True,
            battery_positive_is_discharge=True,
        )
        draft["options"] = {
            "workspace": {
                "battery_cycle": {
                    "enabled": True,
                    "after_upper_soc_mode": "discharge_only",
                    "mode_entity": mode,
                    "grid_charge_switch": grid_charge,
                    "min_surplus_w": 250,
                    "stability_seconds": 0,
                }
            }
        }
        core, options = _validated(entry, draft, [])
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        active = self.hass.data[DOMAIN][entry.entry_id]
        cycle = active.load.battery_cycle
        calls = []

        @callback
        def select(call):
            option = call.data["option"]
            calls.append(option)
            self.hass.states.async_set(
                mode, option, self.hass.states.get(mode).attributes
            )

        self.hass.services.async_register("select", "select_option", select)

        async def save(**changes):
            draft = _snapshot(entry)
            battery_rule(draft["options"]["workspace"], "release").update(changes)
            connection = MagicMock()
            await unwrap(websocket_save)(
                self.hass,
                connection,
                {
                    "id": 3,
                    "entry": entry.entry_id,
                    "revision": draft["revision"],
                    "configuration": draft,
                    "confirmations": [],
                },
            )
            connection.send_error.assert_not_called()
            connection.send_result.assert_called_once()
            self.assertIs(self.hass.data[DOMAIN][entry.entry_id], active)
            self.assertEqual(cycle.config, entry.options["workspace"]["battery_cycle"])
            if task := cycle._task:
                await task

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await active.load.async_update(dt_util.utcnow())
            self.assertEqual(cycle.status, "battery_charging")
            rule_id = battery_rule(active.load.workspace, "release")["id"]
            before = active.energy_costs.replay.battery[rule_id]
            await save(min_surplus_w=750, stability_seconds=30)
            after = active.energy_costs.replay.battery[rule_id]
            self.assertNotEqual(before["id"], after["id"])
            self.assertEqual(before["min_surplus_w"], 250)
            self.assertEqual(after["min_surplus_w"], 750)
            self.assertEqual(cycle.status, "battery_charging")
            self.assertEqual(calls, [])

            await save(min_surplus_w=1250)
            self.assertEqual(cycle.status, "battery_waiting_pv")
            self.assertEqual(calls, ["hold"])

            await save(min_surplus_w=750)
            self.assertEqual(cycle.status, "battery_pv_stabilizing")
            self.assertEqual(calls, ["hold"])

            for entity in ("sensor.test_pv", "sensor.test_grid", "sensor.test_battery"):
                self.hass.states.async_remove(entity)
            await save(pv_release="none")
            self.assertEqual(cycle.status, "battery_charging")
            self.assertEqual(calls, ["hold", "charge_only"])
            self.assertEqual(cycle.plan.selected["release"]["min_surplus_w"], 750)

            draft = _snapshot(entry)
            for key in ("pv_power_entity", "grid_power_entity", "battery_power_entity"):
                draft["data"].pop(key)
            battery_rule(draft["options"]["workspace"], "release").pop("min_surplus_w")
            _validated(entry, draft, [])

            async def tick(soc):
                self.hass.states.async_set(
                    "sensor.test_soc", soc, {"unit_of_measurement": "%"}
                )
                await active.load.async_update(dt_util.utcnow())
                if task := cycle._task:
                    await task

            for soc in (80, 52, 35, 53, 80, 35):
                await tick(soc)
            self.assertEqual(calls[2:], ["discharge_only", "charge_only"] * 2)

            self.hass.states.async_set(grid_charge, "unavailable")
            await tick(45)
            self.assertEqual(cycle.status, "battery_grid_charge_unavailable")
            self.assertEqual(calls[-1], "hold")

    async def test_device_sequence_checks_targets_and_stops_during_slow_write(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        number, mode = "number.fronius_power", "select.fronius_mode"
        rule = {
            "id": "run",
            "name": "Batterie",
            "enabled": True,
            "conditions": [{"source": "window", "op": "eq", "value": "on"}],
            "start": [
                {"entity": number, "service": "set_value", "value": -200},
                {"entity": mode, "service": "select_option", "value": "hold"},
            ],
            "stop": [
                {"entity": mode, "service": "select_option", "value": "automatic"}
            ],
        }
        draft["options"] = {"workspace": {"device_rules": [rule]}}
        core, options = _validated(entry, draft, [])
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        load = self.hass.data[DOMAIN][entry.entry_id].load
        self.hass.states.async_set(number, "unknown", {"min": -1000, "max": 1000})
        self.hass.states.async_set(mode, "automatic", {"options": ["automatic"]})
        entered, complete = Event(), Event()
        calls = []

        async def slow_set(call):
            calls.append(call.data["value"])
            entered.set()
            await complete.wait()

        @callback
        def select(call):
            calls.append(call.data["option"])

        self.hass.services.async_register("number", "set_value", slow_set)
        self.hass.services.async_register("select", "select_option", select)
        now = dt_util.utcnow()

        with (
            patch.object(
                HomeAssistant,
                "is_running",
                new_callable=PropertyMock,
                return_value=True,
            ),
            patch.object(load, "_tariff_values", return_value=(0.15, True)) as tariff,
        ):
            await load.async_update(now)
            await load.device_rules._runs["run"].task
            self.assertEqual(load.commands[mode].result, "failed")
            self.assertEqual(calls, [])
            tariff.return_value = (0.30, False)
            await load.async_update(now)
            await load.async_update(now)
            tariff.return_value = (0.15, True)
            self.hass.states.async_set(
                mode, "automatic", {"options": ["automatic", "hold"]}
            )
            await load.async_update(now)
            await entered.wait()
            tariff.return_value = (0.30, False)
            try:
                await load.async_update(now)
            finally:
                complete.set()
            await load.device_rules._runs["run"].task
            await load.async_update(now)
            await load.device_rules._runs["run"].task
            self.assertEqual(calls, [-200, "automatic"])

    async def configure_review(self, entry, workspace, *, data=None, **sections):
        draft = _snapshot(entry)
        draft["data"].update(data or {})
        draft["options"].update(workspace=workspace, **sections)
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        return self.hass.data[DOMAIN][entry.entry_id]

    async def test_pv_dispatch_meter_feedback_handover_and_island_stop(self):
        entry = await self.add_open_hems()
        draft = _snapshot(entry, self.hass)
        self.assertTrue(draft["pv_dispatch_supported"])
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"].update(
            grid_limits={"import_positive": True, "l1": "sensor.mains"},
            workspace={
                "permissions": [
                    {
                        "id": "upper",
                        "name": "Oben",
                        "entity": "binary_sensor.upper",
                        "priority": 6,
                    },
                    {
                        "id": "lower",
                        "name": "Unten",
                        "entity": "binary_sensor.lower",
                        "priority": 4,
                    },
                ],
                "loads": [
                    {
                        "id": "boiler",
                        "name": "Boiler",
                        "mode": "pv",
                        "control": "feed_in",
                        "power": "sensor.heat",
                        "output": "number.feed",
                        "enabled": True,
                        "min_power_w": 750,
                        "max_power_w": 3000,
                        "step_w": 750,
                        "phases": [{"phase": "l1", "maximum": 14}],
                    },
                    {
                        "id": "ev",
                        "name": "Auto",
                        "mode": "pv",
                        "control": "amps",
                        "power": "sensor.ev",
                        "request": "binary_sensor.plugged",
                        "output": "number.amps",
                        "enabled": True,
                        "min_power_w": 1380,
                        "max_power_w": 3680,
                        "step_w": 230,
                        "phases": [{"phase": "l1", "maximum": 16}],
                    },
                    {
                        "id": "suggestion",
                        "name": "Nur Planung",
                        "mode": "pv",
                        "min_power_w": 2000,
                    },
                ],
                "battery_cycle": {
                    "enabled": True,
                    "mode_entity": "select.mode",
                    "grid_charge_switch": "switch.grid_charge",
                    "pv_release": "none",
                    "upper_soc": 80,
                    "lower_soc": 78,
                    "after_upper_soc_mode": "automatic",
                    "rule_priority": 5,
                    "dispatch": {
                        "capacity_kwh": 15.79,
                        "charge_w": 5000,
                        "loads": [
                            {"load": "boiler"},
                            {"load": "ev"},
                            {"load": "suggestion"},
                        ],
                    },
                },
                "battery_rules": [
                    {
                        "id": "sunny",
                        "name": "PV morgen",
                        "action": "mode",
                        "target": "automatic",
                        "enabled": True,
                        "priority": 10,
                        "conditions": [
                            {
                                "source": "entity",
                                "entity": "sensor.tomorrow",
                                "op": "gt",
                                "value": 15,
                            }
                        ],
                    }
                ],
            },
        )
        selector = {"options": ["hold", "charge_only", "automatic", "discharge_only"]}
        states = self.hass.states
        states.async_set("select.mode", "charge_only", selector)
        states.async_set("switch.grid_charge", "off")
        states.async_set("binary_sensor.upper", "on")
        states.async_set("binary_sensor.plugged", "off")
        attrs = {
            "number.feed": {
                "min": -30000,
                "max": 30000,
                "step": 1,
                "unit_of_measurement": "W",
            },
            "number.amps": {"min": 0, "max": 16, "step": 1, "unit_of_measurement": "A"},
        }
        states.async_set("number.feed", 3000, attrs["number.feed"])
        states.async_set("number.amps", 0, attrs["number.amps"])
        calls = []
        at = dt_util.utcnow()

        @callback
        def write(call):
            entity = call.data["entity_id"]
            value = call.data["value"]
            calls.append((entity, value))
            states.async_set(entity, value, attrs[entity], timestamp=at.timestamp())

        @callback
        def select(call):
            states.async_set(
                "select.mode", call.data["option"], selector, timestamp=at.timestamp()
            )

        self.hass.services.async_register("number", "set_value", write)
        self.hass.services.async_register("select", "select_option", select)
        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": draft,
                "confirmations": [],
                "id": 1,
            },
        )
        connection.send_error.assert_not_called()
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.assertAlmostEqual(coordinator.runtime_config["capacity_kwh"], 15.79)
        self.assertIn("runtime_base", _snapshot(entry, self.hass)["rule_estimate_entities"])
        control = coordinator.load
        dispatch = control.pv_dispatch
        self.assertEqual(len(dispatch.loads), 2)
        self.assertEqual(control.managed.active, [])
        self.assertNotIn("switch", _snapshot(entry)["options"]["workspace"]["loads"][0])
        start = dt_util.utcnow()

        async def tick(
            seconds, *, soc=80, battery=2000, export=0, heat=0, ev=0, mains=1
        ):
            nonlocal at
            at = start + timedelta(seconds=seconds)
            # The fixture has inverted grid and battery sensors.
            for entity, value, unit in (
                ("test_pv", 4000, "W"),
                ("test_battery", battery, "W"),
                ("test_grid", export, "W"),
                ("soc", soc, "%"),
                ("heat", heat, "W"),
                ("ev", ev, "W"),
                ("mains", mains, "A"),
            ):
                states.async_set(
                    "sensor." + entity,
                    value,
                    {"unit_of_measurement": unit},
                    timestamp=at.timestamp(),
                )
            with patch.object(dt_util, "utcnow", return_value=at):
                await control.async_update(at)
                if control.battery_cycle._task:
                    await control.battery_cycle._task

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            await tick(0, soc=44)
            self.assertEqual(dispatch.status["reason"], "pv_charging")
            self.assertAlmostEqual(dispatch.status["needed_kwh"], 5.98)
            self.assertFalse(calls)
            await tick(5)
            self.assertEqual(dispatch.status["reason"], "pv_waiting_mode")
            self.assertFalse(calls)
            await tick(10)
            self.assertEqual(calls, [("number.feed", -2000)])
            # The heater already consumes 1500 W. Only report the residual.
            await tick(15, heat=1500, battery=500)
            self.assertEqual(calls[-1], ("number.feed", -500))
            self.assertEqual(dispatch.status["watts"], 1500)
            await tick(20, heat=1500, battery=0, export=500, soc=100)
            self.assertEqual(dispatch.status["signal"], -500)
            before = calls.copy()
            with patch.object(dt_util, "utcnow", return_value=at):
                rows = control.preview(entry.options["workspace"], entry.options, at)
                self.assertEqual(
                    next(r["dispatch"] for r in rows if "dispatch" in r)["signal"], -500
                )
                self.assertEqual(calls, before)
                self.assertIn("dispatch", str(overview_snapshot(coordinator, at)))
            states.async_set("binary_sensor.plugged", "on", timestamp=at.timestamp())
            await tick(30, heat=1500, battery=500)
            self.assertEqual(dispatch.status["reason"], "pv_handover")
            self.assertEqual(calls[-1], ("number.feed", 3000))
            await tick(35)
            self.assertNotIn(("number.amps", 8), calls)
            await tick(55)
            self.assertEqual(calls[-1], ("number.amps", 8))
            await tick(60, ev=1840, battery=160, mains=27)
            self.assertEqual(calls[-1], ("number.amps", 0))
            await tick(65)
            await tick(85, battery=500)
            self.assertEqual(dispatch.status["reason"], "pv_insufficient")
            await tick(90)
            self.assertEqual(calls[-1], ("number.amps", 8))
            await tick(95, battery="unknown")
            self.assertEqual(calls[-1], ("number.amps", 0))
            await tick(100)
            states.async_set("binary_sensor.plugged", "off", timestamp=at.timestamp())
            await tick(120)
            self.assertEqual(calls[-1], ("number.feed", -2000))
            await tick(125, battery=0, export=-200, heat=1500)
            self.assertEqual(dispatch.status["reason"], "pv_import")
            self.assertEqual(calls[-1], ("number.feed", 3000))
            await tick(130)
            await tick(150)
            await tick(155)
            await tick(340)
            self.assertIn("boiler", dispatch.retry_after)
            self.assertEqual(calls[-1], ("number.feed", 3000))
            states.async_set("binary_sensor.plugged", "on", timestamp=at.timestamp())
            await tick(360)
            self.assertEqual(calls[-1], ("number.amps", 8))
            # A higher automatic rule keeps the running EV and the PV budget.
            states.async_set(
                "sensor.tomorrow",
                18,
                {"unit_of_measurement": "kWh"},
                timestamp=at.timestamp(),
            )
            await tick(362, ev=1840, battery=160)
            self.assertEqual(control.battery_cycle.mode_rule, "PV morgen")
            self.assertEqual(calls[-1], ("number.amps", 8))
            with patch.object(dt_util, "utcnow", return_value=at):
                rows = control.preview(entry.options["workspace"], entry.options, at)
                self.assertEqual(rows[0]["name"], "PV morgen")
                self.assertEqual(
                    next(r["dispatch"] for r in rows if "dispatch" in r),
                    dispatch.status,
                )
                self.assertEqual(dispatch.status["reason"], "pv_selected")
            await tick(365, battery=-100)
            self.assertEqual(dispatch.status["reason"], "pv_import")
            self.assertEqual(calls[-1], ("number.amps", 0))
            states.async_set("binary_sensor.upper", "off", timestamp=at.timestamp())
            await tick(370)
            self.assertEqual(dispatch.status["reason"], "input_permission")
            self.assertEqual(control.battery_cycle.requested_mode, "hold")
            with patch.object(dt_util, "utcnow", return_value=at):
                rows = control.preview(entry.options["workspace"], entry.options, at)
                self.assertEqual(
                    next(r for r in rows if r["name"] == "PV-Überschuss verteilen")[
                        "reason"
                    ],
                    "input_permission",
                )
                self.assertEqual(rows[1]["reason"], "input_permission")
            states.async_set("binary_sensor.upper", "on", timestamp=at.timestamp())
            await tick(375)
            states.async_set("binary_sensor.plugged", "off", timestamp=at.timestamp())
            await tick(650)
            self.assertEqual(calls[-1], ("number.feed", -2000))
            states.async_set(
                "sensor.tomorrow",
                18,
                {"unit_of_measurement": "kWh"},
                timestamp=at.timestamp(),
            )
            await tick(652, soc=44, battery=500, export=1000, heat=750)
            self.assertEqual(control.battery_cycle.mode_rule, "PV morgen")
            self.assertEqual(control.battery_cycle.state.phase, "charge")
            # The override cannot bypass 78 %. Wait for charge-only feedback.
            self.assertEqual(control.battery_cycle.requested_mode, "charge_only")
            self.assertEqual(dispatch.status["reason"], "pv_waiting_mode")
            await tick(653, soc=44, battery=500, export=1000, heat=0)
            self.assertEqual(calls[-1], ("number.feed", 3000))
            # Fresh readings after the stop and the 15 second restart delay.
            await tick(670, soc=44, battery=500, export=1000, heat=0)
            self.assertEqual(dispatch.status["reason"], "pv_selected")
            self.assertEqual(calls[-1], ("number.feed", -1000))
            control.supply.active = True
            control.supply.state = "uncertain"
            with patch.object(control.supply, "update"):
                await tick(675)
            self.assertEqual(calls[-1], ("number.feed", 3000))
            self.assertFalse(
                await control._command("number.feed", "set_value", value=-1000)
            )
            self.assertEqual(dispatch.status["reason"], "island_paused")
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))

    async def test_backup_runtime_without_grid_meter(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        coordinator = await self.configure_review(
            entry,
            {
                "energy_flow": {
                    "method": "ac",
                    "inverter_ac": "sensor.ac",
                    "invert_inverter_ac": True,
                    "inverter_dc": "sensor.dc",
                },
                "island": {
                    "mode": "active",
                    "frequency": "sensor.hz",
                    "battery_soc_entity": "sensor.soc",
                    "pv_power_entity": ["sensor.solar"],
                    "capacity_kwh": 10,
                    "reserve_soc": 10,
                    "efficiency": 90,
                    "inverter_efficiency_mode": "ac_dc",
                },
            },
        )
        start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0) + timedelta(
            hours=1
        )
        self.hass.states.async_set("sensor.test_grid", "unavailable")
        profile = coordinator.profile.week
        yesterday = dt_util.as_local(start).date() - timedelta(days=1)
        profile.days[yesterday] = [Block(900 * 300, 300) for _ in range(12)]
        saved = profile.dump()

        async def step(second, hz=51, ac=-0.4, soc=20):
            at = start + timedelta(seconds=second)
            for entity, value, unit in (
                ("hz", hz, "Hz"),
                ("ac", ac, "kW"),
                ("dc", 500, "W"),
                ("soc", soc, "%"),
                ("solar", 500, "W"),
            ):
                self.hass.states.async_set(
                    "sensor." + entity,
                    value,
                    {"unit_of_measurement": unit},
                    timestamp=at.timestamp(),
                )
            with patch.object(dt_util, "utcnow", return_value=at):
                await coordinator.async_refresh()
            self.assertTrue(coordinator.last_update_success)
            return overview_snapshot(coordinator, at)["supply"]

        for second in range(0, 310, 10):
            view = await step(second)
            self.assertIsNone(view["runtime_island"])
            self.assertIsNone(view["island_budget"])
        self.assertEqual(view["island_remaining"], 20)
        self.assertEqual(
            self.get_state(entry, "sensor", "runtime_dynamic"), "unavailable"
        )
        self.assertIsNone(coordinator.data["island_average"])
        self.assertEqual(
            self.get_state(entry, "sensor", "runtime_island"), "unavailable"
        )
        await step(310)
        view = await step(320)
        self.assertFalse(view["grid_ready"])
        self.assertEqual(view["house_entity"], "sensor.ac")
        self.assertTrue(view["estimated"])
        self.assertEqual(view["island_average"], 400)
        self.assertEqual(view["runtime_efficiency"]["inverter"]["source"], "ac_dc")
        self.assertIsNone(view["runtime_profile"])
        self.assertIsNone(coordinator.data["house_load"])
        # 1 kWh above reserve, 90% battery, 400 W AC / 80% = 500 W DC.
        # Live solar covers the first five minutes. No battery flow is added.
        self.assertAlmostEqual(view["runtime_island"], 1.8 + 5 / 60)
        for key, value in {
            "runtime_dynamic": view["runtime_island"],
            "runtime_current": view["runtime_island"],
            "island_current": 400,
            "island_average": 400,
            "island_progress": 100,
            "battery_energy": 1,
            "inverter_efficiency": 80,
            "inverter_loss": 100,
        }.items():
            self.assertAlmostEqual(
                float(self.get_state(entry, "sensor", key)), value, places=2
            )
        self.assertEqual(coordinator.runtime_details["model"], "island")
        self.assertNotEqual(
            self.get_state(entry, "sensor", "runtime_island"), "unavailable"
        )
        self.assertEqual(view["island_budget_status"], "no_forecast")
        self.assertEqual(
            self.get_state(entry, "sensor", "island_budget"), "unavailable"
        )
        forecast = coordinator.forecast
        forecast.hourly = {start: 400}
        forecast.hourly_updated_at = start
        with patch.object(
            forecast,
            "update",
            return_value={
                "power": None,
                "remaining": None,
                "today": None,
                "tomorrow": None,
            },
        ):
            view = await step(330)
        self.assertAlmostEqual(view["runtime_island"], 1.8 + (3600 - 330) / 3600)
        self.assertEqual(view["pv_method"], "hourly")
        self.assertEqual(view["island_budget_status"], "current_hour")
        target = start + timedelta(hours=2)
        forecast.hourly = {target: 400}
        with patch.object(
            forecast,
            "update",
            return_value=dict.fromkeys(("power", "remaining", "today", "tomorrow")),
        ):
            view = await step(335)
            # 720 usable Wh / (2 h minus 335 s), rounded down.
            self.assertEqual(view["island_budget"], 377)
            self.assertEqual(view["island_margin"], -23)
            self.assertEqual(view["island_budget_until"], target.isoformat())
            self.assertEqual(
                float(self.get_state(entry, "sensor", "island_margin")), -23
            )
            self.assertEqual(
                float(self.get_state(entry, "sensor", "island_budget")), 377
            )
            view = await step(340, soc="unavailable")
            self.assertIsNone(view["runtime_island"])
            self.assertIsNone(view["island_budget"])
            self.assertIsNone(view["island_budget_until"])
            self.assertEqual(
                self.get_state(entry, "sensor", "island_margin"), "unavailable"
            )
            self.assertEqual((await step(345, soc=10))["island_budget"], 0)
            self.assertEqual((await step(350, soc=10))["runtime_island"], 0)
            view = await step(360, ac="unavailable")
            self.assertIsNone(view["runtime_island"])
            self.assertIsNone(view["island_budget"])
            self.assertIsNotNone((await step(365))["island_budget"])
            view = await step(370, hz=50)
            self.assertIsNone(view["runtime_island"])
            self.assertIsNone(view["island_budget"])
            self.assertIsNone(view["island_margin"])
        for second in (380, 390, 400):
            view = await step(second)
        self.assertEqual(view["island_remaining"], 300)
        self.assertIsNone(view["runtime_island"])
        self.assertIsNone(view["island_budget"])
        self.assertEqual(profile.dump(), saved)

    async def test_island_controls_requests_and_solar_runtime(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        switches = []
        notices = []
        at = dt_util.utcnow()

        @callback
        def switch(call):
            item = call.data["entity_id"]
            if isinstance(item, list):
                item = item[0]
            switches.append((item, call.service))
            self.hass.states.async_set(item, call.service[5:], timestamp=at.timestamp())

        @callback
        def notify(call):
            notices.append(dict(call.data))

        for service in ("turn_on", "turn_off"):
            self.hass.services.async_register("switch", service, switch)
        self.hass.services.async_register("notify", "mobile_app_test", notify)
        for entity in (
            "switch.heat",
            "switch.shed",
            "switch.ev",
            "switch.extra",
            "switch.disabled",
            "binary_sensor.heat",
            "binary_sensor.ev",
        ):
            self.hass.states.async_set(entity, "on")
        self.hass.states.async_set(
            "number.ev", 6, {"min": 6, "max": 16, "step": 1, "unit_of_measurement": "A"}
        )
        self.hass.states.async_set("sensor.test_grid", "unavailable")
        draft = _snapshot(entry, self.hass)
        self.assertIn("notify.mobile_app_test", draft["notify_services"])
        load = {
            "id": "heat",
            "name": "Heat",
            "switch": "switch.heat",
            "enabled": True,
            "request": "binary_sensor.heat",
            "min_on": 120,
            "phases": [{"phase": "l1", "maximum": 3}],
        }
        workspace = {
            "island": {
                "mode": "active",
                "frequency": "sensor.hz",
                "capacity_kwh": 10,
                "reserve_soc": 10,
                "efficiency": 90,
                "house_power": "sensor.home",
                "ac_estimate": True,
                "battery_soc_entity": "sensor.soc",
                "charge_w": 2000,
                "pv_power_entity": ["sensor.pv_backup"],
                "currents": {"l1": "sensor.island_current"},
                "voltage": {"l1": "sensor.volts"},
                "limit_a": 10,
                "limit_w": 3000,
                "return_seconds": 15,
            },
            "energy_costs": {
                "enabled": True,
                "feed_price": 0.10,
                "fixed_buy_price": 0.30,
            },
            "notifications": {
                "recipients": ["notify.mobile_app_test"],
                "timeout": 30,
                "rules": [
                    {
                        "id": "entrance",
                        "name": "Backup",
                        "enabled": True,
                        "trigger": "supply:island",
                        "message": "On battery",
                    },
                    {
                        "id": "tariff",
                        "name": "Price",
                        "enabled": True,
                        "trigger": "rules:heat_rule",
                    },
                ],
            },
            "loads": [
                load,
                {
                    **load,
                    "enabled": False,
                    "id": "ignored",
                    "name": "Ignored",
                    "switch": "switch.disabled",
                },
            ],
            "rules": [
                {
                    "id": "heat_rule",
                    "load": "heat",
                    "name": "Time",
                    "action": "on",
                    "enabled": True,
                    "logic": "any",
                    "conditions": [
                        {"source": "window", "op": "eq", "value": "on"},
                        {
                            "source": "entity",
                            "entity": "binary_sensor.heat",
                            "op": "eq",
                            "value": "on",
                        },
                    ],
                }
            ],
            "device_rules": [
                {
                    "id": "extra",
                    "enabled": True,
                    "name": "Switch",
                    "start": [{"entity": "switch.extra", "service": "turn_on"}],
                    "stop": [],
                }
            ],
        }
        draft["options"].update(
            workspace=workspace,
            grid_limits={
                "import_positive": True,
                "l1": "sensor.mains",
                "shed_switches": ["switch.shed"],
            },
            wallbox={
                "enable_switch": "switch.ev",
                "request": "binary_sensor.ev",
                "current_number": "number.ev",
                "ev_l1": "sensor.ev",
                "maximum_a": 6,
            },
        )
        connection = MagicMock()
        await unwrap(websocket_save)(
            self.hass,
            connection,
            {
                "entry": entry.entry_id,
                "revision": draft["revision"],
                "configuration": draft,
                "confirmations": [],
                "id": 1,
            },
        )
        connection.send_error.assert_not_called()
        coordinator = self.hass.data[DOMAIN][entry.entry_id]
        self.assertEqual(coordinator.load.supply.cfg["house_power"], "sensor.home")
        c = coordinator.load
        start = dt_util.utcnow()

        # An established grid profile must not drive the island estimate.
        yesterday = dt_util.as_local(start).date() - timedelta(days=1)
        coordinator.profile.week.days[yesterday] = [
            Block(750 * 300, 300) for _ in range(12)
        ]

        async def step(seconds, hz=51, amps=2, house=450):
            nonlocal at
            at = start + timedelta(seconds=seconds)
            for entity, value, unit in [
                ("hz", hz, "Hz"),
                ("soc", 55, "%"),
                ("home", house, "W"),
                ("island_current", amps, "A"),
                ("volts", 230, "V"),
                ("pv_backup", 900, "W"),
                ("ev", 0, "A"),
                ("mains", 1, "A"),
            ]:
                self.hass.states.async_set(
                    "sensor." + entity,
                    value,
                    {"unit_of_measurement": unit},
                    timestamp=at.timestamp(),
                )
            if seconds >= 15:
                self.hass.states.async_set(
                    "sensor.test_grid",
                    0,
                    {"unit_of_measurement": "W"},
                    timestamp=at.timestamp(),
                )
            with patch.object(dt_util, "utcnow", return_value=at):
                await coordinator.async_refresh()
                await self.hass.async_block_till_done()
            self.assertTrue(coordinator.last_update_success)

        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            for sec in (0, 5, 10, 15):
                await step(sec)
            self.assertCountEqual(
                switches,
                [
                    (s, "turn_off")
                    for s in ("switch.heat", "switch.shed", "switch.ev", "switch.extra")
                ],
            )
            self.assertEqual(c.supply.state, "island")
            self.assertEqual(self.get_state(entry, "sensor", "supply_mode"), "island")
            self.assertEqual(self.get_state(entry, "sensor", "base_load"), "450.0")
            self.assertEqual(coordinator.data["pv_power"], 900)
            # Neither immediate nor profile estimates bypass the measuring phase.
            for key in (
                "runtime_profile",
                "runtime_base",
                "runtime_now",
                "runtime_island",
            ):
                self.assertIsNone(coordinator.data[key])
            self.assertEqual(coordinator.island_demand.remaining, 295)
            self.assertNotIn("runtime_without_pv", coordinator.data)
            self.assertIsNone(coordinator.data["grid_power"])
            self.assertIsNone(coordinator.data["tariff_window_active"])
            self.assertIsNone(coordinator.data["current_tariff"])
            view = overview_snapshot(coordinator, at)
            self.assertEqual(view["supply"]["savings_status"], "active")
            self.assertNotIn("runtime_without_pv", view["supply"])
            self.assertEqual(coordinator.data["lifetime_cost"], 0)
            self.assertAlmostEqual(
                coordinator.data["lifetime_pv_saving"], 450 * 5 / 3600000 * 0.30
            )
            self.assertAlmostEqual(
                view["energy_costs"]["periods"]["year"]["total_saving"],
                450 * 5 / 3600000 * 0.30,
            )
            self.assertEqual(view["summary"]["house_load"], 450)
            self.assertFalse(view["summary"]["mains"])
            points = [
                row.get("entity") for group in view["groups"].values() for row in group
            ]
            self.assertNotIn("sensor.test_grid", points)
            self.assertIn("sensor.pv_backup", points)
            self.assertIn("sensor.island_current", points)
            self.assertEqual(len(view["notifications"]["requests"]), 2)
            self.assertEqual(len(notices), 3)
            self.assertIn("On battery", [n["message"] for n in notices])
            heat = next(n for n in notices if n["message"].startswith("Heat"))
            approve = heat["data"]["actions"][0]["action"]
            self.assertNotIn(approve, json.dumps(view))
            with patch.object(dt_util, "utcnow", return_value=at):
                self.hass.bus.async_fire(
                    "mobile_app_notification_action", {"action": approve}
                )
                await self.hass.async_block_till_done()
            self.assertTrue(c.notifications.allowed("heat"))
            request = next(
                row
                for row in view["notifications"]["requests"]
                if row["name"] == "Ladestation"
            )
            with patch.object(dt_util, "utcnow", return_value=at):
                websocket_supply_response(
                    self.hass,
                    connection,
                    {
                        "id": 2,
                        "entry": entry.entry_id,
                        "approve": False,
                        "request": request["id"],
                    },
                )
            self.assertEqual(
                connection.send_result.call_args.args[1], {"accepted": True}
            )
            self.assertFalse(c.notifications.respond(request["id"], True, at))
            await step(20, amps=9)
            self.assertNotIn(("switch.heat", "turn_on"), switches)
            await step(25, house=2900)
            self.assertNotIn(("switch.heat", "turn_on"), switches)
            await step(30)
            self.assertIn(("switch.heat", "turn_on"), switches)
            self.assertNotIn(("switch.ev", "turn_on"), switches)
            self.hass.states.async_set(
                "binary_sensor.heat", "off", timestamp=at.timestamp()
            )
            await step(35)
            self.assertEqual(c._state("switch.heat"), "off")
            self.hass.states.async_set(
                "binary_sensor.heat", "on", timestamp=at.timestamp() + 1
            )
            await step(40)
            self.assertFalse(c.notifications.allowed("heat"))
            with patch.object(dt_util, "utcnow", return_value=at):
                self.hass.bus.async_fire(
                    "mobile_app_notification_action", {"action": approve}
                )
                await self.hass.async_block_till_done()
            self.assertFalse(c.notifications.allowed("heat"))
            for t in range(45, 75, 5):
                await step(t)
            self.assertEqual(c.notifications.requests["heat"].state, "expired")
            self.assertEqual(len(notices), 4)
            self.hass.states.async_set(
                "binary_sensor.ev", "off", timestamp=at.timestamp()
            )
            await step(75)
            self.hass.states.async_set(
                "binary_sensor.ev", "on", timestamp=at.timestamp() + 1
            )
            await step(80)
            new_ev = c.notifications.requests[WALLBOX_RULE_TARGET]
            self.assertTrue(c.notifications.respond(new_ev.nonce, True, at))
            await step(85)
            self.assertIn(("switch.ev", "turn_on"), switches)
            self.assertEqual(c._state("switch.ev"), "on")
            saved = coordinator.data["lifetime_total_saving"]
            self.assertGreater(saved, 450 * 75 / 3600000 * 0.30)
            await step(90, 50)
            self.assertEqual(c._state("switch.ev"), "off")
            self.assertFalse(c.notifications.requests)
            for t in (95, 100):
                await step(t, 50)
                self.assertEqual(c.supply.state, "returning")
            await step(105, 50)
            self.assertEqual(c.supply.state, "grid")
            self.assertEqual(coordinator.data["grid_power"], 0)
            self.assertIsNone(coordinator.data["runtime_base"])
            self.assertEqual(coordinator.data["lifetime_total_saving"], saved)
            self.assertEqual(coordinator.data["lifetime_cost"], 0)
            self.assertIsNone(coordinator.energy_costs.island_status)
        self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
        self.assertIsNone(c.notifications._unsubscribe)

    async def test_island_does_not_issue_battery_hold_on_update_or_unload(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 65, {"unit_of_measurement": "%"})
        self.hass.states.async_set(
            "select.battery",
            "automatic",
            {"options": ["automatic", "hold", "charge_only", "discharge_only"]},
        )
        self.hass.states.async_set("switch.grid_charge", "off")
        workspace = {
            "island": {"mode": "active", "frequency": "sensor.hz"},
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.battery",
                "grid_charge_switch": "switch.grid_charge",
                "pv_release": "none",
            },
        }
        normal = await self.configure_review(
            entry,
            {"battery_cycle": workspace["battery_cycle"]},
            data={"battery_soc_entity": "sensor.soc"},
        )
        with patch.object(normal.load.battery_cycle, "_apply") as shutdown:
            coordinator = await self.configure_review(
                entry, workspace, data={"battery_soc_entity": "sensor.soc"}
            )
            shutdown.assert_not_awaited()
        ctl = coordinator.load
        with (
            patch.object(
                HomeAssistant,
                "is_running",
                new_callable=PropertyMock,
                return_value=True,
            ),
            patch.object(ctl.battery_cycle, "_apply") as send,
        ):
            await coordinator.async_refresh()
            self.assertTrue(ctl.supply.paused)
            self.assertTrue(
                await ctl.async_apply_battery_rules(ctl.workspace["battery_rules"])
            )
            self.assertFalse(
                await ctl._command("select.battery", "select_option", option="hold")
            )
            self.assertTrue(await self.hass.config_entries.async_unload(entry.entry_id))
            send.assert_not_awaited()

    async def test_wallbox_checks_every_phase_and_reports_actual_permission(self):
        entry = await self.add_open_hems()
        phases = ("l1", "l2", "l3")
        coordinator = await self.configure_review(
            entry,
            {
                "rules": [
                    {
                        "id": "ev",
                        "name": "Laden",
                        "load": WALLBOX_RULE_TARGET,
                        "action": "on",
                        "enabled": True,
                    }
                ]
            },
            grid_limits={
                "import_positive": True,
                **{p: "sensor.grid_" + p for p in phases},
            },
            wallbox={
                "enable_switch": "switch.ev",
                "current_number": "number.limit",
                "request": "binary_sensor.plugged",
                **{"ev_" + p: "sensor.ev_" + p for p in phases},
            },
        )
        load = coordinator.load
        publish = self.hass.states.async_set
        publish("binary_sensor.plugged", "on")
        attrs = {"unit_of_measurement": "A"}
        calls = []

        @callback
        def record(call):
            calls.append((call.service, call.data.get("value")))

        self.hass.services.async_register("switch", "turn_off", record)
        self.hass.services.async_register("number", "set_value", record)
        now = dt_util.utcnow()
        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            for phase in phases:
                calls.clear()
                publish("switch.ev", "on")
                publish("number.limit", 6, {**attrs, "min": 6, "max": 16, "step": 1})
                for p in phases:
                    publish(
                        "sensor.grid_" + p,
                        20 if p == phase else 6,
                        attrs,
                        timestamp=now.timestamp(),
                    )
                    publish(
                        "sensor.ev_" + p,
                        16 if p == phase else 6,
                        attrs,
                        timestamp=now.timestamp() - (12 if p == phase else 0),
                    )
                preview = load.preview(load.workspace, entry.options, now)[0]
                self.assertEqual(
                    (preview["action"], preview["reason"]), ("off", "measurement_skew")
                )
                self.assertFalse(calls)
                result = await load.async_update(now)
                self.assertEqual(result["wallbox_current_limit"], 0)
                self.assertEqual(calls, [("turn_off", None)])
                self.assertEqual(load.wallbox_plan.reason, "measurement_skew")
                publish("sensor.ev_" + phase, 6, attrs, timestamp=now.timestamp())
                self.assertEqual(
                    load.preview(load.workspace, entry.options, now)[0]["targets"][
                        phase
                    ],
                    9,
                )
                result = await load.async_update(now)
                self.assertEqual(result["wallbox_current_limit"], 9)
                self.assertEqual(calls[-1], ("set_value", 9))
                now += timedelta(seconds=20)
            publish("binary_sensor.plugged", "off")
            now -= timedelta(seconds=20)
            await load.async_update(now)
            rule = overview_snapshot(coordinator, now)["active_rules"][0]
            preview = load.preview(load.workspace, entry.options, now)[0]
            self.assertEqual(
                (rule["name"], rule["status"], rule["reason"]),
                ("Laden", "off", "missing_request"),
            )
            self.assertEqual(
                (preview["action"], preview["reason"]), ("off", "missing_request")
            )

    async def test_load_preview_shares_phase_and_runtime_guards_without_writing(self):
        entry = await self.add_open_hems()
        workspace = {
            "loads": [
                {
                    "id": "heat",
                    "name": "Heizung",
                    "switch": "switch.heat",
                    "enabled": True,
                    "min_off": 1,
                    "min_on": 1,
                    "phases": [{"phase": "l1", "maximum": 5}],
                }
            ],
            "rules": [
                {
                    "id": "go",
                    "name": "Start",
                    "load": "heat",
                    "action": "on",
                    "enabled": True,
                }
            ],
        }
        coordinator = await self.configure_review(
            entry, workspace, grid_limits={"l1": "sensor.grid", "import_positive": True}
        )
        load = coordinator.load
        start = dt_util.utcnow()
        self.hass.states.async_set("switch.heat", "off", timestamp=start.timestamp())
        with patch.object(
            HomeAssistant, "is_running", new_callable=PropertyMock, return_value=True
        ):
            for seconds, amps, reason in (
                (1, 5, "minimum_off"),
                (61, 20, "phase_limit"),
                (62, 15, "Start"),
                (63, 15, "minimum_on"),
            ):
                now = start + timedelta(seconds=seconds)
                self.hass.states.async_set(
                    "sensor.grid",
                    amps,
                    {"unit_of_measurement": "A"},
                    timestamp=now.timestamp(),
                )
                if seconds == 63:
                    self.hass.states.async_set(
                        "switch.heat", "on", timestamp=now.timestamp()
                    )
                    load.workspace["rules"][0]["action"] = "off"
                history = list(load.managed.history)
                with patch.object(load, "_command", return_value=True) as command:
                    preview = load.preview(load.workspace, entry.options, now)[0]
                    self.assertEqual(list(load.managed.history), history)
                    command.assert_not_called()
                    await load.async_update(now)
                    if seconds == 62:
                        command.assert_awaited_once_with("switch.heat", "turn_on")
                status = load.managed.status["heat"]
                self.assertEqual(preview["reason"], reason)
                self.assertEqual(
                    (preview["action"], reason), (status["action"], status["reason"])
                )
                active = overview_snapshot(coordinator, now)["active_rules"][0]
                self.assertEqual(active["name"], "Start")
                self.assertEqual(active["status"], preview["action"])
                if reason != "Start":
                    self.assertEqual(active["reason"], reason)
                    self.assertNotIn("rule_id", status)

    async def test_missing_and_capped_tariff_windows_in_preview_and_operation(self):
        entry = await self.add_open_hems()
        local = dt_util.start_of_local_day() + timedelta(hours=12)
        now = local.astimezone(UTC)
        for mode, tariff, rows in [
            ("sensor", {"price_source": "sensor.price"}, []),
            ("api", {"price_url": "https://example.test/prices"}, []),
            (
                "weekly",
                {},
                [
                    {
                        "day": local.weekday(),
                        "start": "00:00",
                        "end": "23:45",
                        "price": 0.3,
                    }
                ],
            ),
        ]:
            with (
                self.subTest(mode=mode),
                patch(
                    "custom_components.open_hems.tariff_source.async_fetch_prices",
                    return_value=(),
                ),
            ):
                c = await self.configure_review(
                    entry, {"tariff_mode": mode, "weekly": rows}, tariff=tariff
                )
                load = c.load
                if mode == "api":
                    load.tariff_source.last_success = now - timedelta(minutes=31)
                    load.tariff_source._next_poll = now + timedelta(minutes=5)
                for op, value in [("eq", "off"), ("ne", "on")]:
                    rule = {
                        "load": "test",
                        "name": "Start",
                        "enabled": True,
                        "priority": 1,
                        "action": "on",
                        "conditions": [{"source": "window", "op": op, "value": value}],
                    }
                    for price, window in [
                        load._tariff_values(now),
                        load.preview_tariff(load.workspace, load.tariff, now, local)[
                            :2
                        ],
                    ]:
                        self.assertIsNone(window)
                        self.assertEqual(
                            decide(
                                self.hass,
                                {"rules": [rule]},
                                {"id": "test"},
                                now,
                                local,
                                price,
                                window,
                            ).action,
                            "off",
                        )
        for ceiling in (0.2, 0.5):
            c = await self.configure_review(
                entry,
                {
                    "tariff_mode": "weekly",
                    "weekly": [
                        {
                            "day": local.weekday(),
                            "start": "00:00",
                            "end": "24:00",
                            "price": 0.3,
                        }
                    ],
                },
                tariff={"maximum_price": ceiling},
            )
            self.assertEqual(c.load._tariff_values(now), (0.3, False))
            self.assertEqual(
                c.load.preview_tariff(c.load.workspace, c.load.tariff, now, local)[:2],
                (0.3, False),
            )
            self.assertEqual(c.load._window is None, ceiling < 0.3)

    async def test_formula_live_source_age_and_explicit_reference_survive_reload(self):
        entry = await self.add_open_hems()
        now = dt_util.utcnow()
        for entity, value in (("sensor.watts", 4500), ("sensor.start", 0)):
            self.hass.states.async_set(entity, value, timestamp=now.timestamp() - 600)
        formula = {
            "id": "power",
            "name": "Leistung",
            "tokens": [
                {"kind": "entity", "entity": "sensor.watts"},
                {"kind": "operator", "value": "-"},
                {"kind": "entity", "entity": "sensor.start", "reference": True},
            ],
        }
        coordinator = await self.configure_review(entry, {"formulas": [formula]})
        result = entity_registry.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_formula_power"
        )

        def test_source(entity):
            condition = {
                "source": "entity",
                "entity": entity,
                "op": "ge",
                "value": 4000,
                "max_age": 120,
            }
            at = dt_util.utcnow()
            return evaluate_conditions(
                self.hass,
                {},
                {"conditions": [condition]},
                at,
                dt_util.as_local(at),
                None,
                None,
            )

        for entity in ("sensor.watts", result):
            self.assertIsNone(test_source(entity))
        self.hass.states.async_set("sensor.watts", 4500)
        await coordinator.async_refresh()
        for entity in ("sensor.watts", result):
            self.assertTrue(test_source(entity))
        self.hass.states.async_set("sensor.start", "unknown")
        await coordinator.async_refresh()
        self.assertIsNone(test_source(result))

    async def test_only_one_owner_on_import_save_and_startup_then_deliberate_takeover(
        self,
    ):
        first, second = await self.add_open_hems(), await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 45, {"unit_of_measurement": "%"})
        self.hass.states.async_set(
            "select.mode", "hold", {"options": ["hold", "automatic", "charge_only"]}
        )
        self.hass.states.async_set("switch.ac", "off")
        workspace = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.ac",
                "pv_release": "none",
            }
        }
        core = {"battery_soc_entity": "sensor.soc"}
        await self.configure_review(first, workspace, data=core)
        await self.configure_review(second, {}, data=core)
        draft = _snapshot(second)
        draft["options"]["workspace"] = workspace
        connection = MagicMock()
        msg = {"id": 20, "entry": second.entry_id, "revision": draft["revision"]}
        unwrap(websocket_export)(
            self.hass,
            connection,
            {"id": 10, "entry": first.entry_id, "include_entities": True},
        )
        backup = connection.send_result.call_args.args[1]
        unwrap(websocket_import)(self.hass, connection, {**msg, "backup": backup})
        self.assertIn("select.mode", connection.send_error.call_args.args[2])
        connection.reset_mock()
        await unwrap(websocket_save)(
            self.hass, connection, {**msg, "configuration": draft, "confirmations": []}
        )
        self.assertIn("select.mode", connection.send_error.call_args.args[2])
        self.assertFalse(second.options["workspace"].get("battery_rules"))
        await self.hass.config_entries.async_unload(second.entry_id)
        self.hass.config_entries.async_update_entry(second, options=dict(first.options))
        with patch(
            "custom_components.open_hems.load_controller.LoadController._command"
        ) as command:
            self.assertFalse(
                await self.hass.config_entries.async_setup(second.entry_id)
            )
            command.assert_not_called()
        self.assertNotIn(second.entry_id, self.hass.data[DOMAIN])
        self.assertTrue(await self.hass.config_entries.async_unload(first.entry_id))
        self.assertTrue(await self.hass.config_entries.async_reload(second.entry_id))

    async def test_reconfigure_respects_required_measurements_for_active_features(self):
        entry = await self.add_open_hems()
        workspace = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.ac",
                "pv_release": "none",
            },
            "energy_costs": {"enabled": True, "feed_price": 0.1},
        }
        await self.configure_review(
            entry, workspace, data={"battery_soc_entity": "sensor.soc"}
        )
        flow = self.hass.config_entries.flow
        for key, error in [
            ("battery_soc_entity", "battery_soc"),
            ("grid_power_entity", "cost_grid"),
        ]:
            draft = _snapshot(entry)
            draft["data"].pop(key)
            with self.assertRaises(vol.Invalid):
                _validated(entry, draft, [], self.hass)
            form = await flow.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            result = await flow.async_configure(form["flow_id"], draft["data"])
            self.assertEqual(result["errors"], {"base": error})
            self.assertIn(key, entry.data)
            flow.async_abort(form["flow_id"])
        await self.configure_review(entry, {})
        form = await flow.async_init(
            DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
        )
        result = await flow.async_configure(form["flow_id"], dict(_BASE_DATA))
        self.assertEqual(result["reason"], "reconfigure_successful")
        await self.hass.async_block_till_done()
        self.assertNotIn("battery_soc_entity", entry.data)

    async def test_override_observes_both_soc_thresholds_across_reload(self):
        entry = await self.add_open_hems()
        publish = self.hass.states.async_set
        modes = ["hold", "automatic", "charge_only", "discharge_only"]
        publish("select.mode", "hold", {"options": modes})
        publish("switch.ac", "off")
        writes = []

        @callback
        def select(call):
            writes.append(call.data["option"])
            publish("select.mode", writes[-1], {"options": modes})

        self.hass.services.async_register("select", "select_option", select)
        workspace = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.ac",
                "pv_release": "none",
                "lower_soc": 30,
                "upper_soc": 60,
                "after_upper_soc_mode": "automatic",
                "rule_priority": 1,
            },
            "battery_rules": [
                {
                    "id": "priority",
                    "name": "Priorität",
                    "enabled": True,
                    "action": "mode",
                    "target": "automatic",
                    "priority": 2,
                    "conditions": [
                        {
                            "source": "entity",
                            "entity": "input_boolean.override",
                            "op": "eq",
                            "value": "on",
                        }
                    ],
                }
            ],
        }
        await self.configure_review(
            entry, workspace, data={"battery_soc_entity": "sensor.soc"}
        )

        async def tick(soc, override, expected, phase):
            publish("sensor.soc", soc, {"unit_of_measurement": "%"})
            publish("input_boolean.override", override)
            cycle = self.hass.data[DOMAIN][entry.entry_id].load.battery_cycle
            cycle.update(dt_util.utcnow(), block_priority=-10002, grid_block=None)
            if cycle._task:
                await cycle._task
            self.assertEqual(self.hass.states.get("select.mode").state, expected)
            self.assertEqual(cycle.state.phase, phase)

        await tick(45, "off", "charge_only", "charge")
        await tick(61, "on", "automatic", "discharge")
        await tick("unavailable", "on", "hold", "discharge")
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        await tick(54, "on", "automatic", "discharge")
        await tick(50, "off", "automatic", "discharge")
        await tick(29, "on", "charge_only", "charge")
        await tick(40, "off", "charge_only", "charge")

    async def test_shedding_does_not_wait_for_hourly_solar_and_unload_cancels_fetch(
        self,
    ):
        entry = await self.add_open_hems()
        ready, release, shed, stopped = Event(), Event(), Event(), Event()
        entity = (
            entity_registry.async_get(self.hass)
            .async_get_or_create(
                "sensor", "forecast_solar", "roof_energy_production_tomorrow"
            )
            .entity_id
        )
        self.hass.states.async_set(entity, 4, {"unit_of_measurement": "kWh"})

        async def delayed(*args):
            ready.set()
            try:
                await release.wait()
            finally:
                stopped.set()
            return {}

        @callback
        def turn_off(call):
            self.hass.states.async_set(call.data["entity_id"], "off")
            shed.set()

        self.hass.services.async_register("switch", "turn_off", turn_off)
        self.hass.services.async_register(
            "forecast_solar",
            "get_forecast",
            delayed,
            supports_response=SupportsResponse.ONLY,
        )
        with patch(
            "custom_components.open_hems.solar_forecast.SolarForecast._get_hours",
            side_effect=delayed,
        ):
            async with timeout(2):
                c = await self.configure_review(
                    entry,
                    {"forecasts": [{"id": "roof", "name": "Roof", "entry": "roof"}]},
                    grid_limits={
                        "l1": "sensor.grid",
                        "import_positive": True,
                        "shed_switches": ["switch.boiler"],
                    },
                )
                await ready.wait()
                self.hass.states.async_set(
                    "sensor.grid", 26, {"unit_of_measurement": "A"}
                )
                self.hass.states.async_set("switch.boiler", "on")
                with patch.object(
                    HomeAssistant,
                    "is_running",
                    new_callable=PropertyMock,
                    return_value=True,
                ):
                    await c.async_refresh()
                self.assertTrue(shed.is_set())
                self.assertFalse(stopped.is_set())
                self.assertTrue(
                    await self.hass.config_entries.async_unload(entry.entry_id)
                )
                self.assertTrue(stopped.is_set())
                self.assertTrue(c.forecast._task.done())

    async def test_savings_command_is_admin_only_and_entry_scoped(self):
        entry = await self.add_open_hems()
        coordinator = await self.configure_review(
            entry,
            {
                "energy_costs": {
                    "enabled": True,
                    "fixed_buy_price": 0.3,
                    "feed_price": 0.05,
                }
            },
        )
        costs = coordinator.energy_costs
        today = dt_util.now().date().isoformat()
        costs.data["days"][today] = {
            "priced": 60,
            "reference_seconds": 60,
            "reference": 7,
            "reference_net": 2,
        }
        connection = MagicMock()
        msg = {"id": 44, "entry": entry.entry_id}
        connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            websocket_savings(self.hass, connection, msg)
        connection.user.is_admin = True
        await unwrap(websocket_savings)(
            self.hass, connection, {**msg, "day": "2027-02-29"}
        )
        self.assertEqual(connection.send_error.call_args.args[1], "invalid_period")
        await unwrap(websocket_savings)(
            self.hass, connection, {**msg, "entry": "unknown"}
        )
        self.assertEqual(connection.send_error.call_args.args[1], "not_found")
        connection.send_result.assert_not_called()
        await unwrap(websocket_savings)(self.hass, connection, msg)
        ident, details = connection.send_result.call_args.args
        self.assertEqual(ident, 44)
        self.assertEqual(details["first_day"], today)
        self.assertEqual(details["months"][0]["total_saving"], 5)
        self.assertNotIn(
            "months", overview_snapshot(coordinator, dt_util.utcnow())["energy_costs"]
        )

    async def test_full_and_portable_cost_history_around_zurich_midnight(self):
        entry = await self.add_open_hems()
        coordinator = await self.configure_review(
            entry,
            {
                "energy_costs": {
                    "enabled": True,
                    "fixed_buy_price": 0.3,
                    "feed_price": 0.05,
                }
            },
        )
        costs = coordinator.energy_costs
        zone = ZoneInfo("Europe/Zurich")
        before = datetime(2026, 12, 14, 23, 59, 55, tzinfo=zone)
        costs.previous = None
        costs.data["days"] = {
            (before.date() - timedelta(days=i)).isoformat(): {
                "priced": 60,
                "reference_seconds": 60,
                "import_cost": 1.0,
                "reference_net": 1.0,
                "reference": 2.0,
                "comparisons": 1,
                "shift": 0.25,
            }
            for i in range(401)
        }
        for seconds in (0, 10):
            costs.update(
                before + timedelta(seconds=seconds), 7200, zone, grid_power=3600
            )
            self.assertEqual(len(costs.data["days"]), 401)
            self.assertEqual(
                costs.data["archived"].get("import_cost", 0), int(seconds > 0)
            )
            expected = costs.lifetime_values()
            self.assertAlmostEqual(expected["lifetime_cost"], 401 + seconds * 0.0003)
            for full in (True, False):
                with self.subTest(seconds=seconds, include_entities=full):
                    connection = MagicMock()
                    msg = {"entry": entry.entry_id, "id": 1}
                    unwrap(websocket_export)(
                        self.hass,
                        connection,
                        {**msg, "include_entities": full, "include_cost_history": True},
                    )
                    connection.send_error.assert_not_called()
                    backup = connection.send_result.call_args.args[1]
                    settings = (
                        [] if full else portable_settings(backup["configuration"])
                    )
                    assignments = {
                        field["slot"]: f"{field['domain']}.rebound_{field['slot'][4:]}"
                        for row in settings
                        for field in row["fields"]
                    }
                    unwrap(websocket_import)(
                        self.hass,
                        connection,
                        {
                            **msg,
                            "revision": _snapshot(entry)["revision"],
                            "backup": backup,
                            "assignments": assignments,
                        },
                    )
                    connection.send_error.assert_not_called()
                    history = connection.send_result.call_args.args[1]["cost_history"]
                    self.assertEqual(history, backup["cost_history"])
                    with patch.object(costs, "data", history):
                        self.assertEqual(costs.lifetime_values(), expected)


class WorkspaceCalculationsTest(unittest.TestCase):
    def test_lowering_legacy_cycle_preserves_mode_order_and_profiles(self):
        profile = {"id": "profile", "action": "profile", "priority": 3}
        old = {
            "battery_cycle": {"enabled": True, "priority": -1},
            "permissions": [{"priority": -1}],
            "battery_rules": [
                {"id": "second", "action": "mode", "priority": 4},
                profile,
                {"id": "first", "action": "mode", "priority": 8},
            ],
        }
        new = upgrade_battery_order(old)
        self.assertEqual(new["battery_cycle"]["rule_priority"], -1)
        self.assertEqual(
            [(r["id"], r["priority"]) for r in new["battery_rules"]],
            [("first", -1), ("second", -1), ("profile", 3)],
        )
        self.assertEqual(old["battery_rules"][0]["priority"], 4)

    def test_battery_order_migration_keeps_overrides_and_is_idempotent(self):
        old = {
            "battery_cycle": {"enabled": True, "priority": 8, "rule_priority": 2},
            "permissions": [{"priority": 5}, {"priority": 8}],
            "battery_rules": [{"action": "mode", "priority": 7}],
        }
        new = upgrade_battery_order(old)
        self.assertEqual(new["battery_cycle"], {"enabled": True, "rule_priority": 6})
        self.assertEqual(new["battery_rules"], old["battery_rules"])
        self.assertEqual(upgrade_battery_order(new), new)
        # Retain the higher mode's guard at 5 without also gating on 3.
        old["permissions"].append({"priority": 3})
        old["battery_rules"][0]["priority"] = 4
        self.assertEqual(
            upgrade_battery_order(old)["battery_cycle"]["rule_priority"], 3.5
        )
        old["battery_cycle"]["enabled"] = False
        self.assertEqual(
            upgrade_battery_order(old)["battery_cycle"]["rule_priority"], 2
        )

    def test_local_weekly_slots_keep_the_repeated_hour(self):
        rows = [
            {"day": 6, "start": "00:00", "end": "02:30", "price": 0.1},
            {"day": 6, "start": "02:30", "end": "24:00", "price": 0.2},
        ]
        slots = weekly_slots(rows, date(2026, 10, 25), ZoneInfo("Europe/Zurich"))
        self.assertEqual(
            sum((slot.end - slot.start for slot in slots), timedelta()),
            timedelta(hours=25),
        )
        self.assertEqual([slot.price for slot in slots], [0.1, 0.2, 0.1, 0.2])
        self.assertEqual(slots[1].start, datetime(2026, 10, 25, 0, 30, tzinfo=UTC))

    def test_phase_targets_respect_voltage_and_limit_with_an_unused_phase(self):
        volts = {"l1": 230, "l2": 230, "l3": 230}
        targets = asymmetric_targets(
            {"l1": 9, "l2": 9, "l3": 0},
            {},
            {"l1": 16, "l2": 16},
            volts,
            23,
            3680,
        )
        self.assertEqual(targets, {"l1": 7, "l2": 7})
