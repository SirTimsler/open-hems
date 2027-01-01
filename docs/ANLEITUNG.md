# Open HEMS in Home Assistant

Open HEMS liest PV-, Netz- und Batteriemessungen. Du kannst den gemessenen PV-Überschuss für eigene Verbraucherregeln verwenden.

## Installation und Update

Voraussetzung ist mindestens Home Assistant Core 2025.12.5. Die [Systemanforderungen](../README.md#systemanforderungen) erläutern Hardware, Arbeitsspeicher und die gemessene Zusatzlast.

1. Öffne den Marketplace unter **Einstellungen → Marketplace** ab Home Assistant 2026.11 oder das [HACS-Dashboard](https://www.hacs.xyz/docs/faq/custom_repositories/). Füge `https://github.com/SirTimsler/open-hems` als benutzerdefiniertes Repository hinzu. Wähle in HACS den Typ **Integration**. Wenn Open HEMS bereits aufgeführt ist, kannst du den Eintrag direkt öffnen.
2. **Open HEMS** herunterladen und Home Assistant neu starten.
3. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach **Open HEMS** suchen und deine Messentitäten zuordnen. PV-Prognosen und Verbraucherregeln richtest du danach über **Open HEMS → Konfiguration** ein.

Für eine manuelle Installation kopiere `custom_components/open_hems` aus dem Release in das Home-Assistant-Konfigurationsverzeichnis unter `custom_components/open_hems`. Starte Home Assistant neu und füge die Integration wie oben hinzu.

Bestehende Konfigurationseinträge werden automatisch migriert. Für Änderungen an Eingängen und Schwellenwerten wähle im Menü der Integration **Neu konfigurieren**.

**Update von 0.2.** Falls der frühere externe Schaltpfad eingerichtet ist, prüfe vor dem Update das damalige Freigabebit und die zugehörigen Home-Assistant-Automationen. Die Konfigurationsmigration entfernt den Schaltaktor aus Open HEMS.

## Systemübersicht

Nach der Installation erscheint für Administratoren **Open HEMS** in der Home-Assistant-Seitenleiste. Oben siehst du, ob eine Störung erkannt wurde. Ist eine Strommessung am Hausanschluss eingerichtet, zeigt die Übersicht L1, L2 und L3 mit Stromstärke und Reserve je Aussenleiter. Unter **Verbraucher** findest du die Ladestation und steuerbare Lasten. Die PV-Prognose zeigt die geschätzten Gesamterträge für heute und morgen. Die Seite aktualisiert sich alle fünf Sekunden.

| Anzeige | Bedeutung |
| --- | --- |
| Wert / Ist-Zustand | Letzter von Home Assistant gemeldeter Messwert oder Zustand mit Meldezeit. |
| Letzter Befehl | Letztes Ein, Aus oder der letzte Ladestrom-Sollwert, den Open HEMS gesendet hat. Die Anzeige beginnt nach einem Neustart oder Neuladen der Integration neu. |
| Status | Zeigt lesbare, fehlende, veraltete oder ungültige Werte. Bei einem Aktor erscheint zusätzlich, ob der Befehl fehlgeschlagen ist, auf Rückmeldung wartet oder bestätigt wurde. |
| Zustand hat sich seither geändert | Home Assistant hatte den Befehl bestätigt. Seitdem änderte sich der Zustand, etwa durch eine manuelle Bedienung. |

Die Rückmeldung beruht auf dem Zustand der zugeordneten Home-Assistant-Entität. Die Übersicht selbst ist für die Diagnose gedacht. Einstellungen erreichst du weiterhin über **Einstellungen → Geräte & Dienste → Open HEMS**.

## Konfiguration

Öffne **Open HEMS → Konfiguration** in der Seitenleiste. Die [Konfigurationsanleitung](KONFIGURATION.md) beschreibt alle Reiter, die Regelvorschau, Gerätegruppen und die Bestätigung der Aussenleiter für asymmetrische Laststeuerung.

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du einzelne Bereiche auswählen oder eine [vollständige ZIP-Sicherung für den Umzug derselben Anlage](KONFIGURATION.md#umzug-auf-eine-neue-home-assistant-installation) erstellen. Bisherige JSON-Sicherungen bleiben lesbar.

## Entitäten zuordnen

| Eingang | Signal |
| --- | --- |
| PV-Leistung | Momentane PV-Erzeugung in W oder kW. |
| Netzleistung | Saldierte Leistung am Netzanschlusspunkt in W oder kW. Vorzeichen so einstellen, dass Netzbezug in Open HEMS positiv erscheint. |
| Batterieleistung | Bei Anlagen mit Speicher die momentane Batterieleistung in W oder kW zuordnen. Vorzeichen so einstellen, dass Entladung positiv erscheint. |
| Batterie-Ladezustand | Optional in Prozent. Wird bei der Batteriesteuerung verwendet. |

Ohne zugeordnete Batterie-Entitäten geht Open HEMS von einer Anlage ohne Speicher aus. Für Quellen ohne Einheit nimmt die Integration je nach Feld W, Prozent oder kWh an. Die Live-Quellen müssen spätestens alle 120 Sekunden erneut an Home Assistant melden, auch wenn der Wert gleich bleibt. Prognosewerte gelten bis zu zwei Stunden. Fehlen aktuelle oder plausible Werte, zeigt Home Assistant bei den abhängigen Messentitäten `unavailable` an.

- **Measured PV surplus** ist die gemessene Einspeisung abzüglich Batterieentladung, begrenzt auf den Bereich zwischen null und der gemessenen PV-Erzeugung.
- **Available flexible power** kann zusätzlich eine Prognoseschätzung nahe am eingestellten Einspeiselimit enthalten. Wenn kein Limit verwendet wird, setze es in Open HEMS auf `0`. Das Feld dient der Auswertung der Messwerte.
- Bei bestehenden Waschmaschinenempfehlungen wird **Washing machine recommended** aktiv, sobald der gemessene PV-Überschuss die eingestellte Leistung während der ganzen Mindestdauer deckt. Zu wenig Überschuss, fehlende Messdaten oder eine Abfragelücke von mehr als 15 Sekunden setzen das Fenster zurück.

## Hausanschluss, Ladestation und Tarifsteuerung

Unter **Open HEMS → Konfigurieren** kannst du die Hauptsicherung und die Phasenströme hinterlegen. Open HEMS kann Verbraucher bei Überlast abwerfen und den Ladestrom einer Wallbox begrenzen. Unter **Regeln** legst du Schaltungen für Hoch- und Niedertarif oder ein günstiges Tariffenster fest. Die [Einrichtungsanleitung für Lastmanagement](LASTMANAGEMENT.md) beschreibt die benötigten Entitäten und Tarifdaten.

## Energiekosten und Ersparnis

Unter **Open HEMS → Konfiguration → Energiekosten** wählst du die Netzleistung oder Zähler für Bezug und Einspeisung. Die Übersicht zeigt neben den Kosten die gesamte Ersparnis und den darin enthaltenen Anteil durch Open HEMS. Die [Anleitung zur Kostenauswertung](ENERGIEKOSTEN.md) beschreibt Tarife, Vergleichszeiten und Messlücken. Tippe auf **Davon durch Open HEMS**, öffne einen Monat und wähle **Ursachenanalyse**. Dort kannst du einen negativen Betrag zeitlich einordnen. Öffne die [Regelsimulation](ENERGIEKOSTEN.md#regelsimulation), wähle den Zeitraum und eine Regel und tippe auf **Ohne Regel simulieren**. Die Regel bleibt in deiner Anlage aktiv.

## Wirkungsgrad und Heizverhalten

Unter **Open HEMS → Konfiguration → Wirkungsgrad** kannst du Formeln mit Entitäten, Zahlen, Rechenzeichen und Klammern erstellen. Wähle Live-Werte, eine feste Dauer, eine SOC-Differenz oder einen festen SOC-Bereich. Bei **Batteriezyklus** gibst du die Zielzahl an Prozentpunkten je Richtung ein. Lade- und Entladezähler addieren die Teilstrecken mit ihren kWh auch über mehrere Richtungswechsel. Im Editor siehst du den Messstatus und das Ergebnis. Gespeicherte Formeln stehen als Home-Assistant-Sensoren zur Verfügung. Die [Anleitung für freie Formeln](WIRKUNGSGRAD.md) beschreibt Beispiele und den Wechsel von den bisherigen Wirkungsgradprofilen.

## Bestehende Waschmaschinen-Benachrichtigungen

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

## Fehlersuche

- **Einspeisung wird als Bezug angezeigt.** Prüfe das Vorzeichen der Netzleistung bei einem bekannten Bezug und bei einer bekannten Einspeisung. Korrigiere es mit **Neu konfigurieren**.
- **Fehlender PV-Überschuss trotz Sonne.** Vergleiche PV-Erzeugung, Einspeisung und Batterieentladung zur gleichen Zeit. Eine PV-Prognose ersetzt die gemessene Einspeisung für die Empfehlung nicht.
- **Keine Handy-Mitteilung.** Prüfe, ob das Ereignis in **Entwicklerwerkzeuge → Ereignisse** eintrifft und die Companion-App-Aktion auf dem gewünschten Gerät funktioniert.

Bei einem [Issue auf GitHub](https://github.com/SirTimsler/open-hems/issues/new/choose) helfen die Versionen, betroffenen Entitäten, Einheiten und anonymisierte Beispielwerte.
