# Open HEMS konfigurieren

Öffne **Open HEMS → Konfiguration** in der Home-Assistant-Seitenleiste. Die Konfiguration ist für Administratoren sichtbar. Unter **Start** findest du den Einrichtungsstand und kannst Gruppen wie Wechselrichter, Ladestation oder Heizstab anlegen.

**Speichere jeden Reiter einzeln.** Die Schaltfläche unten nennt den aktiven Reiter, zum Beispiel **«Batterie» speichern**. Wenn du mit offenen Änderungen wechseln möchtest, hast du zwei Möglichkeiten.

- **Zurück** lässt den Reiter mit deinen Eingaben offen. Du kannst die Änderungen noch prüfen und speichern.
- **Änderungen verwerfen** öffnet den gewünschten Reiter mit den zuletzt gespeicherten Einstellungen. Der verworfene Entwurf beeinflusst die Regelvorschau nicht.

Auch die Schaltflächen **Öffnen** auf der Startseite, der Wechsel der Installation und die Rückkehr zur Systemübersicht fragen vor dem Verwerfen nach. Schlägt das Speichern fehl, bleiben deine Eingaben erhalten. Beim Speichern kann Home Assistant die Integration neu laden. Gesteuerte Verbraucher können dabei kurz pausieren.

Für die Entitätsauswahl suche nach dem Anzeigenamen oder der Entitäts-ID. Die Auswahl zeigt passende Entitätstypen zum jeweiligen Feld. Farben und Schrift übernimmt Open HEMS vom aktiven Home-Assistant-Theme.

| Reiter | Einrichtung |
| --- | --- |
| **Start** | Einrichtungsstand, Sicherung der Einstellungen, Betriebsprotokoll und Gerätegruppen. |
| **Zuleitung** | Hauptsicherung je Aussenleiter, Regelreserve, Netzstrom und Netzspannung für L1–L3, Netzfrequenz, zulässige Schieflast und optional [Backup / Inselbetrieb](INSELBETRIEB.md). |
| **Benachrichtigungen** | Empfänger, Antwortfrist für Lastfreigaben und [Meldungen zu Regeln und Versorgungsart](INSELBETRIEB.md#freigaben-und-benachrichtigungen). |
| **Regeln** | Batterieregeln einzeln priorisieren, Lasten schalten und Geräteabläufe mit Schaltern, Zahlenwerten, Auswahloptionen und Tasten einrichten. Bedingungen können Entitäten, den aktuellen Preis, Hoch- und Niedertarif, das Tariffenster und die lokale Uhrzeit vergleichen. |
| **Lasten** | Schaltbare Lasten und [PV-Verbraucher mit oder ohne Kontakt](#pv-überschuss-mit-ziel-soc-verteilen) anlegen. Leistungsstufen, Stromgrenzen und Mindestzeiten festlegen. |
| **Messungen** | Sensoren für Energie, Leistung und weitere Messgrössen zuordnen, benennen und gruppieren. |
| **PV-Prognosen** | Swiss Solar Forecast, Forecast.Solar oder einzelne Prognosesensoren zuordnen und kombinieren. |
| **Wirkungsgrad** | Mit Live-Werten rechnen oder über eine feste Dauer, eine SOC-Differenz oder einen festen SOC-Bereich messen. |
| **Batterie** | Fronius-Entitäten zuordnen, Entladeprofile anlegen und die Laufzeitschätzung konfigurieren. |
| **Eingänge** | Binäre Eingänge und Freigaben zuordnen, benennen und gruppieren. |
| **Ausgänge** | Schalter und Sollwerte benennen und gruppieren. |
| **Stromtarife** | VSE-Tarife importieren, eine HTTPS-API oder einen Tarifsensor verwenden oder einen Wochentarif erfassen. |
| **Energiekosten** | Netzleistung und Vorzeichen aus «Messungen» übernehmen oder separate Energiezähler verwenden. Rückliefertarif und Vergleichszeiten einstellen. |

Unter **Messungen**, **Eingänge** und **Ausgänge** kannst du eine bereits verwendete Entität direkt aus der Liste übernehmen und ihr einen Anzeigenamen und eine Gruppe geben. Verwendet eine Last oder Berechnung dieselbe Entität, erscheint sie mit ihrer Funktion in der Gruppe. Die Übersicht zeigt den letzten Befehl, den gemeldeten Zustand und den Grund für die Entscheidung. Die letzten Entscheidungen sind bis zum Neustart oder Neuladen in der Ansicht verfügbar.

Die **Systemübersicht** zeigt zuerst die Auffälligkeiten. Mit **Details anzeigen** gelangst du direkt zur betroffenen Zeile. Darunter folgen die Stromreserve pro Aussenleiter unter **Hausanschluss**, der Hausverbrauch, die Batterie und der Netzfluss unter **Leistung jetzt**, dann **Aktive Regeln** und **Energiekosten**.

Über das **Info-Symbol** oben rechts auf einer Kachel öffnest du eine kurze Erklärung zu den angezeigten Werten.

Unter **Geräte und Messungen** findest du **Messpunkte und Lastabwurf** sowie die einklappbare **PV-Anlage**. Die PV-Kategorie zeigt Gesamtleistung, gemessenen Tagesertrag und die addierten Prognosen für heute und morgen. Für den gemessenen Ertrag verwendet Open HEMS die PV-Zähler des Home-Assistant-Energie-Dashboards und deren Fünf-Minuten-Statistik seit Mitternacht. Ordne dort entweder den Gesamtzähler oder die einzelnen Zähler deiner PV-Anlage zu. Bei fehlenden oder veralteten Statistikwerten erscheint «Nicht verfügbar». Auffällige Kategorien starten aufgeklappt. Deine Auswahl bleibt beim Aktualisieren der Messwerte erhalten.

Unter **Messungen → PV-Erzeugung** kannst du mehrere Leistungssensoren hinzufügen, zum Beispiel die DC-Leistung von MPPT 1 und MPPT 2. Wähle je Messpfad entweder den Gesamtwert oder seine einzelnen Eingänge, damit deren Leistung einmal gezählt wird. Open HEMS zeigt die Summe in der Übersicht und nutzt sie für die Energiebilanz und die PV-Freigabe der Batterie. Bei Auffälligkeiten führt die Übersicht zur betroffenen Quelle. Die Summe ist verfügbar, sobald alle ausgewählten Quellen gültige aktuelle Werte melden. Eine bestehende Einzelquelle steht bereits in der Liste.

### Hausverbrauch im Netzbetrieb

Unter **Konfiguration → Messungen → Energiefluss** wählst du die Quelle für den Hausverbrauch. Die Kachel **Leistung jetzt → Hausverbrauch** zeigt die gewählte Methode an. Verwende für alle Eingänge momentane Wirkleistungen in W oder kW.

| Methode | Erforderliche Messwerte |
| --- | --- |
| PV + Batterie + Netz | Bisherige Berechnung und Voreinstellung. PV-Erzeugung plus Entladung minus Ladung plus Netzbezug minus Einspeisung. Bei Anlagen ohne Batterie entfällt der Batterieterm. DC-Messungen können Umwandlungsverluste im Hausverbrauch enthalten. |
| Wechselrichter AC + Netz | Gesamte AC-Wirkleistung des Wechselrichters plus Netzbezug minus Einspeisung. Geeignet, wenn der AC-Sensor die gesamte Erzeugung und den Batteriefluss erfasst. |
| Direkte Hausmessung | Ein separater Sensor misst den gesamten Hausverbrauch. Netz-, PV- und Batteriewerte werden für diesen Wert nicht benötigt. |

Beispiel für einen Hybridwechselrichter mit zwei PV-Eingängen und DC-Speicher

1. Ordne **PV 1** und **PV 2** unter **PV-Erzeugung** zu. Für die PV-Anzeige, die Überschussberechnung und die Batteriesteuerung bleiben die jeweiligen Messungen erforderlich.
2. Ordne unter **Energiemessung** die Netz-Wirkleistung am Hausanschluss zu. Prüfe die Vorzeichen für Bezug und Batterieentladung.
3. Wähle **Wechselrichter AC + Netz**. Ordne die AC-Wirkleistung über alle Phasen zu. Aktiviere **AC-Abgabe ist negativ** nur bei negativ gemeldeter Abgabe. Bei 850 W AC-Abgabe und 100 W Netzbezug verbraucht das Haus 950 W. Bei 100 W Einspeisung sind es 750 W.
4. Optional kannst du die **DC-Gesamtleistung** unter **Energiefluss** zur Diagnose erfassen. Sie kann bereits die Batterieleistung enthalten. Open HEMS zeigt sie separat unter **Geräte und Messungen** an. Sie wird weder zur PV-Erzeugung noch zur Hausleistung addiert.

Ist ein benötigter Messwert veraltet, ungültig oder fehlt er, bleibt die Hausleistung unbekannt. Das gilt auch für einen negativen Gesamtverbrauch. Eine gemessene Null bleibt gültig. Die gewählte Methode liefert die Grundlage für Grundlast, Restlaufzeit und die Kostenschätzung ohne Hausenergiezähler. Im aktiven Inselbetrieb gelten weiterhin die [Ersatzmessungen](INSELBETRIEB.md).

### 7-Tage-Verbrauchsprofil

Öffne **Systemübersicht → Leistung jetzt → 7-Tage-Verbrauchsprofil**. Die zwölf Zeilen zeigen, wie viel Leistung dein Haushalt zur jeweiligen Tageszeit im Mittel benötigt. Die aktuelle Zeitspanne ist hervorgehoben. **Tage** zählt die Kalendertage mit Messdaten im jeweiligen Block. **Erfasst** zeigt die gesamte gültige Messdauer in Stunden und Minuten. Der Home-Assistant-Sensor **7-Tage-Verbrauchsprofil aktueller Block** liefert den Mittelwert der aktuellen Zeitspanne in Watt.

Open HEMS lernt bei gültiger Hausmessung automatisch ab der Installation dieser Funktion. Es berücksichtigt den laufenden Tag und die sechs vorherigen Kalendertage. Die Grenzen liegen bei 00, 02, 04 Uhr und so weiter in der Zeitzone von Home Assistant. Pro Block erscheint der erste Mittelwert nach insgesamt fünf gültigen Messminuten. Ein Strich bedeutet, dass diese Messdauer noch fehlt. Gemessene 0 W zählen mit.

Eine Stunde mit 600 W und eine halbe Stunde mit 300 W im gleichen Zeitblock ergeben 500 W. Für die Gewichtung zählt die tatsächliche Messdauer. Das gilt auch bei den Zeitumstellungen. Zwischen zwei gültigen Aktualisierungen rechnet Open HEMS mit der zuletzt gemessenen Leistung. Unterbrechungen über 15 Sekunden, ungültige Messwerte und Neustarts werden nicht überbrückt. Im erkannten Inselbetrieb und während der Umschaltprüfung pausiert die Erfassung. Bei ausgeschalteter Inselerkennung geht Open HEMS von Netzbetrieb aus.

**Restlaufzeit nach 7-Tage-Profil**

Im Netzbetrieb zeigt die **Akkurestlaufzeit** an, wie lange der Akku beim üblichen Verbrauch der jeweiligen Tageszeit reichen würde. Um 17.30 Uhr zählt noch eine halbe Stunde des Blocks von 16 bis 18 Uhr. Danach gilt das Mittel von 18 bis 20 Uhr. Bei 500 W im ersten und 1000 W im zweiten Block reichen 1,25 kWh ohne weitere PV und Verluste bis 19 Uhr. An Tagen mit Zeitumstellung zählt die tatsächliche Dauer.

Die Anzeige **teils Grundlast** bedeutet, dass Open HEMS für mindestens einen noch offenen Block die aktuelle 15-Minuten-Grundlast einsetzt. Gemessene 0 W bleiben erhalten. Wenn bis zur Reserve kein erlernter Block zum Einsatz kommt, zeigt die Karte **Lernt noch**. Die Zahl der erfassten Blöcke bezieht sich auf das gesamte Tagesprofil.

Nach 168 Stunden endet die Berechnung. Ist die Reserve dann noch nicht erreicht, zeigt die Karte **≥ 7 Tage**. In diesem Fall, während der Lernphase ohne nutzbaren Block sowie im erkannten Inselbetrieb und während der Umschaltung bleibt der Sensor **Restlaufzeit nach 7-Tage-Profil** für Regeln nicht verfügbar.

**Verbraucher aus dem Profil herausrechnen**

1. Öffne **Konfiguration → Messungen → 7-Tage-Verbrauchsprofil**.
2. Wähle **Verbraucher abziehen** und ordne die momentane Leistung des Geräts in W oder kW zu. Ein Beispiel ist die Wallbox. Der Sensor muss beim Laden positive Werte und bei Stillstand 0 W melden.
3. Wähle jeden Verbraucher einmal. Verwende getrennte Messungen ohne Überschneidung, etwa für Wallbox und Boiler. Speichere **Messungen**.

Wenn ein Abzug fehlt, veraltet oder negativ ist oder die Summe der Abzüge die Hausleistung übersteigt, bleibt das Intervall offen. Bereits erfasste Mittelwerte bleiben sichtbar. Die Abzüge gelten für das Profil und die darauf beruhende Restlaufzeit. Bei ungültigen Abzügen pausiert die Profilschätzung. Die aktuelle Hausleistung, die Energiekosten und die bisherige 15-Minuten-Grundlast für Regeln und Akkurestlaufzeit bleiben unverändert. Ohne Abzüge enthält das Profil auch die Verbrauchsspitzen.

Open HEMS speichert höchstens 84 Zeitblöcke mit Leistungsintegral und Messdauer lokal in Home Assistant. Der Zwischenstand wird bei laufender Erfassung etwa alle 15 Minuten und beim regulären Entladen gesichert. Bei einem abrupten Stromausfall können die jüngsten Minuten fehlen. Ein Wechsel der relevanten Messquellen, ihrer Vorzeichen, der abgezogenen Verbraucher oder der Zeitzone startet das Profil neu. Die Konfigurationssicherung enthält die Zuordnungen der Verbraucher. Das Profil kannst du [optional mitsichern](#lerndaten-sichern).

## Laufzeitwerte in Home Assistant und Regeln

Unter **Regeln** kannst du die folgenden Werte als Bedingungen auswählen. Welche Sensoren erscheinen, hängt von der eingerichteten Anlage ab. Open HEMS verwendet die in Home Assistant registrierten Entitäten. Bestehende Regeln und Prioritäten bleiben erhalten.

| Wert | Bedeutung |
| --- | --- |
| Dynamische Akkurestlaufzeit | Wie auf der Karte in der Systemübersicht gilt im Netzbetrieb das Verbrauchsprofil, während der Lernphase ersatzweise die Grundlast. Im bestätigten Inselbetrieb gilt der mittlere Notstromverbrauch nach fünf gültigen Messminuten. Bei der Anzeige **≥ 7 Tage** bleibt der Stundenwert offen. Den geschätzten Zeitpunkt der Reserve gibt es separat in Home Assistant. |
| Restlaufzeit bei momentaner Last inkl. Notstrom | Rechnet mit der aktuellen Last. Im Inselbetrieb kann die AC-Leistung des Wechselrichters die Hausmessung für die Schätzung ersetzen. |
| Batterieenergie über Reserve und PV-Erzeugung bis zur Reserve | Die gespeicherte Energie oberhalb des Reserve-SOC der Schätzung ist in kWh vor Verlusten angegeben. Die geschätzte PV-Energie auf der DC-Seite erscheint separat. |
| Wirksamer Mindest-SOC und verfügbare Energie über Morgenreserve | Die aktive Batterieregel bestimmt die Entladegrenze. Bei aktiver Morgenreserve siehst du zusätzlich, wie viele kWh darüber noch zur Verfügung stehen. Der Reserve-SOC der Laufzeitschätzung bleibt ein eigener Wert. |
| Wirkungsgrade und Verluste | Die Schätzung zeigt den Batteriewirkungsgrad je Richtung und den angerechneten Wechselrichterwirkungsgrad. Sind die Verluste bereits berücksichtigt, entfällt der zweite Wert. Der gemessene Wirkungsgrad und die Verluste in W benötigen ein gültiges AC/DC-Messpaar. |
| Hochgerechnete Batteriekapazität | Der letzte abgeschlossene Messpunkt der gewählten Batterieformel gilt für höchstens 30 Tage. Ohne Auswahl muss genau eine passende SOC-Zählung eingerichtet sein. Die Hochrechnung ersetzt die konfigurierte Kapazität nicht automatisch. |
| Lernfortschritt | Beim Verbrauchsprofil zählt der Anteil der zwölf verwendbaren Zeitblöcke. Bei der Kapazität zählt der weniger weit fortgeschrittene Lade- oder Entladezähler. Beim Notstromverbrauch zählen die ersten fünf gültigen Messminuten. |
| Inselbetrieb | Vergleiche den aktuellen und den mittleren Notstromverbrauch mit dem Verbrauchsbudget. Die Wechselrichterreserve zeigt die verbleibende Leistung in W, die Stromreserve je Aussenleiter und den symmetrisch verfügbaren Strom. Negative Einzelreserven zeigen eine Überschreitung. |

Für **Schöne Zukunft** kannst du die bestehende Prognosebedingung um eine Mindestlaufzeit ergänzen. Für die PV-Ladeplanung kannst du die Batterieenergie über Reserve abfragen. Soll eine Last nur bei genügender Morgenreserve bevorzugt werden, verwende die verfügbare Energie darüber als zusätzliche Bedingung der Lastregel. Die Schutzgrenzen des Lastmanagements gelten weiterhin.

Regeln lesen den zuletzt in Home Assistant veröffentlichten Wert. Dieser kann aus dem vorherigen Aktualisierungszyklus stammen. Vermeide Rückkopplungen, etwa wenn eine Regel ihren eigenen Mindest-SOC als Einschaltbedingung verwendet. Fehlende Messwerte gelten nicht als gemessene Null.

## Betriebsprotokoll exportieren

Öffne **Open HEMS → Konfiguration → Start → Betriebsprotokoll**. Wähle **Von** und **Bis einschliesslich** in der angezeigten Zeitzone von Home Assistant. Die gesamte letzte Minute gehört zum Export. Leere Felder stehen für den frühesten verfügbaren Eintrag bzw. den aktuellen Zeitpunkt. Mit **Protokoll exportieren (JSON)** lädst du die Daten der gewählten Installation herunter. Dafür brauchst du Administratorrechte. Der Export speichert keine Einstellungen und löst keine Schaltungen aus.

Für eine unerwartete Entladung um 00:01 Uhr empfiehlt sich das Zeitfenster von 23:50 Uhr am Vorabend bis 00:10 Uhr. Vergleiche in der Datei unter `events` folgende Einträge.

| Ereignis | Worauf du achten kannst |
| --- | --- |
| `system` | `tariff` ist `low` für NT und `high` für HT. `battery_w` ist beim Entladen positiv und beim Laden negativ. `null` bedeutet, dass ein Wert fehlt. Die Einträge enthalten auch SOC, PV- und Netzleistung, Versorgungsart, Überlaststatus und Entscheidungen zu gesteuerten Lasten. |
| `runtime` | Prüfe das Laufzeitmodell, die Messquellen, fehlende Werte, Wirkungsgrade, das Alter der Stundenprognose in Sekunden und die Reserven. Unter `cycles` findest du je Messung den letzten Kapazitätswert und mögliche Unterbrechungsgründe. |
| `learning_restored` | Zeigt die Anzahl übernommener Profiltage und Kapazitätsreihen beim Wiederherstellen. |
| `battery` | Vergleiche die angeforderte Betriebsart `mode_requested` mit der Rückmeldung `mode_reported`. `mode_source` benennt den Ursprung, etwa `mode_rule` für eine Betriebsartregel, `charge_limit` für eine Ladegrenze oder `default` für die Standardautomatik. Prüfe auch Sperren unter `block` und die Morgenreserve unter `morning`. |
| `battery.rules` | Die Liste im Batterieeintrag zeigt aktivierte Regeln. Die Position zählt alle Batterieregeln von oben, einschliesslich deaktivierter Regeln. `selected` kennzeichnet die Auswahl je Funktion, `device_rule_priority` eine überstimmte Regel. `checks` enthält die geprüften Bedingungen in ihrer Reihenfolge. Eine Gruppe hat ein gemeinsames Ergebnis. |
| `cost_interval` | Die [Ursachenanalyse](ENERGIEKOSTEN.md#ursachenanalyse) fasst den Beitrag zum Open-HEMS-Anteil in CHF pro Viertelstunde zusammen. Vergleiche `saving`, `driver`, `decision`, `soc_end` und `virtual_end`. Bei mehreren Einträgen mit demselben `time` gilt der letzte in der Exportreihenfolge. |
| `command` | `sending` bezeichnet den Versuch, `accepted` die Annahme durch Home Assistant und `failed` einen Fehlschlag. `confirmed` zeigt, ob die Entität den Sollwert gemeldet hat. `output: mode` bezeichnet die Batteriebetriebsart. Die Ausgangsnummer gilt bis zum Neuladen. |

Eine Freigabe in der Betriebsart **Automatik** allein belegt noch keine Entladung. Vergleiche die gemessene Leistung. Bleibt der Tarif gleich, prüfe besonders den Wochentag und die Prognose. Eine feste Quelle «morgen» wechselt um Mitternacht ihren Bezugstag. Die Prognose **am Zieltag** der Morgenreserve orientiert sich am kommenden HT-Beginn.

Die Aufzeichnung beginnt beim ersten Start mit dieser Funktion. Open HEMS protokolliert Zustandswechsel und Befehle. Bei gleichbleibendem Zustand erfasst es etwa alle fünf Minuten einen Zwischenstand und zusätzlich den Tageswechsel. Vorschauen bleiben unberücksichtigt. Pro Installation werden die letzten 14 × 24 Stunden lokal gespeichert. Die Daten bleiben bei einem Neustart erhalten. Open HEMS schreibt sie minutenweise, beim Export und beim regulären Beenden. Bei einem abrupten Stromausfall können die jüngsten Einträge fehlen. Das Entfernen des Integrationseintrags löscht sein Protokoll.

Die JSON-Datei enthält Verbrauchs- und Zeitangaben. Prüfe sie vor dem Weitergeben. Regel- und Gerätenamen, Entitäts-IDs, frei eingegebene Auswahltexte und Zugangsdaten werden nicht ins Betriebsprotokoll übernommen. Dieser separate JSON-Export lässt sich nicht als Konfiguration importieren. Zur Wiederherstellung des Protokolls dient die ZIP-Sicherung.

## Einstellungen sichern und wiederherstellen

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du als Administrator die gespeicherte Konfiguration der ausgewählten Open-HEMS-Installation sichern. Speichere zuerst offene Änderungen in den Reitern. Ausstehende Kostenbuchungen, Lerndaten und Protokolleinträge berücksichtigt Open HEMS bereits vor dem nächsten Schreibintervall.

### Umzug auf eine neue Home-Assistant-Installation

1. Wähle auf der bisherigen Installation **Vollständige Sicherung erstellen**. Diese Schaltfläche erstellt unabhängig von den Häkchen eine komprimierte Datei `open-hems.zip` mit Konfiguration, Regeln, Zuordnungen und allen unten aufgeführten Bereichen. Bewahre die Datei geschützt ausserhalb des Systems auf. Sie ist unverschlüsselt und enthält Verbrauchsdaten und Zeitangaben.
2. Richte auf dem Ziel dieselbe Zeitzone, Geräte, Tarife und Prognoseintegrationen ein. Installiere Open HEMS mit ZIP-Unterstützung, starte Home Assistant neu und lege den Open-HEMS-Eintrag mit den Basismesspunkten an. Ein bereits vorhandener Zieleintrag sollte zuerst gesichert werden. Vermeide gleichzeitige Steuerung durch beide Systeme.
3. Wähle vor **Einstellungen importieren** die zu ersetzenden Bereiche. Für die vollständige Wiederherstellung wähle Lerndaten, Analyse samt Kostenhistorie und Betriebsprotokoll. Ändern sich Entitäts-IDs oder Prognoseeinträge, aktiviere zusätzlich die Neuzuordnung. Öffne die ZIP-Datei direkt.
4. Prüfe im Entwurf alle Reiter, insbesondere Zuordnungen, Phasen, Schaltausgänge, SOC-Grenzen und aktive Regeln. **Import speichern** kann die Gerätesteuerung mit diesen Einstellungen wieder aufnehmen. Bei Abbruch bleibt der bisherige Stand erhalten. Nach 30 Minuten Inaktivität muss die ZIP-Datei neu geladen werden.
5. Vergleiche nach dem Speichern und einem Neustart Tageswerte, Vergleichsbatterie, Viertelstunden, Regelsimulation und Protokoll. Die Aufbewahrungszeiten laufen während des Umzugs weiter.

### Auswahl beim Sichern und Wiederherstellen

| Auswahl | Wirkung beim Import |
| --- | --- |
| Keine Zusatzdaten | Die Konfiguration aller Reiter wird ersetzt. Vorhandene Historien bleiben erhalten, soweit Messquellen und Berechnungsgrundlagen kompatibel bleiben. |
| Kostenhistorie mitsichern | Ersetzt Summen und Vergleichsstand. Alte Viertelstunden, Simulationen, Minutenpuffer und offene Lastvergleiche entfallen. |
| Vollständige Analyse- und Simulationsdaten mitsichern | Ersetzt die Kostenhistorie **einschliesslich** Viertelstunden, damaligen Regelversionen, Simulationsverlauf, Minutenpuffer und ausstehenden Lastvergleichen. Diese Daten gehören zum selben Rechenstand. |
| Lerndaten mitsichern | Ersetzt Verbrauchsprofil, Wechselrichterkurven und Kapazitätshistorien. |
| Betriebsprotokoll mitsichern | Ersetzt das lokale Protokoll durch die noch innerhalb der letzten 14 Tage liegenden Einträge. Der separate Protokollexport bleibt verfügbar. |

Analyse und Betriebsprotokoll lassen sich einzeln wählen. Beide verwenden ZIP. Ohne diese Optionen bleibt es bei JSON, auch ältere JSON-Sicherungen und Vorlagen bleiben lesbar. Wähle nur vorhandene Bereiche aus. Historien gehören ausschliesslich zur selben Anlage. Ein Wechsel der Berechnungsgrundlage kann einen neuen Minutenpuffer erfordern.

Die Sicherung enthält keine HA-Benutzerkonten, Gerätezugänge, Recorder-Daten oder Dateien anderer Integrationen. Live-Befehle, laufende Messintervalle und externe Tarif-Caches werden nicht als Betriebszustand wiederhergestellt. Verwende keine Geheimnisse in Namen oder URL-Pfaden. Der Export lehnt Tarif-URLs mit Anmeldedaten oder Abfrageparametern ab. Sichere Home Assistant separat.

Bei einer Fehlermeldung prüfe zuerst Auswahl, Dateiversion, freien Platz für die entpackten Daten und die unveränderte Originaldatei. ZIP-Dateien sind auf 128 MiB komprimiert und 512 MiB Nutzdaten begrenzt. Die Prüfung umfasst Struktur, Prüfsummen und Datenformate. Öffne nur Sicherungen vertrauenswürdiger Herkunft. Die Prüfsummen bestätigen keinen Absender.

### Zuordnungen und Entwurf

- **Mit Entitätszuordnungen** sichert die bestehenden Entitäts-IDs und Zuordnungen der PV-Prognosen.
- **Ohne Entitätszuordnungen** erstellt eine Vorlage mit Platzhaltern. Gerätegruppen, Regeln, Lasten, Batterieeinstellungen, Formeln und Tarife werden übertragen. Vorübergehende Handvorgaben werden bei einer neuen Zuordnung verworfen.

**Einstellungen importieren** öffnet eine Sicherung mit Zuordnungen direkt als Entwurf. Aktiviere **Vorhandene Entitätszuordnungen beim Import ersetzen**, wenn du auch eine solche Sicherung auf eine andere Anlage übertragen willst.

Bei einer Vorlage führt dich der Import durch die Einstellungen mit offenen Zuordnungen. Wähle passende Entitäten oder Einträge von Swiss Solar Forecast oder Forecast.Solar und gehe mit **Weiter** zum nächsten Schritt. Dieselbe Entität musst du nur einmal zuordnen. **Einstellung verwerfen** überspringt beispielsweise eine einzelne Formel, Last oder Regel. Open HEMS meldet im Entwurf auch abhängige Einstellungen, die dadurch entfallen oder deaktiviert werden. Beim Verwerfen einer Last entfallen ihre Schaltregeln.

Mit **Entwurf prüfen** öffnest du den Import im Reiter **Start**. Über **Bereich prüfen** kannst du alle Teile der Sicherung durchsehen und korrigieren. Bei geänderten asymmetrischen Stromvorgaben bestätigst du im Bereich **Lasten** die Zuordnung der Aussenleiter. Erst **Import speichern** ersetzt die Konfiguration aller Reiter gemeinsam. Wenn du über die Reiterleiste wechselst und **Änderungen verwerfen** wählst, entfällt der gesamte Import einschliesslich einer vorgemerkten Kostenhistorie.

Aktiviere **Kostenhistorie mitsichern**, um die Tageswerte, Datenabdeckung, abgeschlossenen Lastvergleiche, den Stand der [Vergleichsbatterie](ENERGIEKOSTEN.md#vergleichsbatterie) und die kumulierten Beträge zusätzlich zu exportieren. Aktiviere beim Einlesen **Bisherige Kostenhistorie durch die Sicherung ersetzen**, wenn du die Beträge aus der Datei übernehmen willst. Die Historie wird beim Speichern ersetzt. Die Recorder-Messhistorie wird separat über Home Assistant gesichert. Die kurzfristigen Daten für Lastkorrekturen und Regelsimulationen sind im ZIP mit Analyse enthalten. Beachte die [Hinweise zur Umstellung und Wiederherstellung](KOSTENSPEICHER.md).

Open HEMS hält den laufenden und bis zu 400 frühere Kalendertage als Tageswerte vor. Die Beträge älterer Tage bleiben in den kumulierten Werten enthalten. Das gilt auch beim Import einer älteren Sicherung mit 402 Tageswerten.

### Lerndaten sichern

1. Aktiviere **Lerndaten mitsichern** vor dem Export. Diese Auswahl ist unabhängig von der Kostenhistorie. Auch eine Vorlage ohne Entitätszuordnungen enthält dann Verbrauchswerte und Zeitangaben.
2. Aktiviere **Bisherige Lerndaten durch die Sicherung ersetzen** vor dem Einlesen. Prüfe bei einer Neuzuordnung, dass alle Messpunkte noch dieselbe Anlage und dieselben Verbraucher erfassen.
3. Prüfe den Entwurf. Erst **Import speichern** ersetzt das 7-Tage-Verbrauchsprofil, die Wechselrichterkurven für Netz- und Inselbetrieb und bis zu 30 abgeschlossene Kapazitätsmessungen je Formel. Die Werte erscheinen mit der nächsten regulären Aktualisierung. Abgelaufene Profiltage entfallen.

Open HEMS prüft unter anderem Zeitzone, Messmethode, Anzahl der abgezogenen Verbraucher und Zielwerte der SOC-Zähler. Wenn du eine zugehörige Formel verwirfst, importiere die Datei erneut ohne Lerndaten. Laufende Messintervalle, Schaltfreigaben und das Betriebsprotokoll sind in den Lerndaten nicht enthalten.

## Kontaktart der Eingänge

Wähle unter **Eingänge** bei binären Eingängen **Schliesser (aktiv bei Ein)** oder **Öffner (aktiv bei Aus)**. In der Übersicht steht der ausgewertete Zustand. Regeln mit dem Zielwert `on` und Freigabeanforderungen beziehen sich auf diesen aktiven Zustand. Zahlenwerte und Ausgänge behalten ihren gemeldeten Wert. Bestehende Eingänge verwenden standardmässig die bisherige Schliesser-Logik.

## PV-Prognosen

Unter **PV-Prognosen → PV-Prognose hinzufügen → Quelle** findest du die in Home Assistant eingerichteten Anlagen von **Swiss Solar Forecast** und **Forecast.Solar**. Open HEMS ordnet die prognostizierte Leistung, den heutigen Gesamt- und Restertrag und den morgigen Gesamtertrag automatisch zu. Die gemessene PV-Leistung bleibt separat unter **Messungen** eingerichtet.

### Wechsel zu Swiss Solar Forecast

1. Installiere [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast) separat in Home Assistant und richte dort deine Dachflächen ein. Enthält eine Anlage Nordost und Südwest, liefert sie bereits die Summe beider Flächen.
2. Aktiviere nach Möglichkeit in Home Assistant bei dieser Anlage den Diagnosesensor **Prognoselauf**. So erkennt Open HEMS auch ältere Wetterdaten, die Swiss Solar Forecast bei einem Verbindungsunterbruch erneut meldet.
3. Öffne in Open HEMS **Konfiguration → PV-Prognosen**. Ändere bei einer bestehenden Prognose die **Quelle** auf **Swiss Solar Forecast** und deine Anlage oder füge sie neu hinzu. Entferne weitere Prognosen derselben Dachflächen aus Open HEMS und speichere den Reiter. Forecast.Solar kann in Home Assistant zum Vergleichen eingerichtet bleiben.
4. Vergleiche die Tageswerte in der Systemübersicht mit den Anlagensensoren von Swiss Solar Forecast. Regeln, die direkt einzelne Sensoren von Forecast.Solar verwenden, behalten ihre Zuordnung. Passe solche Bedingungen bei Bedarf separat an.

**Jede Dachfläche nur einmal erfassen.** Open HEMS addiert die Quellen. Eine Schweizer Anlage kann nicht gleichzeitig mit einem ihrer einzelnen Dachsensoren gespeichert werden. Überschneidungen zwischen verschiedenen Anbietern lassen sich nicht automatisch erkennen.

### Aktualität und Stundenwerte

Die **Systemübersicht** zeigt die Tageswerte für heute und morgen getrennt. Nach zwei Stunden zeigt ein gelbes Warnsymbol das Alter der ältesten beteiligten Quelle. **Nur Anzeige** bedeutet, dass die Steuerung den Tageswert verwirft. **Für Steuerung zugelassen** bedeutet, dass der Wert die eingestellte Altersgrenze einhält. Ab zwölf Stunden erscheint **Nicht verfügbar**. Das gilt auch, wenn für diesen Tag ein Wert fehlt oder eine Tagesmeldung noch vom Vortag stammt. Ein gemeldeter Ertrag von 0 kWh ist gültig.

Unter **PV-Prognosen → Maximales Prognosealter für die Steuerung** wählst du 1 bis 12 ganze Stunden. Ohne Änderung gelten weiterhin zwei Stunden. Die Grenze gilt für die Prognosesensoren von Open HEMS, PV-Verteilung, Akkurestlaufzeit und Morgenreserve. Bei einem drei Stunden alten Prognoselauf und der Standardeinstellung siehst du die Tageswerte mit **Nur Anzeige**. Mit einer Grenze von vier Stunden kann die Steuerung sie berücksichtigen. Die Warnung bleibt sichtbar.

Bei Swiss Solar Forecast zählt neben dem Meldealter der Sensoren auch der Zeitstempel von **Prognoselauf**, sofern der Diagnosesensor aktiviert ist. Ein fehlender, ungültiger oder zukünftiger Zeitstempel des aktivierten Sensors sperrt Anzeige und Steuerung. Ist der Sensor deaktiviert, zählt das Meldealter. Ein neuer Wetterlauf hebt die Warnung automatisch auf, sobald alle beteiligten Sensormeldungen wieder aktuell sind.

Im **Betriebsprotokoll** enthält das Ereignis `forecast` die Regelgrenze und das Alter der ältesten Meldung pro Messgrösse in Sekunden. Unter `issues` stehen die Position der Quelle, der betroffene Wert und der Ablehnungsgrund. Beispielsweise bedeutet `run_too_old` einen veralteten Modelllauf, `sensor_too_old` eine zu alte Sensormeldung und `previous_day` eine Meldung vom Vortag. Änderungen werden sofort erfasst, bei gleichem Status alle fünf Minuten.

Swiss Solar Forecast liefert die Stundenwerte für heute und morgen über die Sensorattribute. Forecast.Solar benötigt dafür die [Aktion `forecast_solar.get_forecast`](https://www.home-assistant.io/actions/forecast_solar.get_forecast/). Open HEMS verwendet eine gemeinsame Stundenkurve für einen Tag, wenn alle zugeordneten Anlagen eine Kurve dafür liefern. Diese Werte fliessen in die PV-Verteilung und die Schätzung der Akkurestlaufzeit ein. Der Sensor **PV-Ertrag morgen** enthält die mittlere Leistung pro Stunde in W im Attribut `hourly_forecast`. Open HEMS benötigt dafür keinen eigenen Wetterzugang.

### Einzelne Sensoren

Für andere Quellen kannst du **Einzelne Sensoren** auswählen. Ordne für die Systemübersicht den Sensor **PV-Gesamtertrag heute** und den Sensor **PV-Ertrag morgen** zu. Open HEMS addiert je Tag die zugeordneten Prognosen und zeigt das Ergebnis in kWh. Fehlt ein zugeordneter Sensorwert, erscheint für den betroffenen Tag «Nicht verfügbar». Die Prognose der momentanen Leistung und der heutige Restertrag können weiterhin separat zugeordnet werden. Bisherige Prognosesensoren erscheinen beim Öffnen der Konfiguration unter **Bestehende PV-Prognose** und werden beim Speichern übernommen.

Bei manuell zugeordneten Sensoren verwendet Open HEMS die gewählten Einzelwerte. Für die gemeinsame Stundenkurve wähle die Anlagen direkt als Quelle.

## Wenn die Übersicht nicht lädt

Wenn Home Assistant die Daten der Übersicht nicht innerhalb von zehn Sekunden liefert, zeigt das Panel einen Hinweis und versucht es erneut. Mit **Erneut laden** kannst du die Anfrage sofort wiederholen. Bei der Rückkehr in die App und nach dem Wiederverbinden aktualisiert sich die Übersicht. Verspätete Antworten ersetzen keine neueren Werte.

Bleibt der Fehler bestehen, vergleiche die Ansicht in der Home-Assistant-App mit dem Browser. Prüfe nach einem Update den vollständigen Neustart von Home Assistant und öffne die Ansicht erneut. Prüfe unter **Einstellungen → System → Protokolle** zum Zeitpunkt des Fehlers die Einträge zu Open HEMS und zur WebSocket-Verbindung.

## Mehrere Installationen

Mehrere Einträge können dieselben Sensoren lesen. Ein schreibender Ausgang darf jeweils nur einem aktiven Eintrag gehören. Open HEMS prüft diese Zuordnung beim Import, Speichern und Starten. Bei einem Konflikt startet der zweite Eintrag nicht. Deaktiviere die bisherige Steuerung oder entlade den bisherigen Eintrag, bevor du die andere Installation neu lädst.

Die Neukonfiguration in Home Assistant prüft benötigte Messungen genauso wie das Panel. Wenn du den Ladezustand entfernen willst, deaktiviere zuerst die davon abhängigen Batterieregeln. Vor dem Entfernen der Netzleistung kannst du die Kostenerfassung auf separate Energiezähler umstellen. Prüfe auch die PV-Überschussfreigabe.

## Prioritäten und Vorschau

Alle Regeln stehen in einer Liste. Ziehe sie am Griff nach oben oder unten oder nutze die Pfeile. Wenn mehrere Regeln dieselbe Last, dasselbe Gerät oder dieselbe Batteriefunktion steuern, hat die oberste passende Regel Vorrang. Bei Lastregeln mit gleicher Priorität steht das Ausschalten vor dem Einschalten. Nach dem Verschieben übernimmst du die Reihenfolge mit **«Regeln» speichern**.

Neue Regeln sind zunächst deaktiviert. Eine neue Last wird erst nach **Last aktiv steuern** von Open HEMS geschaltet. Beim Bearbeiten siehst du direkt an jeder Bedingung, ob sie erfüllt (grün), nicht erfüllt (rot) oder nicht auswertbar (grau) ist. Grau erscheint etwa bei einer fehlenden Entität, einem leeren Vergleichswert oder einer veralteten Messung. Die Statusanzeige aktualisiert sich mit den aktuellen Werten. Unter **Regelvorschau** siehst du automatisch, welche Entscheidungen und Sperren für den Entwurf gelten. Die Vorschau berücksichtigt Phasenreserve, Mindestlaufzeit, Mindestpause, Ladeanforderung und ausstehende Sollwerte. Sie sendet keine Schaltbefehle. Bei einer pausierten Ladestation nennt die Kachel **Aktive Regeln** den Sperrgrund.

Eine **Eingangsfreigabe** gibt die gewünschte Stellung eines Eingangs vor. Ein abweichender oder fehlender Wert pausiert die darunterstehenden Regeln. Auf der höchsten Prioritätsstufe kann eine Freigabe auch Handvorgaben blockieren. Das optionale Meldealter gilt für Quellen, die sich regelmässig melden.

### Eingangsfreigaben für die Batterie

Ziehe eine Eingangsfreigabe über die Regeln, die darauf warten sollen. Bei gleichem Rang gewinnt die Freigabe. Eine fehlende Freigabe für die gewählte Betriebsart oder eine benötigte Grenze führt zu **Halten**. Eine gesperrte Überschussverteilung stoppt die zugeordneten Lasten. Ziehe die Freigabe über alle Batterieregeln, um die gesamte Steuerung davon abhängig zu machen.

Die **Fronius Netzladefreigabe** bleibt unter **Batterie → Fronius-Anbindung** zugeordnet. Vor **Automatik** und **Nur Laden** schaltet Open HEMS die Netzladefreigabe aus und wartet auf die Rückmeldung. Eine Regel kann diese Prüfung nicht aufheben.

### Grundlast und Restlaufzeit als Bedingung

Öffne eine Regel, wähle **Bedingung hinzufügen** und dann **Quelle → Grundlast**. Für eine Bedingung wie «Grundlast kleiner als 450 W» wählst du den Vergleich **Kleiner (<)** und trägst bei Anzeige in Watt **450** ein. Die Auswahl verwendet den registrierten Sensor dieser Installation, auch wenn du ihn umbenannt hast. Die Bedingung zeigt den aktuellen Wert und die Einheit. Für Berechnungen mit weiteren Messwerten kannst du dieselbe Entität über die Entitätssuche auswählen.

Die **Systemübersicht → Leistung jetzt** zeigt die Grundlast auch im Netzbetrieb. Dazu braucht es aktuelle Messwerte für die [gewählte Hausverbrauchsmethode](#hausverbrauch-im-netzbetrieb). Die Grundlast wird bereits ohne Kapazitätsangabe oder Inselerkennung berechnet. Bei fehlenden Messungen ist die Bedingung nicht auswertbar.

Mit **Batterie → Akkurestlaufzeit** kannst du zusätzlich die Schätzungen bei Grundlast, bei aktueller Last und nach 7-Tage-Profil für Regeln nutzen. Wähle unter **Bedingung → Quelle** die gewünschte Restlaufzeit in Stunden. Bestehende Regeln behalten ihre Quelle. Trage die Kapazität und die Reserve für die Berechnung ein. Ordne unter **Messungen** den Ladezustand zu. Die Schätzung rechnet mit PV und Batterie ohne weiteren Netzbezug. Sie verändert die Batteriegrenzen nicht. Siehe [Grundlast und Restlaufzeit](INSELBETRIEB.md#grundlast-und-restlaufzeit).

### Bedingungen aufbauen

| Logik | Die Regel gilt, wenn … |
| --- | --- |
| AND (UND) | alle Bedingungen zutreffen |
| OR (ODER) | mindestens eine Bedingung zutrifft |
| NAND | mindestens eine Bedingung sicher falsch ist |
| NOR | alle Bedingungen sicher falsch sind |
| XOR | eine ungerade Anzahl Bedingungen zutrifft |
| XNOR (XAND) | eine gerade Anzahl Bedingungen zutrifft, einschliesslich null |
| Genau eine | exakt eine Bedingung zutrifft |

Bei genau zwei Bedingungen bedeutet XNOR, dass beide denselben Wahrheitswert haben. Eine Bedingungsgruppe erlaubt gemischte Logik wie `(A AND B) OR C`. Wähle dafür **OR** auf Regelebene und **AND** für die Gruppe mit A und B. Fehlende Messwerte lassen sich nicht durch eine Negation als bestätigte Bedingung verwenden. Eine Regel ohne Bedingungen gilt jederzeit.

Als Quellen stehen Entitätszustände und einzelne Attribute, Strompreis, Tarifstufe, Tariffenster, Uhrzeit, Zeitfenster und Wochentage zur Auswahl. Unter der gewählten Entität steht ihr aktueller Wert mit Einheit. Das optionale **Maximale Meldealter (s)** gilt auch für jeden Einzelwert einer Berechnung. Normale Sensoren verwenden standardmässig 120 Sekunden. Sensoren von Swiss Solar Forecast und Forecast.Solar übernehmen die Einstellung unter **PV-Prognosen**. Ein explizites Meldealter in einer Bedingung hat für diesen Eingang Vorrang. Bei aktivem **Prognoselauf** gilt das gewählte Meldealter auch für den Zeitstempel des Schweizer Wettermodells. In der Vorschau von Batterieregeln siehst du, ob das Zeitfenster geschlossen ist, ein Vergleich nicht zutrifft oder welcher Eingang fehlt oder zu alt ist. Ein Zeitfenster von 22:00 bis 06:00 läuft über Mitternacht. Wochentage beziehen sich auf das aktuelle lokale Datum.

Mit **Mehrere Entitäten berechnen** kannst du zum Beispiel die Leistungen zweier MPPT-Sensoren addieren und prüfen, ob die Summe grösser als 1’500 W ist. Zur Wahl stehen Summe, Differenz, Mittelwert, Minimum, Maximum, Produkt und Quotient. Bei einer Differenz oder einem Quotienten beginnt die Berechnung mit dem ersten Wert. Leistung wird in W, Energie in kWh, Strom in A, Spannung in V und Frequenz in Hz vereinheitlicht. Bei einer Summe, Differenz oder einem Vergleich der Einzelwerte müssen die Einheiten zusammenpassen. Das angezeigte Ergebnis zeigt, in welcher Einheit du den Grenzwert eingibst.

## Fronius direkt aus Open HEMS steuern

Unter **Konfiguration → Regeln → Regel hinzufügen → Fronius-Ladevorlage** findest du einen vorbereiteten Geräteablauf. Wähle die Entitäten deiner Fronius-Integration unter **Zielentität**. Die Vorlage verwendet das günstige Tariffenster als Bedingung.

| Zeitpunkt | Fronius-Entität | Wert |
| --- | --- | --- |
| Start, optional vor den Zahlenwerten | Netzladen erlauben (Modbus) | Ein, falls Open HEMS die Freigabe erteilen soll |
| Start, zuerst | Laden bis (%) | 50 % |
| Start, danach | Leistungsvorgabe (− Laden / + Entladen) | −200 W |
| Ende | Betriebsart | Automatik |

Die Netzladung muss am Fronius erlaubt und die Modbus-Netzladefreigabe aktiv sein. Falls der Ablauf die Freigabe beim Start einschaltet, kannst du als letzten Endschritt den Schalter wieder ausschalten. Die Betriebsart Automatik hebt die Modbus-Leistungsvorgaben auf. Das Ladeziel überwacht die Fronius-Integration. Open HEMS sendet den Start einmal je erfüllter Bedingung und führt die konfigurierten Ende-Aktionen aus, sobald die Regel endet. Ein Neustart oder Neuladen wertet die Bedingungen neu aus.

Mit **Regel hinzufügen → Geräteablauf** kannst du dieselben Aktionen frei kombinieren. Wähle beispielsweise einen Watt- oder Prozentwert für die AC-Grenze, eine Betriebsart für die Batterie oder eine Taste zum Aufheben von Vorgaben. Eigene Aktionen werden über die bereitgestellten Fronius-Entitäten ausgeführt. Eine Automation in Home Assistant ist dafür nicht erforderlich.

Wenn mehrere Geräteabläufe dieselbe Entität oder dasselbe in Home Assistant registrierte Gerät bedienen, gewinnt die höhere Priorität. Konfigurierte Eingangsfreigaben und die vorhandene Netzüberwachung können einen Ablauf blockieren oder beenden. Wähle Ende-Aktionen so, dass sie den Auftrag sicher zurücknehmen. Bei einem fehlerhaften Startschritt stoppt die Startfolge. Ein bereits begonnener Ablauf versucht seine Ende-Aktionen auszuführen.

## Batterieregeln und Entladeprofile

Starte Home Assistant nach dem Update vollständig neu und öffne Open HEMS erneut. Beim ersten Start und beim Import älterer Sicherungen zerlegt Open HEMS den bisherigen Batteriezyklus. Die eingestellten Grenzen, Tarifstufen, PV-Schwellen und Lasten erscheinen als einzelne Regeln an der bisherigen Position. Bestehende Regelkennungen und die Zuordnung der Entitäten bleiben erhalten. Ein deaktivierter Zyklus erzeugt keine aktiven Regeln. Prüfe nach der Übernahme die Reihenfolge und **Regelvorschau**. Die Entladegrenze gilt jetzt auch bei einer vorrangigen Prognoseregel.

Wähle unter **Regeln → Regel hinzufügen** die gewünschte Aktion. Jede Karte hat einen eigenen Namen, Aktivierung, Zeitfenster und Bedingungen. Ein Zeitfenster von 22:00 bis 06:00 läuft über Mitternacht. Ziehe die Karte an die gewünschte Stelle oder verwende die Pfeile. Mit **Regel duplizieren** erhältst du eine deaktivierte Kopie mit eigenen Bedingungen. Speichere mit **«Regeln» speichern**.

Pro Funktion gilt die oberste passende Regel. So können eine Betriebsart, eine Reserve und zwei Watt-Limits gleichzeitig wirken. Auf den Karten und in der Vorschau steht, welche Regel Vorrang hat. Die Vorschau zeigt die daraus resultierende Betriebsart und sendet keine Befehle. Unter **Systemübersicht → Aktive Regeln** siehst du die aktuelle Auswahl. **Batterie** in der Systemübersicht zeigt die Rückmeldungen.

| Aktion | Wirkung |
| --- | --- |
| Batterie-Betriebsart | Automatik, Nur Laden, Nur Entladen oder Halten wählen. |
| Batterie-Entladegrenze | An und unter der Grenze die Entladung sperren. Eine höhere Betriebsartregel kann die Reserve nicht aufheben. Zwei Reserven konkurrieren über ihre Reihenfolge. |
| Batterie-Ladegrenze | Das Ziel setzt den Umschaltpunkt. Wähle, ob die Betriebsartregeln gelten oder die Ladegrenze selbst eine Betriebsart anfordert. Bei zwei Anforderungen an die Betriebsart gewinnt die höher platzierte Regel. |
| PV-Ladefreigabe | PV-Leistung und/oder Überschuss mit Stabilitätszeit prüfen. Wahlweise nur in der Ladephase. |
| Batterie-Ladeleistung | Die erlaubte Ladeleistung in Watt begrenzen. |
| Batterie-Entladeleistung | Die erlaubte Entladeleistung in Watt begrenzen. |
| Batterie-Entladeprofil | Bei **Nur Entladen** das unter **Batterie** hinterlegte Profil verwenden. Bei gleichzeitiger Entladeleistungsregel gewinnt die höher platzierte Vorgabe. |
| PV-Ladepriorität | Den PV-Überschuss bis zum Ladeziel zuerst der Batterie anbieten. Ohne aktives Ziel bleibt der Vorrang bestehen. |
| PV-Überschussverteilung | Aus den ausgewählten PV-Verbrauchern unter **Lasten** einen geeigneten Verbraucher bestimmen. |

### Leistung begrenzen

Trage unter **Batterie → Entladeprofile** zum Beispiel «Grundverbrauch» mit 300 W ein und speichere vor dem Wechsel zu **Regeln**. Ein Entladeprofil allein übernimmt den Wechselrichter nicht. Die direkten Watt-Limits wirken auch in **Automatik**. Sie begrenzen die Leistung in einer bereits erlaubten Richtung. Der Hausverbrauch und das PV-Angebot bestimmen die tatsächliche Leistung.

Open HEMS ermittelt die Watt-Entitäten und die Modbus-Rückmeldung derselben Batterie über die Fronius-Modbus-Integration. Beim Wechsel der Limits kann die Batterie kurz halten, bis die Einstellungen bestätigt sind. Die bestätigte Leistung kann wegen der Geräteschrittweite etwas niedriger ausfallen. Fehlen die erforderlichen Rückmeldungen oder überschreitet die Vorgabe den Gerätebereich, fordert der Regler **Halten** an. Die maximale Ladeleistung unter **Batteriedaten für die PV-Planung** dient nur der Prognose.

## Batterie mit PV laden und für den Hausverbrauch entladen

1. Ordne unter **Messungen** den Batterie-Ladezustand zu. PV-Schwellen benötigen die PV-Leistung. Für die Überschussschwelle und die Verteilung braucht es ausserdem die Netzleistung und die Batterieleistung mit den passenden Vorzeichen.
2. Wähle unter **Batterie** die Fronius-Entitäten **Betriebsart** und **Netzladen erlauben (Modbus)**. Speichere die Zuordnung.
3. Lege unter **Regeln** eine **Batterie-Entladegrenze** und eine **Batterie-Ladegrenze** an. Für einen wiederkehrenden Zyklus wählst du beispielsweise bei 30 % die Entladegrenze und bei 50 % das Ziel. Mit **Nur Laden** bis zum Ziel und **Nur Entladen** danach wechselt die Richtung erst wieder bei 30 %. Mit **Automatik** nach dem Ziel ist weiteres PV-Laden möglich. Ohne aktive Entladegrenze beginnt unterhalb des Ziels wieder die Ladephase.
4. Ergänze bei Bedarf eine **PV-Ladefreigabe**. Eine Schwelle von 300 W Überschuss und 1’000 W PV-Leistung mit UND muss bei einer Stabilitätszeit von 30 Sekunden so lange durchgehend erfüllt sein. ODER verlangt nur eine der beiden Schwellen. Ohne zusätzliche Freigabe bestimmt der Wechselrichter den Ladestart aus PV.

Für die Überschussschwelle berücksichtigt Open HEMS die laufende Batterieladung und zieht Batterieeinspeisung ab. Bei einer unerfüllten Schwelle bleibt in Automatik oberhalb der Reserve die Entladung möglich, sofern die Messwerte gültig sind. Die Leistungswerte für PV-Schwellen benötigen eine Aktualisierung alle 30 Sekunden, der Ladezustand alle 120 Sekunden. Ein fehlender benötigter SOC oder widersprüchliche aktive Grenzen führen zu **Halten**. Nach einem Neustart übernimmt Open HEMS die zuletzt gespeicherte Phase für dieselbe Betriebsart-Entität und dasselbe Ladeziel.

Für einen manuellen Test deaktiviere zuerst die Batterieregeln und speichere. Die Steuerung fordert beim Beenden im Netzbetrieb **Halten** an. Wähle am Wechselrichter anschliessend die gewünschte Betriebsart. Während der Steuerung haben die Batterieregeln Vorrang vor konkurrierenden Geräteabläufen.

## PV-Strom für den Hochtarif reservieren

Wähle unter **Stromtarife** einen [VSE- oder Wochentarif mit zwei Preisstufen](STROMTARIFE.md#hoch--und-niedertarif-als-regel-verwenden). **HT- und NT-Regeln anlegen** erstellt zwei getrennte, zunächst deaktivierte Betriebsartregeln. Bearbeite sie einzeln, aktiviere die gewünschten Regeln und prüfe die Vorschau.

| Reihenfolge im Beispiel | Bedingung | Ergebnis |
| --- | --- | --- |
| 1. Reserve | SOC ≤ 30 % | Entladen gesperrt |
| 2. Prognose-Ausnahme | NT UND PV-Prognose morgen > 15 kWh | Automatik oberhalb der Reserve |
| 3. Niedertarif | NT | Nur Laden aus PV |
| 4. Hochtarif | HT | Automatik für den Eigenverbrauch |
| 5. Ladegrenze | Ziel 50 % | In beiden Feldern **Betriebsartregeln folgen** wählen |
| 6. PV-Ladepriorität | Ladephase | Batterie gegenüber zusätzlichen PV-Verbrauchern bevorzugen |

Die Tarifstufe passt sich dem ausgewählten Tarifplan an. Bei fehlender Tarifstufe und ohne andere passende Betriebsart bleibt die Entladung gesperrt. Kann jede konfigurierte Tarifregel laden, bleibt PV-Ladung möglich. Andernfalls gilt **Halten**.

### Ausnahme über die Regelpriorität

Erstelle eine **Batterie-Betriebsart** mit **Automatik** und verknüpfe Niedertarif und die gewählte Prognose-Entität mit UND. Verschiebe die Ausnahme über die NT-Regel. Bei 42 % SOC und guter Prognose darf die Batterie den Haushalt versorgen. Bei fehlender oder zu niedriger Prognose greift wieder die NT-Regel. Bei 30 % SOC sperrt die Reserve die Entladung auch bei guter Prognose. Der Beispielwert von 15 kWh wird beim Update nicht automatisch eingetragen.

### Morgenreserve für den Hochtarif

Eine Nachtregel wie «Schöne Zukunft» kann die Energie für die Grundlast zum nächsten Hochtarif zurückhalten. Über das **ⓘ** neben der Morgenreserve öffnest du die Erklärung, auch wenn die Option ausgeschaltet ist.

Den Mindest-SOC übernimmt Open HEMS aus der obersten aktuell passenden Regel **Batterie-Entladegrenze**. Der im Wechselrichter eingestellte Mindest-SOC wird nicht ausgelesen. Trage unter **Batterie** die nutzbare Kapazität ein. Zusätzlich braucht Open HEMS die PV-, Netz- und Batterieleistung, den Ladezustand und eine Stundenprognose unter **PV-Prognosen**.

1. Öffne die Regel unter **Regeln → Batterie-Betriebsart**. Wähle **Automatik** oder **Nur Entladen** und aktiviere **Morgenreserve für den Hochtarif**.
2. Wähle unter **Zeitfenster** entweder **Feste Uhrzeiten** oder **Tarifwechsel · NT → HT**. Die beiden Varianten sind unten beschrieben.
3. Wähle für eine Bedingung wie «mehr als 6 kW» die Quelle **PV-Spitzenleistung am Zieltag (kW)**. Sie verwendet die höchste prognostizierte Stundenmittelleistung. Für eine Grenze beim gesamten Tagesertrag gibt es **PV-Ertrag am Zieltag (kWh)**. Der Zieltag ist der Tag, an dem der HT beginnt. Er bleibt über Mitternacht gleich. Ersetze dafür eine bisherige feste «morgen»-Entität in der Regel. Bestehende Bedingungen werden beim Update beibehalten.
4. Ordne die Ausnahme über der NT-Regel **Nur Laden** ein. Prüfe die Vorschau und speichere. Sobald die Ausnahme endet, gilt wieder die nächste passende Betriebsart. Im HT kann z. B. **Automatik** die Batterie bis zur normalen Entladegrenze nutzen.

| Zeitfenster | Beginn und Ende der Freigabe | Beginn der Morgenreserve |
| --- | --- | --- |
| Feste Uhrzeiten | Zum Beispiel 21:00 bis 06:00 Uhr | Separat einstellbar, z. B. 07:00 Uhr. Die NT-Regel kann die Stunde davor überbrücken. |
| Tarifwechsel · NT → HT | Ab Beginn des NT bis zum ersten anschliessenden HT | Der tatsächliche HT-Beginn aus dem Tarifplan. Die Uhrzeitfelder entfallen. |

Bei **Tarifwechsel** brauchst du einen [VSE- oder Wochentarif mit eindeutigen Preisstufen](STROMTARIFE.md#hoch--und-niedertarif-als-regel-verwenden). Eine weitere NT-Bedingung ist überflüssig. Bestehende Bedingungen bleiben wirksam. Prüfe insbesondere separat erfasste Zeitbedingungen. Unterbrechungen im Tarifplan oder eine unbekannte Tarifstufe verhindern die Freigabe durch die Regel.

Bei Wil.Strom Basis kann der NT von Freitag 21:00 Uhr bis Montag 07:00 Uhr dauern. Die Vorschau zeigt während des NT den nächsten HT-Beginn mit Datum. Liegt erst eine Prognose für Samstag oder Sonntag vor, wartet die Regel auf die Stundenprognose für Montag. Sie prüft die Freigabe erneut, sobald die Daten vorliegen.

Open HEMS sucht ab dem HT-Beginn die erste Stunde, in der die prognostizierte PV-Leistung die berechnete Grundlast deckt. Bis dahin reserviert es den gesamten Grundbedarf. Was die PV vorher produziert, bleibt als zusätzlicher Puffer unberücksichtigt.

| Beispiel bei 10 kWh nutzbarer Kapazität und vollem Akku | Ergebnis |
| --- | --- |
| Verfügbar oberhalb der Entladegrenze von 20 % | 8 kWh |
| Grundlast von 07:00 bis 11:00 bei 500 W | 2 kWh Morgenreserve |
| Entladegrenze in der Nacht | 20 % + 20 Prozentpunkte = 40 % |
| Für die Nacht verfügbar | 8 kWh − 2 kWh = 6 kWh |

Die Vorschau und die aktive Regel zeigen die Berechnung mit den aktuellen Werten. Fehlen erforderliche Daten, erreicht die PV laut Prognose die Grundlast am Zieltag nie oder ist die Nachtgrenze erreicht, gibt die Regel keine Entladung frei. Die Morgenreserve ändert das Ladeziel und die dauerhafte Entladegrenze nicht.

## PV-Überschuss mit Ziel-SOC verteilen

Unter **Lasten → PV-Verbraucher hinzufügen** hinterlegst du Mindestleistung, Maximalleistung und Schrittweite einmal je Gerät. Unter **Regeln → PV-Überschussverteilung** wählst du die Geräte aus. Die Regel speichert ihre Kennungen und die optionale Priorität. Änderungen an den Leistungswerten gelten damit auch in der Regel. Die Zuordnung bleibt beim Umbenennen erhalten.

### Lasten einrichten

| Ansteuerung | Zuordnung in Home Assistant | Verhalten |
| --- | --- | --- |
| Nur planen | Kein Ausgang und keine Phasenmessung erforderlich | Zeigt eine Empfehlung, wenn keine steuerbare Last bereit ist. Ohne Maximalleistung gilt eine feste Stufe. |
| Feste Leistung | Schalter | Schaltet die hinterlegte Leistung als Ganzes. |
| Leistungsvorgabe | Zahlenwert in W | Gibt die grösste passende Stufe vor. |
| Ladestrom | Zahlenwert in A | Rechnet symmetrisch mit 230 V je gewählter Phase. Bei drei Phasen und 6–16 A ergeben sich 4’140 bis 11’040 W in Schritten von 690 W. |
| Netzmesswert | Vorzeichenbehafteter Zahlenwert in W | Das Gerät wählt seine Stufen selbst. Negative Werte bedeuten Einspeisung. |

Für jede steuerbare Last brauchst du die **gemessene Leistung des Geräts**, die genutzten Aussenleiter mit Maximalstrom und unter **Zuleitung** die zugehörigen Netzströme mit bestätigtem Vorzeichen. Ein Anforderungseingang kann z. B. ein angeschlossenes Fahrzeug melden. Der gemessene Gerätestrom je Phase erlaubt, den laufenden Strom aus der Belastung herauszurechnen. Sonst reserviert Open HEMS zusätzlich zum gemessenen Netzbezug den benötigten Strom. Bei symmetrischen Stromvorgaben begrenzt die knappste Phase den Sollwert.

Ein Zahlenwert genügt ohne Freigabeschalter, wenn das Gerät damit auch stoppen kann. Für Leistungs- und Stromvorgaben muss dafür 0 zulässig sein. Bei einer Wallbox mit einem Stellbereich ab 6 A brauchst du zusätzlich eine Freigabe. Prüfe Einheit, Grenzen, Auflösung und Rückmeldung der Entität. Verwende jeden Ausgang nur in einem Regler. Entferne eine vorhandene Zuordnung im bisherigen Wallbox-Regler, bevor du dieselben Ausgänge einer PV-Last zuordnest.

### Batterie und Regel einrichten

1. Ordne unter **Messungen** PV-Leistung, Netzleistung, Batterieleistung und SOC mit korrekten Vorzeichen zu. Unter **PV-Prognosen** kannst du mehrere Dachflächen kombinieren.
2. Ordne unter **Batterie** Betriebsart und Netzladefreigabe zu und speichere. Für die optimierte Planung hinterlege dort auch nutzbare Kapazität und maximale Ladeleistung.
3. Aktiviere die gewünschten Regeln für Lade- und Entladegrenze. Beispielsweise beginnt bei 78 % eine neue Ladephase bis 80 %.
4. Wähle in der **PV-Ladepriorität** Strategie und Planungsdaten. Die Prognosereserve reduziert die erwartete künftige Erzeugung. Lege eine **PV-Überschussverteilung** an. Ihre Leistungsreserve in W bleibt bei der Auswahl der Stufen frei.
5. Wähle mindestens eine Last. Prüfe die schreibgeschützte Regelvorschau. Erst mit **Steuerung durch PV-Regel erlauben** an der jeweiligen Last und der gespeicherten Zuordnung übernimmt Open HEMS deren Ausgänge. Beim Speichern kann der Regler direkt Befehle senden.

**Batterie schnellstmöglich laden** lässt Fronius mit dem verfügbaren PV-Überschuss laden. Bis zum Ziel nutzt eine Last nur die verbleibende Einspeisung, z. B. an der Ladeleistungsgrenze. Bei 15,79 kWh nutzbarer Kapazität, 44 % SOC, Ziel 80 % und 95 % Wirkungsgrad fehlen rund 5,98 kWh. Ab 11 Uhr mit 2 kW Überschuss ist das Ziel gegen 14 Uhr erreichbar. Danach kann eine Last mit 750-W-Stufen bei 50 W Reserve 1’500 W nutzen. Bei 500 W bleibt sie aus.

**Eigenverbrauch optimieren** kann eine ganze Stufe früher freigeben. Dazu schätzt Open HEMS bis zur Zielzeit pro Zeitabschnitt die nach Hausverbrauch und Ladegrenze nutzbare Energie. Die ersten fünf Minuten beruhen auf der aktuellen PV-Leistung. Für den Rest kommen Stundenwerte oder eine Tageslichtkurve aus der Ertragsprognose zum Einsatz. Nur ein späterer Überschuss unterhalb der kleinsten nutzbaren Stufe kann eine vorgezogene Ladung ersetzen. Die Energiereserve muss dafür mindestens fünf Minuten bzw. die längere Mindestlaufzeit abdecken. Die Prognose wird laufend neu bewertet. Bei fehlender Reserve, abgelaufener Zielzeit oder fehlender Prognose hat die Batterie Vorrang. Die Zielzeit ist eine Schätzung. Der Regler fordert keine Netzladung an.

### Auswahl und Rückmeldung

Pro Regel wird jeweils **eine** steuerbare Last bedient. Zuerst prüft Open HEMS Anforderung, Betriebsart, Sperren, Messwerte, Stellbereich und Stromreserve. Unter den geeigneten Lasten gilt die höhere Prioritätszahl. Bei gleicher oder fehlender Priorität gewinnt die grösste nutzbare Leistung in ganzen Stufen. Bei Gleichstand läuft das aktive Gerät weiter. Eine Mindestlaufzeit wirkt nur bei ausreichender Leistung und gültigen Freigaben. Bei einem Wechsel wartet Open HEMS auf Abschaltung, Leistungsrückgang und frische Netzströme. Zieht ein Gerät drei Minuten lang weniger als die Hälfte seiner Mindestleistung, pausiert es für fünf Minuten.

Die Leistungsbilanz zählt den gemessenen Verbrauch der laufenden Last einmal zurück. In der Ladephase gilt die tatsächliche Netzleistung. In Automatik gilt Netzleistung plus Batterieleistung mit Bezug und Entladung positiv. Ist die Batterie voll und ihre Leistung null, bleibt die Netzleistung. Bei 1’500 W Heizleistung, 500 W Batterieladung und 0 W am Netz erhält der Heizstab −500 W. Die 1’500 W sind im gemessenen Restwert bereits berücksichtigt.

Für **ASKOHEAT+** kannst du eine vorhandene Home-Assistant-Zahlenentität für [Load Feedin, Register 202](https://www.download.askoma.com/askofamily_plus/modbus/askoheat-modbus.html) verwenden. Aktiviere den passenden Gerätemodus und vermeide weitere Schreiber auf dem Messwert. Die Integration öffnet selbst keine Modbus-Verbindung. Änderungen überträgt sie im Regelzyklus von rund fünf Sekunden, unveränderte aktive Einspeisewerte spätestens nach rund 30 Sekunden. Beim Stoppen meldet sie einen positiven Bezug in Höhe der aufgerundeten Maximalleistung und schaltet einen zugewiesenen Freigabeschalter aus. Prüfe am Gerät, dass Heizung und eigene Abschaltung bei Kommunikationsausfall wie vorgesehen funktionieren.

Die Regel benötigt aktuelle Leistungs- und Phasenmessungen innerhalb von 15 Sekunden. PV-, Netz-, Batterie- und laufende Geräteleistung dürfen höchstens fünf Sekunden auseinanderliegen. Netzbezug oder Batterieentladung über der Leistungsreserve, fehlende Messwerte, Überlast und gesperrte Eingänge stoppen die PV-Freigabe. Die bestätigten Betriebsarten **Automatik** und **Nur Laden** erlauben die Verteilung. Bei aktivem Inselschutz pausiert sie auch bei unklarer Versorgung. Der Regler kann bei einer unterbrochenen Verbindung keine physische Abschaltung garantieren. **Systemübersicht → Batterie** zeigt die letzte Entscheidung und **Geräte und Messungen** die Rückmeldung der Ausgänge.

## Laststeuerung je Aussenleiter einrichten

- **Ein / Aus.** Gib für jeden benutzten Aussenleiter die Stromaufnahme an, die vor dem Einschalten reserviert werden muss. Verwende dafür den erwarteten Spitzenwert einschliesslich Anlaufstrom.
- **Symmetrisch.** Wähle den gemeinsamen Sollwert in A und den gemessenen Verbraucherstrom je benutztem Aussenleiter. Der kleinste verfügbare Strom bestimmt den gemeinsamen Sollwert.
- **Asymmetrisch.** Wähle den gemessenen Verbraucherstrom und einen unabhängigen A-Sollwert pro benutztem Aussenleiter. Unter **Zuleitung** müssen die Netzströme und Spannungen aller drei Aussenleiter und die zulässige Schieflast in VA hinterlegt sein.

Bei asymmetrischer Steuerung zeigt die Konfiguration eine Warnung und verlangt die Bestätigung der physischen Zuordnung. L1 am Netz-Messpunkt, L1 an der Verbrauchermessung und der Sollwert für L1 am Verbraucher müssen denselben Aussenleiter betreffen. Dasselbe gilt für L2 und L3. Änderst du die Zuordnung unter **Zuleitung**, bestätigst du sie vor dem Speichern für jede betroffene Last direkt in diesem Reiter.

Verwende pro Phase einen tatsächlichen, zeitnah aktualisierten Messwert. Open HEMS prüft die Struktur und Aktualität der Zuordnung. Die physische Zuordnung ist an der Anlage zu verifizieren. Der Schieflastvergleich verwendet die aus Netzstrom und Spannung ermittelten Phasenwerte. Werden erforderliche Werte ungültig oder überschreitet der Vorschlag die eingestellten Grenzen, wird der Verbraucher pausiert. Bei Kommunikationsausfall muss die Ladeeinrichtung vor Ort auf einen sicheren Wert begrenzen oder stoppen. [WV-CH 2025, Kapitel 1.6](https://www.strom.ch/de/media/13359/download#page=11) · [Kapitel 12.1](https://www.strom.ch/de/media/13359/download#page=41)

Die Messpunkte und Ausgänge des bestehenden Wallbox-Reglers stehen unter **Lasten → Bestehenden Wallbox-Regler konfigurieren**. Wähle unter **Regeln → Last schalten** das Ziel **Ladestation**, um die Ladefreigabe zu programmieren. Zum Wechsel auf ein neues Lastprofil entferne die bisherige Ladestationsregel und ordne Schalter und Sollwert dem neuen Profil zu.

## Tarif und Wirkungsgrad

Unter **Batterie → Akkurestlaufzeit** kannst du für Batterie und Wechselrichter unabhängig zwischen statischen Werten und Messungen wechseln. Für eine DC-seitig gemessene Batterie wählst du **Dynamisch · Batteriezyklus** und die gespeicherte Zyklusformel. [Wirkungsgrade für die Akkurestlaufzeit](WIRKUNGSGRAD.md#wirkungsgrade-für-die-akkurestlaufzeit) erklärt die Auswahl der Messseiten und die Ersatzwerte.

Ein Wochentarif kann beispielsweise montags von 00:00 bis 06:00, 06:00 bis 21:00 und 21:00 bis 24:00 unterschiedliche Preise haben. Die Intervalle eines Tages dürfen sich nicht überschneiden. Preisregeln werten das aktuelle Intervall aus. Für die Planung des günstigsten zusammenhängenden Fensters braucht der betreffende Tag eine vollständige Abdeckung. Bei einer API zeigt **API prüfen** die Zahl der eingelesenen Intervalle und den Preis für den aktuellen Zeitpunkt. Das JSON-Format beschreibt die [Lastmanagement-Anleitung](LASTMANAGEMENT.md#preisquelle-anbinden).

Unter **Wirkungsgrad** kannst du frei zusammengesetzte Formeln speichern. Die Bausteine lassen sich per Ziehen oder mit den Pfeilen verschieben. Wähle für eine Messung die Dauer, die SOC-Differenz oder die festen SOC-Grenzen und pro Entität die Auswertung. Bei **Batteriezyklus** zählen Laden und Entladen getrennt bis zur eingestellten SOC-Differenz. Die Vorlage verwendet standardmässig 10 Prozentpunkte je Richtung. Im Editor siehst du den Status und das letzte Ergebnis. Die [Anleitung für freie Formeln](WIRKUNGSGRAD.md) erklärt Einheiten, Rechenbeispiele und die Migration ab 0.12.0.

Bestehende Einträge und Optionen aus 0.5.1 werden übernommen. Die Zusammenstellung der Gerätegruppen, neue Regeln und asymmetrische Lastregler richtest du bei Bedarf ein.
