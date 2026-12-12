# Wirkungsgrad und freie Formeln

Öffne **Open HEMS → Konfiguration → Wirkungsgrad** und wähle **Formel hinzufügen**. Gib der Formel einen Namen und ordne sie bei Bedarf einer Gerätegruppe zu.

1. Füge mit **+ Entität** die gewünschten Home-Assistant-Entitäten hinzu. Neben jeder Entität siehst du den aktuellen Wert mit Einheit.
2. Füge die Rechenzeichen `+`, `−`, `×`, `÷`, Klammern und bei Bedarf über **+ Zahl** Konstanten hinzu. Verschiebe alle Bausteine mit dem Griff oder den Pfeilen. Die Formel folgt der Reihenfolge von oben nach unten und berücksichtigt Klammern sowie Punkt vor Strich.
3. Gib die Ergebniseinheit ein. Unter **Live-Ergebnis** siehst du den aktuellen Wert und die Formel mit eingesetzten Zahlen.
4. Speichere die Formel. Sie erscheint in der Systemübersicht unter ihrer Gerätegruppe oder unter **Wirkungsgrad**. Home Assistant legt für jede gespeicherte Formel einen Sensor am Gerät **Open HEMS** an.

Die Formel rechnet mit den Zahlenwerten in den angezeigten Entitätseinheiten. Wenn du W und kW oder Wh und kWh kombinierst, füge den entsprechenden Umrechnungsfaktor selbst ein. Die Ergebniseinheit beschriftet das Ergebnis. Ein fehlender numerischer Wert, eine Division durch null oder ein Ergebnis ausserhalb des Zahlenbereichs macht den Formelsensor vorübergehend unverfügbar. Sobald gültige Werte vorliegen, wird er wieder aktualisiert.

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
