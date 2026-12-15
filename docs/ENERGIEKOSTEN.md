# Energiekosten und Ersparnis

Mit [JSON / VSE](STROMTARIFE.md) verwendet die Kostenrechnung die zum Messzeitpunkt gültige Tarifrevision. Unter **Energiekosten** lässt sich zusätzlich ein importierter Rückliefertarif mit optionalem manuellem Ersatzwert auswählen. Bestehende feste Bezugspreise gelten weiterhin in den anderen Quellenmodi.

## Einrichtung

1. Öffne **Open HEMS → Konfiguration → Energiekosten** und aktiviere die Erfassung.
2. Die Standardauswahl **Konfigurierte Netzleistung übernehmen** verwendet die Netzleistung aus **Messungen**. Open HEMS übernimmt dort auch die Einstellung **Positive Netzleistung bedeutet Bezug**. In der Kostenkonfiguration siehst du den verwendeten Sensor und welche Richtung das positive Vorzeichen hat. Mit **Separate Energiezähler verwenden** kannst du je einen fortlaufenden Zähler für Bezug und Einspeisung auswählen. Bereits zugeordnete Energiezähler bleiben nach dem Update ausgewählt. Unterstützt werden Wh, kWh und MWh.
3. Gib den Rückliefertarif in CHF/kWh ein oder aktiviere den importierten Rückliefertarif. Verwende bei einer Anlage ohne Vergütung den Wert 0.
4. Verwende den Bezugstarif aus **Stromtarife**. Bei manuellen Tarifen und bisherigen API- oder Sensorquellen kannst du auch einen festen Bezugstarif für diese Auswertung eingeben. Die zeitabhängigen Preise müssen im verwendeten Intervall vorliegen. Gib die verbrauchsabhängigen Preisanteile ein, die du berücksichtigen möchtest.
5. Ordne optional einen Energiezähler für den gesamten Hausverbrauch zu. Ohne diesen Zähler schätzt Open HEMS die verbrauchte Energie aus der berechneten Hausleistung. Die Kachel kennzeichnet diese Schätzung.

Für eine Last kannst du zusätzlich ihren eigenen fortlaufenden Energiezähler und ihre übliche Startzeit eingeben. Open HEMS erfasst vollständige Vorgänge, die eine Lastregel startet und deren Freigabeschalter den Start bestätigt. Der Vergleich verwendet die übliche Startzeit am selben lokalen Kalendertag und die gemessene Dauer und Energieverteilung des Vorgangs.

## Kachel und Berechnung

Wähle in der Systemübersicht **Heute**, **Monat** oder **Jahr**. Die Abdeckung zeigt, für welchen Anteil des Zeitraums Energie und gültige Preise vorliegen. Bei Verwendung der Netzleistung kennzeichnet die Kachel die umgerechneten kWh als Schätzung. Die Auswertung beginnt mit der Einrichtung. Ist die Abdeckung unvollständig, stellen die angezeigten Beträge die erfassten Teilwerte dar. Zähler-Resets, längere Messlücken und Tarifintervalle ohne Preis bleiben offen. Die Rechnung erfasst die verbrauchsabhängigen Kosten. Grundgebühren, Leistungspreise und andere feste Rechnungspositionen können separat anfallen.

| Anzeige | Berechnung |
| --- | --- |
| Effektive Stromkosten | Summe aus Netzbezug × Bezugspreis abzüglich Einspeisung × Rückliefertarif je Preisintervall. Open HEMS teilt Zählerdifferenzen an Tarifgrenzen zeitanteilig auf. Bei Netzleistung schätzt es den Verlauf zwischen zwei Messwerten und erfasst Bezug und Einspeisung bei einem Vorzeichenwechsel separat. |
| PV & Batterie | Vergleich mit reinem Netzbezug für den erfassten Hausverbrauch. Bei auswertbaren Lastverschiebungen wird für beide Seiten die übliche Startzeit angesetzt. PV und Batterie werden gemeinsam ausgewiesen. |
| Open HEMS | Geschätzter Kostenunterschied der ausgewerteten Laststarts. Die Berechnung verschiebt das Lastprofil in Minutenwerten und bewertet den veränderten Netzbezug beziehungsweise die Einspeisung. Die aufgezeichneten PV- und Batterieflüsse dienen dabei als Vergleichsbasis. |
| Ersparnis gesamt | Summe der beiden Beiträge auf einer gemeinsamen Datenbasis. Sie setzt eine vollständige Hausverbrauchsbasis für die bepreisten Messintervalle voraus. |

Klappe **Verglichene Laststarts** auf, um Startzeit, Vergleichszeit, Energie und Differenz in CHF zu sehen. Ein negativer Betrag bedeutet Mehrkosten. So kann ein Start mit günstigem Netzpreis trotzdem mehr kosten, wenn beim üblichen Start genügend PV-Überschuss vorhanden gewesen wäre. Für einen Vergleich müssen für beide Zeitfenster Messdaten und Preise vorliegen.

Die Kachel rechnet mit dem historischen Tarif zum Messzeitpunkt. Wenn du später Preise änderst, gelten die neuen Preise für die folgende Erfassung. Die Beträge werden innerhalb des gewählten Zeitraums nach dem Zeitpunkt der jeweiligen Netzenergie verbucht. Die Liste ordnet Vergleiche nach dem tatsächlichen Start. Ein Vorgang über Mitternacht kann deshalb Beträge an zwei Tagen verändern.

## Externe Auswertungen

Bei aktivierter Kostenerfassung gibt es in Home Assistant vier kumulierte CHF-Sensoren für Stromkosten, Ersparnis aus PV und Batterie, Ersparnis aus Lastverschiebung sowie Gesamtersparnis. Für eine Amortisationsrechnung ausserhalb von Open HEMS kannst du den aktuellen Zustand des gewünschten Sensors übernehmen. Er enthält die erfassten oder wiederhergestellten Beträge und summiert auch ältere Tage, deren Tagesdetails bereits bereinigt wurden. Wenn für die Gesamtersparnis die Vergleichsbasis fehlt, bleibt dieser Sensor nicht verfügbar.

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du die [Kostenhistorie mitsichern](KONFIGURATION.md#einstellungen-sichern-und-wiederherstellen).
