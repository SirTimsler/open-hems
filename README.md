# Open HEMS

<img src="https://raw.githubusercontent.com/SirTimsler/open-hems/main/custom_components/open_hems/brand/icon.png" width="96" height="96" alt="Open-HEMS-Symbol">

![Home Assistant](https://img.shields.io/badge/Home%20Assistant-Integration-1876ae)
![HACS](https://img.shields.io/badge/HACS-Integration-414b59)
![Schweiz](https://img.shields.io/badge/Fokus-Schweiz-c92832)
![KI-entwickelt](https://img.shields.io/badge/Code-KI--entwickelt-414b59)

Open HEMS ist ein offenes und herstellerunabhängig konzipiertes Heimenergiemanagementsystem (Home Energy Management System) für Home Assistant. Es verbindet Energieproduktion, Energiespeicherung und Energieverbrauch miteinander und ermöglicht einen intelligenten, wirtschaftlichen und netzdienlichen Betrieb elektrischer Anlagen. Die Integration überwacht die Photovoltaikproduktion, Batterieleistung und den Energiefluss am Netzanschluss. Sie empfiehlt beispielsweise den Start der Waschmaschine anhand des gemessenen PV-Überschusses und steuert geeignete flexible Verbraucher sowie Ladestationen unter Berücksichtigung der verfügbaren Stromstärke und der Stromtarife.

**Für die Schweiz entwickelt:** Open HEMS wurde in erster Linie für den Einsatz in der Schweiz ausgelegt. Besondere Berücksichtigung finden Schweizer Stromtarife, der maschinenlesbare Tarifstandard des Verbands Schweizerischer Elektrizitätsunternehmen (VSE), Energiekosten in CHF sowie die Überwachung der einzelnen Phasen am Netzanschluss. Ein Einsatz in anderen Ländern ist grundsätzlich möglich, sofern die jeweiligen technischen und tariflichen Voraussetzungen erfüllt sind.

**Hinweis zur KI-Entwicklung:** Der Programmcode von Open HEMS wurde mithilfe künstlicher Intelligenz (KI) erstellt. Trotz sorgfältiger Weiterentwicklung können Fehler nicht ausgeschlossen werden. Die Konfiguration und das Verhalten der Integration müssen vor dem produktiven Einsatz überprüft werden. Open HEMS ersetzt keine vorgeschriebenen elektrischen Schutz- und Sicherheitseinrichtungen.

[Anleitung](docs/ANLEITUNG.md) · [Änderungsprotokoll](CHANGELOG.md) · [Mitwirken](CONTRIBUTING.md)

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

## Installation über HACS

Vorausgesetzt werden **Home Assistant Core 2025.12.5 oder neuer** und eine eingerichtete [HACS-Installation](https://www.hacs.xyz/docs/use/download/download/).

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SirTimsler&repository=open-hems&category=integration)

1. Öffne in der [HACS-Übersicht](https://www.hacs.xyz/docs/faq/custom_repositories/) das Menü **⋮ → Benutzerdefinierte Repositorys** und füge `https://github.com/SirTimsler/open-hems` als **Integration** hinzu. Falls Open HEMS im HACS-Katalog angezeigt wird, kannst du die Integration direkt auswählen.
2. Lade **Open HEMS** herunter und starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen**, wähle **Open HEMS** und ordne deine Quellentitäten zu.

Für eine manuelle Installation kopierst du den Ordner `custom_components/open_hems` in das Konfigurationsverzeichnis von Home Assistant unter `custom_components/open_hems`. Starte Home Assistant neu und füge die Integration wie oben beschrieben hinzu.

## Energiekosten & Ersparnis

Konfiguriere unter **Konfiguration → Energiekosten** die kumulativen Zähler für Netzbezug und Einspeisung sowie die Einspeisevergütung. Die Übersicht zeigt die anhand der Messwerte ermittelten Nettokosten in CHF und geschätzte Einsparungen durch PV, Batterie und gesteuerte Verbraucher. Die [Anleitung zu Energiekosten](docs/ENERGIEKOSTEN.md) erläutert Vergleichszeiträume, Preise und Datenabdeckung.

## Systemübersicht

Öffne **Open HEMS** mit einem Administratorkonto in der Seitenleiste von Home Assistant. Die Übersicht zeigt die konfigurierten Mess- und Schaltpunkte mit ihren zuletzt gemeldeten Werten und deren Gültigkeit. Bei Aktoren werden der zuletzt gesendete Schaltbefehl und die Rückmeldung von Home Assistant angezeigt. Fehlende Messwerte sowie fehlgeschlagene oder nicht bestätigte Befehle werden hervorgehoben. Die Seite wird automatisch mit der Integration hinzugefügt und alle fünf Sekunden aktualisiert.

## Konfiguration über die Seitenleiste

Unter **Open HEMS → Konfiguration** lassen sich Zuleitung, Regeln, Lasten, Messpunkte, PV-Prognosen, Batterieladung, frei definierbare Berechnungen, Eingänge, Ausgänge und Stromtarife einrichten. Die Gerätegruppen werden in der Übersicht berücksichtigt. Für eine phasenbezogene Steuerung muss die tatsächliche Phasenzuordnung ausdrücklich bestätigt werden. Weitere Informationen findest du in der [Konfigurationsanleitung](docs/KONFIGURATION.md).

## Eingänge konfigurieren

| Eingang | Auswahl |
| --- | --- |
| PV-Leistung | Ein oder mehrere Sensoren der momentanen PV-Erzeugung in W oder kW. Open HEMS summiert die Werte. |
| Netzleistung | Vorzeichenbehaftete Nettoleistung am Netzanschlusspunkt in W oder kW. Stelle das Vorzeichen so ein, dass positive Werte dem Netzbezug entsprechen. |
| Batterieleistung | Bei Anlagen mit Batterie: vorzeichenbehaftete Batterieleistung in W oder kW. Positive Werte müssen nach der Vorzeichenkonfiguration der Entladung entsprechen. |
| Batterieladezustand (SOC) | Ladezustand in Prozent für die Batteriesteuerung. |
| PV-Prognose | Optional: prognostizierte Leistung des aktuellen Zeitintervalls in W oder kW und verbleibender Tagesertrag in Wh oder kWh. |
| Binäre Eingänge | Optionale binäre Home-Assistant-Entitäten für Regelbedingungen. Jeder Kontakt kann als Schliesser oder Öffner konfiguriert werden. |

Die Entitäten werden von den jeweiligen Quellintegrationen bereitgestellt. Open HEMS verwendet deren zuletzt gemeldeten Zustand. Die Live-Sensoren und der Sperreingang müssen mindestens alle 120 Sekunden einen Wert melden, auch wenn dieser unverändert bleibt. Für Prognosen gilt eine maximale Aktualitätsdauer von zwei Stunden. Sind beide Batteriesensoren nicht konfiguriert, geht Open HEMS von einer Anlage ohne Batterie aus. Eingänge lassen sich über **Neu konfigurieren** im Integrationsmenü ändern.

Der **gemessene PV-Überschuss** entspricht der gemessenen Netzeinspeisung abzüglich einer allfälligen positiven Batterieentladeleistung. Der Wert wird auf den Bereich zwischen null und der gemessenen PV-Erzeugung begrenzt. Die **verfügbare flexible Leistung** kann zusätzlich eine Schätzung auf Basis der PV-Prognose im Bereich einer konfigurierten Einspeisegrenze berücksichtigen. Wird diese Grenze nicht benötigt, stelle sie auf `0`.

Die Waschmaschinenempfehlung wird aktiviert, sobald der **gemessene** PV-Überschuss während der konfigurierten Dauer ausreichend hoch war. Open HEMS erstellt optional eine Benachrichtigung in Home Assistant und entfernt sie, wenn das Zeitfenster endet. Beide Zustandswechsel lösen für Automationen das Ereignis `open_hems_advisory` aus. Es enthält die Eintrags-ID, die Last `washing_machine` und den booleschen Wert `recommended`.

## PV-Prognosen

Öffne in der Open-HEMS-Konfiguration **PV-Prognosen**. Füge bestehende Forecast.Solar-Einträge hinzu oder wähle Prognosesensoren manuell aus. Die Integration summiert die aktuelle prognostizierte Leistung, den verbleibenden Tagesertrag und den Ertrag des Folgetages aus allen zugeordneten Quellen. Bei Forecast.Solar-Einträgen mit unterstützter Prognoseaktion stellt der Sensor für den Folgetagesertrag zusätzlich stündliche Durchschnittsleistungen bereit. Siehe [Konfigurationsanleitung](docs/KONFIGURATION.md#pv-prognosen).

## Wirkungsgrad & freie Berechnungen

Unter **Open HEMS → Konfiguration → Wirkungsgrad** kannst du eigene Formeln aus aktuellen Entitätswerten, Zahlenkonstanten, Rechenoperatoren und Klammern zusammenstellen. Die Bausteine lassen sich per Ziehen oder über Pfeiltasten neu anordnen. Jede gespeicherte Formel erscheint in der Systemübersicht und als Sensor in Home Assistant. Die [Anleitung zu freien Berechnungen](docs/WIRKUNGSGRAD.md) enthält Beispiele für Wechselrichter, Batterien und Heizungen.

**Aktualisierung von Versionen vor 0.12.0:** Nach der Aktualisierung über HACS und einem Neustart von Home Assistant entfernt Open HEMS die bisherigen Wirkungsgradprofile, deren Entitäten und die gespeicherten Messdaten des alten Moduls. Batteriesteuerung und Entladeprofile bleiben erhalten. Passe Verweise in Dashboards und Automationen auf alte Wirkungsgradsensoren an die neuen Formelsensoren an.

## Fronius-Batteriesteuerung

Im Konfigurationsreiter **Batterie** lassen sich eine obere SOC-Grenze für die PV-Ladung und eine untere SOC-Grenze für die Entladung zur Versorgung des Haushalts festlegen. Als Ladebedingung kann ein minimaler PV-Überschuss, eine minimale PV-Erzeugung oder beides vorgegeben werden. Open HEMS steuert den Fronius-Batteriemodus und die Netzladefreigabe über Home-Assistant-Entitäten. Die Übersicht zeigt die aktuelle Betriebsphase und den Grund für die jeweilige Entscheidung. Siehe [Anleitung zur Batteriesteuerung](docs/KONFIGURATION.md#batterie-mit-pv-laden-und-für-den-hausverbrauch-entladen).

## Lastmanagement und Stromtarife

Wähle **JSON / VSE-Standard**, um veröffentlichte Schweizer Stromtarifprodukte zu importieren. Die Oberfläche zeigt aktuelle und bevorstehende Preise, Tarifbestandteile und ein 48-Stunden-Diagramm. Die [Anleitung zu Schweizer Stromtarifen](docs/STROMTARIFE.md) beschreibt das Beispiel der Technischen Betriebe Wil (TBW), die Einrichtung über HACS, die Preisvalidierung und das Rückfallverhalten bei fehlenden Tarifdaten.

Öffne **Konfigurieren** bei der Integration, um den Nennstrom der Hauptsicherung einzutragen und die Stromsensoren am Netzanschluss auszuwählen. Beginne mit einer Benachrichtigung in Home Assistant und wähle bei Bedarf Verbraucher aus, die bei einer Überlast abgeschaltet werden sollen. Für die dynamische Wallbox-Steuerung werden ein Schalter für die Ladefreigabe, ein Ladestrom-Sollwert und die gemessenen Ladeströme benötigt. Herstellerintegrationen oder Home Assistant Modbus können diese Entitäten bereitstellen.

Wähle einen Tarifsensor oder eine JSON-Tarifschnittstelle aus, um den aktuellen Strompreis anzuzeigen und ein gemeinsames tägliches Zeitfenster für flexible Verbraucher zu planen. Vor der Freigabe prüft die Integration die Phasenströme und berücksichtigt die konfigurierten Freigaberegeln für Eingänge. Die [Anleitung zum Lastmanagement](docs/LASTMANAGEMENT.md) beschreibt die Voraussetzungen, die von der Verdrahtung unabhängige Konfiguration und das Preisformat.

## Aktualisierung von Version 0.2

Die Integration migriert bestehende Einträge und behält registrierte Entitäts-IDs bei. War Version 0.2 mit einem externen Schaltpfad verbunden, überprüfe vor der Aktualisierung das bisherige Anforderungsbit und die zugehörigen Automationen an der Anlage. Version 0.9.1 wandelt konfigurierte Eingangsbeschränkungen in gewöhnliche Freigaberegeln um und entfernt die alten Diagnoseentitäten.

## Weiterentwicklung

Geplant sind weitere wirtschaftliche Vergleiche zwischen Eigenverbrauch und Netzeinspeisung.

## Unterstützung und Fehler melden

Erstelle bei Fragen oder Fehlern ein [GitHub-Issue](https://github.com/SirTimsler/open-hems/issues/new/choose) mit den verwendeten Versionen und relevanten Messwerten der Quellentitäten. Für Sicherheitsprobleme beachte bitte die [Hinweise zur vertraulichen Meldung](SECURITY.md).
