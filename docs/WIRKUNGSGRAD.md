# Wirkungsgrad und freie Formeln

Öffne **Open HEMS → Konfiguration → Wirkungsgrad** und wähle **Formel hinzufügen**. Gib der Formel einen Namen und ordne sie bei Bedarf einer Gerätegruppe zu.

1. Füge mit **+ Entität** die gewünschten Home-Assistant-Entitäten hinzu. Neben jeder Entität siehst du den aktuellen Wert mit Einheit.
2. Füge die Rechenzeichen `+`, `−`, `×`, `÷`, Klammern und bei Bedarf über **+ Zahl** Konstanten hinzu. Verschiebe alle Bausteine mit dem Griff oder den Pfeilen. Die Formel folgt der Reihenfolge von oben nach unten und berücksichtigt Klammern sowie Punkt vor Strich.
3. Gib unter **Live-Ergebnis** die Ergebniseinheit ein und wähle unter **Nachkommastellen** zwischen 0 und 12. Die Vorschau zeigt sofort das gerundete Ergebnis. Standardmässig werden zwei Nachkommastellen angezeigt.
4. Speichere die Formel. Die Systemübersicht zeigt ihren Namen und das gerundete Ergebnis unter der zugewiesenen Gerätegruppe oder unter **Wirkungsgrad**. Home Assistant legt am Gerät **Open HEMS** einen Sensor mit der vollen Rechengenauigkeit und der gewählten Standardanzeige an.

Die Formel rechnet mit den Zahlenwerten in den angezeigten Entitätseinheiten. Wenn du W und kW oder Wh und kWh kombinierst, füge den entsprechenden Umrechnungsfaktor selbst ein. Die Ergebniseinheit beschriftet das Ergebnis. Ein fehlender numerischer Wert, eine Division durch null oder ein Ergebnis ausserhalb des Zahlenbereichs macht den Formelsensor vorübergehend unverfügbar. Sobald gültige Werte vorliegen, wird er wieder aktualisiert.

## Meldealter in Regeln

Für eine Regel mit Formelsensor zählt die älteste Meldung aller Live-Eingänge. Bei einem maximalen Meldealter von 120 Sekunden bleibt ein zehn Minuten alter Leistungswert auch in der Formel `Leistung × 1` veraltet.

Markiere bei einer Differenzrechnung nur den gespeicherten Ausgangswert als **Historischer Startwert oder Konstante**. Sein Alter bleibt dann bei der Prüfung unberücksichtigt. Die Entität muss weiterhin einen gültigen Zahlenwert liefern. Zahlenbausteine sind automatisch konstant.

## Rechenbeispiele

| Anwendung | Formel | Einheit |
| --- | --- | --- |
| Wechselrichter | `AC-Ausgangsleistung ÷ DC-Eingangsleistung × 100` | `%` |
| Heizung | `(Raumtemperatur Ende − Raumtemperatur Start) ÷ aufgewendete Energie` | `K/kWh` |
| Heizungs-COP | `abgegebene Wärmeenergie ÷ aufgewendete elektrische Energie` | leer |
| Batterie | `Entladeenergie ÷ Ladeenergie × 100` für dasselbe Ladezustandsfenster | `%` |

Für den Temperaturanstieg pro kWh stammen Startwert, Endwert und Energieverbrauch aus demselben Zeitraum. Mit zwei kumulativen Stromzählerständen kannst du den Nenner als `(Zähler Ende − Zähler Start)` eingeben. Der Formeleditor verarbeitet die bereitgestellten Messwerte. Start- und Endwerte müssen als eigene Entitäten vorliegen.

## Wechsel von früheren Versionen

Beim ersten Start ab **0.12.0** entfernt Open HEMS die bisherigen Wirkungsgradprofile, die zugehörigen Sensoren und die gespeicherten Messdaten des bisherigen Wirkungsgradmoduls. Lade- und Entladeregeln sowie Entladeprofile der Batteriesteuerung bleiben erhalten. Automationen und Dashboards, die einen entfernten Wirkungsgrad-Sensor verwendeten, kannst du auf den entsprechenden neuen Formelsensor umstellen.
