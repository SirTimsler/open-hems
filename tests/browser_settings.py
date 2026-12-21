"""Run with python -m unittest tests.browser_settings after installing Playwright and Chromium."""

import json
import os
from inspect import isawaitable, unwrap
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from custom_components.open_hems.overview import websocket_overview
from custom_components.open_hems.settings import (
    websocket_get,
    websocket_import,
    websocket_preview,
    websocket_save,
)
from tests.test_open_hems import HomeAssistantTestCase

FRONTEND = Path(__file__).resolve().parents[1] / "custom_components/open_hems/frontend"


class SettingsBrowserTest(HomeAssistantTestCase):
    async def test_tab_drafts_and_profile_validation(self):
        self.set_measurements()
        entry = await self.add_open_hems()
        errors, calls = [], []

        async def call_ws(message):
            calls.append(message)
            handler = {
                "open_hems/overview": websocket_overview,
                "open_hems/settings": websocket_get,
                "open_hems/settings/import": websocket_import,
                "open_hems/settings/save": websocket_save,
                "open_hems/settings/preview": websocket_preview,
            }[message["type"]]
            connection = MagicMock()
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
                      import "/overview.js?v=tabs1";
                      document.querySelector("open-hems-overview").hass = {
                        language:"de-CH", themes:{darkMode:true}, states:{},
                        async callWS(msg) {
                          const reply = await window.callWS(msg);
                          if (reply.error) throw reply.error;
                          return reply.result;
                        },
                      };
                    </script>""",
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
            self.assertFalse(errors)
            await browser.close()
