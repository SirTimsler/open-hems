# Open HEMS

<img src="https://raw.githubusercontent.com/SirTimsler/open-hems/main/custom_components/open_hems/brand/icon.png" width="96" height="96" alt="Open-HEMS-Symbol">

![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Integration-1876ae)
![HACS](https://img.shields.io/badge/HACS-Integration-414b59)
![Schweiz](https://img.shields.io/badge/Fokus-Schweiz-c92832)
![KI-entwickelt](https://img.shields.io/badge/Code-KI--entwickelt-414b59)

Open HEMS ist ein offenes und herstellerunabhängig konzipiertes Heimenergiemanagementsystem (Home Energy Management System) für Home Assistant. Es verbindet Energieproduktion, Energiespeicherung und Energieverbrauch miteinander und ermöglicht einen intelligenten, wirtschaftlichen und netzdienlichen Betrieb elektrischer Anlagen. Die Integration überwacht die Photovoltaikproduktion, Batterieleistung und den Energiefluss am Netzanschluss. Sie steuert geeignete flexible Verbraucher sowie Ladestationen anhand der konfigurierten Regeln, der verfügbaren Stromstärke und der Stromtarife.

**Für die Schweiz entwickelt:** Open HEMS wurde in erster Linie für den Einsatz in der Schweiz ausgelegt. Besondere Berücksichtigung finden Schweizer Stromtarife, der maschinenlesbare Tarifstandard des Verbands Schweizerischer Elektrizitätsunternehmen (VSE), Energiekosten in CHF sowie die Überwachung der einzelnen Phasen am Netzanschluss. Ein Einsatz in anderen Ländern ist grundsätzlich möglich, sofern die jeweiligen technischen und tariflichen Voraussetzungen erfüllt sind.

**Hinweis zur KI-Entwicklung:** Der Programmcode von Open HEMS wurde mithilfe künstlicher Intelligenz (KI) erstellt. Trotz sorgfältiger Weiterentwicklung können Fehler nicht ausgeschlossen werden. Die Konfiguration und das Verhalten der Integration müssen vor dem produktiven Einsatz überprüft werden. Open HEMS ersetzt keine vorgeschriebenen elektrischen Schutz- und Sicherheitseinrichtungen.

[Systemanforderungen](#systemanforderungen) · [Anleitung](docs/ANLEITUNG.md) · [Änderungsprotokoll](CHANGELOG.md) · [Mitwirken](CONTRIBUTING.md)

## Systemanforderungen

Open HEMS läuft als Integration im Home-Assistant-Prozess. Plane Prozessor, Arbeitsspeicher und Speicherplatz für Home Assistant und die übrigen installierten Dienste gemeinsam.

| Bereich | Voraussetzung oder Richtwert |
| --- | --- |
| Home Assistant | **Home Assistant Core 2025.12.5 oder neuer.** Installation über den integrierten Marketplace, über HACS oder manuell. |
| Raspberry Pi | Home Assistant empfiehlt für Home Assistant OS einen **Raspberry Pi 4 oder 5 mit mindestens 2 GB RAM**. Die 2 GB beziehen sich auf das gesamte System. [Offizielle Installationsanleitung](https://www.home-assistant.io/installation/raspberrypi/) |
| Speicherplatz | Für Home Assistant OS auf dem Raspberry Pi empfiehlt Home Assistant eine microSD-Karte mit **mindestens 32 GB**. Der Platzbedarf wächst unter anderem mit der Recorder-Messhistorie und den Sicherungen. [Offizielle Installationsanleitung](https://www.home-assistant.io/installation/raspberrypi/) |

### Ressourcenbedarf der Kostenrechnung

Open HEMS speichert die Kostenhistorie vor Ort in SQLite. Im Test mit vier Batterieregeln sank das tägliche Schreibvolumen der Kostenablage um **über 99 %**. Die Regelsimulation lädt die Messabschnitte für den gewählten Zeitraum beim Öffnen der Auswertung.

| Messung mit Home Assistant Core 2026.11.3 | Batterie | Batterie mit zusätzlichem Lastvergleich |
| --- | ---: | ---: |
| Geschrieben pro Testtag, bisherige JSON-Datei | 3,09 GB | 4,13 GB |
| Geschrieben pro Testtag, SQLite | 18,05 MB | 19,68 MB |
| Python-Speicher für die geladene Kostenhistorie | 3,74 MiB | 13,25 MiB |
| Mittlere CPU-Zeit für Kostenberechnung und kumulierte Werte je fünf Sekunden | 1,43 ms | 1,16 ms |

Der Test umfasst 401 Tageswerte und 14 Tage Detaildaten auf einem x86-64-Testsystem. Die Werte betreffen die Kostenrechnung allein. Weitere Komponenten, Recorder, Betriebsprotokoll, Sicherungen und manuell gestartete Simulationen benötigen zusätzliche Ressourcen. Die [Messanleitung und Hinweise zur Datenübernahme](docs/KOSTENSPEICHER.md) beschreiben beide geprüften Home-Assistant-Versionen sowie die Rückkehr zur früheren Ablage.

## Warum ein Energiemanagementsystem (EMS)?

Mit dem Ausbau erneuerbarer Energien, der zunehmenden Elektromobilität und dem Einsatz von Wärmepumpen verändern sich die Anforderungen an unsere Stromnetze. Während früher die Stromproduktion weitgehend dem Verbrauch angepasst wurde, muss heute zunehmend auch der Verbrauch an die verfügbare Produktion angepasst werden.

Ein Energiemanagementsystem (EMS) übernimmt diese Aufgabe auf lokaler Ebene. Es verknüpft Energieproduktion, Energiespeicherung und Energieverbrauch miteinander und ermöglicht einen bedarfsgerechten, wirtschaftlichen und netzdienlichen Betrieb.

### Gleichgewicht zwischen Produktion und Verbrauch

Im Stromnetz müssen Produktion und Verbrauch unter Berücksichtigung von Speichern, Verlusten und Netzaustausch laufend im Gleichgewicht gehalten werden. Photovoltaikanlagen produzieren jedoch abhängig von Tageszeit, Jahreszeit und Wetter unterschiedlich viel Energie.

Werden flexible Verbraucher gezielt zu Zeiten hoher Stromproduktion betrieben, kann die vorhandene Energie effizienter genutzt werden. Dadurch lassen sich sowohl der Netzbezug als auch hohe Einspeisespitzen reduzieren.

### Peak Shaving – Reduktion von Leistungsspitzen

Als Peak Shaving bezeichnet man die gezielte Reduktion kurzfristiger Leistungsspitzen.

Werden beispielsweise eine Wärmepumpe, eine Ladestation und ein Elektroboiler gleichzeitig betrieben, kann eine hohe Belastung des Netzanschlusses entstehen. Ein Energiemanagementsystem erkennt solche Situationen und kann geeignete Verbraucher zeitlich verschieben, deren Leistung reduzieren oder einen Batteriespeicher gezielt einsetzen.

![Peak Shaving – Leistungsspitzen werden zeitlich verteilt](https://raw.githubusercontent.com/SirTimsler/open-hems/main/docs/images/peak_shaving.png)

*Schematische Darstellung: Die oberhalb der Leistungsgrenze liegende Last wird bei zeitlich verschiebbaren Verbrauchern unterhalb der Grenze verteilt. Die Flächen sind illustrativ und nicht massstabgetreu.*

Dadurch ergeben sich verschiedene Vorteile:

- Entlastung des öffentlichen Stromnetzes, insbesondere bei lokal wirksamer Laststeuerung
- Reduktion der Belastung von Leitungen und Transformatoren
- Vermeidung von Überlastungen des Hausanschlusses durch geeignetes Lastmanagement
- Bessere Ausnutzung der bestehenden Netzinfrastruktur
- Reduktion leistungsabhängiger Netzkosten, sofern solche verrechnet werden

### Load Shifting – Zeitliche Verschiebung des Verbrauchs

Beim Load Shifting werden flexible Verbraucher gezielt zu einem energetisch oder wirtschaftlich günstigeren Zeitpunkt betrieben.

So kann beispielsweise ein Elektrofahrzeug während hoher PV-Produktion oder während eines günstigen Stromtarifs geladen werden.

![Load Shifting – Verbrauch zeitlich verschieben](https://raw.githubusercontent.com/SirTimsler/open-hems/main/docs/images/load_shifting.png)

Im Gegensatz zum Peak Shaving steht dabei nicht primär die Begrenzung der maximalen Leistung, sondern die zeitliche Optimierung des Energieverbrauchs im Vordergrund.

### Optimierung des Eigenverbrauchs

Selbst produzierte Energie soll möglichst sinnvoll vor Ort genutzt werden. Ein EMS koordiniert dazu die Photovoltaikanlage, den Batteriespeicher und die steuerbaren Verbraucher.

Dabei ist ein möglichst hoher Eigenverbrauch nicht zwangsläufig das wirtschaftlich beste Ergebnis. Stromtarife, Einspeisevergütungen, Umwandlungsverluste und die Alterung des Batteriespeichers müssen ebenfalls berücksichtigt werden.

### Netzsymmetrie und intelligentes Lastmanagement

Neben der Gesamtleistung spielt auch die Belastung der einzelnen Aussenleiter L1, L2 und L3 eine wichtige Rolle.

![Netzsymmetrie – ungleichmässige und ausgeglichene Phasenbelastung](https://raw.githubusercontent.com/SirTimsler/open-hems/main/docs/images/netzsymmetrie.png)

Durch die Überwachung der einzelnen Phasen können asymmetrische Belastungen erkannt und bei geeigneten Verbrauchern durch gezielte Steuerung reduziert werden.

### Dynamische Stromtarife

Zeitabhängige und dynamische Stromtarife ermöglichen es, den Energieverbrauch auch anhand wirtschaftlicher Kriterien zu optimieren.

Ein EMS kann unter Berücksichtigung von Stromtarifen, Einspeisevergütungen, PV-Prognosen und verfügbaren Speicherkapazitäten ermitteln, wann Energie möglichst sinnvoll verbraucht, gespeichert oder ins öffentliche Netz eingespeist werden soll.

Günstige Stromtarife können dabei einen Anreiz für netzdienliches Verhalten schaffen, bilden jedoch nicht zwangsläufig die tatsächliche lokale Netzbelastung ab.

### Transparenz und Energieeffizienz

Nur wer seine Energieflüsse kennt, kann diese gezielt optimieren. Die kontinuierliche Erfassung von Messwerten ermöglicht es, Energieverluste, ineffiziente Betriebszustände und unnötige Verbräuche zu erkennen.

### Das Ziel von Open HEMS

Open HEMS verfolgt das Ziel, Energie nicht nur möglichst günstig, sondern auch möglichst effizient, ressourcenschonend und netzdienlich zu nutzen.

Durch einen offenen und herstellerunabhängigen Ansatz auf Basis von Home Assistant sollen bestehende Anlagen miteinander verknüpft werden können, ohne dass sämtliche Komponenten vom gleichen Hersteller stammen müssen. Welche Steuerungsmöglichkeiten konkret zur Verfügung stehen, hängt von den eingebundenen Geräten und den vorhandenen Home-Assistant-Entitäten ab. Die obigen Beispiele beschreiben allgemeine EMS-Prinzipien; der aktuelle Funktionsumfang von Open HEMS ist in den folgenden Abschnitten dokumentiert.

**Die Energiewende findet nicht nur in Kraftwerken und Stromnetzen statt, sondern auch in jedem einzelnen Haushalt.**

## Installation über Marketplace oder HACS

Ab Home Assistant **2026.11** findest du den integrierten Marketplace unter **Einstellungen → Marketplace**. Auf älteren unterstützten Core-Versionen erfolgt die Installation über [HACS](https://www.hacs.xyz/docs/use/download/download/). [Home-Assistant-Marketplace](https://www.home-assistant.io/integrations/marketplace/)

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SirTimsler&repository=open-hems&category=integration)

1. Füge `https://github.com/SirTimsler/open-hems` als benutzerdefiniertes Repository hinzu. Wähle in HACS den Typ **Integration**. Ist Open HEMS bereits im Marketplace oder in HACS aufgeführt, kannst du den Eintrag direkt öffnen. [Benutzerdefinierte Repositorys in HACS](https://www.hacs.xyz/docs/faq/custom_repositories/)
2. Lade **Open HEMS** herunter und starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**, wähle **Open HEMS** und ordne deine Messentitäten zu. PV-Prognosen und Regeln richtest du danach in der Seitenleiste unter **Open HEMS → Konfiguration** ein.

Für eine manuelle Installation kopierst du den Ordner `custom_components/open_hems` in das Konfigurationsverzeichnis von Home Assistant unter `custom_components/open_hems`. Starte Home Assistant neu und füge die Integration wie oben beschrieben hinzu.

## Energiekosten & Ersparnis

Unter **Konfiguration → Energiekosten** wählst du Netzleistung oder Energiezähler und die Tarife. Die Systemübersicht zeigt die effektiven Stromkosten, **Ersparnis gesamt** und **Davon durch Open HEMS**. Der zweite Betrag ist schon im ersten enthalten. Die [Vergleichsbatterie](docs/ENERGIEKOSTEN.md#vergleichsbatterie) schätzt den Vorteil der Steuerung gegenüber einer normalen Eigenverbrauchsautomatik, auch ohne schaltbare Last. Die [Monatsauswertung](docs/ENERGIEKOSTEN.md#monatliche-ersparnis-nachvollziehen) zeigt Messbeginn, Diagramm und Rechenweg. In der [Ursachenanalyse](docs/ENERGIEKOSTEN.md#ursachenanalyse) findest du die Viertelstunden mit den grössten Mehrkosten und die damaligen Steuerungsentscheidungen. Mit der [Regelsimulation](docs/ENERGIEKOSTEN.md#regelsimulation) schätzt du, wie sich die Kosten ohne eine einzelne Regel verändert hätten.

## Systemübersicht

Öffne **Open HEMS** mit einem Administratorkonto in der Seitenleiste von Home Assistant. Die Übersicht zeigt die konfigurierten Mess- und Schaltpunkte mit ihren zuletzt gemeldeten Werten und deren Gültigkeit. Bei Aktoren werden der zuletzt gesendete Schaltbefehl und die Rückmeldung von Home Assistant angezeigt. Fehlende Messwerte sowie fehlgeschlagene oder nicht bestätigte Befehle werden hervorgehoben. Die Seite wird automatisch mit der Integration hinzugefügt und alle fünf Sekunden aktualisiert.

## Konfiguration über die Seitenleiste

Unter **Open HEMS → Konfiguration** lassen sich Zuleitung, Regeln, Lasten, Messpunkte, PV-Prognosen, Batterieladung, frei definierbare Berechnungen, Eingänge, Ausgänge und Stromtarife einrichten. Die Gerätegruppen werden in der Übersicht berücksichtigt. Für eine phasenbezogene Steuerung muss die tatsächliche Phasenzuordnung ausdrücklich bestätigt werden. Weitere Informationen findest du in der [Konfigurationsanleitung](docs/KONFIGURATION.md).

### Inselbetrieb und Restlaufzeit

Die [Anleitung zur Laufzeitprüfung](docs/LAUFZEIT_PRUEFEN.md) zeigt an zwei Beispielen, wie sich dieselbe PV-Prognose bei 20 % und 30 % Ladezustand auswirkt. Dort findest du auch Hinweise zu fehlenden Messwerten.

Unter **Zuleitung → Backup / Inselbetrieb** kannst du die Versorgung anhand einer frei wählbaren Hausfrequenz beobachten. Im aktiven Modus pausieren Tarifregeln und reguläre Schaltungen ausserhalb des bestätigten Netzbetriebs. Die Grundlast ist auch mit ausgeschalteter Inselerkennung in der Übersicht und unter **Regeln → Bedingung → Quelle** verfügbar. Bei hinterlegter Kapazität und gültigen Messungen schätzt die Übersicht die Akkurestlaufzeit bei Grundlast und bei aktueller Last. Im Netzbetrieb kommt eine dritte Schätzung nach dem 7-Tage-Verbrauchsprofil hinzu. Im aktiven Inselbetrieb erscheint die Restlaufzeit nach fünf gültigen Messminuten. Sie beruht auf dem tatsächlichen Notstromverbrauch der letzten maximal 60 Minuten einschliesslich Spitzen. Alle Schätzungen berücksichtigen die PV-Prognose. Mit aktueller Stundenprognose zeigt das [Verbrauchsbudget](docs/INSELBETRIEB.md#verbrauchsbudget-im-inselbetrieb), wie viel das Haus bis zur erwarteten PV-Deckung im Mittel verbrauchen kann und wie weit die aktuelle Last darüber oder darunter liegt.

Die [Wechselrichterreserve](docs/INSELBETRIEB.md#wechselrichterreserve) zeigt die freie Gesamtleistung, den Spielraum je Phase und den noch möglichen symmetrischen Strom. Für freigegebene Lasten gelten Dauerleistung und Phasengrenzen gemeinsam. Optional begrenzt die verfügbare PV- und Batterieleistung die Freigabe zusätzlich.

Im bestätigten Inselbetrieb zählt der gesamte versorgte Hausverbrauch zum gültigen Bezugspreis als Ersparnis durch PV und Batterie. Im Reiter **Benachrichtigungen** legst du Empfänger und Meldungen fest. Die [Anleitung zum Inselbetrieb](docs/INSELBETRIEB.md) beschreibt Ersatzmessungen, Grundlast und die Freigabe einzelner Verbraucher.

Die [Laufzeitkarte](docs/INSELBETRIEB.md#reservezeitpunkt-und-info-popups) zeigt die Energie über der Reserve, den erwarteten Reservezeitpunkt und die bis dahin prognostizierte PV-Erzeugung. Über **i** vergleichst du die Laufzeit ohne PV und prüfst das Verbrauchsprofil sowie die [Messverläufe von Batterie und Wechselrichter](docs/WIRKUNGSGRAD.md#messverläufe-in-der-systemübersicht).

Unter **Leistung jetzt → 7-Tage-Verbrauchsprofil** siehst du die mittlere Hausleistung für zwölf Zwei-Stunden-Blöcke und die erfasste Messdauer. Über **Messungen** kannst du einzelne Verbraucher nur für dieses Profil abziehen. Die [Anleitung zum Verbrauchsprofil](docs/KONFIGURATION.md#7-tage-verbrauchsprofil) erklärt die Messung und Speicherung.

## Eingänge konfigurieren

| Eingang | Auswahl |
| --- | --- |
| PV-Leistung | Ein oder mehrere Sensoren der momentanen PV-Erzeugung in W oder kW. Open HEMS summiert die Werte. |
| Hausverbrauch im Netzbetrieb | Unter **Messungen → Energiefluss** zwischen der bisherigen Bilanz, **Wechselrichter AC + Netz** und einer direkten Hausmessung wählen. [Messpunkte und Vorzeichen](docs/KONFIGURATION.md#hausverbrauch-im-netzbetrieb) |
| Netzleistung | Vorzeichenbehaftete Nettoleistung am Netzanschlusspunkt in W oder kW. Stelle das Vorzeichen so ein, dass positive Werte dem Netzbezug entsprechen. |
| Batterieleistung | Bei Anlagen mit Batterie: vorzeichenbehaftete Batterieleistung in W oder kW. Positive Werte müssen nach der Vorzeichenkonfiguration der Entladung entsprechen. |
| Batterieladezustand (SOC) | Ladezustand in Prozent für die Batteriesteuerung. |
| PV-Prognose | Optional: prognostizierte Leistung des aktuellen Zeitintervalls in W oder kW und verbleibender Tagesertrag in Wh oder kWh. |
| Binäre Eingänge | Optionale binäre Home-Assistant-Entitäten für Regelbedingungen. Jeder Kontakt kann als Schliesser oder Öffner konfiguriert werden. |

Die Entitäten werden von den jeweiligen Quellintegrationen bereitgestellt. Open HEMS verwendet deren zuletzt gemeldeten Zustand. Die Live-Sensoren und der Sperreingang müssen mindestens alle 120 Sekunden einen Wert melden, auch wenn dieser unverändert bleibt. Für die Steuerung gilt unter **Konfiguration → PV-Prognosen** standardmässig eine Altersgrenze von zwei Stunden. Die Systemübersicht kennzeichnet ältere Tagesprognosen mit einem Warnsymbol und blendet sie ab zwölf Stunden aus. Sind beide Batteriesensoren nicht konfiguriert, geht Open HEMS von einer Anlage ohne Batterie aus. Eingänge lassen sich über **Neu konfigurieren** im Integrationsmenü ändern.

Der **gemessene PV-Überschuss** entspricht der gemessenen Netzeinspeisung abzüglich einer allfälligen positiven Batterieentladeleistung. Der Wert wird auf den Bereich zwischen null und der gemessenen PV-Erzeugung begrenzt. Die **verfügbare flexible Leistung** kann zusätzlich eine Schätzung auf Basis der PV-Prognose im Bereich einer konfigurierten Einspeisegrenze berücksichtigen. Wird diese Grenze nicht benötigt, stelle sie auf `0`.

Für einen Verbraucher wie die Waschmaschine kannst du unter **Lasten** das Schaltziel hinterlegen und unter **Regeln** den Sensor **Measured PV surplus** als Bedingung auswählen. Die bisherige Waschmaschinenempfehlung läuft bei bestehenden Einstellungen weiter. Ihr Ereignis `open_hems_advisory` enthält die Eintrags-ID, die Last `washing_machine` und den booleschen Wert `recommended`.

## PV-Prognosen

Unter **Konfiguration → PV-Prognosen** kannst du [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast), Forecast.Solar oder einzelne Sensoren auswählen. Open HEMS übernimmt die prognostizierte Leistung, den Gesamtertrag für heute und morgen sowie den heutigen Restertrag. Verfügbare Stundenwerte fliessen in die PV-Verteilung und die Schätzung der Akkurestlaufzeit ein.

Enthält deine Schweizer Anlage bereits Nordost und Südwest, wähle sie nur einmal aus. Entferne beim Wechsel die bisherigen Prognosen derselben Dachflächen aus Open HEMS, da die Werte aller Quellen addiert werden. Die [Konfigurationsanleitung](docs/KONFIGURATION.md#pv-prognosen) beschreibt den Wechsel und die Prüfung des Prognosealters.

## Wirkungsgrad & freie Berechnungen

Für die **Akkurestlaufzeit** kannst du die Wirkungsgrade von Batterie und Wechselrichter getrennt vorgeben oder aus einer Messung übernehmen. Die Übersicht zeigt die verwendeten Werte und mögliche Ersatzwerte. [Wirkungsgrade für die Akkurestlaufzeit einrichten](docs/WIRKUNGSGRAD.md#wirkungsgrade-für-die-akkurestlaufzeit)

Unter **Open HEMS → Konfiguration → Wirkungsgrad** kannst du mit Live-Werten rechnen oder über eine feste Dauer, eine SOC-Differenz oder einen festen SOC-Bereich messen. Die Vorlage **Batteriezyklus** zählt die kWh je SOC-Prozentpunkt für Laden und Entladen getrennt. Teilstrecken bleiben bei Richtungswechseln erhalten. Sobald beide Zähler die eingestellte Punktzahl erreichen, zeigt Open HEMS den geschätzten Wirkungsgrad. Die Bausteine lassen sich per Ziehen oder über Pfeiltasten neu anordnen. Jede gespeicherte Formel erscheint in der Systemübersicht und als Sensor in Home Assistant. Die [Anleitung zu freien Berechnungen](docs/WIRKUNGSGRAD.md) enthält Beispiele für Wechselrichter, Batterien und Heizungen.

**Aktualisierung von Versionen vor 0.12.0:** Nach der Aktualisierung über HACS und einem Neustart von Home Assistant entfernt Open HEMS die bisherigen Wirkungsgradprofile, deren Entitäten und die gespeicherten Messdaten des alten Moduls. Batteriesteuerung und Entladeprofile bleiben erhalten. Passe Verweise in Dashboards und Automationen auf alte Wirkungsgradsensoren an die neuen Formelsensoren an.

## Laufzeit und Reserven in Regeln verwenden

Unter **Regeln** kannst du etwa die dynamische Akkurestlaufzeit, die Batterieenergie über Reserve oder die verbleibende Leistung im Inselbetrieb als Bedingung wählen. Die [Übersicht der Sensoren](docs/KONFIGURATION.md#laufzeitwerte-in-home-assistant-und-regeln) erklärt den Unterschied zwischen der geschätzten Reserve und der aktiven Entladegrenze. Verbrauchsprofil, Wechselrichterkurven und abgeschlossene Kapazitätsmessungen kannst du [unabhängig von der Kostenhistorie sichern](docs/KONFIGURATION.md#lerndaten-sichern).

## Betriebsprotokoll

Unter **Open HEMS → Konfiguration → Start → Betriebsprotokoll** kannst du als Administrator einen Zeitraum aus den letzten 14 Tagen als JSON exportieren. Das [Betriebsprotokoll](docs/KONFIGURATION.md#betriebsprotokoll-exportieren) hilft dir, Tarifstufen, Batterieregeln, Schaltbefehle und gemessene Leistung miteinander zu vergleichen.

## Fronius-Batteriesteuerung

Unter **Batterie** konfigurierst du die Fronius-Entitäten, Entladeprofile und die Daten zur Restlaufzeit. Unter **Regeln** ordnest du Betriebsart, Lade- und Entladegrenzen, Watt-Limits, PV-Ladefreigabe, PV-Ladepriorität und Überschussverteilung einzeln an. Pro Funktion gilt die oberste passende Regel. Für HT und NT kannst du zwei getrennte Betriebsartregeln anlegen. Als Ladebedingung kann ein minimaler PV-Überschuss, eine minimale PV-Erzeugung oder beides vorgegeben werden. Open HEMS steuert den Fronius-Batteriemodus und die Netzladefreigabe über Home-Assistant-Entitäten. Die Übersicht zeigt die aktuelle Betriebsphase und den Grund für die jeweilige Entscheidung. Siehe [Anleitung zur Batteriesteuerung](docs/KONFIGURATION.md#batterie-mit-pv-laden-und-für-den-hausverbrauch-entladen).

Mit der optionalen [Morgenreserve für den Hochtarif](docs/KONFIGURATION.md#morgenreserve-für-den-hochtarif) darf eine Nachtregel nur die Energie oberhalb der normalen Entladegrenze und des berechneten Morgenbedarfs freigeben. Die Regel reserviert die volle Grundlast bis zur ersten ausreichenden PV-Stunde.

## Lastmanagement und Stromtarife

Wähle **JSON / VSE-Standard**, um veröffentlichte Schweizer Stromtarifprodukte zu importieren. Die Oberfläche zeigt aktuelle und bevorstehende Preise, Tarifbestandteile und ein 72-Stunden-Diagramm. Die [Anleitung zu Schweizer Stromtarifen](docs/STROMTARIFE.md) beschreibt das Beispiel der Technischen Betriebe Wil (TBW), die Einrichtung über HACS, die Preisvalidierung und das Rückfallverhalten bei fehlenden Tarifdaten.

Öffne **Konfigurieren** bei der Integration, um den Nennstrom der Hauptsicherung einzutragen und die Stromsensoren am Netzanschluss auszuwählen. Beginne mit einer Benachrichtigung in Home Assistant und wähle bei Bedarf Verbraucher aus, die bei einer Überlast abgeschaltet werden sollen. Für die dynamische Wallbox-Steuerung werden ein Schalter für die Ladefreigabe, ein Ladestrom-Sollwert und die gemessenen Ladeströme benötigt. Herstellerintegrationen oder Home Assistant Modbus können diese Entitäten bereitstellen.

Wähle einen Tarifsensor oder eine JSON-Tarifschnittstelle aus, um den aktuellen Strompreis anzuzeigen und ein gemeinsames tägliches Zeitfenster für flexible Verbraucher zu planen. Vor der Freigabe prüft die Integration die Phasenströme und berücksichtigt die konfigurierten Freigaberegeln für Eingänge. Die [Anleitung zum Lastmanagement](docs/LASTMANAGEMENT.md) beschreibt die Voraussetzungen, die von der Verdrahtung unabhängige Konfiguration und das Preisformat.

## Aktualisierung von Version 0.2

Die Integration migriert bestehende Einträge und behält registrierte Entitäts-IDs bei. War Version 0.2 mit einem externen Schaltpfad verbunden, überprüfe vor der Aktualisierung das bisherige Anforderungsbit und die zugehörigen Automationen an der Anlage. Version 0.9.1 wandelt konfigurierte Eingangsbeschränkungen in gewöhnliche Freigaberegeln um und entfernt die alten Diagnoseentitäten.

## Weiterentwicklung

Geplant sind weitere wirtschaftliche Vergleiche zwischen Eigenverbrauch und Netzeinspeisung.

## Unterstützung und Fehler melden

Erstelle bei Fragen oder Fehlern ein [GitHub-Issue](https://github.com/SirTimsler/open-hems/issues/new/choose) mit den verwendeten Versionen und relevanten Messwerten der Quellentitäten. Für Sicherheitsprobleme beachte bitte die [Hinweise zur vertraulichen Meldung](SECURITY.md).
