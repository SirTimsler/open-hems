# Schweizer Stromtarife importieren

Öffne nach dem Update **Open HEMS → Konfiguration → Stromtarife** und wähle **JSON / VSE-Standard**. Verwende einen öffentlichen HTTPS-Link direkt auf die Tarifdatei. Die Formate «Manuelle Tariferfassung», «HTTPS-API» und «Home-Assistant-Tarifsensor» bleiben verfügbar.

## Technische Betriebe Wil einrichten

1. Gib bei der JSON-URL den [TBW-Tariflink für 2026 und 2027](https://www.tb-wil.ch/tarife/Strompreise%202026%2B2027_JSON-Dateiformat.json) ein und wähle **Verbindung testen**.
2. Wähle die Energielieferung deines Vertrags, zum Beispiel **Wil.Strom Energie** für das Preismodell Basis. Prüfe in **Preiskomponenten und Abgaben** die zugeordneten Netz-, Mess- und Abgabentarife. Wähle Gemeinde oder Kanton, wenn der Versorger mehrere Möglichkeiten veröffentlicht.
3. Setze die MWST der publizierten Preise auf **MWST enthalten**. Die TBW-Datei enthält Bruttowerte. Lass die separat ausgewiesenen Zuschläge bei TBW in der Berechnung.
4. Speichere. Der erste Import läuft beim Aktivieren, danach standardmässig alle 24 Stunden. **Jetzt aktualisieren** lädt die gespeicherte Quelle sofort. Der Verbindungstest prüft den Entwurf. Die Steuerung verwendet den gespeicherten Tarif.

| Wil.Strom Basis inkl. MWST | 2026 | 2027 |
| --- | ---: | ---: |
| Winter, Hochtarif | 35.18 Rp./kWh | 33.13 Rp./kWh |
| Winter, Niedertarif | 30.85 Rp./kWh | 28.80 Rp./kWh |
| Sommer, Hochtarif | 30.85 Rp./kWh | 27.95 Rp./kWh |
| Sommer, Niedertarif | 23.28 Rp./kWh | 20.37 Rp./kWh |
| Grundpreis und Messung | 12.98 CHF/Monat | 12.98 CHF/Monat |

Die Testwerte entsprechen der Summe der Arbeitspreise für Energie, Netz und publizierte Abgaben. [TBW-Preisblatt 2026](https://www.tb-wil.ch/wp-content/uploads/Downloads/Strom/Produkte-und-Preise/Preisliste-Strom-Basis-2026.pdf) · [TBW-Preisblatt 2027](https://www.tb-wil.ch/wp-content/uploads/Downloads/Strom/Produkte-und-Preise/Preisliste-Strom-Basis-2027.pdf)

## Dateiformat und Preiskomponenten

Der Import unterstützt `TariffSubmission` gemäss VSE-Tarifdefinition 1.0.1 (OpenAPI 3.0.3). Er berechnet Einheitstarife und zeitabhängige Tarife anhand der Datums-, Monats-, Wochentags- und Uhrzeitfelder. Preise und Tarifjahre werden anhand der Schweizer Zeit ausgewertet. Beide Vorkommen der wiederholten Stunde im Herbst werden der lokalen Tarifzeit zugeordnet.

Gleich teure, überlappende Intervalle derselben Komponente werden zusammengeführt. Lücken und widersprüchliche Überschneidungen in publizierten Zeitplänen werden gemeldet. Das Tagesende `23:59` und die Mitternachtskonvention `00:00` werden in Folgeintervalle umgesetzt. Fehlende Preise bleiben unverfügbar.

- Bei Preisen exklusive MWST wählst du **MWST ergänzen** und trägst den publizierten MWST-Satz ein. Bei gemischter oder unklarer Steuerbasis prüfe die Unterlagen vor der Freigabe.
- Ein vollständiger Gesamtpreis benötigt Energie, Netznutzung und die zutreffenden Abgaben. Wenn die Abgaben bereits enthalten sind oder entfallen, bestätige das in der Komponentenauswahl. Bei mehreren Gemeinden lässt sich, falls gemäss Vertrag zutreffend, «Keine Gemeindeabgabe» auswählen.
- Ausgewiesene Grund- und Messgebühren sowie Leistungs- und Blindenergiepreise werden separat in ihrer publizierten Einheit angezeigt. Zur Berechnung der Verrechnungsleistung braucht es zusätzlich den Abrechnungszeitraum, die Tarifregel und geeignete Leistungsmesswerte.
- Ein dynamischer Verweis kann Preisintervalle im Open-HEMS-Format (`prices` mit `start`, `end` und `price`) oder im MTD-Format mit `start_timestamp`, `end_timestamp` und einer passenden `grid`- oder `electricity`-Komponente liefern. Die MTD-Netzkomponente wurde mit Groupe E Vario v2 geprüft. Die Berechnung verwendet die passende Einzelkomponente. Bei einer externen Domain prüfst und bestätigst du die dynamische URL in den erweiterten Einstellungen.
- Für die Rücklieferung kann eine separate HTTPS-Quelle im Open-HEMS-Intervallformat verwendet werden. Die TBW-Datei enthält keinen Rückliefertarif. In **Energiekosten** kannst du importierte Rücklieferpreise aktivieren und bei Bedarf einen manuellen Ersatzwert hinterlegen. Ein ausdrücklich eingetragener Nullpreis ist zulässig.

[VSE-Tarifdefinition](https://tariffconverter.strom.ch/ch-electricity-tariffs-openapi.yml) · [VSE-FAQ](https://www.strom.ch/de/media/15523/download) · [Groupe E Vario](https://www.groupe-e.ch/de/sites/default/files/download-items/groupe-e-vario-dynamischer-tarif-option.pdf)

## Hoch- und Niedertarif als Regel verwenden

Bei Batterieregeln kannst du unter **Zeitfenster** zwischen festen Uhrzeiten und Tarifwechseln wählen. **NT → HT** gilt ab Beginn des Niedertarifs bis zum Wechsel in den Hochtarif. **HT → NT** gilt entsprechend während des Hochtarifs. Das Zeitfenster schränkt die gesamte Regel unabhängig von ihrer Bedingungslogik ein. Bei aktiver [Morgenreserve](KONFIGURATION.md#morgenreserve-für-den-hochtarif) steht für Tarifwechsel nur **NT → HT** zur Wahl. Ein saisonaler Preiswechsel innerhalb derselben Tarifstufe beendet das Zeitfenster nicht.

Wähle in der Regel **Bedingung hinzufügen → Tarifstufe → Gleich → Niedertarif** oder **Hochtarif**. Bei einem VSE-Tarif mit zwei eindeutigen Preisstufen wertet Open HEMS das gültige Monats- und Wochenprofil aus. Damit gilt die gleiche Regel im Sommer und Winter und am Wochenende. Ein manueller Wochentarif mit genau zwei Preisen wird ebenfalls unterstützt. Bei Einheitstarifen, dynamischen Preisen und mehrdeutigen Plänen bleibt die Tarifstufe unbekannt. Für diese Quellen kannst du den Preis oder das günstige Tariffenster als Bedingung wählen.

Bestehende Schalter der Tarif-Schaltgruppe erscheinen nach dem Update als Lasten mit Regeln für das günstige Tariffenster. Sie starten mit der bisherigen Gruppenreserve je Schalter, einzeln nach Prüfung der Strommessung. Die bisherige Ladefreigabe der Ladestation erscheint ebenfalls unter **Regeln**.

## Betrieb und Kostenrechnung

Die Tarifübersicht zeigt Quelle, Gültigkeit, die Preisbestandteile, den nächsten Wechsel, die bekannten Tiefst- und Höchstpreise der nächsten 24 Stunden sowie den Verlauf der nächsten 72 Stunden. Zeitlich direkt anschliessende Abschnitte mit gleichem Preis und gleichen Preisbestandteilen gehören zur selben Tarifperiode. Bei einem Preiswechsel siehst du die neue Tarifstufe und bei positivem Ausgangspreis die prozentuale Änderung.

Die günstigste Periode ist der erste Abschnitt mit dem tiefsten bekannten Preis der nächsten 24 Stunden. Läuft sie bereits, zeigt die Kachel die Restdauer. Die Periode reicht bis zum tatsächlichen Wechsel oder zum Ende der verfügbaren Daten, auch über Mitternacht und das Diagramm hinaus. Bei Wil.Strom Basis ist das üblicherweise von Freitag 21:00 Uhr bis Montag 07:00 Uhr. Fehlende Prognoseintervalle bleiben im Verlauf offen. Der aktuelle Gesamtbezugspreis, Rücklieferpreis, nächste Tarifwechsel und Quellenstatus sind auch als Home-Assistant-Entitäten verfügbar. Ladeplanung, Regeln und preisabhängige Steuerungen laufen in Open HEMS.

Bei Ausfällen verwendet Open HEMS die gespeicherten Preise innerhalb ihrer veröffentlichten Gültigkeit. Gibt es keine gültigen Preise, kann ein manueller Bezugspreis für Preisgrenzen und die Kostenrechnung dienen. Die automatische Wahl eines günstigen Zeitfensters setzt vollständige Preisintervalle voraus. Ohne einen verwendbaren Preis bleibt die preisabhängige Steuerung gesperrt. Schutz- und PV-Regeln mit eigenen Bedingungen arbeiten weiter.

Open HEMS warnt bei einer ablaufenden Gültigkeit oder wenn im Herbst das Folgejahr fehlt. Bei einer abgelaufenen oder nicht erreichbaren Quelle kann eine abweichende eindeutige Adresse aus dem ElCom-Verzeichnis angezeigt werden. Vor dem Speichern wird die Netzbetreiber-ID der neuen Datei geprüft. Wenn ein Tarifname über den Jahreswechsel geändert wird, überprüfe die Komponenten erneut. [ElCom-Verzeichnis](https://www.elcom.admin.ch/de/tarifdaten-und-visualisierungen)

Tarifrevisionen werden mit dem Aktivierungszeitpunkt gespeichert. Bereits abgerechnete Beträge bleiben bei Preisänderungen erhalten. Die Kostenrechnung beginnt mit den verfügbaren Zählermessungen. Wenn ein kumulierter Zähler einen Preiswechsel überspannt, wird die Differenz zeitanteilig auf die gültigen Intervalle verteilt und als Schätzung ausgewiesen. [Energiekosten und Ersparnis](ENERGIEKOSTEN.md)
