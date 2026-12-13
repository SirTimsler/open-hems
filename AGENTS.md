# Entwicklungsregeln für Open HEMS

Diese Datei gilt für das ganze Repository. Sie ist die gemeinsame Arbeitsgrundlage für Menschen und Codierassistenten. Lies sie vor jeder Änderung zusammen mit dem aktuellen Code und der betroffenen Anleitung. Dauerhafte Projektentscheidungen gehören hierher oder in die verlinkte Doku.

## Arbeitsstand und Git

- Prüfe vor Änderungen den aktuellen GitHub-Stand von `SirTimsler/open-hems`, den Zielbranch und lokale Änderungen. Verwende bei einem neuen Auftrag `main` als Ausgangspunkt. Setze Arbeit an einem offenen Pull Request auf dessen Branch fort. Angaben aus früheren Chats dienen als Kontext.
- Arbeite auf einem eigenen Branch oder in einem separaten Worktree. Erhalte vorhandene Änderungen anderer Chats und Beiträge. Halte den Diff beim beauftragten Verhalten und verwende die vorhandenen Module und Hilfsfunktionen.
- Beschreibe im Pull Request das Verhalten vorher und nachher, die ausgeführten Prüfungen und mögliche Folgen für existierende Installationen. Ergänze bei einem offenen Pull Request weitere Commits, damit die Review-Historie nachvollziehbar bleibt. Vermeide Force-Pushes. Folge [CONTRIBUTING.md](CONTRIBUTING.md) für Beiträge.
- Prüfe nach einem Merge den tatsächlichen Stand auf `main`. Prüfe bei einem beauftragten Release zusätzlich den veröffentlichten Tag, den zugehörigen Commit und die Version im Manifest.

## Architektur und Code

| Bereich | Zuständige Dateien |
| --- | --- |
| Home-Assistant-Lebenszyklus und Migration | `__init__.py`, `migration.py`, `coordinator.py` |
| Ersteinrichtung und Konfiguration | `config_flow.py`, `settings.py`, `workspace.py` |
| Messwerte, Einheiten und Vorzeichen | `readings.py`, `energy.py` |
| Regeln, Lasten, Batterie und Gerätebefehle | `workspace.py`, `load_controller.py`, `managed_loads.py`, `device_rules.py`, `battery_cycle.py`, `battery_rules.py` |
| Darstellung und Diagnose | `overview.py`, `frontend/`, `sensor.py`, `binary_sensor.py` |

- Verwende die dokumentierten Home-Assistant-APIs und den vorhandenen `DataUpdateCoordinator`. Halte blockierende Datei-, Netzwerk- und andere langsame Arbeit aus dem Event Loop. Beende Listener und Hintergrundaufgaben beim Entladen.
- Verwende im Python-Code Ruff für Lint und Formatierung. Formatiere im Umfang der Änderung. Nutze konkrete Typangaben für neue Schnittstellen und Kommentare für Entscheidungen, die sich aus dem Code allein schwer nachvollziehen lassen. Namen im Code sind Englisch. Die deutsche Oberfläche und Anleitung verwenden Schweizer Rechtschreibung. Halte `translations/de.json` und `translations/en.json` sowie die deutschen und englischen Texte des Panels bei Änderungen synchron.
- Halte Regeln, Prioritäten, Berechnungen mit Einfluss auf die Steuerung und Aktorbefehle im Python-Backend. Verwende die vorhandene Auswertung für Vorschau und Betrieb. Die Vorschau ist schreibgeschützt. JavaScript rendert die gemeldeten Werte und darf lokale Vorschauen anzeigen. Die Systemübersicht zeigt die wichtigsten Werte und den Status. Konfiguration und aufklappbare Diagnose enthalten die Einzelheiten.
- Validiere Einstellungen serverseitig, einschliesslich WebSocket-Payloads. Prüfe neue Optionen vom Eingabefeld über das Speichern bis zum Wiederladen. Bestehende Konfigurationen behalten gültige Standardwerte. Plane für inkompatible Änderungen eine Migration. Bewahre Entitäts-IDs, gespeicherte Regeln und Optionen, auf die bestehende Installationen angewiesen sind.
- Verwende die gemeinsame Messwertaufbereitung für Einheiten, Vorzeichen und Aktualität. Behandle einen fehlenden Messwert anders als eine gemessene Null. Prüfe Hausanschlussgrenzen je Aussenleiter. Respektiere Prioritäten und vorhandene Schutzentscheidungen. Unterscheide bei Aktoren zwischen Sollwert, gesendetem Befehl und bestätigtem Zustand. Aktiviere automatische Eingriffe nur über die dafür vorgesehene Konfiguration.
- Binde Geräte über die konfigurierten Home-Assistant-Entitäten ein. Halte die Einrichtung ohne zusätzliche Helfer und Automationen möglich. Nutze simulierte Entitäten zur Prüfung von Schalt- und Batterielogik. Lass Zugangsdaten und private Anlagendaten aus Code, Logs, Tests und Beispielen.

## Prüfen und veröffentlichen

- Führe Python-Tests im Virtualenv der passenden Home-Assistant-Version aus. Prüfe Änderungen am Integrationscode gegen die in [CONTRIBUTING.md](CONTRIBUTING.md) genannten Prüfversionen. Ergänze bei einer Regression einen gezielten Test, wenn die vorhandenen Tests den Fehlerfall nicht abdecken.
- Führe vor dem Pull Request die passenden Prüfungen aus. Bei JavaScript-Änderungen prüfe die Modulsyntax und den betroffenen Ablauf auf Handy- und Desktopbreite. Bei Konfigurationsänderungen prüfe auch das Speichern und Wiederladen. Nenne ausgelassene oder blockierte Prüfungen ausdrücklich.

```sh
python -m unittest discover -s tests -v
ruff check custom_components tests
node --input-type=module --check < custom_components/open_hems/frontend/settings.js
git diff --check
```

- Open HEMS bleibt als einzelne Custom Integration in `custom_components/open_hems/` installierbar. Halte alle Laufzeitdateien dort. Verwende Home Assistants persistente Ablage für Nutzerdaten ausserhalb des Integrationsordners. Prüfe `manifest.json`, `hacs.json`, Übersetzungen und den paketierten Stand, wenn sich die Installation oder Kompatibilität ändert.
- Veröffentliche Releases nach [docs/RELEASING.md](docs/RELEASING.md). Version im Manifest, Changelog, Versionshinweise und Git-Tag `vX.Y.Z` müssen zum geprüften Commit passen. Prüfe vor einer Veröffentlichung die relevanten Hassfest- und HACS-/Marketplace-Anforderungen. Prüfe bei Paneländerungen auch, ob nach dem Update und Neustart das neue Frontend mit der passenden Backend-Version geladen wird. Halte fest, welche Installations- und Updatepfade getestet wurden.

## Offizielle Vorgaben und Referenzen

Nutze Home Assistants Integrationsregeln für die technische Umsetzung und die HACS-/Marketplace-Vorgaben für Installation und Veröffentlichung. Verwende die Befehle dieses Repositories für Open HEMS. Die Vorgaben im Core-Repository beziehen sich auf dessen eigenen Build, Testaufbau und die dort unterstützte Python-Version.

- [Home Assistant Core – AGENTS.md](https://github.com/home-assistant/core/blob/dev/AGENTS.md)
- [Home Assistant – KI-Werkzeuge und offizielle Skills](https://contributors.home-assistant.io/start/ai-tools/)
- [Home Assistant – Integrationen entwickeln und prüfen](https://github.com/home-assistant/core/blob/dev/.claude/skills/ha-integration-knowledge/SKILL.md)
- [Home Assistant – Programmierstil](https://contributors.home-assistant.io/core/development/style/)
- [HACS – Anforderungen für Integrationen](https://hacs.dev/docs/publish/integration/)
- [Home Assistant Marketplace – Custom Integration veröffentlichen](https://contributors.home-assistant.io/marketplace/guides/integrations/)

Eine verantwortliche Person prüft KI-gestützte Beiträge und muss die Änderungen erklären können. Für Beiträge an Projekte der Open Home Foundation, etwa Home Assistant Core, gilt deren [KI-Richtlinie](https://contributors.home-assistant.io/start/ai-policy/). Menschen reichen dort Beiträge ein und beantworten Rückfragen der Maintainer selbst.
