# Energiekosten und Ersparnis

Mit [JSON / VSE](STROMTARIFE.md) verwendet die Kostenrechnung die zum Messzeitpunkt gültige Tarifrevision. Unter **Energiekosten** lässt sich zusätzlich ein importierter Rückliefertarif mit optionalem manuellem Ersatzwert auswählen. Bestehende feste Bezugspreise gelten weiterhin in den anderen Quellenmodi.

## Einrichtung

1. Öffne **Open HEMS → Konfiguration → Energiekosten** und aktiviere die Erfassung.
2. Die Standardauswahl **Konfigurierte Netzleistung übernehmen** verwendet die Netzleistung aus **Messungen**. Open HEMS übernimmt dort auch die Einstellung **Positive Netzleistung bedeutet Bezug**. In der Kostenkonfiguration siehst du den verwendeten Sensor und welche Richtung das positive Vorzeichen hat. Mit **Separate Energiezähler verwenden** kannst du je einen fortlaufenden Zähler für Bezug und Einspeisung auswählen. Bereits zugeordnete Energiezähler bleiben nach dem Update ausgewählt. Unterstützt werden Wh, kWh und MWh.
3. Gib den Rückliefertarif in CHF/kWh ein oder aktiviere den importierten Rückliefertarif. Verwende bei einer Anlage ohne Vergütung den Wert 0.
4. Verwende den Bezugstarif aus **Stromtarife**. Bei manuellen Tarifen und bisherigen API- oder Sensorquellen kannst du auch einen festen Bezugstarif für diese Auswertung eingeben. Die zeitabhängigen Preise müssen im verwendeten Intervall vorliegen. Gib die verbrauchsabhängigen Preisanteile ein, die du berücksichtigen möchtest.
5. Ordne optional einen Energiezähler für den gesamten Hausverbrauch zu. Ohne diesen Zähler schätzt Open HEMS die verbrauchte Energie aus der berechneten Hausleistung. Die Kachel kennzeichnet diese Schätzung.

Für eine Last kannst du zusätzlich ihren eigenen fortlaufenden Energiezähler und ihre übliche Startzeit eingeben. Open HEMS erfasst vollständige Vorgänge, die eine Lastregel startet und deren Freigabeschalter den Start bestätigt. Der Vergleich verwendet die übliche Startzeit am selben lokalen Kalendertag und die gemessene Dauer und Energieverteilung des Vorgangs.

## Meldezeiten und Preislücken

Open HEMS verwendet bei Energiezählern die Meldezeit in Home Assistant. Ein erneut gemeldeter identischer Zählerstand bestätigt einen Verbrauch von null. Das erneute Abfragen eines alten Zustands liefert keinen neuen Messwert. Zeitversetzte Zähler werden bis zum letzten gemeinsam belegten Zeitpunkt ausgewertet. Bei mehr als 120 Sekunden zwischen Meldungen oder bei einem Rücksprung beginnt die Erfassung mit einem neuen Ausgangswert. Über einen Tarifwechsel verteilt Open HEMS die Differenz zeitanteilig und kennzeichnet die Schätzung.

Für Bezug und Einspeisung zählt jeweils der Preis der geflossenen Energie. Bei reinem Bezug reicht der Bezugspreis für die effektiven Kosten. Fehlt er, bleibt der Betrag ohne andere bewertbare Energie unverfügbar. Ein expliziter Tarif von 0 CHF/kWh ist gültig. Bei teilweise bewertbarer Energie zeigt die Kachel den Teilbetrag und den fehlenden Tarif. Ein Vergleich mit reinem Netzbezug erfordert zusätzlich einen gültigen Bezugspreis.

## Ersparnis im Inselbetrieb

Im [bestätigten Inselbetrieb](INSELBETRIEB.md) berechnet Open HEMS den vermiedenen Netzbezug weiter. Für jedes Zeitintervall gilt die versorgte Hausenergie in kWh multipliziert mit dem zu diesem Zeitpunkt gültigen Bezugspreis. Verbraucht das Haus beispielsweise 2 kWh bei 0,30 CHF/kWh, steigen **PV & Batterie** und die Gesamtersparnis bei vollständiger Vergleichsbasis um 0,60 CHF. Für das Intervall fallen 0 CHF Netzkosten an.

Open HEMS integriert die konfigurierte Insel-Hausleistung zwischen zwei Messmeldungen. Fehlt die Leistung, verwendet es den zugeordneten Hausenergiezähler, sofern dieser noch gültige Messwerte liefert. Für die Ersparnis zählen auch Verbrauchsspitzen. Die Grundlast und die PV-Prognose dienen der separaten Laufzeitschätzung.

Die Tarifregeln bleiben pausiert. Der Bezugspreis dient ausschliesslich der Bewertung. Netzseitige Zähler, Einspeisevergütungen und Vergleiche verschobener Laststarts bleiben für Inselzeiten ausser Betracht. Bei Wechsel der Versorgung oder Messquelle beginnt ein neues Messintervall. Fehlen Messwerte oder der Bezugspreis, bleibt die Zeit offen. Der bisher erfasste Betrag bleibt erhalten.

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

Für eine Amortisationsrechnung kannst du die kumulierten CHF-Sensoren in Home Assistant verwenden. Neben Stromkosten, PV und Batterie, Lastverschiebung und Gesamtersparnis stehen drei weitere Sensoren zur Verfügung.

| Sensor | Bedeutung |
| --- | --- |
| Ersparnis in vergleichbaren Zeiträumen kumuliert | Summe der Ersparnisse in den auswertbaren Zeiträumen mit Hausverbrauch und gültigen Preisen. Bei vollständiger Vergleichsbasis entspricht sie der Gesamtersparnis. Fehlende Zeiträume werden nicht hochgerechnet. |
| Anteil bewerteter Netzenergie | Anteil der gemessenen kWh mit gültigem Preis in der jeweiligen Richtung, bezogen auf die Summe von Bezug und Einspeisung. |
| Abdeckung des Kostenvergleichs | Anteil der bepreisten Zeit mit verwertbarer Hausverbrauchsmessung oder Schätzung und gültigem Bezugspreis. |

Der bisherige Sensor **Gesamtersparnis kumuliert** bleibt bei einer unvollständigen Vergleichsbasis unverfügbar. Für ältere Sicherungen mit Preislücken fehlen teilweise die bepreisten kWh und die zeitliche Zuordnung von Lastverschiebungen. Open HEMS erhält die alten Beträge und weist nur belegbare Anteile aus.

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du die [Kostenhistorie mitsichern](KONFIGURATION.md#einstellungen-sichern-und-wiederherstellen).
