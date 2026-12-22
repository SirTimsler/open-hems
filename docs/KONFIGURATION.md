# Open HEMS konfigurieren

Öffne **Open HEMS → Konfiguration** in der Home-Assistant-Seitenleiste. Die Konfiguration ist für Administratoren sichtbar. Unter **Start** findest du den Einrichtungsstand und kannst Gruppen wie Wechselrichter, Ladestation oder Heizstab anlegen.

**Speichere jeden Reiter einzeln.** Die Schaltfläche unten nennt den aktiven Reiter, zum Beispiel **«Batterie» speichern**. Wenn du mit offenen Änderungen wechseln möchtest, hast du zwei Möglichkeiten.

- **Zurück** lässt den Reiter mit deinen Eingaben offen. Du kannst die Änderungen noch prüfen und speichern.
- **Änderungen verwerfen** öffnet den gewünschten Reiter mit den zuletzt gespeicherten Einstellungen. Der verworfene Entwurf beeinflusst die Regelvorschau nicht.

Auch die Schaltflächen **Öffnen** auf der Startseite, der Wechsel der Installation und die Rückkehr zur Systemübersicht fragen vor dem Verwerfen nach. Schlägt das Speichern fehl, bleiben deine Eingaben erhalten. Beim Speichern kann Home Assistant die Integration neu laden. Gesteuerte Verbraucher können dabei kurz pausieren.

Für die Entitätsauswahl suche nach dem Anzeigenamen oder der Entitäts-ID. Die Auswahl zeigt passende Entitätstypen zum jeweiligen Feld. Farben und Schrift übernimmt Open HEMS vom aktiven Home-Assistant-Theme.

| Reiter | Einrichtung |
| --- | --- |
| **Start** | Einrichtungsstand, Sicherung der Einstellungen und Gerätegruppen. |
| **Zuleitung** | Hauptsicherung je Aussenleiter, Regelreserve, Netzstrom und Netzspannung für L1–L3, Netzfrequenz, zulässige Schieflast und optional [Backup / Inselbetrieb](INSELBETRIEB.md). |
| **Benachrichtigungen** | Empfänger, Antwortfrist für Lastfreigaben und [Meldungen zu Regeln und Versorgungsart](INSELBETRIEB.md#freigaben-und-benachrichtigungen). |
| **Regeln** | Batteriezyklus und Betriebsarten festlegen, Lasten schalten und Geräteabläufe mit Schaltern, Zahlenwerten, Auswahloptionen und Tasten einrichten. Bedingungen können Entitäten, den aktuellen Preis, Hoch- und Niedertarif, das Tariffenster und die lokale Uhrzeit vergleichen. |
| **Lasten** | Schaltbare Lasten und [PV-Verbraucher mit oder ohne Kontakt](#pv-überschuss-mit-ziel-soc-verteilen) anlegen. Leistungsstufen, Stromgrenzen und Mindestzeiten festlegen. |
| **Messungen** | Sensoren für Energie, Leistung und weitere Messgrössen zuordnen, benennen und gruppieren. |
| **PV-Prognosen** | Swiss Solar Forecast, Forecast.Solar oder einzelne Prognosesensoren zuordnen und kombinieren. |
| **Wirkungsgrad** | Freie Formeln mit Live-Werten, Rechenzeichen und Klammern erstellen. |
| **Batterie** | Fronius-Entitäten zuordnen, Entladeprofile anlegen und die Laufzeitschätzung konfigurieren. |
| **Eingänge** | Binäre Eingänge und Freigaben zuordnen, benennen und gruppieren. |
| **Ausgänge** | Schalter und Sollwerte benennen und gruppieren. |
| **Stromtarife** | VSE-Tarife importieren, eine HTTPS-API oder einen Tarifsensor verwenden oder einen Wochentarif erfassen. |
| **Energiekosten** | Netzleistung und Vorzeichen aus «Messungen» übernehmen oder separate Energiezähler verwenden. Rückliefertarif und Vergleichszeiten einstellen. |

Unter **Messungen**, **Eingänge** und **Ausgänge** kannst du eine bereits verwendete Entität direkt aus der Liste übernehmen und ihr einen Anzeigenamen und eine Gruppe geben. Verwendet eine Last oder Berechnung dieselbe Entität, erscheint sie mit ihrer Funktion in der Gruppe. Die Übersicht zeigt den letzten Befehl, den gemeldeten Zustand und den Grund für die Entscheidung. Die letzten Entscheidungen sind bis zum Neustart oder Neuladen in der Ansicht verfügbar.

Die **Systemübersicht** zeigt zuerst die Auffälligkeiten. Mit **Details anzeigen** gelangst du direkt zur betroffenen Zeile. Darunter folgen die Stromreserve pro Aussenleiter unter **Hausanschluss**, der berechnete Hausverbrauch, die Batterie und der Netzfluss unter **Leistung jetzt**, dann **Aktive Regeln** und **Energiekosten**.

Über das **Info-Symbol** oben rechts auf einer Kachel öffnest du eine kurze Erklärung zu den angezeigten Werten.

Unter **Geräte und Messungen** findest du **Messpunkte und Lastabwurf** sowie die einklappbare **PV-Anlage**. Die PV-Kategorie zeigt Gesamtleistung, gemessenen Tagesertrag und die addierten Prognosen für heute und morgen. Für den gemessenen Ertrag verwendet Open HEMS die PV-Zähler des Home-Assistant-Energie-Dashboards und deren Fünf-Minuten-Statistik seit Mitternacht. Ordne dort entweder den Gesamtzähler oder die einzelnen Zähler deiner PV-Anlage zu. Bei fehlenden oder veralteten Statistikwerten erscheint «Nicht verfügbar». Auffällige Kategorien starten aufgeklappt. Deine Auswahl bleibt beim Aktualisieren der Messwerte erhalten.

Unter **Messungen → PV-Erzeugung** kannst du mehrere Leistungssensoren hinzufügen, zum Beispiel die DC-Leistung von MPPT 1 und MPPT 2. Wähle je Messpfad entweder den Gesamtwert oder seine einzelnen Eingänge, damit deren Leistung einmal gezählt wird. Open HEMS zeigt die Summe in der Übersicht und nutzt sie für die Energiebilanz und die PV-Freigabe der Batterie. Bei Auffälligkeiten führt die Übersicht zur betroffenen Quelle. Die Summe ist verfügbar, sobald alle ausgewählten Quellen gültige aktuelle Werte melden. Eine bestehende Einzelquelle steht bereits in der Liste.

## Einstellungen sichern und wiederherstellen

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du die gespeicherte Konfiguration der ausgewählten Open-HEMS-Installation als JSON exportieren.

- **Mit Entitätszuordnungen** sichert die bestehenden Entitäts-IDs und Zuordnungen der PV-Prognosen.
- **Ohne Entitätszuordnungen** erstellt eine Vorlage mit Platzhaltern. Gerätegruppen, Regeln, Lasten, Batterieeinstellungen, Formeln und Tarife werden übertragen. Vorübergehende Handvorgaben werden bei einer neuen Zuordnung verworfen.

**Einstellungen importieren** öffnet eine Sicherung mit Zuordnungen direkt als Entwurf. Aktiviere **Vorhandene Entitätszuordnungen beim Import ersetzen**, wenn du auch eine solche Sicherung auf eine andere Anlage übertragen willst.

Bei einer Vorlage führt dich der Import durch die Einstellungen mit offenen Zuordnungen. Wähle passende Entitäten oder Einträge von Swiss Solar Forecast oder Forecast.Solar und gehe mit **Weiter** zum nächsten Schritt. Dieselbe Entität musst du nur einmal zuordnen. **Einstellung verwerfen** überspringt beispielsweise eine einzelne Formel, Last oder Regel. Open HEMS meldet im Entwurf auch abhängige Einstellungen, die dadurch entfallen oder deaktiviert werden. Beim Verwerfen einer Last entfallen ihre Schaltregeln.

Mit **Entwurf prüfen** öffnest du den Import im Reiter **Start**. Über **Bereich prüfen** kannst du alle Teile der Sicherung durchsehen und korrigieren. Bei geänderten asymmetrischen Stromvorgaben bestätigst du im Bereich **Lasten** die Zuordnung der Aussenleiter. Erst **Import speichern** ersetzt die Konfiguration aller Reiter gemeinsam. Wenn du über die Reiterleiste wechselst und **Änderungen verwerfen** wählst, entfällt der gesamte Import einschliesslich einer vorgemerkten Kostenhistorie.

Aktiviere **Kostenhistorie mitsichern**, um die Tageswerte, Datenabdeckung, abgeschlossenen Lastvergleiche und kumulierten Beträge zusätzlich zu exportieren. Aktiviere beim Einlesen **Bisherige Kostenhistorie durch die Sicherung ersetzen**, wenn du die Beträge aus der Datei übernehmen willst. Die Historie wird beim Speichern ersetzt. Die Recorder-Messhistorie wird separat über Home Assistant gesichert.

Open HEMS hält den laufenden und bis zu 400 frühere Kalendertage als Tageswerte vor. Die Beträge älterer Tage bleiben in den kumulierten Werten enthalten. Das gilt auch beim Import einer älteren Sicherung mit 402 Tageswerten.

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

Open HEMS berücksichtigt Sensormeldungen bis zu einem Alter von zwei Stunden. Ist **Prognoselauf** aktiviert, muss zusätzlich der Zeitstempel des Wettermodells innerhalb dieser zwei Stunden liegen. Fehlt der aktivierte Sensor oder ist sein Zeitstempel ungültig, wird die Schweizer Prognose als nicht verfügbar behandelt. Bei deaktiviertem Diagnosesensor zählt nur das Meldealter der Prognosesensoren.

Swiss Solar Forecast liefert die Stundenwerte für heute und morgen über die Sensorattribute. Forecast.Solar benötigt dafür die [Aktion `forecast_solar.get_forecast`](https://www.home-assistant.io/actions/forecast_solar.get_forecast/). Open HEMS verwendet eine gemeinsame Stundenkurve für einen Tag, wenn alle zugeordneten Anlagen eine Kurve dafür liefern. Diese Werte fliessen in die PV-Verteilung und die Schätzung der Akkurestlaufzeit ein. Der Sensor **PV-Ertrag morgen** enthält die mittlere Leistung pro Stunde in W im Attribut `hourly_forecast`. Open HEMS benötigt dafür keinen eigenen Wetterzugang.

### Einzelne Sensoren

Für andere Quellen kannst du **Einzelne Sensoren** auswählen. Ordne für die Systemübersicht den Sensor **PV-Gesamtertrag heute** und den Sensor **PV-Ertrag morgen** zu. Open HEMS addiert je Tag die zugeordneten Prognosen und zeigt das Ergebnis in kWh. Fehlt ein zugeordneter Sensorwert, erscheint für den betroffenen Tag «Nicht verfügbar». Die Prognose der momentanen Leistung und der heutige Restertrag können weiterhin separat zugeordnet werden. Bisherige Prognosesensoren erscheinen beim Öffnen der Konfiguration unter **Bestehende PV-Prognose** und werden beim Speichern übernommen.

Bei manuell zugeordneten Sensoren verwendet Open HEMS die gewählten Einzelwerte. Für die gemeinsame Stundenkurve wähle die Anlagen direkt als Quelle.

## Wenn die Übersicht nicht lädt

Wenn Home Assistant die Daten der Übersicht nicht innerhalb von zehn Sekunden liefert, zeigt das Panel einen Hinweis und versucht es erneut. Mit **Erneut laden** kannst du die Anfrage sofort wiederholen. Bei der Rückkehr in die App und nach dem Wiederverbinden aktualisiert sich die Übersicht. Verspätete Antworten ersetzen keine neueren Werte.

Bleibt der Fehler bestehen, vergleiche die Ansicht in der Home-Assistant-App mit dem Browser. Prüfe nach einem Update den vollständigen Neustart von Home Assistant und öffne die Ansicht erneut. Prüfe unter **Einstellungen → System → Protokolle** zum Zeitpunkt des Fehlers die Einträge zu Open HEMS und zur WebSocket-Verbindung.

## Mehrere Installationen

Mehrere Einträge können dieselben Sensoren lesen. Ein schreibender Ausgang darf jeweils nur einem aktiven Eintrag gehören. Open HEMS prüft diese Zuordnung beim Import, Speichern und Starten. Bei einem Konflikt startet der zweite Eintrag nicht. Deaktiviere die bisherige Steuerung oder entlade den bisherigen Eintrag, bevor du die andere Installation neu lädst.

Die Neukonfiguration in Home Assistant prüft benötigte Messungen genauso wie das Panel. Wenn du den Ladezustand entfernen willst, deaktiviere zuerst den Batteriezyklus. Vor dem Entfernen der Netzleistung kannst du die Kostenerfassung auf separate Energiezähler umstellen. Prüfe auch die PV-Überschussfreigabe.

## Prioritäten und Vorschau

Alle Regeln stehen in einer Liste. Ziehe sie am Griff nach oben oder unten oder nutze die Pfeile. Wenn mehrere Regeln dieselbe Last, dasselbe Gerät oder dieselbe Batteriefunktion steuern, hat die oberste passende Regel Vorrang. Bei Lastregeln mit gleicher Priorität steht das Ausschalten vor dem Einschalten. Nach dem Verschieben übernimmst du die Reihenfolge mit **«Regeln» speichern**.

Neue Regeln sind zunächst deaktiviert. Eine neue Last wird erst nach **Last aktiv steuern** von Open HEMS geschaltet. Beim Bearbeiten siehst du direkt an jeder Bedingung, ob sie erfüllt (grün), nicht erfüllt (rot) oder nicht auswertbar (grau) ist. Grau erscheint etwa bei einer fehlenden Entität, einem leeren Vergleichswert oder einer veralteten Messung. Die Statusanzeige aktualisiert sich mit den aktuellen Werten. Unter **Regelvorschau** siehst du automatisch, welche Entscheidungen und Sperren für den Entwurf gelten. Die Vorschau berücksichtigt Phasenreserve, Mindestlaufzeit, Mindestpause, Ladeanforderung und ausstehende Sollwerte. Sie sendet keine Schaltbefehle. Bei einer pausierten Ladestation nennt die Kachel **Aktive Regeln** den Sperrgrund.

Eine **Eingangsfreigabe** gibt die gewünschte Stellung eines Eingangs vor. Ein abweichender oder fehlender Wert pausiert die darunterstehenden Regeln. Auf der höchsten Prioritätsstufe kann eine Freigabe auch Handvorgaben blockieren. Das optionale Meldealter gilt für Quellen, die sich regelmässig melden.

### Eingangsfreigaben für die Batterie

Ziehe eine Eingangsfreigabe **über den Batteriezyklus nach Ladezustand**, wenn die Batterie auf diesen Eingang warten soll. Alle dort aktivierten Freigaben müssen erfüllt sein. Fehlt eine davon, fordert Open HEMS **Halten** an und pausiert die PV-Verteilung. Auch eine höher platzierte Betriebsartregel kann diese Sperre bei aktivem Zyklus nicht aufheben. Eine Freigabe **unter dem Zyklus** lässt den Zyklus und die PV-Verteilung weiterlaufen. Für einzelne Entladeprofile gilt die Position der jeweiligen Profilregel.

Die **Fronius Netzladefreigabe** bleibt unter **Batterie → Fronius-Anbindung** zugeordnet. Vor der PV-Ladefreigabe schaltet Open HEMS «Netzladen erlauben» aus und wartet auf die Rückmeldung. Diese Prüfung gilt unabhängig von der Reihenfolge.

Beim Update und beim Import älterer Sicherungen übernimmt Open HEMS die bisherige Zahlengrenze eines aktiven Zyklus in die Reihenfolge. Bei gleichem Rang steht die Freigabe über dem Zyklus. Bisher untergeordnete Betriebsartregeln bleiben untergeordnet. Falls sich alte Sperren und die Reihenfolge der Betriebsartregeln widersprechen, bleibt die strengere Sperre erhalten. Prüfe in diesem Fall die Reihenfolge und die **Regelvorschau**.

### Grundlast und Restlaufzeit als Bedingung

Öffne eine Regel, wähle **Bedingung hinzufügen** und dann **Quelle → Grundlast**. Für eine Bedingung wie «Grundlast kleiner als 450 W» wählst du den Vergleich **Kleiner (<)** und trägst bei Anzeige in Watt **450** ein. Die Auswahl verwendet den registrierten Sensor dieser Installation, auch wenn du ihn umbenannt hast. Die Bedingung zeigt den aktuellen Wert und die Einheit. Für Berechnungen mit weiteren Messwerten kannst du dieselbe Entität über die Entitätssuche auswählen.

Die **Systemübersicht → Leistung jetzt** zeigt die Grundlast auch im Netzbetrieb. Dazu braucht es aktuelle PV- und Netzleistung und bei einer Anlage mit Speicher auch die Batterieleistung. Die Grundlast wird bereits ohne Kapazitätsangabe oder Inselerkennung berechnet. Bei fehlenden Messungen ist die Bedingung nicht auswertbar.

Mit **Batterie → Akkurestlaufzeit** kannst du zusätzlich die Schätzungen bei Grundlast und aktueller Last für Regeln nutzen. Trage die Kapazität und die Reserve für die Berechnung ein. Ordne unter **Messungen** den Ladezustand zu. Die Schätzung rechnet mit PV und Batterie ohne weiteren Netzbezug. Sie verändert die Batteriegrenzen nicht. Siehe [Grundlast und Restlaufzeit](INSELBETRIEB.md#grundlast-und-restlaufzeit).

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

Als Quellen stehen Entitätszustände und einzelne Attribute, Strompreis, Tarifstufe, Tariffenster, Uhrzeit, Zeitfenster und Wochentage zur Auswahl. Unter der gewählten Entität steht ihr aktueller Wert mit Einheit. Das optionale **Maximale Meldealter (s)** gilt auch für jeden Einzelwert einer Berechnung. Normale Sensoren verwenden standardmässig 120 Sekunden, Sensoren von Swiss Solar Forecast und Forecast.Solar zwei Stunden. Bei aktivem **Prognoselauf** gilt das gewählte Meldealter auch für den Zeitstempel des Schweizer Wettermodells. In der Vorschau von Batterieregeln siehst du, ob das Zeitfenster geschlossen ist, ein Vergleich nicht zutrifft oder welcher Eingang fehlt oder zu alt ist. Ein Zeitfenster von 22:00 bis 06:00 läuft über Mitternacht. Wochentage beziehen sich auf das aktuelle lokale Datum.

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

Starte Home Assistant nach einem Update der Integration vollständig neu und öffne danach Open HEMS erneut. So lädt Home Assistant auch die neue Unterstützung für Batterieregeln im Hintergrund.

1. Lege unter **Batterie → Entladeprofile** ein Profil an, zum Beispiel **Grundverbrauch** mit **300 W**. Wähle **«Batterie» speichern**, bevor du zu **Regeln** wechselst. Fehlt der Name oder ist die maximale Entladeleistung ungültig, nennt die Meldung die Profilnummer und die Ansicht springt zum Eingabefeld.
2. Füge unter **Regeln → Regel hinzufügen** eine Regel vom Typ **Batterie-Entladeprofil** hinzu und wähle das Profil aus. **Von 22:00 bis 06:00** läuft über Mitternacht. Optional kannst du weitere Bedingungen hinzufügen, etwa ob die Wärmepumpe läuft. Das oberste passende Entladeprofil gewinnt.
3. Der **Batteriezyklus nach Ladezustand** erscheint beim Aktivieren standardmässig ganz oben. Ziehe benötigte [Eingangsfreigaben](#eingangsfreigaben-für-die-batterie) und **Batterie-Betriebsart**-Regeln, die bei erfüllten Bedingungen übernehmen sollen, darüber. Auch während dieser Zeit merkt sich der Zyklus die zuletzt erreichte Ladezustandsgrenze. Nur die gewinnende Betriebsartregel steuert den Ausgang. Nach ihrer Freigabe setzt Open HEMS den Zyklus in der gespeicherten Phase fort. Fehlende Messwerte ändern die Phase nicht. Wenn der Zyklus deaktiviert ist und keine Betriebsartregel greift, gibt Open HEMS die Steuerung bei erfüllten Freigaben an die Fronius-Automatik zurück.

Mit **Automatik** übernimmt Fronius die Wahl zwischen Laden und Entladen. Wähle **Nur Entladen**, wenn die Regel ausschliesslich die Entladung erlauben soll.

Unter **Systemübersicht → Aktive Regeln** siehst du die gerade ausgewählte Betriebsart-Regel und gegebenenfalls die Entladeregel. Die Rückmeldung des Fronius steht unter **Batterie** in der Kategorienliste.

Das Entladeprofil wirkt bei **Nur Entladen**. Beim Laden oder Halten bleibt die Entladung gesperrt. Nach Ende des Profils gilt wieder die normale Entladeleistung des Wechselrichters. Die Systemübersicht zeigt die Regel, den angeforderten Wert und das bestätigte Limit. Der bestätigte Wert kann wegen der Auflösung des Fronius kleiner ausfallen.

Open HEMS findet **Max. Entladeleistung (W)** und die zugehörige Modbus-Rückmeldung anhand der ausgewählten Betriebsart derselben Batterie in der Fronius-Modbus-Integration. Beide Entitäten müssen verfügbar sein. Bei fehlender Rückmeldung zum Entladeprofil fordert Open HEMS **Halten** an.

## Batterie mit PV laden und für den Hausverbrauch entladen

1. Wähle unter **Messungen** den Batterie-Ladezustand. Wenn du PV-Schwellen verwenden möchtest, wähle auch die PV-Leistung. Für die Überschussschwelle brauchst du die Netzleistung und die vorzeichenbehaftete Batterieleistung. Prüfe die beiden Vorzeicheneinstellungen.
2. Wähle unter **Batterie** die Fronius-Entitäten **Betriebsart** und **Netzladen erlauben (Modbus)**. Der Betriebsart-Selektor muss Halten, nur Laden und nur Entladen anbieten. Wähle **«Batterie» speichern**.
3. Öffne **Regeln → Batteriezyklus nach Ladezustand** oder wähle unter Batterie **Zum Batteriezyklus**. Auch ein deaktivierter Zyklus bleibt in der Liste sichtbar. Wähle **PV-Batteriesteuerung aktiv**, setze die Grenzen und die gewünschte PV-Freigabe. Prüfe die Regelvorschau und wähle **«Regeln» speichern**.

| Einstellung | Bedeutung | Beispiel |
| --- | --- | --- |
| **Laden bis (%)** | Bei dieser oberen Grenze wechselt Open HEMS in die gewählte Betriebsart. | 80 % |
| **Betriebsart nach der Ladegrenze** | **Automatik**, **Halten**, **Nur Laden** oder **Nur Entladen**. Bei neuen Einrichtungen ist Automatik vorausgewählt, sofern der Betriebsart-Selektor sie anbietet. Bei bestehenden Einrichtungen ohne gesetzte Auswahl gilt weiterhin Nur Entladen. | Automatik |
| **Neuer Ladezyklus bei (%)** | Bei dieser unteren Grenze wechselt die Batterie in die Ladephase. Wähle einen bei deinem Fronius erreichbaren Wert auf oder über der eingestellten Mindest- und Notstromreserve. | 45 % |
| **Zusätzliche PV-Freigabe** | **Ohne zusätzliche Freigabe** überlässt dem Fronius den Ladestart aus verfügbarer PV-Energie. **Nach PV-Schwellen** prüft die eingetragenen Wattwerte und die Stabilitätszeit. | Ohne zusätzliche Freigabe |
| **Mindest-PV-Überschuss (W)** | Geschätzter Überschuss nach Hausverbrauch. Die laufende Batterieladung wird zurückgerechnet. Batterieeinspeisung zählt nicht als PV-Überschuss. | 300 W |
| **Mindest-PV-Leistung (W)** | Aktuelle gesamte PV-Produktion. | 1’000 W |
| **Schwellen verknüpfen** | **UND** verlangt beide eingetragenen Schwellen. **ODER** erlaubt Laden, sobald eine der eingetragenen Schwellen erfüllt ist. Du kannst eines der Felder leer lassen. | UND |
| **PV-Freigabe stabil für (s)** | So lange muss die PV-Bedingung vor dem Start oder Wiederanlauf durchgehend erfüllt sein. | 30 s |

Ohne PV-Verteilung gilt folgende Vereinfachung. Wenn du nur die PV-Freigabe oder die Betriebsart nach der Ladegrenze änderst, übernimmt Open HEMS die Einstellungen direkt. Eine laufende Ladung bleibt freigegeben, solange sie die neuen Bedingungen erfüllt. Bei **Nach PV-Schwellen** gilt nach einer Pause die eingestellte Stabilitätszeit. Die eingetragenen Schwellen bleiben beim Wechsel zur anderen Option gespeichert.

In der Ladephase sperrt Open HEMS die Entladung und bestätigt vor der Ladefreigabe, dass die Modbus-Netzladefreigabe ausgeschaltet ist. Der Fronius regelt die tatsächliche Ladeleistung. Fällt eine konfigurierte PV-Freigabe weg, pausiert die Batterie bis zur erneuten Freigabe. Nach Erreichen der oberen Grenze gilt die gewählte Betriebsart. Mit **Automatik** entscheidet Fronius über Laden und Entladen, während Open HEMS die Netzladefreigabe ausgeschaltet hält. Die obere Grenze ist in diesem Modus ein Umschaltpunkt. Fronius kann mit verfügbarem PV-Strom darüber hinaus laden. Die zusätzlichen PV-Schwellen gelten für die Ladephase. **Halten** und **Nur Laden** können den nächsten Zyklus verzögern, weil die Entladung gesperrt bleibt. Sobald die Batterie die untere SoC-Grenze erreicht, beginnt der nächste Ladezyklus. Die Leistungswerte für konfigurierte PV-Schwellen müssen alle 30 Sekunden gemeldet werden, der Ladezustand alle 120 Sekunden. Nach einem Neustart wird die zuletzt gespeicherte Phase für dieselbe Betriebsart-Entität übernommen. Bei der ersten Einrichtung zwischen den beiden Grenzen beginnt Open HEMS mit der Ladephase.

In der **Systemübersicht → Batterie** stehen die Phase, der Grund für die Ladefreigabe oder Sperre und die Rückmeldung zu den Fronius-Befehlen. Eine Sperre kann beispielsweise durch fehlende Phasenstrommessungen, zu wenig PV-Überschuss oder die noch aktive Netzladefreigabe ausgelöst werden. Unter **Ausgänge** kannst du die Fronius-Entitäten einer Gerätegruppe zuordnen. Solange Open HEMS die Batterie per Zyklus oder Betriebsartregel steuert, hat diese Steuerung Vorrang vor konkurrierenden Geräteabläufen, auch vor der Tarif-Ladevorlage. Für einen manuellen Test am Fronius deaktiviere zuerst den Batteriezyklus und die Betriebsartregeln. Beim Deaktivieren fordert Open HEMS einmal **Halten** an. Wähle danach am Fronius **Automatik**, wenn der Wechselrichter die Batterie wieder selbst regeln soll.

## PV-Strom für den Hochtarif reservieren

Aktiviere den Batteriezyklus unter **Regeln** und wähle unter **Stromtarife** einen [VSE- oder Wochentarif mit zwei Preisstufen](STROMTARIFE.md#hoch--und-niedertarif-als-regel-verwenden). Öffne **Regeln → Batteriezyklus nach Ladezustand → Kostenoptimierung** und aktiviere **Tarifabhängige Batteriesteuerung**. Prüfe die Regelvorschau und speichere die Änderungen.

| Tarifstufe | Vorauswahl | Wirkung |
| --- | --- | --- |
| Hochtarif (HT) | Automatik | Fronius darf PV-Überschuss speichern und den Hausverbrauch bis zur unteren SOC-Grenze aus der Batterie decken. |
| Niedertarif (NT) | Nur Laden | PV-Überschuss darf die Batterie laden. Fehlende Energie für das Haus kommt aus dem Netz. Die Batterie darf auch nach Erreichen des Ziel-SOC nicht entladen. |

Die Wahl gilt ab dem Tarifwechsel, auch zwischen den SOC-Grenzen. Bei 60 % SOC, einer unteren Grenze von 40 % und einem Ziel von 80 % darf die Batterie im HT bereits den Haushalt versorgen. Die Ladephase bestimmt weiterhin den Vorrang der Batterie bei der PV-Verteilung. In dieser Phase gelten zusätzliche PV-Schwellen für die Ladung. Solange sie bei gültigen Messwerten nicht erfüllt sind, erlaubt **Automatik** oberhalb der unteren Grenze nur die Entladung.

Bei unbekannter Tarifstufe sperrt der Zyklus die Entladung. Er erlaubt PV-Laden nur, wenn beide Betriebsarten es zulassen. Andernfalls gilt **Halten**. Die Tarifsteuerung fordert keine Netzladung an. **Regelvorschau** und **Systemübersicht → Aktive Regeln** zeigen Tarifstufe und Betriebsart. Die Tarifsteuerung ist anfangs ausgeschaltet. Wenn du sie ausschaltest, gilt wieder die bisherige **Betriebsart nach der Ladegrenze**.

### Ausnahme über die Regelpriorität

Lege bei Bedarf eine **Batterie-Betriebsart** mit **Automatik** an. Kombiniere zum Beispiel **Tarifstufe = Niedertarif** und **PV-Prognose morgen > 15 kWh** über **AND**. Wähle für die Prognose die passende Entität. Ziehe die Regel über den Batteriezyklus und aktiviere sie.

Solange die Ausnahme greift, steuert Fronius die Batterie mit seiner eigenen Mindestreserve. Soll auch die Ausnahme eine höhere SOC-Grenze einhalten, ergänze diese als Bedingung. Open HEMS verfolgt die SOC-Phase weiter und prüft bei aktivem Zyklus auch in **Automatik** die ausgeschaltete Netzladefreigabe. Die PV-Verteilung bleibt nach Bestätigung der Betriebsart verfügbar. Bei ausbleibender oder veralteter Prognose greift wieder die nächste passende Regel.

## PV-Überschuss mit Ziel-SOC verteilen

Unter **Lasten → PV-Verbraucher hinzufügen** hinterlegst du Mindestleistung, Maximalleistung und Schrittweite einmal je Gerät. Unter **Regeln → Batteriezyklus nach Ladezustand → PV-Verteilung** wählst du die Geräte aus. Die Regel speichert ihre Kennungen und die optionale Priorität. Änderungen an den Leistungswerten gelten damit auch in der Regel. Die Zuordnung bleibt beim Umbenennen erhalten.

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
2. Ordne unter **Batterie** die Betriebsart und die Netzladefreigabe zu und speichere. Aktiviere unter **Regeln** den Batteriezyklus. Wähle nach der Ladegrenze **Automatik** oder aktiviere die Tarifsteuerung im Batteriezyklus. Für direktes Laden aus PV eignet sich **Ohne zusätzliche Freigabe**.
3. Aktiviere unter **Regeln → Batteriezyklus nach Ladezustand** die PV-Verteilung. Für das Ladeziel und die untere Grenze gelten die Werte im Abschnitt **Ladezustand** derselben Regel. Beispielsweise beginnt bei 78 % ein neuer Ladezyklus bis 80 %.
4. Gib nutzbare Batteriekapazität, maximale Ladeleistung, Ladewirkungsgrad und eine Zielzeit oder Sonnenuntergang an. Die Prognosereserve reduziert die erwartete künftige Erzeugung. Die Leistungsreserve in W bleibt bei der Auswahl der Stufen frei.
5. Wähle mindestens eine Last. Prüfe die schreibgeschützte Regelvorschau. Erst mit **Steuerung durch PV-Regel erlauben** an der jeweiligen Last und der gespeicherten Zuordnung übernimmt Open HEMS deren Ausgänge. Beim Speichern kann der Regler direkt Befehle senden.

**Batterie schnellstmöglich laden** lässt Fronius mit dem verfügbaren PV-Überschuss laden. Bis zum Ziel nutzt eine Last nur die verbleibende Einspeisung, z. B. an der Ladeleistungsgrenze. Bei 15,79 kWh nutzbarer Kapazität, 44 % SOC, Ziel 80 % und 95 % Wirkungsgrad fehlen rund 5,98 kWh. Ab 11 Uhr mit 2 kW Überschuss ist das Ziel gegen 14 Uhr erreichbar. Danach kann eine Last mit 750-W-Stufen bei 50 W Reserve 1’500 W nutzen. Bei 500 W bleibt sie aus.

**Eigenverbrauch optimieren** kann eine ganze Stufe früher freigeben. Dazu schätzt Open HEMS bis zur Zielzeit pro Zeitabschnitt die nach Hausverbrauch und Ladegrenze nutzbare Energie. Die ersten fünf Minuten beruhen auf der aktuellen PV-Leistung. Für den Rest kommen Stundenwerte oder eine Tageslichtkurve aus der Ertragsprognose zum Einsatz. Nur ein späterer Überschuss unterhalb der kleinsten nutzbaren Stufe kann eine vorgezogene Ladung ersetzen. Die Energiereserve muss dafür mindestens fünf Minuten bzw. die längere Mindestlaufzeit abdecken. Die Prognose wird laufend neu bewertet. Bei fehlender Reserve, abgelaufener Zielzeit oder fehlender Prognose hat die Batterie Vorrang. Die Zielzeit ist eine Schätzung. Der Regler fordert keine Netzladung an.

### Auswahl und Rückmeldung

Pro Regel wird jeweils **eine** steuerbare Last bedient. Zuerst prüft Open HEMS Anforderung, Betriebsart, Sperren, Messwerte, Stellbereich und Stromreserve. Unter den geeigneten Lasten gilt die höhere Prioritätszahl. Bei gleicher oder fehlender Priorität gewinnt die grösste nutzbare Leistung in ganzen Stufen. Bei Gleichstand läuft das aktive Gerät weiter. Eine Mindestlaufzeit wirkt nur bei ausreichender Leistung und gültigen Freigaben. Bei einem Wechsel wartet Open HEMS auf Abschaltung, Leistungsrückgang und frische Netzströme. Zieht ein Gerät drei Minuten lang weniger als die Hälfte seiner Mindestleistung, pausiert es für fünf Minuten.

Die Leistungsbilanz zählt den gemessenen Verbrauch der laufenden Last einmal zurück. In der Ladephase gilt die tatsächliche Netzleistung. In Automatik gilt Netzleistung plus Batterieleistung mit Bezug und Entladung positiv. Ist die Batterie voll und ihre Leistung null, bleibt die Netzleistung. Bei 1’500 W Heizleistung, 500 W Batterieladung und 0 W am Netz erhält der Heizstab −500 W. Die 1’500 W sind im gemessenen Restwert bereits berücksichtigt.

Für **ASKOHEAT+** kannst du eine vorhandene Home-Assistant-Zahlenentität für [Load Feedin, Register 202](https://www.download.askoma.com/askofamily_plus/modbus/askoheat-modbus.html) verwenden. Aktiviere den passenden Gerätemodus und vermeide weitere Schreiber auf dem Messwert. Die Integration öffnet selbst keine Modbus-Verbindung. Änderungen überträgt sie im Regelzyklus von rund fünf Sekunden, unveränderte aktive Einspeisewerte spätestens nach rund 30 Sekunden. Beim Stoppen meldet sie einen positiven Bezug in Höhe der aufgerundeten Maximalleistung und schaltet einen zugewiesenen Freigabeschalter aus. Prüfe am Gerät, dass Heizung und eigene Abschaltung bei Kommunikationsausfall wie vorgesehen funktionieren.

Die Regel benötigt aktuelle Leistungs- und Phasenmessungen innerhalb von 15 Sekunden. PV-, Netz-, Batterie- und laufende Geräteleistung dürfen höchstens fünf Sekunden auseinanderliegen. Netzbezug oder Batterieentladung über der Leistungsreserve, fehlende Messwerte, Überlast und gesperrte Eingänge stoppen die PV-Freigabe. Im Zyklus erlauben **Automatik** und **Nur Laden** die Verteilung. Bei einer vorrangigen Betriebsartregel erlaubt nur **Automatik** die Verteilung. Bei aktivem Inselschutz pausiert sie auch bei unklarer Versorgung. Der Regler kann bei einer unterbrochenen Verbindung keine physische Abschaltung garantieren. **Systemübersicht → Batterie** zeigt die letzte Entscheidung und **Geräte und Messungen** die Rückmeldung der Ausgänge.

## Laststeuerung je Aussenleiter einrichten

- **Ein / Aus.** Gib für jeden benutzten Aussenleiter die Stromaufnahme an, die vor dem Einschalten reserviert werden muss. Verwende dafür den erwarteten Spitzenwert einschliesslich Anlaufstrom.
- **Symmetrisch.** Wähle den gemeinsamen Sollwert in A und den gemessenen Verbraucherstrom je benutztem Aussenleiter. Der kleinste verfügbare Strom bestimmt den gemeinsamen Sollwert.
- **Asymmetrisch.** Wähle den gemessenen Verbraucherstrom und einen unabhängigen A-Sollwert pro benutztem Aussenleiter. Unter **Zuleitung** müssen die Netzströme und Spannungen aller drei Aussenleiter und die zulässige Schieflast in VA hinterlegt sein.

Bei asymmetrischer Steuerung zeigt die Konfiguration eine Warnung und verlangt die Bestätigung der physischen Zuordnung. L1 am Netz-Messpunkt, L1 an der Verbrauchermessung und der Sollwert für L1 am Verbraucher müssen denselben Aussenleiter betreffen. Dasselbe gilt für L2 und L3. Änderst du die Zuordnung unter **Zuleitung**, bestätigst du sie vor dem Speichern für jede betroffene Last direkt in diesem Reiter.

Verwende pro Phase einen tatsächlichen, zeitnah aktualisierten Messwert. Open HEMS prüft die Struktur und Aktualität der Zuordnung. Die physische Zuordnung ist an der Anlage zu verifizieren. Der Schieflastvergleich verwendet die aus Netzstrom und Spannung ermittelten Phasenwerte. Werden erforderliche Werte ungültig oder überschreitet der Vorschlag die eingestellten Grenzen, wird der Verbraucher pausiert. Bei Kommunikationsausfall muss die Ladeeinrichtung vor Ort auf einen sicheren Wert begrenzen oder stoppen. [WV-CH 2025, Kapitel 1.6](https://www.strom.ch/de/media/13359/download#page=11) · [Kapitel 12.1](https://www.strom.ch/de/media/13359/download#page=41)

Die Messpunkte und Ausgänge des bestehenden Wallbox-Reglers stehen unter **Lasten → Bestehenden Wallbox-Regler konfigurieren**. Wähle unter **Regeln → Last schalten** das Ziel **Ladestation**, um die Ladefreigabe zu programmieren. Zum Wechsel auf ein neues Lastprofil entferne die bisherige Ladestationsregel und ordne Schalter und Sollwert dem neuen Profil zu.

## Tarif und Wirkungsgrad

Ein Wochentarif kann beispielsweise montags von 00:00 bis 06:00, 06:00 bis 21:00 und 21:00 bis 24:00 unterschiedliche Preise haben. Die Intervalle eines Tages dürfen sich nicht überschneiden. Preisregeln werten das aktuelle Intervall aus. Für die Planung des günstigsten zusammenhängenden Fensters braucht der betreffende Tag eine vollständige Abdeckung. Bei einer API zeigt **API prüfen** die Zahl der eingelesenen Intervalle und den Preis für den aktuellen Zeitpunkt. Das JSON-Format beschreibt die [Lastmanagement-Anleitung](LASTMANAGEMENT.md#preisquelle-anbinden).

Unter **Wirkungsgrad** kannst du frei zusammengesetzte Formeln speichern. Die Bausteine lassen sich per Ziehen oder mit den Pfeilen verschieben. Du siehst die aktuellen Messwerte und das Ergebnis im Editor. Die [Anleitung für freie Formeln](WIRKUNGSGRAD.md) erklärt Einheiten, Rechenbeispiele und die Migration ab 0.12.0.

Bestehende Einträge und Optionen aus 0.5.1 werden übernommen. Die Zusammenstellung der Gerätegruppen, neue Regeln und asymmetrische Lastregler richtest du bei Bedarf ein.
