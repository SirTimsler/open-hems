# Wirkungsgrad und Heizverhalten

Unter **Einstellungen → Geräte & Dienste → Open HEMS → Konfigurieren** findest du die drei optionalen Messbereiche. Nach dem Speichern erscheinen die zugehörigen Sensoren unter dem Gerät **Open HEMS Efficiency**. Der Batterie-Ladezustand wird in der bestehenden Integration über **Neu konfigurieren** zugeordnet.

| Messbereich | Eingänge | Ergebnis |
| --- | --- | --- |
| Wechselrichter | AC-Ausgangsleistung und Netto-DC-Eingangsleistung in W oder kW | Momentaner DC-zu-AC-Wirkungsgrad in % |
| Batterie | SoC in % sowie ein Batterieleistungssensor mit Vorzeichen oder zwei Energiezähler | Rundlaufwirkungsgrad in %, letzte Lade- und Entladeenergie, SoC-Grenzen, Messdatum und Status |
| Heizung | Kumulierter Stromverbrauch in Wh oder kWh. Dazu Raumtemperatur in °C, ein Wärmemengenzähler oder beide. | Raumtemperaturänderung in K/kWh und, bei Wärmemessung, Leistungszahl (COP) |

## Wechselrichter

**Wirkungsgrad = AC-Ausgangsleistung ÷ DC-Eingangsleistung × 100.** Bei 3’800 W AC aus 4’000 W DC ergibt das 95 %. Verwende die AC-Wirkleistung des Wechselrichters. Der Hausanschlusszähler erfasst zusätzlich andere Verbraucher und Erzeuger.

Beim **Fronius GEN24 mit Batterie** müssen die beiden Messpunkte dieselbe Energieumwandlung abgrenzen. Die PV-Leistung allein eignet sich als DC-Vergleichswert während bestätigtem Batteriestillstand. Für Messungen mit aktiver Batterie verwende einen geeigneten Netto-DC-Wert, der den Beitrag der Batterie vor der AC-Umwandlung berücksichtigt. Bei einer PV-only-Auswertung den DC-Quellsensor in Home Assistant ausserhalb des Batteriestillstands auf `unavailable` setzen.

Die DC-Mindestleistung beträgt standardmässig 100 W. Beide Leistungswerte müssen höchstens 60 Sekunden alt sein und ihre Meldungen höchstens 15 Sekunden auseinanderliegen. Bei einer rechnerischen Effizienz über 100 % bleibt der Sensor unverfügbar. Prüfe dann Messpunkt, Vorzeichen und Zeitversatz.

## Batterie

Open HEMS wählt das SoC-Fenster automatisch. Sobald die Batterie nach einer ausreichend langen Ladung wieder entlädt, wird der beobachtete Höchststand zur oberen Grenze. Die untere Grenze liegt **10 Prozentpunkte** darunter. Open HEMS wertet die Lade- und die Entladeenergie zwischen genau diesen beiden Grenzen aus.

Beispiel. Die Batterie lädt von 40 auf 80 % und entlädt anschliessend bis 65 %. Der Vergleich umfasst **70 → 80 %** beim Laden und **80 → 70 %** beim Entladen. Bei 1,80 kWh Ladeenergie und 1,60 kWh Entladeenergie ergibt sich **88,9 % Rundlaufwirkungsgrad**. Die Anzeige steht bereits beim Erreichen von 70 % zur Verfügung. Steigt der Ladezustand beim nächsten Ladevorgang beispielsweise bis 95 %, liegt das nächste Messfenster bei 85–95 %. Der BMS-SoC bestimmt die Grenzen. [NREL, Performance and Health Test](https://docs.nlr.gov/docs/fy17osti/67419.pdf#page=5)

Unter **Open HEMS Efficiency** kannst du die beiden SoC-Grenzen des letzten abgeschlossenen Zyklus neben seinem Datum und den zugehörigen kWh ablesen.

### Messquelle auswählen

Wähle **Open HEMS → Konfigurieren → Batterie → Messquelle**. Beide Modi verwenden den Batterie-Ladezustand aus **Neu konfigurieren**.

| Messquelle | Einrichtung |
| --- | --- |
| **Eine Batterieleistung mit Vorzeichen** | Ein Sensor in W oder kW genügt. Wenn die Batterieleistung unter **Neu konfigurieren** bereits zugeordnet ist, lass das Feld **Batterieleistung** hier leer. Open HEMS übernimmt dann den Sensor und standardmässig dessen Vorzeicheneinstellung. Für einen separaten Leistungssensor kannst du **Positiv = Laden** oder **Positiv = Entladen** auswählen. |
| **Zwei Energiezähler** | Wähle die kumulierten Sensoren für Lade- und Entladeenergie in Wh oder kWh. Beide brauchen denselben Messpunkt, zum Beispiel die beiden Richtungszähler des Wechselrichters. Der Hausanschlusszähler misst den gesamten Standort. |

Im Leistungsmodus rechnet Open HEMS intern von **W auf kWh**. Lade- und Entladeenergie werden zwischen den gemeldeten Leistungspunkten separat integriert. Dadurch entfällt das Anlegen von Template-Sensoren oder Integral-Helfern. Bei seltenen Meldungen oder schnellen Lastwechseln kann der errechnete Wert von einem direkt messenden Energiezähler abweichen.

### Messgrenze und Datenqualität

- Messwerte an der Batteriegrenze ergeben einen DC-Rundlaufwert. Eine AC-Messung ergibt einen Systemwert inklusive Umwandlungsverlusten, sofern sie den Speicherpfad in beiden Richtungen separat erfasst. Eine gemeinsam genutzte AC-Leitung eines Hybridwechselrichters mit gleichzeitig laufender PV trennt diese Flüsse nicht.
- Der SoC und die gewählten Messquellen müssen spätestens alle 120 Sekunden melden. Im Leistungsmodus gelangen nur neue Meldungen in die Integration. Lücken über 120 Sekunden und Messwerte über der eingestellten maximalen Batterieleistung verwerfen die laufende Messung. Die kWh an übersprungenen SoC-Grenzen werden zwischen den benachbarten Messwerten linear interpoliert. Grobe SoC-Schritte und asynchron eintreffende Zählerdaten begrenzen die Genauigkeit.
- Unterbrechungen, rückwärts laufende Zähler, Richtungswechsel innerhalb eines Messabschnitts und unplausible Sprünge verwerfen die laufende Messung. Gegenfluss bis insgesamt 0,02 kWh pro Abschnitt wird als Messrauschen toleriert. Im Zählermodus ist der Grenzwert für einen Zählersprung die eingestellte maximale Batterieleistung, umgerechnet auf zwei Minuten, plus 0,01 kWh Rundungstoleranz. Die Entladung durch das ganze Fenster muss innerhalb von 48 Stunden nach der Ladung abgeschlossen sein.
- Der letzte abgeschlossene, gültige Messwert bleibt mit Datum erhalten. Nach einem HA-Neustart beginnt eine laufende Messung erneut. Lade- und Entladevorgänge werden aus beobachteten Daten erkannt. Ein zuletzt in 0.4.0 oder 0.4.1 gemessener Wert über genau 10 Prozentpunkte kann beim Update übernommen werden.

## Heizung

**Raumtemperaturänderung pro kWh = (Temperatur am Ende − Temperatur am Anfang) ÷ bezogene elektrische Energie.** Das gleitende Fenster umfasst standardmässig 30 Minuten. Wenn die Raumtemperatur um 1 K steigt und das Heizgerät 0,5 kWh Strom bezieht, ergibt sich **2 K/kWh**. Ein negativer Wert zeigt, dass der Raum im Messfenster trotz bezogenem Strom abgekühlt ist. Für vergleichbare Messungen sind ähnliche Aussentemperaturen, Lüftungszustände und Starttemperaturen wichtig.

Für eine Wärmepumpe ergibt ein Wärmemengenzähler den **COP = abgegebene Wärmeenergie ÷ elektrische Energie** im selben Zeitraum. Beispiel. 3 kWh Wärme bei 1 kWh Strom ergeben einen COP von 3. Für eine elektrische Direktheizung kann derselbe Quotient mit gemessener nutzbarer Wärme angegeben werden. Raumtemperatur allein bildet den Wärmefluss sowie die Speicherwirkung des Raums nicht ab. [US Department of Energy, COP-Definition](https://heatpumpdata.energy.gov/system/files/files/cchp-2025-02/heat-pump-water-heaters-cold-climates_0.pdf#page=67)

Mit einem vorhandenen Leistungssensor kannst du den kumulativen Stromverbrauch der Heizung ebenfalls über einen Integral-Helfer bereitstellen. Mit ein- und ausschaltenden Lasten eignet sich die Methode **Links**, wenn der gemeldete Leistungswert bis zur nächsten Meldung gilt. Ist der Strombezug im Messfenster kleiner als 0,02 kWh, bleibt die Anzeige unverfügbar.
