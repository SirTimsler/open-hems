"""Run with python -m unittest tests.browser_settings after installing Playwright and Chromium."""

import json
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from inspect import isawaitable, unwrap
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from homeassistant.components import frontend
from homeassistant.util import dt as dt_util
from playwright.async_api import async_playwright, expect

from custom_components.open_hems.load_profile import Block
from custom_components.open_hems.overview import websocket_overview
from custom_components.open_hems.settings import (
    _snapshot,
    _validated,
    websocket_archive,
    websocket_export,
    websocket_get,
    websocket_import,
    websocket_log,
    websocket_preview,
    websocket_replay,
    websocket_save,
    websocket_savings,
    websocket_vse_status,
)
from tests.test_formula_measurements import battery_formula
from tests.test_open_hems import HomeAssistantTestCase
from tests.test_solar_forecast import add_provider

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components/open_hems/frontend"


class SettingsBrowserTest(HomeAssistantTestCase):
    @asynccontextmanager
    async def panel(self, *, early_properties=False):
        panel = self.hass.data[frontend.DATA_PANELS]["open-hems"]
        module_url = panel.config["_panel_custom"]["module_url"]
        errors, calls = [], []

        async def call_ws(message):
            calls.append(message)
            handler = {
                "open_hems/overview": websocket_overview,
                "open_hems/savings": websocket_savings,
                "open_hems/rule_replay": websocket_replay,
                "open_hems/settings": websocket_get,
                "open_hems/settings/import": websocket_import,
                "open_hems/settings/export": websocket_export,
                "open_hems/settings/archive": websocket_archive,
                "open_hems/settings/log": websocket_log,
                "open_hems/settings/save": websocket_save,
                "open_hems/settings/vse_status": websocket_vse_status,
                "open_hems/settings/preview": websocket_preview,
            }[message["type"]]
            connection = MagicMock()
            connection.user.id = "test-admin"
            result = unwrap(handler)(self.hass, connection, {"id": 1, **message})
            if isawaitable(result):
                await result
            if connection.send_error.called:
                args, details = connection.send_error.call_args
                return {"error": {"code": args[1], "message": args[2], **details}}
            return {
                "result": json.loads(
                    json.dumps(connection.send_result.call_args.args[1], default=str)
                )
            }

        async def serve(route):
            filename = Path(urlsplit(route.request.url).path).name
            if filename.endswith(".js"):
                await route.fulfill(
                    path=FRONTEND / filename, content_type="text/javascript"
                )
            else:
                await route.fulfill(
                    content_type="text/html",
                    body="""<!doctype html>
                    <style>html,body {height:100%;margin:0}</style>
                    <open-hems-overview></open-hems-overview>
                    <script type="module">
                      const early = EARLY_PROPERTIES;
                      const moduleUrl = "PANEL_MODULE_URL";
                      if (!early) await import(moduleUrl);
                      const panel = document.querySelector("open-hems-overview");
                      panel.narrow = true;
                      panel.hass = {
                        language:"de-CH", themes:{darkMode:true}, states:{},
                        async callWS(msg) {
                          const reply = await window.callWS(msg);
                          if (reply.error) throw reply.error;
                          return reply.result;
                        },
                      };
                      if (early) await import(moduleUrl);
                    </script>""".replace("PANEL_MODULE_URL", module_url).replace(
                        "EARLY_PROPERTIES", json.dumps(early_properties)
                    ),
                )

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                executable_path=os.getenv("HEMS_BROWSER")
            )
            page = await browser.new_page(viewport={"width": 360, "height": 760})
            page.set_default_timeout(4500)
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.expose_function("callWS", call_ws)
            await page.route("**/*", serve)
            await page.goto("http://localhost/")

            def button(name):
                return page.get_by_role("button", name=name, exact=True)

            yield page, button, calls
            self.assertFalse(errors)
            await browser.close()

    async def test_consumption_profile_and_exclusion_reload(self):
        self.set_measurements()
        self.hass.states.async_set("sensor.ev", 400, {"unit_of_measurement": "W"})
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, _):
            title = "7-Tage-Verbrauchsprofil"
            await button("Konfiguration").click()
            await button("Messungen").click()
            await page.get_by_text(title, exact=True).click()
            await button("Verbraucher abziehen").click()
            await page.locator("open-hems-overview").evaluate("""panel => {
                panel.hass = {...panel._hass, states:{"sensor.ev":{state:"400",attributes:{unit_of_measurement:"W"}}}};
            }""")
            meter = page.get_by_label("Leistung des Verbrauchers", exact=True)
            await meter.fill("sensor.ev")
            await page.keyboard.press("Enter")
            await button("«Messungen» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertEqual(
                entry.options["workspace"]["profile_exclusions"], ["sensor.ev"]
            )
            profile = self.hass.data["open_hems"][entry.entry_id].profile
            start = datetime.now(profile.zone).replace(hour=10, minute=5) - timedelta(
                days=1
            )
            for second in range(0, 301, 5):
                profile.week.sample(
                    start + timedelta(seconds=second), 470, profile.zone
                )
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await page.get_by_text(title, exact=True).click()
                table = page.locator(".load-profile table")
                await expect(table.locator("tbody tr")).to_have_count(12)
                await expect(table.locator("tbody tr").nth(5)).to_contain_text("470 W")
                await expect(table.locator('[aria-current="time"]')).to_have_count(1)
                self.assertTrue(
                    await table.evaluate(
                        "el => el.getBoundingClientRect().right <= innerWidth"
                    )
                )
                await button("Konfiguration").click()
                await button("Messungen").click()
                await expect(meter).to_have_value("sensor.ev")

    async def test_energy_flow_selection_and_reload(self):
        self.set_measurements(grid=-0.1)
        self.hass.states.async_set("sensor.ac", -750, {"unit_of_measurement": "W"})
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, _):
            await button("Konfiguration").click()
            await button("Messungen").click()
            method = page.get_by_label("Hausverbrauch im Netzbetrieb")
            await expect(method).to_have_value("dc")
            await method.select_option("ac")
            await page.locator("open-hems-overview").evaluate("""panel => {
                panel.hass = {...panel._hass, states:{"sensor.ac":{state:"-750",attributes:{unit_of_measurement:"W"}}}};
            }""")
            ac = page.get_by_label("AC-Leistung des Wechselrichters", exact=True)
            await ac.fill("sensor.ac")
            await page.keyboard.press("Enter")
            polarity = page.get_by_label("AC-Abgabe ist negativ")
            await polarity.check()
            await button("«Messungen» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertEqual(entry.options["workspace"]["energy_flow"]["method"], "ac")
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await expect(
                    page.get_by_text("Wechselrichter AC + Netz", exact=True)
                ).to_be_visible()
                await expect(
                    page.get_by_text("850 W", exact=True).first
                ).to_be_visible()
                await button("Konfiguration").click()
                await button("Messungen").click()
                await expect(method).to_have_value("ac")
                await expect(ac).to_have_value("sensor.ac")
                await expect(polarity).to_be_checked()
                await method.select_option("direct")
                await expect(page.get_by_label("Direkte Hausleistung")).to_be_visible()
                self.assertTrue(
                    await method.evaluate(
                        "el => el.getBoundingClientRect().right <= innerWidth"
                    )
                )

    async def test_zip_review_and_restore(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, _calls):
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await button("Konfiguration").click()
                costs = self.hass.data["open_hems"][entry.entry_id].energy_costs
                day = dt_util.now().date().isoformat()
                costs.data["days"][day] = {"priced": 60, "import_cost": 7}
                await expect(
                    page.get_by_label("Betriebsprotokoll mitsichern")
                ).not_to_be_checked()
                self.assertTrue(
                    await page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    )
                )
                async with page.expect_download() as download:
                    await button("Vollständige Sicherung erstellen").click()
                file = await (await download.value).path()
                costs.data["days"][day]["import_cost"] = 8
                await page.get_by_label(
                    "Analyse- und Simulationsdaten samt Kostenhistorie ersetzen"
                ).check()
                await page.get_by_label("Bisheriges Betriebsprotokoll ersetzen").check()
                await page.get_by_label(
                    "Bisherige Lerndaten durch die Sicherung ersetzen"
                ).check()
                async with page.expect_file_chooser() as chooser:
                    await button("Einstellungen importieren").click()
                await (await chooser.value).set_files(
                    {
                        "name": "backup.zip",
                        "mimeType": "application/zip",
                        "buffer": file.read_bytes(),
                    }
                )
                await expect(
                    page.get_by_text("Viertelstunden, Regelversionen", exact=False)
                ).to_be_visible()
                self.assertEqual(costs.data["days"][day]["import_cost"], 8)
                await button("Import speichern").click()
                await expect(page.locator(".footer")).to_contain_text("Gespeichert")
                self.assertTrue(
                    await self.hass.config_entries.async_reload(entry.entry_id)
                )
                restored = self.hass.data["open_hems"][entry.entry_id].energy_costs
                self.assertEqual(restored.data["days"][day]["import_cost"], 7)

    async def test_learning_export_draft_and_restore(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, calls):
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await button("Konfiguration").click()
                export = page.get_by_label("Lerndaten mitsichern")
                restore = page.get_by_label(
                    "Bisherige Lerndaten durch die Sicherung ersetzen"
                )
                await expect(export).not_to_be_checked()
                await expect(restore).not_to_be_checked()
                await export.check()
                async with page.expect_download() as download:
                    await button("Mit Entitätszuordnungen").click()
                file = await (await download.value).path()
                backup = json.loads(file.read_text())
                self.assertIn("learning", backup)
                self.assertNotIn("cost_history", backup)
                await restore.check()
                async with page.expect_file_chooser() as chooser:
                    await button("Einstellungen importieren").click()
                await (await chooser.value).set_files(
                    {
                        "name": "backup.json",
                        "mimeType": "application/json",
                        "buffer": file.read_bytes(),
                    }
                )
                await expect(
                    page.get_by_text(
                        "Beim Speichern werden Verbrauchsprofil", exact=False
                    )
                ).to_be_visible()
                await button("Import speichern").click()
                await expect(page.locator(".footer")).to_contain_text("Gespeichert")
                saved = [call for call in calls if call["type"].endswith("/save")][-1]
                self.assertEqual(saved["learning"], backup["learning"])
                self.assertNotIn("learning", entry.options)

    async def test_cost_history_roundtrip_after_import_and_reload(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, _):
            for width in (360, 1280):
                costs = self.hass.data["open_hems"][entry.entry_id].energy_costs
                day = dt_util.now().date().isoformat()
                costs.data["days"][day] = {
                    "sampled": 60,
                    "priced": 60,
                    "import_cost": 0.15,
                }
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await button("Konfiguration").click()
                await page.get_by_label("Kostenhistorie mitsichern").check()
                async with page.expect_download() as download:
                    await button("Mit Entitätszuordnungen").click()
                file = await (await download.value).path()
                backup = json.loads(file.read_text())["cost_history"]
                self.assertEqual(backup["days"][day]["import_cost"], 0.15)
                self.assertNotIn("cost_intervals", backup)
                costs.data["days"][day]["import_cost"] = 0.25
                await page.get_by_label(
                    "Bisherige Kostenhistorie durch die Sicherung ersetzen"
                ).check()
                async with page.expect_file_chooser() as chooser:
                    await button("Einstellungen importieren").click()
                await (await chooser.value).set_files(
                    {
                        "name": "backup.json",
                        "mimeType": "application/json",
                        "buffer": file.read_bytes(),
                    }
                )
                await expect(
                    page.get_by_text(
                        "Beim Speichern ersetzt die Sicherung", exact=False
                    )
                ).to_be_visible()
                await button("Import speichern").click()
                await expect(page.locator(".footer")).to_contain_text("Gespeichert")
                self.assertTrue(
                    await self.hass.config_entries.async_reload(entry.entry_id)
                )
                saved = self.hass.data["open_hems"][entry.entry_id].energy_costs
                self.assertEqual(saved.export_history(), backup)

    async def test_log_download(self):
        self.set_measurements()
        await self.add_open_hems()
        async with self.panel() as (page, button, calls):
            await button("Konfiguration").click()
            export = button("Protokoll exportieren (JSON)")
            await expect(export).to_be_visible()
            group = page.get_by_role("group", name="Betriebsprotokoll")
            start, end = (
                group.get_by_label("Von"),
                group.get_by_label("Bis einschliesslich"),
            )
            await start.fill("2026-12-28T00:01")
            await end.fill("2026-12-27T23:59")
            await export.click()
            await expect(group.get_by_role("status")).to_contain_text("Reihenfolge")
            await start.fill("")
            await end.fill("")
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                self.assertTrue(
                    await group.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
                )
                async with page.expect_download() as download:
                    await export.click()
                file = await (await download.value).path()
                result = json.loads(file.read_text())
                self.assertEqual(result["format"], "open_hems_log")
                self.assertIn("system", [e["event"] for e in result["events"]])
                await expect(button("«Start» speichern")).to_be_disabled()
            self.assertFalse(any(call["type"].endswith("/save") for call in calls))

    async def test_tariff_period_across_the_weekend(self):
        from tests.test_vse_tariffs import Catalog, at, selection, tbw_document

        self.set_measurements()
        entry = await self.add_open_hems()
        catalog = Catalog(tbw_document())
        self.hass.config_entries.async_update_entry(
            entry,
            options={"workspace": {"tariff_mode": "vse", "vse": selection(catalog)}},
        )
        with (
            patch(
                "custom_components.open_hems.vse_source.async_catalog",
                return_value=catalog,
            ),
            patch(
                "custom_components.open_hems.vse_source.dt_util.utcnow",
                return_value=at("2026-12-25T22:35"),
            ),
            # The HA timer uses the real system clock. Once this fixture's
            # weekend is in the past it continuously fires the same boundary.
            # This view uses the explicitly refreshed, frozen price book.
            patch(
                "custom_components.open_hems.vse_source.async_track_point_in_utc_time"
            ),
        ):
            self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
            await self.hass.data["open_hems"][entry.entry_id].load.vse.async_refresh(
                force=True
            )
            async with self.panel() as (page, button, _):
                await button("Konfiguration").click()
                await button("Stromtarife").click()
                for width in (360, 1280):
                    await page.set_viewport_size({"width": width, "height": 820})
                    cards = page.locator(".vse-card")
                    await expect(cards.nth(0)).to_contain_text("28.12.26")
                    await expect(cards.nth(1)).to_contain_text("Hochtarif")
                    await expect(cards.nth(1)).to_contain_text("+14.04")
                    await expect(cards.nth(3)).to_contain_text("Bereits aktiv")
                    await expect(cards.nth(3)).to_contain_text("56 h 25 min")
                    await expect(page.locator(".vse-line")).to_have_count(3)
                    await expect(page.locator(".vse-prices")).to_contain_text(
                        "72 Stunden"
                    )
                    self.assertTrue(
                        await cards.evaluate_all(
                            "nodes => nodes.every(n => n.scrollWidth <= n.clientWidth + 1)"
                        )
                    )

    async def test_morning_reserve_save_and_reload(self):
        from homeassistant.helpers import entity_registry

        from tests.test_morning_reserve import at, local, night_rules
        from tests.test_solar_forecast import curve

        entry = await self.add_open_hems()
        provider = await add_provider(self.hass)
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        workspace = draft["options"]["workspace"] = night_rules()
        workspace["tariff_mode"] = "weekly"
        workspace["weekly"] = [
            {"day": 6, "start": "20:00", "end": "24:00", "price": 0.2},
            {"day": 0, "start": "00:00", "end": "08:00", "price": 0.2},
            {"day": 0, "start": "08:00", "end": "20:00", "price": 0.4},
        ]
        workspace["forecasts"] = [
            {"id": "solar", "name": "Dach", "entry": provider.entry_id}
        ]
        rule = workspace["battery_rules"][0]
        for key in ("morning_start", "start_time", "end_time"):
            del rule[key]
        rule.update(name="Schöne Zukunft", conditions=[])
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        now = at(27, 22)
        publish = self.hass.states.async_set
        for name, value in (
            ("test_grid", -500),
            ("test_pv", 0),
            ("test_battery", 0),
            ("soc", 100),
        ):
            publish(
                f"sensor.{name}",
                value,
                {"unit_of_measurement": "%" if name == "soc" else "W"},
                timestamp=now.timestamp(),
            )
        for key, hours in (
            ("energy_today", []),
            (
                "energy_tomorrow",
                [
                    curve(at(28, 10), 490),
                    curve(at(28, 11), 500),
                    curve(at(28, 12), 6100),
                ],
            ),
        ):
            sensor = entity_registry.async_get(self.hass).async_get_or_create(
                "sensor",
                provider.domain,
                f"{provider.entry_id}_{key}",
                config_entry=provider,
            )
            publish(
                sensor.entity_id,
                8,
                {"unit_of_measurement": "kWh", "forecast": hours},
                timestamp=now.timestamp(),
            )
        with (
            patch.object(dt_util, "as_local", side_effect=local),
            patch.object(dt_util, "utcnow", return_value=now),
        ):
            self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
            async with self.panel() as (page, button, _):

                async def open_rule():
                    await button("Konfiguration").click()
                    await button("Regeln").click()
                    await page.get_by_text("Schöne Zukunft", exact=True).first.click()

                await open_rule()
                title = "Morgenreserve für den Hochtarif"
                option = page.get_by_role("checkbox", name=title, exact=True)
                info = button("Info zu " + title)
                label = page.get_by_label
                await expect(option).not_to_be_checked()
                await info.click()
                dialog = page.get_by_role("dialog", name=title)
                await expect(dialog).to_be_visible()
                await expect(dialog).to_contain_text("Batterie-Entladegrenze")
                await expect(dialog).to_contain_text("Mindest-SOC des Wechselrichters")
                await expect(dialog).to_contain_text("2 kWh")
                await expect(dialog).to_contain_text("Zieltag")
                await expect(button("Schliessen")).to_be_in_viewport()
                self.assertTrue(
                    await dialog.evaluate(
                        "d => d.scrollWidth <= d.clientWidth + 1 && d.getBoundingClientRect().width <= innerWidth"
                    )
                )
                await button("Schliessen").click()
                await expect(dialog).not_to_be_visible()
                await expect(info).to_be_focused()
                await expect(option).not_to_be_checked()
                await option.check()
                await expect(page.locator(".rule-body:visible")).not_to_contain_text(
                    "Mindest-SOC des Wechselrichters"
                )
                timing = label("Zeitfenster", exact=True)
                await expect(timing).to_have_value("time")
                await expect(label("Nachtfreigabe von")).to_have_value("21:00")
                await expect(label("Nachtfreigabe bis")).to_have_value("06:00")
                await expect(label("Beginn des Hochtarifs")).to_have_value("07:00")
                await button("Bedingung hinzufügen").click()
                await label("Quelle", exact=True).select_option("morning_peak_kw")
                await label("Vergleich", exact=True).select_option("gt")
                await label("Vergleichswert").fill("6")
                await expect(page.locator(".rule-condition-status")).to_have_text(
                    "Erfüllt"
                )
                summary = page.locator(".morning-summary")
                await expect(summary).to_contain_text("Morgenreserve 2 kWh")
                await expect(summary).to_contain_text("Nachtgrenze 40 %")
                await expect(summary).to_contain_text("Für die Nacht frei 6 kWh")
                await button("«Regeln» speichern").click()
                await expect(page.locator(".footer")).to_contain_text("Gespeichert")
                await page.set_viewport_size({"width": 1280, "height": 800})
                await page.reload()
                await open_rule()
                await expect(option).to_be_checked()
                await expect(label("Quelle", exact=True)).to_have_value(
                    "morning_peak_kw"
                )
                await expect(summary).to_contain_text("500 W 07:00–11:00")
                await label("Beginn des Hochtarifs").fill("07:30")
                await expect(summary).to_contain_text("Morgenreserve 1.75 kWh")
                await label("Quelle", exact=True).select_option("morning_kwh")
                await label("Vergleich", exact=True).select_option("gt")
                await label("Vergleichswert").fill("6")
                await expect(summary).to_contain_text("Für die Nacht frei 6.25 kWh")
                await expect(page.locator(".rule-condition-status")).to_have_text(
                    "Erfüllt"
                )
                await info.click()
                await page.keyboard.press("Escape")
                await expect(dialog).not_to_be_visible()
                await timing.select_option("low")
                await expect(label("Nachtfreigabe von")).to_have_count(0)
                await expect(label("Nachtfreigabe bis")).to_have_count(0)
                await expect(label("Beginn des Hochtarifs")).to_have_count(0)
                await expect(page.locator(".tariff-peak")).to_contain_text(
                    "28.12.2026, 08:00"
                )
                await expect(summary).to_contain_text("Morgenreserve 1.5 kWh")
                await expect(summary).to_contain_text("500 W 08:00–11:00")
                await expect(page.locator(".rule-condition-status")).to_have_text(
                    "Erfüllt"
                )
                await timing.select_option("time")
                await expect(label("Beginn des Hochtarifs")).to_have_value("07:30")
                await timing.select_option("low")
                await button("«Regeln» speichern").click()
                await expect(page.locator(".footer")).to_contain_text("Gespeichert")
                await page.set_viewport_size({"width": 360, "height": 760})
                await page.reload()
                await open_rule()
                await expect(timing).to_have_value("low")
                await expect(label("Beginn des Hochtarifs")).to_have_count(0)
                await expect(summary).to_contain_text("500 W 08:00–11:00")
                saved = entry.options["workspace"]["battery_rules"][0]
                self.assertEqual(saved["tariff_window"], "low")
                self.assertEqual(saved["morning_start"], "tariff")
                self.assertNotIn("start_time", saved)
                self.assertNotIn("end_time", saved)

    async def test_formula_windows_cycle_duration_and_live_on_mobile_and_desktop(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 40, {"unit_of_measurement": "%"})
        self.hass.states.async_set(
            "sensor.test_battery", 1, {"unit_of_measurement": "kW"}
        )
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, "battery_soc_entity": "sensor.soc"}
        )
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        async with self.panel() as (page, button, calls):

            async def open_editor(width):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await button("Konfiguration").click()
                await button("Wirkungsgrad").click()

            label = page.get_by_label
            mode = label("Messart", exact=True)
            difference = label("SOC-Differenz (Prozentpunkte)", exact=True)
            methods = label("Auswertung", exact=True)
            save = button("«Wirkungsgrad» speichern")
            status = page.locator(".formula-status")
            await open_editor(360)
            await button("Batteriezyklus hinzufügen").click()
            await expect(mode).to_have_value("soc_delta")
            await expect(label("SOC-Entität")).to_have_value("sensor.soc")
            await expect(methods.first).to_have_value("negative")
            await expect(methods.last).to_have_value("positive")
            await expect(page.locator(".formula-expression")).to_have_text(
                "Entladeenergie ÷ Ladeenergie × 100"
            )
            await expect(label("Vollständiger Zyklus")).to_have_count(0)
            await expect(label("Start-SOC (%)")).to_have_count(0)
            await expect(difference).to_have_value("10")
            await expect(page.locator(".formula-value")).to_have_text("—")
            await difference.fill("0")
            await save.click()
            await expect(page.locator(".footer")).to_contain_text("Formel 1")
            await difference.fill("12.5")
            await save.click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            counters = page.locator(".soc-counters")
            await expect(counters.locator("progress")).to_have_count(2)
            await expect(counters).to_contain_text("Laden · 0 / 12.5")
            await expect(counters).to_contain_text("Entladen · 0 / 12.5")
            await page.reload()
            await expect(page.locator(".formula-row")).to_contain_text("Laden 0/12.5")
            await expect(page.locator(".formula-row")).to_contain_text(
                "Entladen 0/12.5"
            )
            await button("Konfiguration").click()
            await button("Wirkungsgrad").click()
            coordinator = self.hass.data["open_hems"][entry.entry_id]
            measurement = next(iter(coordinator.measurements.windows.values()))
            started = datetime.fromtimestamp(measurement.previous.time, UTC)
            for elapsed, soc, power in (
                (5, 46.25, -0.9),
                (10, 40, 1),
                (15, 46.25, -0.9),
                (20, 40, 0),
            ):
                self.hass.states.async_set(
                    "sensor.soc", soc, {"unit_of_measurement": "%"}
                )
                self.hass.states.async_set(
                    "sensor.test_battery", power, {"unit_of_measurement": "kW"}
                )
                with patch(
                    "homeassistant.util.dt.utcnow",
                    return_value=started + timedelta(seconds=elapsed),
                ):
                    await coordinator.async_refresh()
                await page.locator("open-hems-overview").evaluate(
                    "panel => panel.refresh()"
                )
                if elapsed == 15:
                    await expect(counters).to_contain_text("Laden · 12.5 / 12.5")
                    await expect(counters).to_contain_text("Entladen · 6.25 / 12.5")
                    await expect(page.locator(".formula-value")).to_have_text("—")
                    await counters.locator("details.current summary").click()
                    await expect(counters.locator("tbody tr")).to_have_count(13)
            await expect(status).to_contain_text("Letzte Messung")
            await expect(counters).to_contain_text("Laden · 0 / 12.5")
            await expect(page.locator(".formula-value")).to_have_text("90.00 %")
            self.assertTrue(
                any(call.get("formula_entry") == entry.entry_id for call in calls)
            )
            for width in (360, 1280):
                await open_editor(width)
                await expect(mode).to_have_value("soc_delta")
                await expect(difference).to_have_value("12.5")
                await counters.locator("details.previous summary").click()
                await expect(counters.locator("tbody tr")).to_have_count(13)
                await expect(page.locator(".formula-value")).to_have_text("90.00 %")
                self.assertTrue(
                    await page.locator(".formula-grid").evaluate(
                        "e => e.scrollWidth <= e.clientWidth + 1 && e.getBoundingClientRect().right <= innerWidth"
                    )
                )
            await mode.select_option("soc")
            await expect(label("Start-SOC (%)")).to_have_value("40")
            await label("Vollständiger Zyklus").check()
            await label("Ziel-SOC (%)").fill("40")
            await save.click()
            await expect(page.locator(".footer")).to_contain_text("Formel 1")
            await label("Ziel-SOC (%)").fill("80")
            await save.click()
            await expect(status).to_contain_text("Wartet auf Start")
            await open_editor(360)
            await expect(mode).to_have_value("soc")
            await expect(label("Vollständiger Zyklus")).to_be_checked()
            await mode.select_option("duration")
            await label("Dauer (Minuten)").fill("30")
            await expect(label("SOC-Entität")).to_have_count(0)
            await expect(page.locator(".formula-value")).to_have_text("—")
            await save.click()
            await expect(status).to_contain_text("Misst seit")
            await open_editor(360)
            await expect(label("Dauer (Minuten)")).to_have_value("30")
            await mode.select_option("live")
            await expect(methods).to_have_count(0)
            await save.click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            saved = entry.options["workspace"]["formulas"][0]
            self.assertNotIn("window", saved)
            self.assertFalse(any("measurement" in t for t in saved["tokens"]))
            await button("Formel entfernen").click()
            await button("Formel hinzufügen").click()
            await mode.select_option("duration")
            await button("+ Entität").click()
            await page.locator("open-hems-overview").evaluate("""panel => {
                const hass = panel._hass;
                panel.hass = {...hass, states:{"sensor.heat":{state:"15",attributes:{unit_of_measurement:"Wh"}}}};
            }""")
            await label("Entität", exact=True).fill("sensor.heat")
            await page.keyboard.press("Enter")
            await expect(methods).to_have_value("counter")
            await methods.select_option("delta")
            await save.click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await open_editor(1280)
            await expect(methods).to_have_value("delta")
            await expect(status).to_contain_text("sensor.heat")

    async def test_older_forecast_warning(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {
            "forecasts": [{"id": "pv", "name": "PV", "today": "sensor.today"}]
        }
        self.hass.states.async_set(
            "sensor.today",
            0,
            {
                "unit_of_measurement": "kWh",
                "open_hems_oldest_source": (
                    datetime.now(UTC) - timedelta(hours=3)
                ).isoformat(),
            },
        )
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        async with self.panel() as (page, _, _):
            await page.locator("summary").filter(has_text="PV-Anlage").first.click()
            warning = page.locator(".forecast-age")
            await expect(warning).to_be_visible()
            await expect(warning).to_contain_text("3 h 0 min alt")
            await expect(warning).to_contain_text("Nur Anzeige")
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                self.assertTrue(
                    await warning.evaluate(
                        "n => n.scrollWidth <= n.clientWidth + 1 && n.getBoundingClientRect().right <= innerWidth"
                    )
                )

    async def test_swiss_forecast_choice_save_and_reload(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        swiss = await add_provider(self.hass)
        solar = await add_provider(self.hass, "forecast_solar")
        second = await add_provider(self.hass, "forecast_solar")
        async with self.panel() as (page, button, _):
            await button("Konfiguration").click()
            await button("PV-Prognosen").click()
            await button("PV-Prognose hinzufügen").click()
            source = page.get_by_label("Quelle", exact=True)
            limit = page.get_by_label("Maximales Prognosealter für die Steuerung")
            await expect(limit).to_have_value("2")
            await limit.select_option("6")
            await source.select_option(value=solar.entry_id)
            await button("PV-Prognose hinzufügen").click()
            await source.last.select_option(value=second.entry_id)
            await button("«PV-Prognosen» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await expect(source).to_have_count(2)
            await source.first.select_option(label="Swiss Solar Forecast · Hausdach")
            await button("Entfernen").last.click()
            await expect(source).to_have_value(swiss.entry_id)
            await expect(
                page.get_by_text("Aktiviere bei Swiss Solar Forecast", exact=False)
            ).to_be_visible()
            await expect(page.get_by_label("Name", exact=True)).to_have_value(
                "Hausdach"
            )
            await button("«PV-Prognosen» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertEqual(entry.options["workspace"]["forecast_rule_hours"], 6)
            forecasts = entry.options["workspace"]["forecasts"]
            self.assertEqual([row["entry"] for row in forecasts], [swiss.entry_id])
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await button("Konfiguration").click()
                await button("PV-Prognosen").click()
                await expect(source).to_have_value(swiss.entry_id)
                await expect(limit).to_have_value("6")
                self.assertTrue(
                    await source.evaluate(
                        "s => s.getBoundingClientRect().right <= innerWidth"
                    )
                )
            await button("PV-Prognose hinzufügen").click()
            await expect(
                source.last.locator(f'option[value="{swiss.entry_id}"]')
            ).to_have_count(0)
            await source.last.select_option(value=solar.entry_id)
            await expect(source.last).to_have_value(solar.entry_id)

    async def test_comparison_inputs_and_two_savings_metrics(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, _):
            await button("Konfiguration").click()
            await button("Energiekosten").click()
            label = page.get_by_label
            await label("Energiekosten erfassen").check()
            await label("Rückliefertarif (CHF/kWh)").fill("0.05")
            await label("Batteriebetrieb vergleichen").select_option("on")
            await label("Mindest-SOC ohne Open HEMS (%)").fill("15")
            await label("Max. Entladeleistung DC (W)").fill("2000")
            await label("Wert gespeicherter Energie (CHF/kWh)").fill("0.23")
            await button("«Energiekosten» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await page.reload()
            await button("Konfiguration").click()
            await button("Energiekosten").click()
            await expect(label("Batteriebetrieb vergleichen")).to_have_value("on")
            await expect(label("Mindest-SOC ohne Open HEMS (%)")).to_have_value("15")
            await expect(label("Max. Entladeleistung DC (W)")).to_have_value("2000")
            await expect(label("Wert gespeicherter Energie (CHF/kWh)")).to_have_value(
                "0.23"
            )
            costs = self.hass.data["open_hems"][entry.entry_id].energy_costs
            costs.data["days"] = {
                dt_util.now().date().isoformat(): {
                    "sampled": 60,
                    "priced": 60,
                    "reference_seconds": 60,
                    "reference": 3,
                    "reference_net": 1,
                    "model_net": 1,
                    "model_seconds": 60,
                    "virtual_cost": 0.7,
                    "stock": 0.1,
                }
            }
            start = (
                dt_util.now()
                .replace(hour=0, minute=0, second=0, microsecond=0)
                .timestamp()
            )
            costs.data["cost_intervals"] = {
                str(int(start)): {
                    "start": start,
                    "end": min(start + 60, dt_util.now().timestamp()),
                    "seconds": 60,
                    "import_delta": -0.30,
                    "credit_delta": 0,
                    "stock": 0.10,
                    "actual": 1,
                    "virtual_start": 40,
                    "virtual_end": 39,
                    "soc_start": 40,
                    "soc_end": 40,
                    "forecast": 0.08,
                    "matched_pv": 0.03,
                    "forecast_seconds": 60,
                    "decision": {
                        "requested": "hold",
                        "reported": "automatic",
                        "rules": [
                            {
                                "position": 2,
                                "action": "reserve",
                                "lower_soc": 40,
                                "priority": 80,
                            }
                        ],
                    },
                    "unconfirmed": True,
                }
            }
            key = "a" * 24
            costs.replay.labels[key] = "Nachtreserve"
            costs.data["cost_intervals"][str(int(start))]["_frames"] = [
                {
                    "start": start,
                    "end": min(start + 60, dt_util.now().timestamp()),
                    "before": 40,
                    "after": 40,
                    "basis": [10, 1, None, None, 0.3, 0.1, 0.2],
                    "control": {
                        "rules": [
                            {
                                "id": key,
                                "action": "mode",
                                "target": "hold",
                                "position": 1,
                                "priority": 90,
                            }
                        ]
                    },
                    "house": 0.1,
                    "solar": 0,
                    "eta": 1,
                    "inverter": 1,
                    "actual": 0.03,
                }
            ]
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 800})
                await page.reload()
                await expect(page.locator(".open-savings")).to_have_count(2)
                await expect(
                    page.locator(".metric")
                    .filter(has=page.locator(".open-savings"))
                    .last
                ).to_contain_text("Davon durch Open HEMS")
                await page.locator(".open-savings").last.click()
                dialog = page.get_by_role("dialog")
                await expect(dialog.locator(".savings-tabs button")).to_have_count(2)
                await expect(dialog.locator(".savings-bar.negative")).to_have_count(1)
                await expect(dialog.locator(".savings-math")).to_contain_text(
                    "Netzkosten der Vergleichsanlage"
                )
                await expect(dialog.locator(".savings-math")).to_contain_text("-0.20")
                await dialog.locator(".cost-analysis > summary").click()
                await dialog.locator(".rule-replay > summary").click()
                await expect(dialog.locator(".rule-replay select")).to_contain_text(
                    "Nachtreserve"
                )
                await button("Ohne Regel simulieren").click()
                replay = dialog.locator(".replay-output")
                await expect(replay).to_contain_text("Geschätzte Mehrkosten")
                await expect(replay).to_contain_text("0.01 CHF")
                await expect(replay).to_contain_text("Halten / Automatik")
                self.assertTrue(
                    await dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
                )
                await dialog.locator(".rule-replay > summary").click()
                window = dialog.locator(".cost-window")
                await expect(window).to_contain_text("Höhere Bezugskosten")
                await window.locator("summary").click()
                await expect(window).to_contain_text("Halten / Automatik")
                await expect(window).to_contain_text("Priorität 80")
                await expect(window).to_contain_text("-0.05 kWh")
                await expect(window).to_contain_text("Befehl zeitweise unbestätigt")
                self.assertTrue(
                    await dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
                )
                await button("Zeitlicher Verlauf").click()
                await expect(button("Grösste Mehrkosten zuerst")).to_be_visible()
                await button("Ersparnis gesamt").click()
                await expect(dialog.locator(".savings-bar.negative")).to_have_count(0)
                self.assertTrue(
                    await dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
                )
                await button("Schliessen").click()

    async def test_partial_savings_and_small_differences(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        costs = self.hass.data["open_hems"][entry.entry_id].energy_costs
        costs.config = {"enabled": True, "fixed_buy_price": 0.30, "feed_price": 0.05}
        now = datetime(2027, 1, 1, 18, 0, tzinfo=UTC)
        costs.data["days"] = {
            "2027-01-01": {
                "sampled": 60000,
                "priced": 60000,
                "reference_seconds": 59995,
                "reference": 2.946,
                "reference_net": 0.904,
            }
        }
        at = int(now.timestamp()) - 3600
        costs.data["cost_intervals"] = {
            str(at + i * 900): {
                "start": at + i * 900,
                "end": at + (i + 1) * 900,
                "import_delta": value,
            }
            for i, value in enumerate([-0.003, 0.002, -0.001, 0])
        }
        with patch("homeassistant.util.dt.utcnow", return_value=now):
            async with self.panel() as (page, button, _):
                for width in (360, 1280):
                    await page.set_viewport_size({"width": width, "height": 800})
                    total = page.locator(".open-savings").first
                    await expect(total).to_have_accessible_name(
                        "Monatsauswertung · Ersparnis gesamt · CHF 2.04 · Teilbetrag"
                    )
                    await total.click()
                    dialog = page.get_by_role("dialog")
                    await expect(dialog.locator(".savings-bar.partial")).to_have_count(
                        1
                    )
                    await expect(dialog.locator("summary.savings-row")).to_contain_text(
                        "2.04Teilbetrag"
                    )
                    await expect(dialog.locator(".savings-math")).to_contain_text(
                        "Bepreiste Zeit ohne Hausvergleich · 5 s"
                    )
                    await button("Davon durch Open HEMS").click()
                    await expect(dialog.locator(".savings-bar.partial")).to_have_count(
                        0
                    )
                    await dialog.locator(".cost-analysis > summary").click()
                    await expect(dialog.locator(".cost-minor")).to_contain_text(
                        "Minus unter 1 Rp."
                    )
                    await expect(dialog.locator(".cost-window")).to_have_count(0)
                    await button("Alle Viertelstunden anzeigen").click()
                    await expect(dialog.locator(".cost-window")).to_have_count(4)
                    await expect(
                        dialog.locator(".cost-window summary small")
                    ).to_have_count(0)
                    await button("Kleine Abweichungen zusammenfassen").click()
                    await expect(dialog.locator(".cost-window")).to_have_count(0)
                    self.assertTrue(
                        await dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
                    )
                    await button("Schliessen").click()

    async def test_savings_show_midmonth_start_on_mobile_and_desktop(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        costs = self.hass.data["open_hems"][entry.entry_id].energy_costs
        costs.config = {"enabled": True, "fixed_buy_price": 0.30, "feed_price": 0.05}
        costs.data["days"] = {
            "2026-11-28": {"sampled": 120, "priced": 120},
            "2026-12-15": {
                "sampled": 60,
                "priced": 60,
                "reference_seconds": 60,
                "reference": 8,
            },
            "2026-12-22": {
                "sampled": 60,
                "priced": 60,
                "reference_seconds": 60,
                "reference": 2,
            },
        }
        costs.data["starts"] = {
            "2026-12-22": {
                "measurement": "2026-12-22T00:00:00",
                "savings": "2026-12-22T00:03:10",
            }
        }
        now = datetime.fromisoformat("2026-12-22T12:00:00+00:00")
        with patch("homeassistant.util.dt.utcnow", return_value=now):
            async with self.panel() as (page, button, _):
                period = page.locator(".overview-section > .savings-period")
                await expect(period).to_contain_text("22.12.2026, 00:03:10")
                await expect(period).to_contain_text(
                    "Erster erfasster Vergleich 15.12.2026"
                )
                await button("Monat").click()
                await expect(period).to_have_text("Ersparnis ab 15.12.2026")
                await button("Jahr").click()
                await expect(period).to_contain_text("Messbeginn 28.11.2026")
                await page.locator(".open-savings").last.click()
                dialog = page.get_by_role("dialog")
                await expect(dialog.locator(".savings-dates")).to_contain_text(
                    "15.12.2026"
                )
                await dialog.locator(".savings-from", has_text="15.12.").click()
                await expect(
                    dialog.locator("details[open] .savings-period")
                ).to_have_text("Ersparnis ab 15.12.2026")
                for width in (360, 1280):
                    await page.set_viewport_size({"width": width, "height": 800})
                    self.assertTrue(
                        await dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
                    )
                await button("Schliessen").click()
                await expect(period).to_contain_text("Ersparnis ab 15.12.2026")

    async def test_panel_receives_properties_set_before_registration(self):
        # On a direct launch HA can attach hass and narrow while the overview
        # module is still waiting for its dependencies. Do not remount the panel.
        self.set_measurements()
        await self.add_open_hems()
        async with self.panel(early_properties=True) as (page, button, calls):
            await expect(button("Konfiguration")).to_be_enabled()
            await expect(button("Info zu Grundlast")).to_be_visible()
            self.assertEqual([c["type"] for c in calls], ["open_hems/overview"])
            panel = page.locator("open-hems-overview")
            self.assertTrue(
                await panel.evaluate("p => p.menu.narrow && p.hasAttribute('dark')")
            )
            await page.set_viewport_size({"width": 1280, "height": 820})
            await panel.evaluate("""p => {
              p.narrow = false;
              p.hass = {...p._hass, connection: {}, language: "en", themes: {darkMode: false}};
            }""")
            await expect(button("Configuration")).to_be_enabled()
            self.assertTrue(
                await panel.evaluate("p => !p.menu.narrow && !p.hasAttribute('dark')")
            )
            await page.reload()
            await expect(button("Konfiguration")).to_be_enabled()
            await button("Konfiguration").click()
            await expect(button("Regeln")).to_be_visible()

    async def test_mobile_overview_timeout_retry_reconnect_and_late_reply(self):
        self.set_measurements()
        await self.add_open_hems()
        async with self.panel() as (page, button, _):
            await expect(button("Konfiguration")).to_be_enabled()
            await page.clock.install()
            await page.evaluate("""() => {
              const previous = document.querySelector("open-hems-overview");
              const hass = previous._hass;
              previous.remove();
              const panel = document.createElement("open-hems-overview");
              window.pending = [];
              window.holdOverview = true;
              panel.hass = {...hass, callWS(msg) {
                if (window.holdOverview) return new Promise(resolve => pending.push(resolve));
                return hass.callWS(msg);
              }};
              document.body.append(panel);
            }""")
            await expect(page.get_by_text("Open HEMS wird geladen …")).to_be_visible()
            await page.clock.run_for(10050)
            await expect(page.get_by_role("alert")).to_contain_text("10 Sekunden")
            await page.evaluate("window.holdOverview = false")
            await page.clock.run_for(5100)
            await expect(button("Konfiguration")).to_be_enabled()
            await page.evaluate(
                "window.pending.splice(0).forEach(finish => finish([]))"
            )
            await expect(button("Info zu Grundlast")).to_be_visible()
            await page.evaluate("""() => {
                window.holdOverview = true;
                window.dispatchEvent(new Event("online"));
            }""")
            await page.clock.run_for(10050)
            await page.evaluate("window.holdOverview = false")
            await button("Erneut laden").click()
            await expect(page.get_by_role("alert")).to_have_count(0)
            await page.evaluate("""() => {
                window.holdOverview = true;
                window.dispatchEvent(new Event("online"));
                const panel = document.querySelector("open-hems-overview");
                panel.remove();
                window.holdOverview = false;
                document.body.append(panel);
                window.pending.splice(0).forEach(finish => finish([]));
            }""")
            await expect(button("Konfiguration")).to_be_enabled()
            await expect(button("Info zu Grundlast")).to_be_visible()
            await page.evaluate("""() => {
                document.querySelector("open-hems-overview").replaceWith(
                  document.createElement("open-hems-overview")
                );
            }""")
            await page.clock.run_for(10050)
            await expect(page.get_by_role("alert")).to_contain_text("nicht erreichen")
            await button("Erneut laden").click()
            await expect(button("Konfiguration")).to_be_enabled()

    async def test_inverter_reserve_save_and_reload(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        phases = ("l1", "l2", "l3")
        draft["options"]["workspace"] = {
            "island": {
                "mode": "active",
                "frequency": "sensor.hz",
                "house_power": "sensor.house",
                "limit_a": 16,
                "limit_w": 8000,
                "currents": {p: "sensor.i_" + p for p in phases},
                "voltage": {p: "sensor.u_" + p for p in phases},
            }
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        async with self.panel() as (page, button, _):

            async def limits():
                await button("Konfiguration").click()
                await button("Zuleitung").click()
                await open_details()

            async def open_details():
                for label in (
                    "Lastfreigabe und Inselgrenzen",
                    "Verfügbare Leistung aus PV und Batterie",
                ):
                    summary = page.get_by_text(label, exact=True)
                    if not await summary.evaluate("e => e.parentElement.open"):
                        await summary.click()

            await limits()
            await button("Leistungsquelle hinzufügen").click()
            await open_details()
            await page.locator("open-hems-overview").evaluate("""panel => {
                panel.hass = {...panel._hass, states:{"sensor.available":{state:"5",attributes:{unit_of_measurement:"kW"}}}};
            }""")
            source = page.get_by_label("Verfügbare Leistung", exact=True)
            percent = page.get_by_label("Nutzbarer Anteil der Summe (%)")
            await source.fill("sensor.available")
            await page.keyboard.press("Enter")
            await percent.fill("90")
            await button("«Zuleitung» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            coordinator = self.hass.data["open_hems"][entry.entry_id]
            self.assertEqual(
                coordinator.load.supply.cfg["available_power"], ["sensor.available"]
            )
            at = datetime.now(UTC) + timedelta(minutes=1)
            readings = [("available", 5, "kW"), ("hz", 51, "Hz"), ("house", 1050, "W")]
            for p, value in zip(phases, (2, 2, 1)):
                readings.extend([("i_" + p, value, "A"), ("u_" + p, 230, "V")])
            for seconds in (-10, -5, 0):
                stamp = at + timedelta(seconds=seconds)
                for key, value, unit in readings:
                    self.hass.states.async_set(
                        "sensor." + key,
                        value,
                        {"unit_of_measurement": unit},
                        timestamp=stamp.timestamp(),
                    )
                with patch("homeassistant.util.dt.utcnow", return_value=stamp):
                    await coordinator.async_refresh()
            with patch("homeassistant.util.dt.utcnow", return_value=at):
                for width in (360, 1280):
                    await page.set_viewport_size({"width": width, "height": 820})
                    await page.reload()
                    card = page.locator(".inverter-reserve")
                    await expect(card).to_contain_text("3.45 kW Reserve")
                    await expect(card).to_contain_text("Symmetrisch je Phase · 5 A")
                    await expect(card.locator(".phase-reserves strong")).to_have_text(
                        ["14 A", "14 A", "15 A"]
                    )
                    self.assertTrue(
                        await card.evaluate(
                            "el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().right <= innerWidth"
                        )
                    )
                    await button("Info zu Wechselrichterreserve").click()
                    await expect(page.get_by_role("dialog")).to_contain_text(
                        "Phasenspannungen"
                    )
                    await page.keyboard.press("Escape")
                    await limits()
                    await expect(source).to_have_value("sensor.available")
                    await expect(percent).to_have_value("90")

    async def test_island_runtime_countdown_and_average(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["options"]["workspace"] = {
            "island": {
                "mode": "active",
                "frequency": "sensor.hz",
                "battery_soc_entity": "sensor.soc",
                "capacity_kwh": 10,
                "limit_w": 3000,
                "efficiency": 100,
            },
            "energy_flow": {"method": "ac", "inverter_ac": "sensor.ac"},
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data["open_hems"][entry.entry_id]
        self.hass.states.async_set("sensor.test_grid", "unavailable")
        start = datetime.now(UTC)

        async def step(second):
            at = start + timedelta(seconds=second)
            for entity, value, unit in (
                ("hz", 51, "Hz"),
                ("ac", 500, "W"),
                ("soc", 50, "%"),
                ("test_pv", 0, "W"),
            ):
                self.hass.states.async_set(
                    "sensor." + entity,
                    value,
                    {"unit_of_measurement": unit},
                    timestamp=at.timestamp(),
                )
            with patch("homeassistant.util.dt.utcnow", return_value=at):
                await coordinator.async_refresh()

        for second in (0, 5, 10, 15):
            await step(second)
        async with self.panel() as (page, button, _):
            for ready in (False, True):
                if ready:
                    for second in range(20, 311, 10):
                        await step(second)
                for width in (360, 1280):
                    await page.set_viewport_size({"width": width, "height": 820})
                    await page.reload()
                    cards = page.locator(".supply-card .duration-grid .metric")
                    await expect(cards).to_have_count(2)
                    await expect(cards.first).to_contain_text(
                        "8 h 00 min" if ready else "4:55"
                    )
                    await expect(cards.last).to_contain_text("500 W")
                    await expect(
                        page.get_by_text("AC-Schätzung · sensor.ac")
                    ).to_be_visible()
                    if ready:
                        await expect(cards.first).to_contain_text("Ø 500 W")
                        await expect(cards.last).to_contain_text("8 h 00 min")
                        await expect(page.locator(".runtime-overview")).to_contain_text(
                            "4 kWh"
                        )
                    else:
                        await expect(
                            page.get_by_text("Akkurestlaufzeit wird ermittelt")
                        ).to_be_visible()
                    self.assertTrue(
                        await cards.evaluate_all(
                            "nodes => nodes.every(el => el.getBoundingClientRect().right <= innerWidth && el.scrollWidth <= el.clientWidth)"
                        )
                    )
                    await button("Info zu Notstrom").click()
                    await expect(page.get_by_role("dialog")).to_contain_text(
                        "60 Minuten"
                    )
                    await page.keyboard.press("Escape")

            await expect(
                page.get_by_text("Verbrauchsbudget offen.", exact=False)
            ).to_be_visible()
            # 4 kWh above reserve for ten hours. Current demand is 100 W over.
            at = start + timedelta(seconds=320)
            forecast = coordinator.forecast
            forecast.hourly_updated_at = at
            forecast.hourly = {at + timedelta(hours=10): 500}
            with patch.object(
                forecast,
                "update",
                return_value=dict.fromkeys(("power", "remaining", "today", "tomorrow")),
            ):
                await step(320)
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                cards = page.locator(".supply-card .duration-grid .metric")
                await expect(cards).to_have_count(4)
                await expect(cards.nth(2)).to_contain_text("Ø 400 W")
                await expect(cards.nth(2)).to_contain_text("Bis ")
                await expect(cards.last.locator(".warning")).to_have_text("-100 W")
                await expect(cards.last).to_contain_text("Über Budget")
                self.assertTrue(
                    await cards.evaluate_all(
                        "nodes => nodes.every(el => el.getBoundingClientRect().right <= innerWidth && el.scrollWidth <= el.clientWidth)"
                    )
                )
                await button("Info zu Verbrauchsbudget").click()
                await expect(page.get_by_role("dialog")).to_contain_text("Puffer")
                await page.keyboard.press("Escape")
                await button("Info zu Spielraum").click()
                await expect(page.get_by_role("dialog")).to_contain_text("Spitzen")
                await page.keyboard.press("Escape")

            # The configured total takes precedence over a 4 kW energy budget.
            forecast.hourly = {at + timedelta(seconds=10, hours=1): 500}
            with patch.object(
                forecast,
                "update",
                return_value=dict.fromkeys(("power", "remaining", "today", "tomorrow")),
            ):
                await step(330)
            await page.set_viewport_size({"width": 360, "height": 820})
            await page.reload()
            await expect(cards.nth(2)).to_contain_text("Ø 3 kW")
            await expect(cards.nth(2)).to_contain_text("Inselgrenze")
            await expect(cards.last).to_contain_text("Unter Budget")
            await expect(cards.last.locator(".warning")).to_have_count(0)

    async def test_profile_runtime_card(self):
        self.set_measurements(grid=-0.4)
        for name in ("test_pv", "test_battery"):
            self.hass.states.async_set(
                "sensor." + name, 0, {"unit_of_measurement": "W"}
            )
        self.hass.states.async_set("sensor.soc", 50, {"unit_of_measurement": "%"})
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "island": {"capacity_kwh": 10, "reserve_soc": 10, "efficiency": 100}
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data["open_hems"][entry.entry_id]
        profile = coordinator.profile
        yesterday = datetime.now(profile.zone).date() - timedelta(days=1)
        profile.week.days[yesterday] = [Block(500 * 300, 300) for _ in range(12)]
        await coordinator.async_refresh()
        async with self.panel() as (page, button, _):
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await expect(
                    page.get_by_text("7-Tage-Profil · 8 h 00 min")
                ).to_be_visible()
                await page.get_by_text("Akkurestlaufzeit bis 10 %").click()
                cards = page.locator(".duration-grid .metric")
                await expect(cards).to_have_count(3)
                await expect(cards.first).to_contain_text("12/12 Blöcke")
                self.assertTrue(
                    await cards.evaluate_all(
                        "nodes => nodes.every(el => el.getBoundingClientRect().right <= innerWidth && el.scrollWidth <= el.clientWidth)"
                    )
                )
                await button("Info zu 7-Tage-Profil").click()
                await expect(page.get_by_role("dialog")).to_contain_text(
                    "fünf gemessene Minuten"
                )
                dialog = page.get_by_role("dialog")
                await expect(dialog).to_contain_text("Ohne PV")
                await expect(dialog).to_contain_text("4 kWh")
                await expect(dialog.locator("dd").nth(3)).to_have_text("0 kWh")
                await expect(dialog.locator("svg rect[rx='3']")).to_have_count(12)
                await page.keyboard.press("Escape")
                await expect(page.locator(".duration-grid")).not_to_contain_text(
                    "Ohne PV"
                )

    async def test_runtime_chart_snapshots(self):
        self.set_measurements(grid=0)
        for key, value, unit in [("ac", 930, "W"), ("dc", 1, "kW"), ("soc", 60, "%")]:
            self.hass.states.async_set(
                "sensor." + key, value, {"unit_of_measurement": unit}
            )
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "energy_flow": {
                "method": "ac",
                "inverter_ac": "sensor.ac",
                "inverter_dc": "sensor.dc",
            },
            "island": {"capacity_kwh": 10},
            "formulas": [{**battery_formula(5, False), "unit": "%"}],
        }
        data, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=data, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        coordinator = self.hass.data["open_hems"][entry.entry_id]
        async with self.panel() as (page, button, _):
            await page.get_by_text("Akkurestlaufzeit bis 10 %").click()
            await button("Info zu Batteriekapazität").click()
            dialog = page.get_by_role("dialog")
            await expect(dialog).to_contain_text("Noch keine vollständige Messung")
            await page.keyboard.press("Escape")
            coordinator.measurements.windows["eff"].capacity.extend(
                [(1710000000, 9.5), (1710200000, 9.7)]
            )
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await page.get_by_text("Akkurestlaufzeit bis 10 %").click()
                for name, count, value in [
                    ("Wirkungsgradkurve", 1, "93"),
                    ("Batteriekapazität", 2, "9.7 kWh"),
                ]:
                    await button("Info zu " + name).click()
                    await expect(dialog.locator("svg circle")).to_have_count(count)
                    await dialog.locator("summary").click()
                    await expect(dialog.locator("table")).to_contain_text(value)
                    self.assertTrue(
                        await dialog.locator("#info-text").evaluate(
                            "el => el.scrollWidth <= el.clientWidth"
                        )
                    )
                    await expect(dialog.locator("thead")).to_have_css(
                        "position", "static"
                    )
                    await expect(dialog.locator("tbody tr").first).to_have_css(
                        "display", "table-row"
                    )
                    await page.keyboard.press("Escape")

    async def test_runtime_efficiency_sources_save_and_reload(self):
        self.set_measurements(grid=0)
        self.hass.states.async_set("sensor.ac", 930, {"unit_of_measurement": "W"})
        self.hass.states.async_set("sensor.dc", 1, {"unit_of_measurement": "kW"})
        self.hass.states.async_set("sensor.soc", 60, {"unit_of_measurement": "%"})
        entry = await self.add_open_hems()
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "energy_flow": {
                "method": "ac",
                "inverter_ac": "sensor.ac",
                "inverter_dc": "sensor.dc",
            },
            "formulas": [
                {
                    "id": "cycle",
                    "name": "DC-Zyklus",
                    "unit": "%",
                    "tokens": [{"kind": "entity", "entity": "sensor.cycle"}],
                }
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        async with self.panel() as (page, button, _):
            label = page.get_by_label
            await button("Konfiguration").click()
            await button("Batterie").click()
            await label("Kapazität bei 100 % (kWh)").fill("10")
            battery = label("Batteriewirkungsgrad", exact=True)
            wr = label("Wechselrichterwirkungsgrad", exact=True)
            await expect(battery).to_have_value("static")
            await battery.select_option("cycle")
            source = label("Messformel Batterie (%)", exact=True)
            await source.select_option("cycle")
            await label("Ersatzwert je Richtung (%)").fill("88")
            await wr.select_option("ac_dc")
            await label("Ersatzwert DC → AC (%)").fill("92")
            await label("Bezugsseite der PV-Prognose").select_option("dc")
            await button("«Batterie» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            for width in (360, 1280):
                await page.set_viewport_size({"width": width, "height": 820})
                await page.reload()
                await page.get_by_text("Akkurestlaufzeit bis 10 %", exact=True).click()
                await expect(
                    page.get_by_text(
                        "Batterie je Richtung · 88 % · Ersatzwert · Messwert fehlt"
                    )
                ).to_be_visible()
                await expect(
                    page.get_by_text("Wechselrichter · 93 % · AC/DC")
                ).to_be_visible()
                await button("Konfiguration").click()
                await button("Batterie").click()
                await expect(battery).to_have_value("cycle")
                await expect(source).to_have_value("cycle")
                await expect(wr).to_have_value("ac_dc")
                await expect(label("Bezugsseite der PV-Prognose")).to_have_value("dc")
                self.assertTrue(
                    await source.evaluate(
                        "el => el.getBoundingClientRect().right <= innerWidth"
                    )
                )
            await battery.select_option("static")
            await expect(source).to_have_count(0)
            await button("«Batterie» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertNotIn(
                "battery_efficiency_formula", entry.options["workspace"]["island"]
            )

    async def test_battery_cycle_settings_and_baseload_rule_on_grid(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 60, {"unit_of_measurement": "%"})
        self.hass.states.async_set("switch.grid_charge", "off")
        self.hass.states.async_set(
            "select.mode", "hold", {"options": ["charge_only", "hold", "automatic"]}
        )
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "battery_cycle": {
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.grid_charge",
            },
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))

        async with self.panel() as (page, button, _):
            label = page.get_by_label
            await button("Info zu Grundlast").click()
            await expect(page.get_by_role("dialog")).to_contain_text("15 Minuten")
            await page.keyboard.press("Escape")
            await button("Konfiguration").click()
            await button("Batterie").click()
            await expect(label("PV-Batteriesteuerung aktiv")).to_have_count(0)
            await expect(label("Laden bis (%)")).to_have_count(0)
            await label("Kapazität bei 100 % (kWh)").fill("15.8")
            await label("Reserve für die Schätzung (%)").fill("30")
            await button("«Batterie» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await button("Zu den Batterieregeln").click()
            await expect(
                page.get_by_text("Batteriezyklus nach Ladezustand")
            ).to_have_count(0)

            async def add(kind, name, field, value):
                await label("Aktion der neuen Regel").select_option(kind)
                await button("Regel hinzufügen").click()
                card = (
                    page.locator("details[open]")
                    .filter(has=label("Regelname", exact=True))
                    .last
                )
                await card.get_by_label("Regelname").fill(name)
                await card.get_by_label(field, exact=True).fill(value)
                await card.get_by_label("Regel aktiv").check()
                await card.locator("summary").click()

            await add("battery_reserve", "Reserve", "Untere SOC-Grenze (%)", "30")
            await add("battery_charge_limit", "Ziel", "Laden bis (%)", "75")
            await add("battery_release", "Sonne", "Mindest-PV-Leistung (W)", "600")
            await button("HT- und NT-Regeln anlegen").click()
            await expect(page.locator(".rule-item")).to_have_count(5)
            await expect(label("Tarifabhängige Batteriesteuerung")).to_have_count(0)
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            work = entry.options["workspace"]
            self.assertEqual(work["battery_cycle"]["mode_entity"], "select.mode")
            self.assertNotIn("enabled", work["battery_cycle"])
            self.assertEqual(work["battery_rules"][0]["lower_soc"], 30)
            self.assertEqual(work["battery_rules"][1]["upper_soc"], 75)
            self.assertEqual(work["battery_rules"][2]["min_pv_w"], 600)
            self.assertEqual(
                [r["target"] for r in work["battery_rules"][-2:]],
                ["automatic", "charge_only"],
            )
            self.assertFalse(any(r["enabled"] for r in work["battery_rules"][-2:]))
            await page.get_by_text("Ziel", exact=True).click()
            await label("Laden bis (%)").fill("55")
            await button("Batterie").click()
            await button("Änderungen verwerfen").click()
            await button("Zu den Batterieregeln").click()
            if not await label("Laden bis (%)").is_visible():
                await page.get_by_text("Ziel", exact=True).click()
            await expect(label("Laden bis (%)")).to_have_value("75")
            await page.set_viewport_size({"width": 1280, "height": 820})
            await page.reload()
            await page.get_by_text("Akkurestlaufzeit bis 30 %").click()
            await expect(button("Info zu Aktuelle Last")).to_be_visible()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await label("Aktion der neuen Regel").select_option("battery_mode")
            await button("Regel hinzufügen").click()
            await label("Regelname").fill("Nacht")
            await label("Betriebsart", exact=True).select_option("hold")
            await button("Bedingung hinzufügen").click()
            await label("Quelle", exact=True).select_option("base_load")
            await label("Vergleich", exact=True).select_option("gt")
            await label("Vergleichswert").fill("100")
            await expect(page.locator(".rule-condition-status")).to_contain_text(
                "Erfüllt"
            )
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            stored = entry.options["workspace"]["battery_rules"][-1]["conditions"][0]
            self.assertEqual(stored["source"], "entity")
            self.assertEqual(
                stored["entity"],
                _snapshot(entry, self.hass)["rule_estimate_entities"]["base_load"],
            )
            await page.reload()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await page.get_by_text("Nacht", exact=True).click()
            await expect(label("Quelle", exact=True)).to_have_value("base_load")
            await label("Quelle", exact=True).select_option("runtime_base")
            await expect(label("Quelle", exact=True)).to_have_value("runtime_base")
            await label("Quelle", exact=True).select_option("runtime_profile")
            await expect(label("Quelle", exact=True)).to_have_value("runtime_profile")
            await label("Quelle", exact=True).select_option("battery_energy")
            await label("Vergleich", exact=True).select_option("gt")
            await label("Vergleichswert").fill("0.5")
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await page.reload()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await page.get_by_text("Nacht", exact=True).click()
            await expect(label("Quelle", exact=True)).to_have_value("battery_energy")
            await expect(label("Vergleichswert")).to_have_value("0.5")

    async def test_tab_drafts_and_profile_validation(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, calls):
            await button("Konfiguration").click()
            await button("Batterie").click()
            await button("Entladeprofil hinzufügen").click()
            await button("«Batterie» speichern").click()
            name = page.locator("#profile-1-name")
            await expect(name).to_be_focused()
            await expect(name).to_have_attribute("aria-invalid", "true")
            await expect(page.locator("#profile-1-name-error")).to_contain_text(
                "Entladeprofil 1"
            )
            await name.fill("Nacht")
            await button("«Batterie» speichern").click()
            await expect(page.locator("#profile-1-watts")).to_be_focused()
            await page.locator("#profile-1-watts").fill("300")
            await button("«Batterie» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await button("Entladeprofil hinzufügen").click()
            await page.locator("#profile-2-watts").fill("125")
            await button("«Batterie» speichern").click()
            await expect(page.locator("#profile-2-name")).to_be_focused()
            await button("Regeln").click()
            await expect(page.get_by_role("dialog")).to_contain_text("Batterie")
            await button("Zurück").click()
            await expect(page.locator("#profile-2-watts")).to_have_value("125")
            await button("Regeln").click()
            await button("Änderungen verwerfen").click()
            await expect(page.locator("open-hems-settings")).to_contain_text(
                "Noch keine Regel eingerichtet."
            )
            preview = next(
                c for c in reversed(calls) if c["type"] == "open_hems/settings/preview"
            )
            profiles = [
                {
                    "id": entry.options["workspace"]["battery_cycle"][
                        "discharge_profiles"
                    ][0]["id"],
                    "name": "Nacht",
                    "watts": 300,
                }
            ]
            self.assertEqual(
                preview["configuration"]["options"]["workspace"]["battery_cycle"][
                    "discharge_profiles"
                ],
                profiles,
            )
            await page.set_viewport_size({"width": 1280, "height": 820})
            await page.get_by_label("Aktion der neuen Regel").select_option(
                "battery_profile"
            )
            await expect(button("«Regeln» speichern")).to_be_disabled()
            await button("Regel hinzufügen").click()
            await page.get_by_label("Regelname").fill("Grundlast")
            await page.get_by_label("Entladeprofil", exact=True).select_option(
                profiles[0]["id"]
            )
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await button("Batterie").click()
            await expect(name).to_have_value("Nacht")
            await expect(page.locator("#profile-2-name")).to_have_count(0)
            await name.fill("Anderer Name")
            await button("Batterie").click()
            await expect(page.get_by_role("dialog")).to_have_count(0)
            await button("Regeln").click()
            await page.keyboard.press("Escape")
            await expect(name).to_have_value("Anderer Name")
            await button("Regeln").click()
            await button("Änderungen verwerfen").click()
            await button("Start").click()
            await button("Gruppe hinzufügen").click()
            await page.get_by_label("Gruppenname").fill("Verwerfen")
            await button("Öffnen").first.click()
            await button("Änderungen verwerfen").click()
            await page.get_by_label("Hauptsicherung je Aussenleiter (A)").fill("32")
            await button("«Zuleitung» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertEqual(entry.options["workspace"]["groups"], [])
            self.assertEqual(
                entry.options["workspace"]["battery_cycle"]["discharge_profiles"],
                profiles,
            )
            self.assertEqual(
                entry.options["workspace"]["battery_rules"][0]["name"], "Grundlast"
            )
            await page.reload()
            await button("Konfiguration").click()
            await button("Zuleitung").click()
            await expect(
                page.get_by_label("Hauptsicherung je Aussenleiter (A)")
            ).to_have_value("32")
            # An import is a single pending restore on Start. Its own section
            # picker lets the user inspect all values before saving or discarding.
            await button("Start").click()
            backup = {
                "format": "open_hems",
                "version": 1,
                "configuration": {
                    "data": dict(entry.data),
                    "options": dict(entry.options),
                },
            }
            file = {
                "name": "test.json",
                "mimeType": "application/json",
                "buffer": json.dumps(backup).encode(),
            }
            await page.locator('input[type="file"]').set_input_files(file)
            section = page.get_by_label("Bereich prüfen")
            await section.select_option("battery")
            await name.fill(" ")
            await section.select_option("rules")
            await button("Zum Feld").click()
            await expect(name).to_be_focused()
            await expect(name).to_have_attribute("aria-invalid", "true")
            await button("Batterie").click()
            await expect(page.get_by_role("dialog")).to_contain_text("Importentwurf")
            await button("Änderungen verwerfen").click()
            await expect(name).to_have_value("Nacht")
            await expect(button("«Batterie» speichern")).to_be_disabled()

    async def test_battery_permission_moves_preview_and_saved_order(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 40, {"unit_of_measurement": "%"})
        self.hass.states.async_set("switch.grid_charge", "off")
        self.hass.states.async_set(
            "select.mode", "hold", {"options": ["charge_only", "hold", "automatic"]}
        )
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
                {"id": "gate", "name": "Freigabe", "entity": "binary_sensor.missing"}
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))

        async with self.panel() as (page, button, _):
            await button("Konfiguration").click()
            await button("Batterie").click()
            await expect(
                page.get_by_text("Prioritätsgrenze", exact=False)
            ).to_have_count(0)
            await expect(page.get_by_text("Fronius Netzladefreigabe")).to_be_visible()
            await button("Regeln").click()
            first = page.locator(".rule-item summary").first
            active = "Wirksame Betriebsart · Nur Laden"
            blocked = "Eingangsfreigabe fehlt"
            await expect(first).to_contain_text("Entladegrenze")
            await expect(page.get_by_text(active).first).to_be_visible()
            await button("Freigabe · Nach oben").click()
            await button("Freigabe · Nach oben").click()
            await expect(first).to_contain_text("Freigabe")
            await expect(page.get_by_text(blocked).first).to_be_visible()
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertNotIn("priority", entry.options["workspace"]["battery_cycle"])

            await page.set_viewport_size({"width": 1280, "height": 820})
            await page.reload()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await expect(first).to_contain_text("Freigabe")
            await expect(page.get_by_text(blocked).first).to_be_visible()
            await button("Freigabe · Ziehen zum Verschieben").drag_to(
                page.locator(".rule-item summary").last
            )
            await expect(page.get_by_text(active).first).to_be_visible()
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await page.reload()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await expect(first).to_contain_text("Entladegrenze")
            await expect(page.get_by_text(active).first).to_be_visible()

    async def test_independent_power_rules_copy_move_and_delete(self):
        entry = await self.add_open_hems()
        async with self.panel() as (page, button, _):
            await button("Konfiguration").click()
            await button("Regeln").click()
            await page.get_by_label("Aktion der neuen Regel").select_option(
                "battery_charge_power"
            )
            await button("Regel hinzufügen").click()
            await page.get_by_label("Regelname").fill("Morgen")
            await page.get_by_label("Maximale Ladeleistung (W)").fill("1200")
            await button("Regel duplizieren").click()
            cards = page.locator(".rule-item")
            await expect(cards).to_have_count(2)
            await cards.last.get_by_label("Maximale Ladeleistung (W)").fill("600")
            await button("Morgen (Kopie) · Nach oben").click()
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            one, two = entry.options["workspace"]["battery_rules"]
            self.assertNotEqual(one["id"], two["id"])
            self.assertGreater(two["priority"], one["priority"])
            self.assertEqual((one["watts"], two["watts"]), (1200, 600))
            await page.set_viewport_size({"width": 1280, "height": 820})
            await page.reload()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await expect(cards.first).to_contain_text("Morgen (Kopie)")
            await cards.first.locator("summary").click()
            await button("Regel entfernen").click()
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            self.assertEqual(entry.options["workspace"]["battery_rules"], [one])

    async def test_migrated_forecast_priority_and_pv_cards(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        self.hass.states.async_set("sensor.soc", 30, {"unit_of_measurement": "%"})
        self.hass.states.async_set("switch.grid_charge", "off")
        self.hass.states.async_set(
            "select.mode",
            "hold",
            {"options": ["charge_only", "hold", "automatic", "discharge_only"]},
        )
        draft = _snapshot(entry)
        draft["data"]["battery_soc_entity"] = "sensor.soc"
        draft["options"]["workspace"] = {
            "battery_cycle": {
                "enabled": True,
                "mode_entity": "select.mode",
                "grid_charge_switch": "switch.grid_charge",
                "pv_release": "none",
                "upper_soc": 50,
                "lower_soc": 30,
                "rule_priority": 5,
                "tariff_modes": {"high": "automatic", "low": "charge_only"},
                "dispatch": {
                    "loads": [{"load": "heat"}],
                    "capacity_kwh": 15.8,
                    "charge_w": 5000,
                },
            },
            "loads": [
                {"name": "Heizung", "id": "heat", "mode": "pv", "min_power_w": 750}
            ],
            "battery_rules": [
                {
                    "id": "sun",
                    "name": "Prognose",
                    "priority": 10,
                    "enabled": True,
                    "action": "mode",
                    "target": "automatic",
                },
                {
                    "id": "backup",
                    "name": "Ersatz",
                    "priority": 4,
                    "enabled": True,
                    "action": "mode",
                    "target": "hold",
                },
            ],
        }
        core, options = _validated(entry, draft, [], self.hass)
        self.hass.config_entries.async_update_entry(entry, data=core, options=options)
        self.assertTrue(await self.hass.config_entries.async_reload(entry.entry_id))
        async with self.panel() as (page, button, _):
            await button("Konfiguration").click()
            await button("Regeln").click()
            cards = page.locator(".rule-item")
            await expect(cards).to_have_count(8)
            await expect(cards.first).to_contain_text("Begrenzt durch Entladegrenze")
            await expect(cards.last).to_contain_text("Übersteuert durch Prognose")
            await button("Entladegrenze · Nach oben").click()
            await expect(cards.first).to_contain_text("Entladegrenze")
            await page.get_by_text("PV-Ladepriorität", exact=True).first.click()
            await page.get_by_label("Ladestrategie").select_option("optimized")
            await page.get_by_text("PV-Überschuss verteilen", exact=True).first.click()
            await page.get_by_label("Leistungsreserve (W)").fill("65")
            await expect(page.get_by_label("Heizung · 750 W")).to_be_checked()
            await button("«Regeln» speichern").click()
            await expect(page.locator(".footer")).to_contain_text("Gespeichert")
            await page.set_viewport_size({"width": 1280, "height": 820})
            await page.reload()
            await button("Konfiguration").click()
            await button("Regeln").click()
            await expect(cards.first).to_contain_text("Entladegrenze")
            await expect(cards.nth(1)).to_contain_text("Begrenzt durch Entladegrenze")
            saved = entry.options["workspace"]["battery_rules"]
            self.assertEqual(
                next(r["strategy"] for r in saved if r["action"] == "pv_priority"),
                "optimized",
            )
            self.assertEqual(
                next(r["margin_w"] for r in saved if r["action"] == "dispatch"), 65
            )
