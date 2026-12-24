# Wirkungsgrad und freie Formeln

Öffne **Open HEMS → Konfiguration → Wirkungsgrad**. Wähle **Formel hinzufügen** für eine eigene Rechnung oder **Batteriezyklus hinzufügen** für die vorbereitete Messung mit der konfigurierten Batterieleistung. Beide Varianten lesen nur Messwerte. Sie senden keine Befehle an den Wechselrichter.

## Batteriezyklus messen

1. Wähle **Batteriezyklus hinzufügen**. Die Schaltfläche erscheint, sobald eine Batterieleistung eingerichtet ist. Die Vorlage übernimmt deren Vorzeichen und die hinterlegte SOC-Entität. Du kannst die Entitäten in der Formel ändern.
2. Gib die **SOC-Differenz** in Prozentpunkten ein. Die Vorlage verwendet 10 Prozentpunkte. Du kannst zwischen 0,1 und 100 wählen. Den oberen Ladestand ermittelt Open HEMS während der Ladung.
3. Prüfe die beiden Bausteine für die Leistung. In der Formel steht die Entladeenergie vor dem Divisionszeichen und die Ladeenergie danach. Bei positivem Entladevorzeichen ergibt sich `positive Leistung in kWh ÷ Betrag der negativen Leistung in kWh × 100`. Bei umgekehrtem Vorzeichen vertauscht die Vorlage die Auswertungen.
4. Speichere die Formel. Das Ergebnis erscheint nach dem ersten vollständigen Zyklus. Bei 1,2 kWh Entladeenergie und 1,3 kWh Ladeenergie zeigt sie **92,31 %**. Die nächste vollständige Messung ersetzt dieses Ergebnis.

**Beispiel mit 10 Prozentpunkten**

Die Batterie lädt von 40 auf 73 %. Open HEMS vergleicht die Ladung von 63 auf 73 % mit der Entladung zurück auf 63 %. Lädt die Batterie vor dem Entladen weiter bis 81 %, verschiebt sich der Vergleich auf 71 → 81 → 71 %. Der Editor zeigt den tatsächlich gemessenen Bereich.

Für feste Grenzen wählst du **Fester SOC-Bereich** und gibst **Start-SOC** und **Ziel-SOC** ein. Mit 40 % und 80 % misst du eine Ladung. Für eine einzelne Entladung vertauschst du die Grenzen. Mit **Vollständiger Zyklus bis zurück zum Start-SOC** erfasst du beide Richtungen.

Verwende eine Leistung, die ausschliesslich den Energiefluss der Batterie misst. Eine gemeinsame AC-Leistung von PV und Batterie trennt die beiden Beiträge nicht. Ein DC-Batteriesensor erfasst nur die Verluste zwischen seinen Messpunkten. Alternativ kannst du zwei separate, aufwärtszählende Energiezähler mit **Zählerzuwachs (kWh)** verwenden.

## Eigene Formel erstellen

Gib der Formel einen Namen und wähle bei Bedarf eine Gerätegruppe. Die **Messart** gilt für alle Entitäten einer Formel. So vergleichen Zähler und Nenner denselben Abschnitt.

| Messart | Verhalten |
| --- | --- |
| Live-Werte | Die Formel rechnet direkt mit den aktuellen Entitätswerten. Bestehende Formeln bleiben in diesem Modus. |
| Feste Dauer | Sobald alle Werte gültig sind, beginnt ein Intervall von 1 bis 525600 ganzen Minuten. Die Intervalle folgen ohne geplante Pause aufeinander. |
| SOC-Differenz | Der höchste erreichte SOC bestimmt die obere Grenze. Der Zyklus ist vollständig, sobald die eingestellte Differenz beim Laden und anschliessend beim Entladen durchlaufen wurde. |
| Fester SOC-Bereich | Die Messung beginnt beim Durchlaufen des Startwerts in Richtung des Ziels. Optional muss der Ladezustand anschliessend zum Startwert zurückkehren. |

Füge mit **+ Entität** die Messwerte hinzu. Bei einer Zeit- oder SOC-Messung wählst du pro Baustein die **Auswertung**. Du kannst dieselbe Entität mehrmals verwenden.

| Auswertung | Ergebnis |
| --- | --- |
| Differenz | Änderung in der ursprünglichen Einheit. Sie darf negativ sein. |
| Zählerzuwachs | Zunahme eines Energiezählers in Wh, kWh oder MWh, umgerechnet in kWh. Ein Rücksprung verwirft die laufende Messung. |
| Energie aus Leistung | Zeitlich aufsummierte Leistung in W, kW oder MW mit ihrem Vorzeichen. Das Ergebnis ist in kWh. |
| Positive oder negative Leistung | Nur die gewählte Richtung zählt. Beide Energiemengen werden als positive kWh ausgegeben. |
| Zeitlicher Mittelwert | Mittelwert in der ursprünglichen Einheit, gewichtet nach der Dauer zwischen zwei Abfragen. |
| Startwert oder Endwert | Wert der Entität an der jeweiligen Grenze in ihrer ursprünglichen Einheit. |

Ergänze die Rechenzeichen `+`, `−`, `×`, `÷`, Klammern und bei Bedarf über **+ Zahl** Konstanten. Verschiebe die Bausteine mit dem Griff oder den Pfeilen. Die Formel folgt der Reihenfolge von oben nach unten und berücksichtigt Klammern sowie Punkt vor Strich.

Trage die **Ergebniseinheit** ein und wähle 0 bis 12 Nachkommastellen. Die Einheit beschriftet das Ergebnis. Beim Rechnen mit Live-Werten musst du unterschiedliche Einheiten wie W und kW selbst umrechnen. Die Anzeige rundet standardmässig auf zwei Nachkommastellen. Home Assistant stellt das ungerundete Ergebnis als Sensor am Gerät **Open HEMS** bereit.

## Beispiele

| Anwendung | Messart und Auswertung | Formel |
| --- | --- | --- |
| Wechselrichter | Live-Werte in derselben Leistungseinheit | `AC-Ausgangsleistung ÷ DC-Eingangsleistung × 100` in % |
| Heizwirkung | 60 Minuten, Raumtemperatur als Differenz und Stromzähler als Zählerzuwachs | `Temperaturänderung ÷ elektrische Energie` in K/kWh |
| Heizungs-COP | 24 Stunden (1440 Minuten), Wärme- und Stromzähler jeweils als Zählerzuwachs | `Wärmeenergie ÷ elektrische Energie` |
| Nutzbare Entladeenergie | 80 → 40 %, ohne Rückweg, nur Entladerichtung der Batterieleistung | Ein einzelner Baustein mit Ergebnis in kWh |

## Messbeginn, Unterbrüche und Genauigkeit

- Die Messung läuft nach dem Speichern im Hintergrund. Das Panel darf geschlossen sein. Frühere Werte aus der Home-Assistant-Historie werden nicht nachträglich ausgewertet.
- Bei **SOC-Differenz** verwirft Open HEMS einen zu kurzen Anstieg. Steigt der SOC auf dem Rückweg vorzeitig wieder an, beginnt ein neuer Versuch. Damit stammen beide Energiemengen aus demselben Zyklus.
- Bei einem Start mitten im **festen SOC-Bereich** wartet Open HEMS auf den nächsten vollständigen Durchlauf. Kehrt der SOC vor Erreichen des Ziels zum Startwert zurück, wird dieser Versuch verworfen. Bei einem vollständigen Zyklus bleiben Abschnitte jenseits des Ziels unberücksichtigt, etwa eine weitere Ladung von 80 auf 95 % und zurück.
- Open HEMS fragt die Entitäten im normalen Takt von fünf Sekunden ab. Zwischen zwei Abfragen gilt für Leistung und Mittelwert der zuletzt gelesene Wert. Für übersprungene SOC-Grenzen, Zeitgrenzen und Zählerstände schätzt Open HEMS die Zwischenwerte linear. Die Genauigkeit hängt vom Meldeintervall und der Auflösung der Sensoren ab.
- Ein fehlender, ungültiger oder über 120 Sekunden alter Wert sowie eine Abfragelücke von mehr als 15 Sekunden verwerfen den laufenden Abschnitt. Der letzte abgeschlossene Wert bleibt mit seinem Zeitstempel erhalten. Bis zum ersten Abschluss und bei einer Division durch null ist der Formelsensor nicht verfügbar.
- Im Editor siehst du den Messstatus, die Werte der letzten abgeschlossenen Messung und deren Beginn und Ende. Die Systemübersicht zeigt das Ergebnis. Der Sensor enthält die Attribute `measurement_start` und `measurement_end`. Bei **SOC-Differenz** zeigen `measurement_lower_soc` und `measurement_upper_soc` die Grenzen der letzten abgeschlossenen Messung.
- Abgeschlossene Messwerte bleiben bei einem Neustart erhalten. Ändert sich das Messfenster, die Reihenfolge der Messeingänge, eine Messentität oder deren Auswertung, beginnt die Messung neu. Der Konfigurationsexport enthält die Einstellungen. Messdaten bleiben lokal bei der Installation.

## Meldealter in Regeln

Bei einer Live-Formel zählt die älteste Meldung aller Live-Eingänge. Markiere nur einen fest gespeicherten Ausgangswert als **Historischer Startwert oder Konstante**. Sein Alter bleibt dann bei der Prüfung unberücksichtigt. Die Entität muss weiterhin einen gültigen Zahlenwert liefern. Zahlenbausteine sind automatisch konstant.

Bei abgeschlossenen Messungen zählt der frühere Zeitpunkt aus Messende und ältester Eingangsmeldung bei Abschluss. Ein wiederholt angezeigtes Ergebnis wird dadurch für Regeln nicht künstlich aufgefrischt.

## Wechsel von früheren Versionen

Beim ersten Start ab **0.12.0** entfernt Open HEMS die bisherigen Wirkungsgradprofile, die zugehörigen Sensoren und die gespeicherten Messdaten des bisherigen Wirkungsgradmoduls. Lade- und Entladeregeln sowie Entladeprofile der Batteriesteuerung bleiben erhalten. Automationen und Dashboards, die einen entfernten Wirkungsgrad-Sensor verwendeten, kannst du auf den entsprechenden neuen Formelsensor umstellen.
