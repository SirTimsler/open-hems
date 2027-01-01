# Changelog

## Noch nicht veröffentlicht

- **Ersparnis gesamt** zeigt bei Lücken einen gekennzeichneten Teilbetrag. Im Monatsvergleich ist die fehlende Dauer sichtbar. Die **Ursachenanalyse** fasst Abweichungen unter einem Rappen je Viertelstunde pro Tag zusammen. Die Einzelwerte bleiben abrufbar.

- Bei **Batterieregeln** kannst du das Zeitfenster mit Uhrzeiten oder über die Tarifwechsel **NT → HT** und **HT → NT** festlegen. Die Morgenreserve kann dem nächsten HT-Beginn im Tarifplan folgen. Das **ⓘ** neben der Option erklärt Mindest-SOC, Prognose und Berechnung. Bestehende Uhrzeitregeln bleiben erhalten.

- **Stromtarife** fasst zusammenhängende Tarifperioden über Mitternacht hinweg zusammen. Die günstigste Periode zeigt ihre verbleibende Dauer. Das Diagramm umfasst 72 Stunden, der nächste Wechsel zeigt Tarifstufe und Preisänderung.

- Unter **Regeln → Batterie-Betriebsart** kannst du eine Morgenreserve aktivieren. Die Nachtregel reserviert die volle Grundlast vom eingestellten HT-Beginn bis zur ersten ausreichenden PV-Stunde. Frühere PV-Erträge bleiben als Puffer. Zwei neue Prognosebedingungen für kW und kWh behalten über Mitternacht denselben Zieltag bei.

- Unter **Wirkungsgrad** können Formeln Entitäten über eine feste Dauer, eine SOC-Differenz oder zwischen festen SOC-Grenzen messen. Die Vorlage **Batteriezyklus** zählt die kWh pro SOC-Prozentpunkt getrennt für Laden und Entladen. Richtungswechsel lassen beide Zählerstände bestehen. Sobald beide das Ziel erreichen, vergleicht Open HEMS gleich viele Punkte. Überschüssige Punkte zählen für die nächste Messung. Bestehende Live-Formeln bleiben erhalten.

- Unter **PV-Prognosen** kannst du Anlagen von Swiss Solar Forecast direkt auswählen. Open HEMS übernimmt die Anlagensumme und die Stundenwerte für heute und morgen. Bei aktiviertem Diagnosesensor **Prognoselauf** prüft Open HEMS auch das Alter des Wettermodells.

- Beim direkten Start der Companion App mit Open HEMS übernimmt die Systemübersicht die Verbindung auch dann, wenn Home Assistant sie schon während des Ladens übergibt. Der Wechsel über die Seitenleiste entfällt.

- Unter **Energiekosten & Ersparnis** steht, ab wann die Ersparnis im gewählten Zeitraum berechnet wurde. Die Monatsliste kennzeichnet einen Start mitten im Monat. Neue Messintervalle enthalten die Uhrzeit, bisherige Tageswerte behalten das bekannte Datum.

- Der bisherige Batteriezyklus wird beim Update und beim Import in einzelne Regeln aufgeteilt. HT und NT sind getrennte Betriebsartregeln. Eine Prognose-Ausnahme lässt die aktive Entladegrenze bestehen. Lade- und Entladeleistung können unabhängig in Watt begrenzt werden. Die Regelkarten zeigen, welche Regel Vorrang hat.
- Die Übersicht zeigt die Grundlast im Netzbetrieb. Grundlast und beide Laufzeitschätzungen lassen sich direkt als Regelquelle auswählen. Die Schätzungen benötigen Kapazität und aktuelle Messwerte.
- Bei ausbleibender Antwort lädt die Systemübersicht erneut. Eine alte Antwort kann die aktuelle Ansicht nach einem Verbindungswechsel nicht überschreiben.

- Unter **Regeln** bestimmt die Reihenfolge, welche Eingangsfreigaben die Batterieregeln sperren. Die separate Zahlengrenze entfällt. Open HEMS übernimmt bestehende Sperren beim Update und beim Import älterer Sicherungen.

- Jeder Reiter speichert seine Änderungen separat. Vor dem Wechsel kannst du zurückkehren oder die Eingaben verwerfen. Bei ungültigen Entladeprofilen führt die Meldung direkt zum Profilnamen oder zur maximalen Entladeleistung.

- Die Ersparniskacheln öffnen eine Monatsauswertung mit Messbeginn, Jahresauswahl, Grafik und Rechenweg in CHF. Monatssummen und erster Messtag bleiben beim Archivieren und in der Kostensicherung erhalten.

- Optionale Inselerkennung mit Hausfrequenz, Ersatzmessungen und eigener Anzeige ergänzen. Tarifregeln im Inselbetrieb aussetzen und die Ersparnis für den versorgten Hausverbrauch zum gültigen Bezugspreis weiterberechnen.
- Grundlast über Leistungsspitzen hinweg interpolieren und die Restlaufzeit bei Grundlast und aktueller Last jeweils mit PV-Prognose anzeigen. Den separaten Vergleich ohne PV entfernen.
- Gesteuerte Verbraucher bei unklarer Versorgung und Inselbetrieb ausschalten. Neue Bedarfe einzeln freigeben und Benachrichtigungen für Regeln konfigurieren.

- Zeitversatz pro Ladephase prüfen, Ausgänge je Installation reservieren und die stündliche PV-Prognose im Hintergrund abrufen.
- Fehlende Tarifpläne und alte Formeleingänge kennzeichnen. Ladezustandsgrenzen während einer übergeordneten Betriebsartregel weiter beobachten.
- Freigaben und Sperrgründe in Vorschau und Betrieb gleich berechnen. Benötigte Messpunkte auch bei der Neukonfiguration in Home Assistant prüfen.
- Kosten nach tatsächlichen Zählermeldungen verbuchen, fehlende Preise anzeigen und Sicherungen am Tageswechsel verlustfrei einlesen.
- Drei weitere Sensoren für vergleichbare Ersparnis und Datenabdeckung anbieten. Integration und Frontend automatisch in GitHub Actions prüfen.

## 0.16.11

- Kostenhistorie optional mit den Einstellungen sichern und wiederherstellen.
- Kumulierte Stromkosten und Ersparnisse als CHF-Sensoren in Home Assistant bereitstellen.

## 0.16.10

- Systemübersicht mit Stromreserve am Hausanschluss, aktueller Leistung, aktiven Regeln und Energiekosten in dieser Reihenfolge anzeigen.
- PV-Kategorie einklappbar machen und den gemessenen Tagesertrag aus den PV-Zählern des Home-Assistant-Energie-Dashboards ergänzen.

## 0.16.9

- Ersteinrichtung auf Energiemessungen beschränken. PV-Prognosen und Verbraucherregeln werden anschliessend in Open HEMS eingerichtet.

## 0.16.8

- Aktuelle PV-Gesamtleistung und die summierten Ertragsprognosen für heute und morgen im selben Bereich der Systemübersicht anzeigen.

## 0.16.7

- Regelbedingungen im Entwurf automatisch mit aktuellen Werten prüfen und farblich markieren.

## 0.16.6

- Info-Symbole mit kurzen Erklärungen auf den Kacheln der Systemübersicht ergänzen.

## 0.16.5

- Einstellungen mit oder ohne Entitätszuordnungen exportieren. Beim Import Entitäten schrittweise neu zuordnen oder einzelne Einstellungen verwerfen.

## 0.16.4

- Gespeicherte Einstellungen als JSON exportieren und als prüfbaren Entwurf importieren.

## 0.16.3

- In der Systemübersicht die PV-Prognosen auf die geschätzten Gesamterträge für heute und morgen beschränken.

## 0.16.2

- Stromstärke und Reserve für L1, L2 und L3 am Hausanschluss anzeigen. Die Ladestation in der Systemübersicht unter Verbraucher einordnen.

## 0.16.1

- In der Systemübersicht pro Formel nur Name und Endergebnis anzeigen.
- Nachkommastellen pro Formel einstellen und in der Live-Vorschau prüfen.

## 0.16.0

- Energiekosten aus der bereits konfigurierten Netzleistung und Vorzeicheneinstellung ermitteln.
- Bezug und Einspeisung bei Vorzeichenwechseln separat bewerten. Zugeordnete Energiezähler bleiben verwendbar.

[Versionshinweise](docs/releases/v0.16.0.md)

## 0.15.0

- Configure tariff switching and wallbox permissions in Rules. Migrate existing tariff switches and wallbox settings.
- Compare high and low tariff levels in rules using the active VSE season or a two-rate manual schedule.

[Release notes](docs/releases/v0.15.0.md)

## 0.14.0

- Import VSE tariffs with product and component selection, a 48-hour price view and separate fixed and demand charges.
- Retain valid tariffs across outages and restarts. Record dated revisions and apply the applicable import and feed-in rates in energy accounting.
- Expose the next tariff change, feed-in rate and source status in Home Assistant.

[Release notes](docs/releases/v0.14.0.md)

## 0.13.0

- Add an Energy costs & savings card with day, month and year totals in CHF.
- Use metered import and export values to calculate running costs. Show separately estimated PV and battery benefits and savings from managed load starts.

[Release notes](docs/releases/v0.13.0.md)

## 0.12.0

- Add a free-form editor with live entity readings, numbers, arithmetic operators, parentheses and reorderable blocks.
- Expose saved formulas in the system overview and as Home Assistant sensors.
- Remove the retired efficiency profiles, entities and stored efficiency data when upgrading. Battery control and discharge profiles are retained.

[Release notes](docs/releases/v0.12.0.md)

## 0.11.4

- Choose the battery operating mode after the cycle reaches the upper state-of-charge threshold. New cycles default to Automatic.

## 0.11.3

- Show active load rules, device sequences, input blocks and battery rules in a dedicated overview card.

## 0.11.2

- Show the selected battery operating-mode and discharge rules on the overview battery card, including when the detail group is collapsed.

## 0.11.1

- Allow higher-priority battery mode rules to temporarily take over from the state-of-charge cycle.
- Apply the forecast freshness window to Forecast.Solar readings in rules and support a configurable maximum age per condition input.
- Distinguish closed battery-rule time windows, unmet conditions and unavailable or stale inputs in the preview.

## 0.11.0

- Put load, device, battery and input permission rules in one list with drag and arrow controls for priority.
- Combine conditions with AND, OR, NAND, NOR, XOR and XNOR. Add condition groups, weekdays and overnight time windows.
- Show live Home Assistant states and attributes in the editor. Calculate from multiple entities with unit conversion and display the result beside the condition.

## 0.10.1

- Show an update and restart message when the running backend does not yet support battery rules or discharge profiles.

## 0.10.0

- Add named battery discharge caps and battery rules with priority and overnight windows. The automatic SoC cycle is listed as the highest-priority mode rule.
- Verify the Fronius discharge cap and charge block before reporting the profile as active.

## 0.9.9

- Surface actionable issues, current energy flows, and per-phase headroom in the system overview. Collapsed categories show a short status and issues link to their affected points.

## 0.9.8

- Collapse categories in the system overview while keeping their issue counts visible.

## 0.9.7

- Configure multiple PV power sources for the overview, energy balance, and battery charging thresholds.

## 0.9.6

- Allow the battery to repeat its SoC cycle without additional PV thresholds while keeping grid charging blocked.

## 0.9.5

- Apply PV charging threshold changes without reloading the integration or stopping an active charge that still meets the conditions.

## 0.9.4

- Recheck battery-control measurements and input permissions after load commands to avoid spurious holds on newly reported data.
- Show why the battery is paused alongside command confirmation in the system overview.

## 0.9.3

- Display current headroom to the main fuse rating as a percentage for each phase, with the smallest reserve shown in the overview.

[Release notes](docs/releases/v0.9.3.md)

## 0.9.2

- Added searchable entity selection across the configuration panel.
- Matched the typography and colours to the active Home Assistant theme.

[Release notes](docs/releases/v0.9.2.md)

## 0.9.1

- Simplified input handling with ordinary configurable permission rules.
- Retired the old dedicated input diagnostics and migrated existing input restrictions.

[Release notes](docs/releases/v0.9.1.md)

## 0.9.0

- Added normally open and normally closed polarity for binary inputs.
- Added multiple PV forecast sources, automatic Forecast.Solar mapping and tomorrow's forecast.
- Added tomorrow's hourly power forecast when the Forecast.Solar action is available.

## 0.8.0

- Added a Fronius battery profile that alternates PV-only charging and household discharge using two configurable state-of-charge limits.
- Added PV surplus and production thresholds with AND/OR logic and a configurable stability period.
- Added battery phase, PV surplus estimate and inverter feedback to the system overview.

[Release notes](docs/releases/v0.8.0.md)

## 0.7.0

- Added native device rules with ordered start and end actions for Home Assistant switches, numbers, selects and buttons.
- Added a Fronius charging template using the low-cost tariff window and separate target-state-of-charge and wattage actions.
- Included device actions and their reported result in the Open HEMS overview.

[Release notes](docs/releases/v0.7.0.md)

## 0.6.1

- Applied the blue colour palette and higher-contrast status colours across the overview and configuration tabs.
- Bundled Barlow Semi Condensed and DM Sans for headings, readings and controls.
- Added a dark palette that follows Home Assistant's dark mode.

[Release notes](docs/releases/v0.6.1.md)

## 0.6.0

- Added a tabbed configuration panel and user-named equipment groups in the overview.
- Added priority-based load rules, dry-run preview, time-limited manual settings and recent decision history.
- Added optional asymmetric control with per-phase current setpoints and explicit phase-mapping confirmation.
- Added manual weekday tariff schedules, a tariff API test and multiple efficiency profiles.

[Release notes](docs/releases/v0.6.0.md)

## 0.5.1

- Added a live Home Assistant sidebar overview for configured measurement and control points.
- Shows readings and availability, last control commands and the independently reported state. Highlights stale inputs, failed commands and missing feedback.

[Release notes](docs/releases/v0.5.1.md)

## 0.5.0

- Added per-phase service current monitoring, configurable fuse alerts and optional load shedding.
- Added dynamic current limiting and start/stop control for one EV charger via Home Assistant entities.
- Added current tariff reporting and daily planning of a shared low-cost window using a tariff sensor or a JSON API.
- Added a German setup guide for mains monitoring, EV charging and tariff-controlled loads.

[Release notes](docs/releases/v0.5.0.md)

## 0.4.2

- Select the battery measurement window automatically from the observed charge peak and the ten percentage points below it.
- Show the SoC boundaries of the last battery measurement alongside its energy totals and timestamp.

[Release notes](docs/releases/v0.4.2.md)

## 0.4.1

- Battery efficiency supports two energy counters or a single signed power sensor.
- The power option can reuse the existing battery sensor and its sign convention.

[Release notes](docs/releases/v0.4.1.md)

## 0.4.0

- Added optional inverter efficiency, battery round-trip measurements and heating performance sensors.
- Added configurable SoC boundaries with persistent battery results and rolling heating measurement windows.
- Added an efficiency options screen and a guide to selecting measurement inputs.

[Release notes](docs/releases/v0.4.0.md)

## 0.3.0

- Added measured PV surplus with battery-discharge deduction, input freshness checks and elapsed-time tracking for recommendation windows.
- Added configuration updates in the Home Assistant UI and migration of older entries.
- Prepared HACS metadata, brand images, documentation and GitHub validation.

[Release notes and upgrade details](docs/releases/v0.3.0.md)
