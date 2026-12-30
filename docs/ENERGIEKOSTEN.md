# Energiekosten und Ersparnis

Mit [JSON / VSE](STROMTARIFE.md) verwendet die Kostenrechnung die zum Messzeitpunkt gültige Tarifrevision. Unter **Energiekosten** lässt sich zusätzlich ein importierter Rückliefertarif mit optionalem manuellem Ersatzwert auswählen. Bestehende feste Bezugspreise gelten weiterhin in den anderen Quellenmodi.

## Einrichtung

1. Öffne **Open HEMS → Konfiguration → Energiekosten** und aktiviere die Erfassung.
2. Die Standardauswahl **Konfigurierte Netzleistung übernehmen** verwendet die Netzleistung aus **Messungen**. Open HEMS übernimmt dort auch die Einstellung **Positive Netzleistung bedeutet Bezug**. In der Kostenkonfiguration siehst du den verwendeten Sensor und welche Richtung das positive Vorzeichen hat. Mit **Separate Energiezähler verwenden** kannst du je einen fortlaufenden Zähler für Bezug und Einspeisung auswählen. Bereits zugeordnete Energiezähler bleiben nach dem Update ausgewählt. Unterstützt werden Wh, kWh und MWh.
3. Gib den Rückliefertarif in CHF/kWh ein oder aktiviere den importierten Rückliefertarif. Verwende bei einer Anlage ohne Vergütung den Wert 0.
4. Verwende den Bezugstarif aus **Stromtarife**. Bei manuellen Tarifen und bisherigen API- oder Sensorquellen kannst du auch einen festen Bezugstarif für diese Auswertung eingeben. Die zeitabhängigen Preise müssen im verwendeten Intervall vorliegen. Gib die verbrauchsabhängigen Preisanteile ein, die du berücksichtigen möchtest.
5. Ordne optional einen Energiezähler für den gesamten Hausverbrauch zu. Ohne diesen Zähler schätzt Open HEMS die verbrauchte Energie aus der unter [Messungen → Energiefluss](KONFIGURATION.md#hausverbrauch-im-netzbetrieb) gewählten Hausleistung. Die Kachel kennzeichnet diese Schätzung.

Für eine Last kannst du zusätzlich ihren eigenen fortlaufenden Energiezähler und ihre übliche Startzeit eingeben. Open HEMS erfasst vollständige Vorgänge, die eine Lastregel startet und deren Freigabeschalter den Start bestätigt. Der Vergleich verwendet die übliche Startzeit am selben lokalen Kalendertag und die gemessene Dauer und Energieverteilung des Vorgangs.

## Meldezeiten und Preislücken

Open HEMS verwendet bei Energiezählern die Meldezeit in Home Assistant. Ein erneut gemeldeter identischer Zählerstand bestätigt einen Verbrauch von null. Das erneute Abfragen eines alten Zustands liefert keinen neuen Messwert. Zeitversetzte Zähler werden bis zum letzten gemeinsam belegten Zeitpunkt ausgewertet. Bei mehr als 120 Sekunden zwischen Meldungen oder bei einem Rücksprung beginnt die Erfassung mit einem neuen Ausgangswert. Über einen Tarifwechsel verteilt Open HEMS die Differenz zeitanteilig und kennzeichnet die Schätzung.

Für Bezug und Einspeisung zählt jeweils der Preis der geflossenen Energie. Bei reinem Bezug reicht der Bezugspreis für die effektiven Kosten. Fehlt er, bleibt der Betrag ohne andere bewertbare Energie unverfügbar. Ein expliziter Tarif von 0 CHF/kWh ist gültig. Bei teilweise bewertbarer Energie zeigt die Kachel den Teilbetrag und den fehlenden Tarif. Ein Vergleich mit reinem Netzbezug erfordert zusätzlich einen gültigen Bezugspreis.

## Ersparnis im Inselbetrieb

Im [bestätigten Inselbetrieb](INSELBETRIEB.md) berechnet Open HEMS den vermiedenen Netzbezug weiter. Für jedes Zeitintervall gilt die versorgte Hausenergie in kWh multipliziert mit dem zu diesem Zeitpunkt gültigen Bezugspreis. Verbraucht das Haus beispielsweise 2 kWh bei 0,30 CHF/kWh, steigen **PV & Batterie** und die Gesamtersparnis bei vollständiger Vergleichsbasis um 0,60 CHF. Für das Intervall fallen 0 CHF Netzkosten an.

Open HEMS integriert die konfigurierte Insel-Hausleistung zwischen zwei Messmeldungen. Fehlt die Leistung, verwendet es den zugeordneten Hausenergiezähler, sofern dieser noch gültige Messwerte liefert. Für die Ersparnis zählen auch Verbrauchsspitzen. Die Grundlast und die PV-Prognose dienen der separaten Laufzeitschätzung.

Die Tarifregeln bleiben pausiert. Der Bezugspreis dient ausschliesslich der Bewertung. Netzseitige Zähler, Einspeisevergütungen und Vergleiche verschobener Laststarts bleiben für Inselzeiten ausser Betracht. Bei Wechsel der Versorgung oder Messquelle beginnt ein neues Messintervall. Fehlen Messwerte oder der Bezugspreis, bleibt die Zeit offen. Der bisher erfasste Betrag bleibt erhalten.

## Kachel und Berechnung

Wähle in der Systemübersicht **Heute**, **Monat** oder **Jahr**. Unter **Ersparnis ab** steht der Beginn des ersten auswertbaren Vergleichs im gewählten Zeitraum. Dazu zählt auch eine berechnete Ersparnis von 0 CHF. Liegt der erste erfasste Vergleich vor diesem Zeitraum, siehst du zusätzlich dessen Datum.

Der **Messbeginn** kann früher liegen. Wenn beispielsweise die ersten Messwerte am 14. Dezember vorliegen, der Hausverbrauch und ein gültiger Bezugspreis aber erst ab dem 15. Dezember gemeinsam verfügbar sind, beginnt der Hausvergleich am 15. Dezember. Auch ein ausgewerteter Lastvergleich zählt für den Beginn der Ersparnis. Open HEMS speichert für neue Intervalle die Uhrzeit in der lokalen Zeit der Anlage. Für ältere Tageswerte zeigt es nur das Datum.

Die Abdeckung zeigt, für welchen Anteil des Kalenderzeitraums Energie und gültige Preise vorliegen. Bei Verwendung der Netzleistung kennzeichnet die Kachel die umgerechneten kWh als Schätzung. Ist die Abdeckung unvollständig, stellen die angezeigten Beträge die erfassten Teilwerte dar. Zähler-Resets, längere Messlücken und Tarifintervalle ohne Preis bleiben offen. Die Rechnung erfasst die verbrauchsabhängigen Kosten. Grundgebühren, Leistungspreise und andere feste Rechnungspositionen können separat anfallen.

| Anzeige | Berechnung |
| --- | --- |
| Effektive Stromkosten | Summe aus Netzbezug × Bezugspreis abzüglich Einspeisung × Rückliefertarif je Preisintervall. Open HEMS teilt Zählerdifferenzen an Tarifgrenzen zeitanteilig auf. Bei Netzleistung schätzt es den Verlauf zwischen zwei Messwerten und erfasst Bezug und Einspeisung bei einem Vorzeichenwechsel separat. |
| PV & Batterie | Vergleich mit reinem Netzbezug für den erfassten Hausverbrauch. Bei auswertbaren Lastverschiebungen wird für beide Seiten die übliche Startzeit angesetzt. PV und Batterie werden gemeinsam ausgewiesen. |
| Open HEMS | Geschätzter Kostenunterschied der ausgewerteten Laststarts. Die Berechnung verschiebt das Lastprofil in Minutenwerten und bewertet den veränderten Netzbezug beziehungsweise die Einspeisung. Die aufgezeichneten PV- und Batterieflüsse dienen dabei als Vergleichsbasis. |
| Ersparnis gesamt | Summe der beiden Beiträge auf einer gemeinsamen Datenbasis. Sie setzt eine vollständige Hausverbrauchsbasis für die bepreisten Messintervalle voraus. |

Klappe **Verglichene Laststarts** auf, um Startzeit, Vergleichszeit, Energie und Differenz in CHF zu sehen. Ein negativer Betrag bedeutet Mehrkosten. So kann ein Start mit günstigem Netzpreis trotzdem mehr kosten, wenn beim üblichen Start genügend PV-Überschuss vorhanden gewesen wäre. Für einen Vergleich müssen für beide Zeitfenster Messdaten und Preise vorliegen.

Die Kachel rechnet mit dem historischen Tarif zum Messzeitpunkt. Wenn du später Preise änderst, gelten die neuen Preise für die folgende Erfassung. Die Beträge werden innerhalb des gewählten Zeitraums nach dem Zeitpunkt der jeweiligen Netzenergie verbucht. Die Liste ordnet Vergleiche nach dem tatsächlichen Start. Ein Vorgang über Mitternacht kann deshalb Beträge an zwei Tagen verändern.

## Monatliche Ersparnis nachvollziehen

Tippe unter **Systemübersicht → Energiekosten & Ersparnis** auf **PV & Batterie**, **Open HEMS** oder **Ersparnis gesamt**. Das Popup zeigt den ersten erfassten Messtag und den Stand beim Öffnen. Die Grafik beginnt mit dem gewählten Beitrag. Über der Grafik kannst du das Jahr und den Beitrag wechseln. Die Monatsliste zeigt alle drei Beträge in CHF, unabhängig von der Auswahl **Heute**, **Monat** oder **Jahr** auf der Übersicht.

Beginnt die Berechnung mitten im Monat, steht unter dem Monatsnamen zum Beispiel **ab 15.12.**. Ein Tipp auf einen Balken oder eine Monatszeile öffnet den Rechenweg mit dem vollständigen Startdatum. Fehlt bei älteren Monatssummen der genaue Starttag, weist Open HEMS darauf hin. Für den Vergleich bewertet Open HEMS den Hausverbrauch mit den jeweils gültigen Bezugspreisen und zieht die effektiven Netzkosten für dieselben Zeiträume ab. Die Netzkosten entsprechen den Bezugskosten abzüglich der Einspeisevergütung. Open HEMS zeigt diese Aufteilung, wenn sie sich für denselben Zeitraum belegen lässt.

Angenommen, der Hausverbrauch hätte bei reinem Netzbezug 57.48 CHF gekostet. Bei 31.20 CHF Bezugskosten und 6.20 CHF Einspeisevergütung betragen die Netzkosten 25.00 CHF. Eine Korrektur um −0.31 CHF berücksichtigt die übliche Startzeit der verschobenen Lasten.

| Rechnung für den Beispielmonat | Betrag |
| --- | ---: |
| PV & Batterie | 57.48 − 25.00 − 0.31 = **32.17 CHF** |
| Open HEMS · Vorteil der tatsächlichen gegenüber der üblichen Startzeit | **2.10 CHF** |
| Ersparnis gesamt | 32.17 + 2.10 = **34.27 CHF** |

Ohne auswertbare Lastverschiebung bleibt **Open HEMS** offen. Bei vollständiger Basis für den Hausvergleich entspricht die Gesamtersparnis dann dem Beitrag von PV und Batterie. Fehlt der Hausvergleich für einen Teil der bepreisten Zeit, zeigt der Rechenweg die Ersparnis für die vergleichbaren Zeiträume separat. Die Gesamtersparnis bleibt offen.

- Die Zeitabdeckung bezieht sich auf den Kalendermonat, im laufenden Monat bis zum Öffnen der Auswertung. Ein später Messbeginn und Lücken verringern die Abdeckung. Open HEMS rechnet fehlende Zeit nicht hoch.
- Ein Strich bedeutet, dass der Vergleich fehlt. Ein Punkt auf der Nulllinie steht für einen ermittelten Nullbetrag. Negative Werte liegen unter der Nulllinie. Die Anzeige rundet auf Rappen.
- Nach rund 400 Tagen behält Open HEMS die Monatssummen und den ersten Messtag beim Archivieren der Tageswerte. Beide bleiben in Sicherungen mit Kostenhistorie erhalten. Liegen aus einer früheren Version nur undatierte Summen vor, zeigt das Popup **Messbeginn unbekannt** und das erste verfügbare Datum der Monatsdaten. Die undatierten Beträge bleiben in den kumulierten Sensoren enthalten.

## Externe Auswertungen

Für eine Amortisationsrechnung kannst du die kumulierten CHF-Sensoren in Home Assistant verwenden. Neben Stromkosten, PV und Batterie, Lastverschiebung und Gesamtersparnis stehen drei weitere Sensoren zur Verfügung.

| Sensor | Bedeutung |
| --- | --- |
| Ersparnis in vergleichbaren Zeiträumen kumuliert | Summe der Ersparnisse in den auswertbaren Zeiträumen mit Hausverbrauch und gültigen Preisen. Bei vollständiger Vergleichsbasis entspricht sie der Gesamtersparnis. Fehlende Zeiträume werden nicht hochgerechnet. |
| Anteil bewerteter Netzenergie | Anteil der gemessenen kWh mit gültigem Preis in der jeweiligen Richtung, bezogen auf die Summe von Bezug und Einspeisung. |
| Abdeckung des Kostenvergleichs | Anteil der bepreisten Zeit mit verwertbarer Hausverbrauchsmessung oder Schätzung und gültigem Bezugspreis. |

Der bisherige Sensor **Gesamtersparnis kumuliert** bleibt bei einer unvollständigen Vergleichsbasis unverfügbar. Für ältere Sicherungen mit Preislücken fehlen teilweise die bepreisten kWh und die zeitliche Zuordnung von Lastverschiebungen. Open HEMS erhält die alten Beträge und weist nur belegbare Anteile aus.

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du die [Kostenhistorie mitsichern](KONFIGURATION.md#einstellungen-sichern-und-wiederherstellen).
