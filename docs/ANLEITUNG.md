# Open HEMS in Home Assistant

Open HEMS liest die bestehende PV-, Netz- und Batterietelemetrie. Die Integration zeigt den gemessenen PV-Überschuss, empfiehlt ein Zeitfenster für die Waschmaschine und kann den Zustand einer EW-Sperre anzeigen.

## Installation und Update

Voraussetzung ist mindestens Home Assistant Core 2025.12.5.

1. In HACS **⋮ → Benutzerdefinierte Repositories** öffnen und `https://github.com/SirTimsler/open-hems` als **Integration** hinzufügen. Wenn Open HEMS bereits im HACS-Katalog angezeigt wird, kannst du es direkt auswählen.
2. **Open HEMS** herunterladen und Home Assistant neu starten.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach **Open HEMS** suchen und deine Entitäten zuordnen.

Für eine manuelle Installation kopiere `custom_components/open_hems` aus dem Release in das Home-Assistant-Konfigurationsverzeichnis unter `custom_components/open_hems`. Starte Home Assistant neu und füge die Integration wie oben hinzu.

Bestehende Konfigurationseinträge werden automatisch migriert. Für Änderungen an Eingängen und Schwellenwerten wähle im Menü der Integration **Neu konfigurieren**.

**Update von 0.2.** Falls der frühere LOGO!-Schaltpfad eingerichtet ist, prüfe vor dem Update das damalige Freigabebit und die zugehörigen Home-Assistant-Automationen. Die Konfigurationsmigration entfernt den Schaltaktor aus Open HEMS. Ein gesetztes Bit in der LOGO! muss an der Anlage geprüft werden.

## Systemübersicht

Nach der Installation erscheint für Administratoren **Open HEMS** in der Home-Assistant-Seitenleiste. Die Übersicht zeigt alle zugeordneten Mess- und Schaltpunkte, gruppiert nach Hausanschluss, Ladestation, Tarifen, Energiemessung und Wirkungsgrad. Oben siehst du, ob eine Störung erkannt wurde. Die Seite aktualisiert sich alle fünf Sekunden.

| Anzeige | Bedeutung |
| --- | --- |
| Wert / Ist-Zustand | Letzter von Home Assistant gemeldeter Messwert oder Zustand mit Meldezeit. |
| Letzter Befehl | Letztes Ein, Aus oder der letzte Ladestrom-Sollwert, den Open HEMS gesendet hat. Die Anzeige beginnt nach einem Neustart oder Neuladen der Integration neu. |
| Status | Zeigt lesbare, fehlende, veraltete oder ungültige Werte. Bei einem Aktor erscheint zusätzlich, ob der Befehl fehlgeschlagen ist, auf Rückmeldung wartet oder bestätigt wurde. |
| Zustand hat sich seither geändert | Home Assistant hatte den Befehl bestätigt. Seitdem änderte sich der Zustand, etwa durch eine manuelle Bedienung. |

Die Rückmeldung beruht auf dem Zustand der zugeordneten Home-Assistant-Entität. Die Übersicht selbst ist für die Diagnose gedacht. Einstellungen erreichst du weiterhin über **Einstellungen → Geräte & Dienste → Open HEMS**.

## Konfiguration

Öffne **Open HEMS → Konfiguration** in der Seitenleiste. Die [Konfigurationsanleitung](KONFIGURATION.md) beschreibt alle Reiter, die Regelvorschau, Gerätegruppen und die Bestätigung der Aussenleiter für asymmetrische Laststeuerung.

## Entitäten zuordnen

| Eingang | Signal |
| --- | --- |
| PV-Leistung | Momentane PV-Erzeugung in W oder kW. |
| Netzleistung | Saldierte Leistung am Netzanschlusspunkt in W oder kW. Vorzeichen so einstellen, dass Netzbezug in Open HEMS positiv erscheint. |
| Batterieleistung | Bei Anlagen mit Speicher die momentane Batterieleistung in W oder kW zuordnen. Vorzeichen so einstellen, dass Entladung positiv erscheint. |
| Batterie-Ladezustand | Optional in Prozent. Wird bei der EW-Diagnose berücksichtigt, wenn ausgewählt. |
| PV-Prognose | Optional. Momentane prognostizierte Leistung in W oder kW und erwarteter Ertrag für den Rest des Tages in Wh oder kWh. |
| EW-Sperre | Optionaler Home-Assistant-`binary_sensor`, zum Beispiel ein LOGO!-Signal aus der Modbus-Integration. `on` bedeutet gesperrt. |

Ohne zugeordnete Batterie-Entitäten geht Open HEMS von einer Anlage ohne Speicher aus. Für Quellen ohne Einheit nimmt die Integration je nach Feld W, Prozent oder kWh an. Die Live-Quellen müssen spätestens alle 120 Sekunden erneut an Home Assistant melden, auch wenn der Wert gleich bleibt. Prognosewerte gelten bis zu zwei Stunden. Fehlen aktuelle oder plausible Werte, zeigt Home Assistant bei den abhängigen Messentitäten `unavailable` an.

- **Measured PV surplus** ist die gemessene Einspeisung abzüglich Batterieentladung, begrenzt auf den Bereich zwischen null und der gemessenen PV-Erzeugung.
- **Available flexible power** kann zusätzlich eine Prognoseschätzung nahe am eingestellten Einspeiselimit enthalten. Wenn kein Limit verwendet wird, setze es in Open HEMS auf `0`. Das Feld dient der Auswertung der Messwerte.
- **Washing machine recommended** wird aktiv, sobald der gemessene PV-Überschuss die eingestellte Leistung während der ganzen Mindestdauer deckt. Zu wenig Überschuss, fehlende Messdaten oder eine Abfragelücke von mehr als 15 Sekunden setzen das Fenster zurück.

## Hausanschluss, Ladestation und Tarifsteuerung

Unter **Open HEMS → Konfigurieren** kannst du die Hauptsicherung und die Phasenströme hinterlegen. Optional kann Open HEMS Verbraucher abwerfen, den Ladestrom einer Wallbox begrenzen und Verbraucher in einem günstigen Tariffenster freigeben. Die [Einrichtungsanleitung für Lastmanagement](LASTMANAGEMENT.md) beschreibt die benötigten Entitäten und Tarifdaten.

## Wirkungsgrad und Heizverhalten

Über **Open HEMS → Konfigurieren** kannst du die Messungen für Wechselrichter, Batterie und Heizung aktivieren. Die Werte erscheinen im Gerät **Open HEMS Efficiency**. In der [Messanleitung](WIRKUNGSGRAD.md) findest du die passenden Sensoren, das SoC-Messfenster und Beispiele für die Interpretation.

## Benachrichtigungen

Die eingebaute Benachrichtigung erscheint in Home Assistant und verschwindet, sobald das PV-Fenster endet. Für eine Handy-Mitteilung kannst du aus dem Ereignis `open_hems_advisory` eine Automation erstellen. Ersetze `notify.mobile_app_mein_handy` durch deine Companion-App-Aktion.

```yaml
alias: Open HEMS – Waschmaschine
triggers:
  - trigger: event
    event_type: open_hems_advisory
    event_data:
      load: washing_machine
      recommended: true
actions:
  - action: notify.mobile_app_mein_handy
    data:
      title: Open HEMS
      message: Jetzt ist genug gemessener PV-Überschuss für die Waschmaschine verfügbar.
mode: single
```

Das Ereignis enthält bei mehreren Open-HEMS-Instanzen zusätzlich `entry_id` zur Zuordnung. Beim Schliessen des Fensters wird `recommended: false` gemeldet. [Home-Assistant-Ereignistrigger](https://www.home-assistant.io/docs/automation/trigger/#event-trigger)

## EW-Sperre in der Schweiz

Das EW-Signal und **EW PV surplus window progress** dienen der Diagnose. Bei 100 % hat der gemessene PV-Überschuss während der ganzen konfigurierten Dauer zur eingestellten Last gepasst. Die Freigabe einer gesperrten Last richtet sich nach der konkreten Vereinbarung und dem Sperrsignal des Netzbetreibers.

Die WV-CH 2025, Ziff. 1.9.4 Abs. 3, gibt der garantierten Netzbetreibersteuerung Vorrang. Für Technische Betriebe Wil sind der lokale Anhang und die Bedingungen für den jeweiligen Anschluss oder Tarif relevant. [WV-CH 2025, Kap. 1.9](https://www.aew.ch/sites/default/files/2025-12/Werkvorschriften-Deutschschweiz.pdf#page=13) · [TBW-Anhang](https://www.tb-wil.ch/wp-content/uploads/Downloads/Strom/Hausinstallationen/Vorschriften-TBW/Anhang-zu-den-WV-CH-2025.pdf)

## Fehlersuche

- **Einspeisung wird als Bezug angezeigt.** Prüfe das Vorzeichen der Netzleistung bei einem bekannten Bezug und bei einer bekannten Einspeisung. Korrigiere es mit **Neu konfigurieren**.
- **Fehlender PV-Überschuss trotz Sonne.** Vergleiche PV-Erzeugung, Einspeisung und Batterieentladung zur gleichen Zeit. Eine PV-Prognose ersetzt die gemessene Einspeisung für die Empfehlung nicht.
- **EW-Signal ist nicht verfügbar.** Prüfe in Home Assistant, ob der Binärsensor existiert, sich bei einem bekannten Statuswechsel korrekt verhält und bei gleichbleibendem Zustand regelmässig meldet.
- **Keine Handy-Mitteilung.** Prüfe, ob das Ereignis in **Entwicklerwerkzeuge → Ereignisse** eintrifft und die Companion-App-Aktion auf dem gewünschten Gerät funktioniert.

Bei einem [Issue auf GitHub](https://github.com/SirTimsler/open-hems/issues/new/choose) helfen die Versionen, betroffenen Entitäten, Einheiten und anonymisierte Beispielwerte.
