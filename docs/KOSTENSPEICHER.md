# Kostenhistorie speichern und wiederherstellen

Open HEMS führt pro Eintrag eine lokale SQLite-Datenbank für die Energiekosten. Der normale Steuerungstakt bleibt bei fünf Sekunden. Eine Änderung startet eine Wartezeit von höchstens fünf Minuten bis zum Speichern. Weitere Messwerte verschieben diesen Termin nicht. Beim geordneten Beenden oder Neuladen sichert die Integration ausstehende Daten.

## Vor dem Update

Erstelle eine vollständige Home-Assistant-Sicherung und bewahre sie ausserhalb der Anlage auf. Bei der ersten Einrichtung nach dem Update braucht Open HEMS vorübergehend Platz für die bestehende Kostenhistorie und die neue Datenbank. Die Übernahme erfolgt automatisch und erfordert keine neue Konfiguration.

Der Eintrag mit der Kennung `<id>` verwendet im Home-Assistant-Konfigurationsordner die folgenden Dateien.

| Datei in `.storage/` | Zweck |
| --- | --- |
| `open_hems.<id>.energy_costs.sqlite` | Aktuelle Kostenhistorie einschliesslich Diagnose und Vergleichsbatterie |
| `open_hems.<id>.energy_costs.previous` | Unveränderter Stand der bisherigen JSON-Datei zum Zeitpunkt der Übernahme, sofern vorhanden |
| `open_hems.<id>.energy_costs.active` | Kennzeichnung der abgeschlossenen Umstellung. Sie verhindert eine automatische Neuinitialisierung bei verlorener Datenbank. |
| `open_hems.<id>.energy_costs.building` | Vorläufige Datenbank während der Migration |

Die Übernahme liest die gesamte bisherige Ablage samt Minutenwerten, ausstehenden Lastvergleichen und Regeldaten. Open HEMS vergleicht den zurückgelesenen Inhalt vor der Aktivierung mit der Quelle. Erst danach wird die bisherige JSON-Datei umbenannt. Die Migrationskopie wird beim nächsten Start oder Neuladen nach Ablauf von 14 Tagen entfernt. Beim Entfernen der Integration wird auch die zugehörige Historie dieses Eintrags entfernt.

## Was gespeichert wird

- Eine Transaktion umfasst geänderte Tageswerte, Messflüsse, den Stand der Vergleichsbatterie und die zugehörigen Diagnosedaten. Die Speicherung verwendet absolute Werte. Dadurch kann ein fehlgeschlagener Vorgang beim nächsten Versuch keinen Betrag doppelt addieren.
- Die Tageswerte und Monatsarchive folgen den bisherigen Fristen. Beim täglichen Bereinigen bleiben vier Tage an Minutenwerten für verspätete Lastvergleiche erhalten. Bis zum nächsten Bereinigen kommen neue Minuten hinzu.
- Die [Ursachenanalyse und Regelsimulation](ENERGIEKOSTEN.md#ursachenanalyse) nutzen maximal 14 × 24 Stunden an Detaildaten. Historische Regelversionen können von mehreren Abschnitten gemeinsam verwendet werden. Beim Öffnen werden die Daten für den angefragten Zeitraum mit noch ungesicherten Messungen zusammengeführt.
- Der manuelle [Kostenexport](KONFIGURATION.md) bleibt kompatibel. Beim Einlesen ersetzt er die bisherigen Summen samt Vergleichsstand. Er enthält weder den kurzfristigen Korrekturpuffer noch die Detailhistorie für Regelsimulationen. Diese beginnen nach dem Import neu.

### ZIP-Sicherung

Die [Sicherung mit Analyse](KONFIGURATION.md#umzug-auf-eine-neue-home-assistant-installation) enthält auch die Detailhistorie. Open HEMS ergänzt den gespeicherten Stand für den Export um die vorgemerkten Änderungen und überträgt die Daten in Blöcken. Historische Regeln bleiben über ihre Kennungen verknüpft. Die normale inkrementelle Speicherung bleibt unverändert.

Der Import baut zunächst eine temporäre Datenbank aus geprüften Datensätzen auf. Beim Speichern werden ausgewählte Kosten- und Protokolldaten gemeinsam in einer SQLite-Transaktion ersetzt. Die HA-Konfiguration und die Lerndaten verwenden weiterhin eigene Speicher. Eine ZIP-Sicherung ersetzt daher keine vollständige Home-Assistant-Sicherung für den Fall eines Stromausfalls während des Imports.

## Bei einer Störung

Bei einem Stromausfall kann das noch ungesicherte Intervall fehlen. Eine abgebrochene SQLite-Transaktion wird beim erneuten Öffnen verworfen. Bei Schreibfehlern meldet Home Assistant eine Störung und Open HEMS versucht die Sicherung erneut. Ausstehende Werte bleiben im Rahmen der Aufbewahrungsfristen im Arbeitsspeicher. Prüfe den freien Speicherplatz vor einem Neustart. Ein Neustart während der Störung kann die ungesicherten Änderungen verlieren.

Bei einer unlesbaren oder fehlenden aktiven Datenbank pausiert die Kostenerfassung. Die Gerätesteuerung bleibt unabhängig davon in Betrieb. Sichere den aktuellen Zustand, prüfe die Meldung und stelle bei Bedarf eine vollständige Sicherung wieder her. Die frühere Migrationskopie enthält keine Buchungen seit der Umstellung. Entferne die Kennzeichnung der Umstellung nicht einzeln.

## Rückkehr zur Version vor der Umstellung

Eine vollständige Sicherung stellt den Stand zum Sicherungszeitpunkt wieder her. Für die Rückkehr mit den neueren Buchungen steht zusätzlich ein Offline-Export bereit.

1. Home Assistant geordnet stoppen. Den gesamten Konfigurationsordner einschliesslich `.storage` sichern. Mit einer Kopie des Ordners auf einem Rechner mit Python 3.13 oder 3.14 arbeiten.
2. Einen separaten leeren Zielordner anlegen. Im kopierten Konfigurationsordner das mitgelieferte Skript ausführen. Die Eintragskennung und den Zielordner anpassen.

```sh
python3 custom_components/open_hems/cost_database.py \
  .storage/open_hems.EINTRAGS_ID.energy_costs.sqlite \
  /pfad/zum/leeren-zielordner
```

3. Das Skript liest alle gespeicherten Datensätze, rekonstruiert die bisherige interne JSON-Datei, überprüft den Inhalt und gibt den Pfad aus. Es überschreibt keine vorhandene Zieldatei. Bei einem Fehler die bisherige Installation unverändert lassen.
4. Vor dem Start der älteren Integration die SQLite-Datei samt eventuellen Neben-, Markierungs- und Sicherungsdateien dieses Eintrags aus `.storage` in einen separaten Sicherungsordner verschieben. Die geprüfte Datei unter ihrem ausgegebenen Namen `open_hems.<id>.energy_costs` in `.storage` übernehmen. Zugriffsrechte und Eigentümer wie bei den übrigen Dateien in diesem Ordner setzen.
5. Die zum Stand vor der Umstellung passende Integration installieren und Home Assistant starten. Messbeginn, beide Ersparniswerte und den letzten vollständigen Monat vergleichen. Die Sicherungen bis zum Abschluss der Prüfung aufbewahren. Bei einer erneuten Aktualisierung wird die dann aktuelle JSON-Datei übernommen.

## Vergleichsmessung

Der Linux-Test verwendet Home Assistant Core mit simulierten Werten für zwei PV-Anteile, 15,8 kWh Kapazität und vier passende Batterieregeln. Er vergleicht die reine Batterieauswertung und die Variante mit zusätzlichem Minutenpuffer für eine konfigurierte Last. Einen tatsächlich verschobenen Start über einen Neustart hinweg prüft die separate Testsuite.

14 Tage mit Minutenmessungen und 386 weitere Tageswerte bilden den Ausgangsbestand. Der folgende Testtag hat 17’280 Messschritte im Fünf-Sekunden-Takt, zwei Bezugspreise und 288 explizite Speichervorgänge. Der Test zählt die vom Prozess geschriebenen Bytes über den Linux-Zähler `wchar` für jeden Speichervorgang einschliesslich temporärer Dateien und SQLite-Journal. Die einmalige Migration wird getrennt erfasst. Das Messverfahren erfasst keine tatsächlichen Schreibvorgänge des Flash-Controllers, keine Recorder-Daten und kein Betriebsprotokoll.

Die CPU-Zeit gilt für Kostenberechnung und kumulierte Werte pro Messschritt. Die Zeit auf dem Hauptthread beim Speichern wird separat gemessen. Die Speicherwerte stammen aus Python-Allokationen während eines normalen Neustarts nach abgeschlossener Migration. Die Laufzeiten der Simulation beinhalten den Datenabruf. Die Messung erfolgt auf x86-64 mit temporärem Dateisystem. Die tatsächlichen Zeiten auf einem Raspberry Pi können abweichen.

### Home Assistant Core 2026.11.3

| Messwert | Batterie JSON | Batterie SQLite | Mit Last JSON | Mit Last SQLite |
| --- | ---: | ---: | ---: | ---: |
| Schreibvolumen in MB pro Testtag | 3090,71 | 18,05 | 4132,61 | 19,68 |
| Speicher nach Neustart in MiB | 18,03 | 3,74 | 24,24 | 13,25 |
| Speicherspitze beim Neustart in MiB | 150,12 | 3,76 | 196,23 | 13,27 |
| CPU pro Messschritt in ms, Mittelwert | 1,51 | 1,43 | 1,82 | 1,16 |
| CPU pro Messschritt in ms, 95. Perzentil | 4,30 | 3,71 | 4,88 | 2,70 |
| CPU des Hauptthreads pro Sicherung in ms | 24,68 | 1,62 | 48,64 | 1,94 |
| Gesamtdauer pro Sicherung in ms | 31,93 | 4,31 | 64,42 | 4,71 |
| Simulation eines Tages in s | 0,49 | 0,38 | 0,34 | 0,44 |
| Simulation über 14 Tage in s | 5,79 | 6,23 | 4,59 | 3,07 |

Das tägliche Schreibvolumen sank um **99,42 %** und **99,52 %**. Bei der einmaligen Übernahme wurden 6,26 MB bzw. 8,28 MB geschrieben.

### Home Assistant Core 2025.12.5

| Messwert | Batterie JSON | Batterie SQLite | Mit Last JSON | Mit Last SQLite |
| --- | ---: | ---: | ---: | ---: |
| Schreibvolumen in MB pro Testtag | 3090,71 | 18,14 | 4132,61 | 20,43 |
| Speicher nach Neustart in MiB | 18,64 | 3,74 | 24,85 | 13,25 |
| Speicherspitze beim Neustart in MiB | 150,60 | 3,76 | 196,71 | 13,27 |
| CPU pro Messschritt in ms, Mittelwert | 1,27 | 1,80 | 1,25 | 2,05 |
| CPU pro Messschritt in ms, 95. Perzentil | 2,93 | 4,71 | 2,97 | 5,53 |
| CPU des Hauptthreads pro Sicherung in ms | 27,22 | 2,10 | 39,11 | 2,47 |
| Gesamtdauer pro Sicherung in ms | 33,79 | 4,96 | 46,51 | 5,72 |
| Simulation eines Tages in s | 0,19 | 0,44 | 0,30 | 0,25 |
| Simulation über 14 Tage in s | 3,12 | 7,70 | 4,18 | 4,84 |

Das tägliche Schreibvolumen sank um **99,41 %** und **99,51 %**. Bei der einmaligen Übernahme wurden 6,26 MB bzw. 8,28 MB geschrieben.

Die Messzeiten einzelner Durchläufe schwanken mit der Systemlast. Während eines Teils der Messungen liefen auch Browsertests. Unter Core 2025.12.5 benötigten die laufende Berechnung und die 14-Tage-Simulation in diesem Test mehr Zeit als zuvor. Beim Abruf der Simulation kommen jetzt Datenbankzugriffe hinzu. Der zeitliche Vorteil liegt vor allem beim regelmässigen Speichern. Die RAM-Werte umfassen weder den einmaligen Import der alten JSON-Datei noch eine laufende Simulation.

### Messung wiederholen

Im eingerichteten Test-Virtualenv aus dem Repository-Stamm ausführen. Für einen Versionsvergleich dasselbe Testprogramm in einer separaten Arbeitskopie des Ausgangsstands verwenden.

```sh
git worktree add --detach ../open-hems-referenz 8b74ce875b0c1723f2114301551765c66ccb3d71
cp tests/benchmark_costs.py ../open-hems-referenz/tests/
(cd ../open-hems-referenz && python -m tests.benchmark_costs) > vorher.jsonl
python -m tests.benchmark_costs > nachher.jsonl
python -m tests.benchmark_costs --check vorher.jsonl nachher.jsonl
```

Die Prüfung verlangt für beide Szenarien mindestens 95 % weniger geschriebene Bytes sowie gleiche kumulierte Werte und Simulationsbeträge. Sie vergleicht zusätzlich Prüfsummen über Kostenexport, Monatsauswertung und vollständige Viertelstundendaten einschliesslich der Regelversionen.
