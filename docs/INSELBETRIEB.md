# Inselbetrieb und Akkurestlaufzeit

Die Erkennung ist nach einem Update **ausgeschaltet**. Open HEMS wertet Messungen aus und steuert zugeordnete Verbraucher. Der Wechselrichter und die Umschalteinrichtung bleiben für die Stromversorgung und die Netztrennung zuständig. Eine Freigabe in Open HEMS ersetzt keinen Geräteschutz.

## Zuerst beobachten

1. Öffne **Konfiguration → Zuleitung → Backup / Inselbetrieb**. Wähle **Beobachten** und die Entität für die Hausfrequenz. Sie muss während eines Netzausfalls weiter in Hz oder kHz melden. Im Beobachtungsmodus bleiben die bisherigen Steuerungen aktiv.
2. Prüfe die Anzeige bei bekannter Versorgung und das Meldeintervall der Entitäten. Ein ausgefallener Zähler allein bestätigt keinen Inselbetrieb. Ein optionales Stellungssignal muss zur Frequenz passen. Ein bedeutet Insel, Aus bedeutet Netz.
3. Ordne unter **Ersatzmessungen** die gesamte versorgte Hausleistung zu. Ein Fronius Smart Meter oder ein Shelly Pro 3EM am Netzanschluss erfasst im Inselbetrieb den Hausverbrauch nicht. Wenn genau ein Wechselrichter das ganze Haus versorgt, kann seine AC-Abgabe als Schätzung dienen. Prüfe das Vorzeichen. Wähle bei Bedarf andere Quellen für Ladezustand, Batterieleistung und PV-Leistung. Leere Felder übernehmen die bisherigen Quellen und Vorzeichen.
4. Trage unter **Batterie → Akkurestlaufzeit** Kapazität, Reserve, Wirkungsgrad und maximal berücksichtigte PV-Nachladung ein. Ordne unter **PV-Prognosen** zum Beispiel Nordost und Südwest einmal pro Dachfläche zu.
5. Prüfe Lasten, Bedarfsentitäten, Abschaltmöglichkeiten und Empfänger. Wähle erst danach **Aktiv**. Nach jedem Start oder Neuladen bleibt die automatische Steuerung bis zur Bestätigung der Versorgung gesperrt.

## Erkennung bei 51 Hz

| Anzeige | Standardeinstellung im aktiven Modus |
| --- | --- |
| Inselprüfung | 50,8 bis 51,2 Hz über mindestens 10 Sekunden und mindestens drei neue Meldungen |
| Inselbetrieb | Bestätigt. Bei weiteren Messungen bleibt die Insel zwischen 50,7 und 51,3 Hz bestätigt. Die Übersicht zeigt dezente rote Diagonalstreifen. |
| Netzprüfung | 49,8 bis 50,2 Hz und aktuelle Werte für die konfigurierte Netzleistung und alle zugeordneten Netzströme über mindestens 60 Sekunden. Mindestens drei neue Messungen sind erforderlich. |
| Netzbetrieb | Die reguläre Steuerung kann wieder arbeiten. |
| Versorgung unklar | Messung fehlt, ist zu alt, liegt ausserhalb des Bereichs oder widerspricht dem Stellungssignal. Freigaben verfallen. |

Inselfrequenz, Bestätigungszeiten und maximales Meldealter sind einstellbar. Bei der Erkennung gilt standardmässig ein Alter von höchstens 15 Sekunden. Prüfe den Wert insbesondere bei langsam aktualisierten Zählern. Wiederholtes Lesen derselben Meldung bestätigt keinen Wechsel. Kehrt der Netzanschluss früher zurück als die Versorgung des Hauses, bleibt bei 51 Hz der Inselbetrieb bestehen.

## Was beim Wechsel passiert

Im aktiven Modus pausieren ausserhalb des bestätigten Netzbetriebs die regulären Schaltungen, Batterie- und Tarifvorgaben. Auch kombinierte Regeln mit Preis, Tariffenster oder Hoch- und Niedertarif werden ausgesetzt. Open HEMS gibt keine neue Betriebsart für die Batterie vor. Zuvor gesendete Vorgaben können im Wechselrichter weiter gelten. Prüfe sie am Gerät.

Open HEMS fordert das Ausschalten aller aktiv verwalteten Lasten, der gesteuerten Ladestation, der Lastabwurfschalter und der von aktiven Geräteabläufen eingeschalteten Schalter an. Die Netzladefreigabe der Batterie ist davon ausgenommen. Eine fehlende Ausschaltbestätigung erscheint in der Übersicht. Bei Tasten, Zahlenwerten und Auswahlfeldern lässt sich kein allgemeiner Aus-Befehl ableiten. Verwende für unterbrechbare Verbraucher einen tatsächlichen Freigabeschalter.

## Ersparnis im Inselbetrieb

Bei aktivierter Kostenerfassung zählt der gesamte versorgte Hausverbrauch einschliesslich Leistungsspitzen zur **Ersparnis gesamt**. Die Vergleichsbatterie pausiert. Dem Anteil **Davon durch Open HEMS** wird für die Inselzeit kein zusätzlicher Vorteil zugerechnet. Open HEMS bewertet ihn mit dem Bezugspreis, der zur jeweiligen Zeit im Netzbetrieb gegolten hätte. Die Tarifregeln bleiben ausgesetzt. Netzbezug, Einspeisung und reale Netzkosten betragen für diese Zeit null.

Die Berechnung beginnt mit aktuellen Messwerten im bestätigten Inselbetrieb. Vorrang hat die unter **Ersatzmessungen** gewählte Hausleistung. Fehlt sie, kann der unter **Energiekosten** zugeordnete Hausenergiezähler einspringen, sofern er die versorgten Verbraucher weiterhin erfasst. Die [Kostenberechnung](ENERGIEKOSTEN.md#ersparnis-im-inselbetrieb) lässt Zeiten mit unklarer Versorgung, fehlenden Messwerten oder fehlendem Bezugspreis offen.

## Freigaben und Benachrichtigungen

- Hinterlege je Verbraucher oder Ladestation einen eigenständigen **Bedarf**. Eine Last ohne Bedarfsentität bleibt in der Insel ausgeschaltet. Die vorhandene Kontaktart des Eingangs wird berücksichtigt.
- In **Zuleitung → Backup / Inselbetrieb → Lastfreigabe und Inselgrenzen** sind eine Gesamtgrenze in W und eine Grenze je Phase in A mit geeigneter Reserve erforderlich. Ordne die Ströme der versorgten Hausseite für alle konfigurierten Phasen und die Spannungen der Lastphasen zu. Für asymmetrische Steuerung sind alle drei Spannungen nötig. Kontrolliere die Phasenzuordnung erneut.
- Eine Anforderung erzeugt im bestätigten Inselbetrieb eine Meldung in Home Assistant. Administratoren können in der Systemübersicht **Freigeben** oder **Ablehnen**. Unter **Benachrichtigungen** kannst du zusätzlich die Benachrichtigungsaktionen der gewünschten Companion Apps auswählen. Nur Geräte mit Unterstützung für Aktionsschaltflächen ermöglichen eine Entscheidung direkt in der Nachricht.
- Die erste gültige Antwort gilt nur für den laufenden Bedarf. Nach Ablehnung oder Fristablauf (standardmässig fünf Minuten) bleibt die Last aus, bis ein neuer Bedarf anliegt. Ende des Bedarfs, Wechsel der Versorgung und Neuladen verwerfen die Freigabe. Eine alte Nachricht kann keine neue Anfrage beantworten.
- Auch nach Zustimmung prüft Open HEMS Abschaltbestätigung, Eingangsfreigaben, aktive Aussperrungen, Mindestpause, Hausleistung, Phasenströme und Leistungsreserve. Strom- und Spannungsmessungen dürfen höchstens 15 Sekunden alt sein. Die Steuerung wartet nach einer Erhöhung auf neue Messwerte und mindestens 15 Sekunden. Bei fehlenden Voraussetzungen kann die Last trotz Freigabe aus bleiben. Liegen die Voraussetzungen wieder vor, darf sie beim selben genehmigten Bedarf erneut starten.
- Unter **Benachrichtigungen** lassen sich zusätzlich Meldungen für eine Versorgungsart, eine sperrende Eingangsfreigabe oder die erfüllten Bedingungen einer aktivierten Last-, Geräte- oder Batterieregel anlegen. Der Auslöser bestätigt keine Schaltung. Wähle Titel, Text, Art und optional einen Wiederholungsabstand. Bei 0 Minuten erfolgt eine Meldung pro Eintritt. Der Verlauf enthält die letzten 30 Ereignisse seit dem Laden der Integration.

## Wechselrichterreserve

Unter **Zuleitung → Backup / Inselbetrieb → Lastfreigabe und Inselgrenzen** trägst du die **Dauerleistung** für den Notstrombetrieb in W und die Stromgrenze je Aussenleiter in A ein. Plane die erforderliche Reserve bereits bei diesen Werten ein. Kurzzeitige Spitzenleistungen bleiben für Anlaufvorgänge frei. Die Hauptsicherung am Netzanschluss bestimmt diese Grenzen im Inselbetrieb nicht.

Ordne die gesamte versorgte AC-Hausleistung, die Ausgangsströme und die Spannungen gegen Neutralleiter zu. Wenn ein Wechselrichter allein das ganze Haus versorgt, kannst du seine AC-Abgabe ausdrücklich als Hausleistung auswählen. Die automatische Ersatzmessung der Laufzeitschätzung reicht für eine Lastfreigabe nicht aus. Überprüfe die Phasenzuordnung von Zuleitung, Wechselrichter und Verbrauchern.

### Verfügbare Leistung aus PV und Batterie

Ohne zusätzliche Quellen gilt die feste Gesamtgrenze. Wenn sich die verfügbare Leistung während des Betriebs ändert, kannst du unter **Verfügbare Leistung aus PV und Batterie** eine zusätzliche Grenze hinterlegen.

- Wähle entweder eine Gesamtleistung oder getrennte Beiträge, zum Beispiel die aktuelle Leistung von PV1 und PV2 und die **aktuell maximal zulässige Entladeleistung** des Batteriemanagements. Verwende jede Quelle genau einmal. Die momentane Batterieentladung sagt nicht aus, wie viel die Batterie liefern könnte. Verwende weder Ladezustand noch Tagesprognose oder DC-Gesamtleistung mit bereits enthaltenem Batterieanteil als zusätzlichen Beitrag.
- Alle Quellen müssen auf derselben Seite gemessen sein und nichtnegative Leistungswerte liefern. **Nutzbarer Anteil der Summe (%)** ist bei gewählten Quellen erforderlich. Bei bereits verfügbarer AC-Leistung sind 100 % möglich. Bei DC-Werten berücksichtige Umwandlungsverluste und eine geeignete Reserve. Der Faktor ist unabhängig von den für die Laufzeit geschätzten Wirkungsgraden.
- Open HEMS multipliziert die Summe mit diesem Anteil und wählt den kleineren Wert aus Ergebnis und fester Gesamtgrenze. Bei 1 kW PV, 5 kW verfügbarer Batterieentladung und 90 % Anteil ergeben sich beispielsweise 5,4 kW. Ein Messwert von 0 W zählt. Fehlt ein gewählter Beitrag oder ist er veraltet, sperrt Open HEMS die Freigabe und fordert das Abschalten laufender verwalteter Lasten an.

### Was die Übersicht anzeigt

| Anzeige | Berechnung |
| --- | --- |
| Gesamtreserve | Wirksame Gesamtgrenze abzüglich versorgter Hausleistung |
| L1, L2, L3 | Stromgrenze pro Phase abzüglich Betrag des jeweiligen Ausgangsstroms |
| Symmetrisch je Phase | Kleinerer Wert aus knappster Phasenreserve und Gesamtreserve geteilt durch die Summe der gemessenen Phasenspannungen, mindestens 0 A |

**Beispiel** · Bei 8’000 W Dauerleistung, 16 A je Phase, dreimal 230 V und noch keiner Last ergibt sich für gleichmässige Belastung rund 11,59 A je Phase. Mit 4’000 W Hausverbrauch und 14 A, 2 A, 2 A verbleiben 4’000 W und 2 A, 14 A, 14 A. Symmetrisch bleiben 2 A je Phase. Eine einzelne 13-A-Last an L2 beansprucht rechnerisch 2’990 W und passt noch in beide Grenzen. An L1 wäre sie gesperrt.

Die Phasenreserven sind keine voneinander unabhängigen Leistungszusagen. Für eine Schaltlast rechnet Open HEMS beim Start mit ihrem Maximalstrom. Bei einstellbaren Verbrauchern und der Wallbox begrenzt es die Sollwerte vor dem Runden auf die Geräteschritte. Es berücksichtigt nur zusätzliche Ströme und rechnet eine vorgesehene Senkung auf einer anderen Phase erst nach der Messung an. Mindeststrom, bestätigte Phasenzuordnung und die Schieflastprüfung für asymmetrische Lasten bleiben wirksam.

Die für eine Freigabe benötigten Messungen müssen aktuell sein und dürfen höchstens fünf Sekunden auseinanderliegen. Für Hausleistung, Quellen, Ströme und Spannungen gilt in der Freigabeprüfung eine Obergrenze von 15 Sekunden. Eine überschrittene Grenze kann eine bereits freigegebene Last abschalten. Die Zustimmung für den laufenden Bedarf ersetzt keine Prüfung. Die **Wechselrichterreserve** betrifft die momentan mögliche Leistung. Das **Verbrauchsbudget** weiter unten ist ein Richtwert für den Durchschnitt bis zur nächsten PV-Deckung.

## Restlaufzeit im Inselbetrieb

Sobald Open HEMS im Modus **Aktiv** die Insel bestätigt, zeigt die Übersicht bei der Versorgung **Akkurestlaufzeit wird ermittelt**, die aktuelle Last und die noch fehlende Messzeit. Der Countdown startet bei 5:00. Die Zeit vor der Bestätigung zählt nicht. Im Modus **Beobachten** wird keine Inselprognose erstellt.

- **Ab fünf gültigen Messminuten** rechnet Open HEMS mit dem zeitgewichteten Mittel seit der Bestätigung. Alle versorgten Lasten einschliesslich Spitzen zählen. Die Abzüge aus dem Netzprofil und der Filter für die Grundlast bleiben hier ausser Betracht.
- **Ab einer Stunde** zählen die gültigen Abschnitte der letzten 60 Minuten. Die Schätzung passt sich mit neuen Meldungen an.
- **Bei Messlücken** bleibt die Laufzeit ohne aktuellen Leistungswert offen. Nur die Zeit zwischen zwei Meldungen derselben Quelle bis zum maximalen Meldealter zählt. Wiederholtes Lesen und Quellenwechsel füllen keine Lücken. Gemessene 0 W zählen zur Messzeit. Bei einem Mittel von 0 W lässt sich keine endliche Entladezeit angeben.
- **Bei Verlust der Inselbestätigung**, Neustart oder Neuladen beginnt die Messung bei der nächsten bestätigten Insel von vorn. Das gespeicherte Netzprofil bleibt erhalten.

Vorrang hat **Zuleitung → Backup / Inselbetrieb → Hausleistung im Inselbetrieb**. Fehlt ein gültiger Wert, nutzt die Laufzeitschätzung die unter **Messungen → Energiefluss** hinterlegte AC-Abgabe des Wechselrichters mit dem dort gewählten Vorzeichen. Die Karte nennt die Quelle und kennzeichnet die **AC-Schätzung**. Sie ist nur aussagekräftig, wenn dieser Wechselrichter alle versorgten Verbraucher allein speist. Der Smart Meter am Netzanschluss wird dafür nicht benötigt. Die AC-Abgabe enthält den Batterieanteil bereits. Die DC-Gesamtleistung eignet sich deshalb auch nicht als reine PV-Leistung. Verwende dafür die PV-Eingänge.

Diese automatische Ersatzmessung gilt nur für die Inselprognose. Lastfreigaben und Ersparnis behalten ihre eigenen Messvoraussetzungen. Der Sensor **Restlaufzeit bei Notstromverbrauch** liefert Stunden bis zur Reserve. Während der ersten fünf gültigen Minuten bleiben auch die bisherigen Laufzeitsensoren für Grundlast und aktuelle Last ohne Wert. Danach sind diese beiden bei gültiger zugeordneter Hausmessung weiterhin abrufbar.

## Verbrauchsbudget im Inselbetrieb

Die [Beispiele mit 20 % und 30 % SOC](LAUFZEIT_PRUEFEN.md#zwei-morgen-mit-derselben-pv-prognose) vergleichen Laufzeit, Verbrauchsbudget und Wechselrichterreserve bei derselben Last.

Nach fünf gültigen Messminuten zeigt die Übersicht neben der Restlaufzeit das **Verbrauchsbudget** und den **Spielraum**. Das Budget beantwortet die Frage, wie viel das Haus bis zur nächsten ausreichenden PV-Produktion im Mittel verbrauchen kann.

1. Open HEMS sucht in der aktuellen Stundenprognose für heute und morgen die erste Stunde, in der die PV-Leistung den mittleren Notstromverbrauch deckt. Bei einer DC-Prognose berücksichtigt es den Wirkungsgrad des Wechselrichters. Der Beginn dieser Stunde ist der Zielzeitpunkt in der Zeitzone von Home Assistant.
2. Open HEMS zieht die eingestellte Reserve ab und berücksichtigt die Wirkungsgrade für Batterieentladung und Wechselrichter. Die verbleibende Energie in Wh geteilt durch die Stunden bis zum Ziel ergibt das Budget in W, abgerundet auf ganze Watt. PV-Erträge vor dem Ziel bleiben als Puffer. Die Restlaufzeit rechnet diese Erträge weiterhin ein.
3. Eine hinterlegte **Grenze gesamt (W)** unter **Zuleitung → Backup / Inselbetrieb → Lastfreigabe und Inselgrenzen** begrenzt auch das Budget. In diesem Fall erscheint der Hinweis **Inselgrenze**. Ohne diese Einstellung kann der rechnerische Durchschnitt kurz vor dem Ziel sehr hoch werden.
4. Der **Spielraum** ist das Budget abzüglich der aktuellen Hausleistung. Die Anzeige aktualisiert sich mit den Messungen. Ein negativer Wert zeigt eine momentane Überschreitung. Für die Energiebilanz zählt der Durchschnitt über die verbleibende Zeit.

**Beispiel** · Sind nach Abzug von Reserve und Verlusten noch 720 Wh verfügbar und deckt die PV laut Prognose in 1½ Stunden den mittleren Verbrauch, beträgt das Budget 480 W. Bei 415 W aktueller Last bleiben 65 W Spielraum. Steigt die Last auf 600 W, zeigt die Übersicht −120 W.

Ein Tagesertrag allein liefert keinen verlässlichen Zeitpunkt. Fehlt eine aktuelle Stundenprognose, deckt keine Stunde den Verbrauch oder ist die entsprechende Stunde schon angebrochen, erklärt die Übersicht den Grund für das fehlende Budget. Es gilt dasselbe maximale Prognosealter wie für die Regeln. Bei fehlender Messung, fehlender Kapazität, 0 W im Mittel oder ausserhalb der bestätigten aktiven Insel gibt es ebenfalls keinen Budgetwert. Ist die Batteriereserve bereits erreicht und ein zukünftiges Ziel bekannt, beträgt das Budget 0 W.

Bei aktiver Erkennung stehen die beiden Home-Assistant-Sensoren **Verbrauchsbudget im Inselbetrieb** und **Verbleibendes Leistungsbudget im Inselbetrieb** in W zur Verfügung. Das Attribut `budget_until` enthält bei gültigem Budget den Zielzeitpunkt in UTC. Die Werte dienen der Orientierung. Sie ändern keine Freigaben oder Batteriebefehle und sagen nichts über die verfügbare Leistung einzelner Phasen aus.

## Grundlast und Restlaufzeit

Das [7-Tage-Verbrauchsprofil](KONFIGURATION.md#7-tage-verbrauchsprofil) erfasst den üblichen Verbrauch im Netzbetrieb separat. Während der Umschaltung und im erkannten Inselbetrieb pausiert die Erfassung. Die Laufzeitschätzung nach Profil pausiert ebenfalls. Der übliche Netzverbrauch fliesst damit nicht in die Schätzung für den Inselbetrieb ein.

Der Home-Assistant-Sensor für die Grundlast steht auch im Netzbetrieb zur Verfügung. Die Berechnung verwendet bis zu 15 Minuten der Hausleistung und gewichtet nach Zeit. Ein Anstieg von mindestens 450 W über den Median der letzten bis zu zwölf bereinigten Werte beginnt standardmässig eine Spitze. Währenddessen bleibt die Schätzung vorläufig. Nach drei Messungen unterhalb der halben Anstiegsschwelle über dem Vergleichswert verbindet Open HEMS den letzten Wert davor linear mit dem ersten Wert danach. Eine anhaltende Änderung zählt nach standardmässig 60 Minuten wieder zur Grundlast. Beide Schwellen sind einstellbar. Der Algorithmus erkennt Leistungsänderungen, keine einzelnen Geräte. Nach einem Neustart oder einer Messlücke von mehr als drei Minuten beginnt die Berechnung neu.

Unter **Batterie → Akkurestlaufzeit** stehen die Einstellungen unabhängig von der Inselerkennung zur Verfügung. Bestehende Angaben bleiben erhalten. Ist das Kapazitätsfeld leer, verwendet Open HEMS die Kapazität aus der PV-Verteilung, sofern dort eine hinterlegt ist. Die Reserve ist eine Rechengrösse. Sie setzt keine Lade- oder Entladegrenze am Wechselrichter.

Im Netzbetrieb zeigt die aufklappbare **Akkurestlaufzeit** unter **Leistung jetzt**, wie lange Batterie und PV den Bedarf ohne weiteren Netzbezug decken könnten. Im aktiven Inselbetrieb steht die Schätzung für den Notstromverbrauch direkt bei der Versorgung. Bei fehlenden Messungen gibt Open HEMS keinen alten Grundlastwert als neue Messung aus. Während der Umschaltprüfung bleibt die Laufzeit unbekannt.

Für jede Schätzung bis zur Reserve gibt es einen eigenen Laufzeitsensor. **Grundlast** verwendet die berechnete Grundlast des Hauses. **Aktuelle Last** rechnet mit dem momentanen Hausverbrauch einschliesslich Verbrauchsspitzen. Im Netzbetrieb wechselt **7-Tage-Profil** alle zwei Stunden zum passenden Verbrauchsmittel. Alle Schätzungen berücksichtigen die aktuelle PV-Leistung und die erwartete PV-Erzeugung. Über das Info-Symbol erhältst du eine Erklärung zur jeweiligen Berechnung. Grundlage ist die Kapazität bei 100 % multipliziert mit der Differenz zwischen Ladezustand und Mindestladestand in Prozentpunkten, geteilt durch 100.

1. Für die ersten fünf Minuten zählt die gemessene PV-Leistung, sofern sie aktuell ist. Anschliessend verwendet Open HEMS die stündlichen Prognosen für heute und morgen in zeitlicher Reihenfolge. Die gemessene Erzeugung dieses Zeitraums wird im verbleibenden Tagesbudget berücksichtigt.
2. Liegen nur Tageswerte vor, verteilt eine angenäherte Tageskurve den erwarteten Ertrag zwischen Sonnenaufgang und Sonnenuntergang am Standort von Home Assistant. Bei einer Gesamtprognose für heute zählt nur der noch bevorstehende Anteil. Eine explizite Restprognose hat Vorrang.
3. PV deckt zuerst den Verbrauch. Überschüsse können den Akku bis zur Kapazitätsgrenze und höchstens mit der eingetragenen Ladeleistung nachladen. Bei 0 W wird nur der Direktverbrauch berücksichtigt. Für Laden und Entladen gilt der Batteriewirkungsgrad je Richtung. Bei AC-Hausmessung berücksichtigt die Schätzung die DC-AC-Wandlung für den Hausverbrauch. DC-Überschuss lädt den DC-gekoppelten Akku direkt. Siehe [Wirkungsgrade für die Akkurestlaufzeit](WIRKUNGSGRAD.md#wirkungsgrade-für-die-akkurestlaufzeit).
4. Sobald die Reserve erreicht ist, endet die Schätzung. Spätere Sonne verlängert die Laufzeit dann nicht mehr. Ohne aktuelle Prognose und nach dem Prognosezeitraum wird keine weitere PV angerechnet.

Wetter, Abregelung und zusätzliche Verbraucher können die tatsächliche Laufzeit verändern. Fehlende Kapazität, fehlender Ladezustand oder eine unbekannte Last ergeben keine Laufzeitangabe.

## Reservezeitpunkt und Info-Popups

Klappe im Netzbetrieb **Leistung jetzt → Akkurestlaufzeit** auf. Die Zeile unter den Schätzungen nennt das verwendete Lastmodell. Sobald ein gelernter Block vor Erreichen der Reserve zum Einsatz kommt, gilt das **7-Tage-Profil**. Während der Lernphase gilt die **Grundlast**. Im aktiven Inselbetrieb erscheint die Karte direkt bei der Versorgung. Hier bestimmt der **mittlere Inselverbrauch** den Reservezeitpunkt. Die aktuelle Last zeigt daneben, wie lange die Batterie bei gleichbleibendem Momentanverbrauch reichen würde.

| Anzeige | Bedeutung |
| --- | --- |
| Batterie über Reserve | Gespeicherte Energie vor Verlusten. Bei 10 kWh Kapazität, 50 % SOC und 10 % Reserve sind es 4 kWh. |
| Reserve voraussichtlich | Zeitpunkt in der Zeitzone von Home Assistant. Bei bereits erreichter Reserve gilt der Zeitpunkt der Berechnung. Bei einer Profilreichweite von mindestens sieben Tagen ohne ermittelten Endzeitpunkt bleibt das Datum offen. |
| PV bis Reserve (DC) | Bis zum Reservezeitpunkt erwartete Erzeugung auf der DC-Seite, einschliesslich allfälliger ungenutzter Überschüsse. Bei fehlenden PV-Daten steht ein Strich. Bei einer gemessenen oder prognostizierten Null steht 0 kWh. |
| Prognosequelle | Stundenwerte, Tageswerte nach Sonnenstand, eine Kombination oder nur die ersten fünf Minuten mit aktueller PV-Leistung. Fehlen beide Quellen, rechnet Open HEMS ohne PV. |

Tippe auf **i** bei einer Schätzung. Das Popup zeigt die Berechnungsgrundlagen und den Vergleich **Ohne PV**. Er verwendet dieselbe Reserve und dieselben Verluste, lässt aber aktuelle und erwartete PV-Erzeugung weg. Der Vergleich im Profil bleibt offen, falls ohne PV bis zur Reserve kein gelernter Block zum Einsatz kommt. Die Grundlast hat einen eigenen Vergleich.

Im Popup **7-Tage-Profil** zeigt jeder Balken den Mittelwert für zwei Stunden. Der hinterlegte Block ist gerade aktiv. Der Lernstand zählt die Blöcke mit mindestens fünf erfassten Minuten. Unter **Messwerte** stehen Leistung, Tage und Messdauer je Block. Das Diagramm ist auch über das Info-Symbol im **7-Tage-Verbrauchsprofil** erreichbar.

Die Info-Symbole bei den Wirkungsgraden öffnen die [Messverläufe für Batterie und Wechselrichter](WIRKUNGSGRAD.md#messverläufe-in-der-systemübersicht). Alle Popups zeigen den Stand beim Öffnen. Schliesse und öffne sie erneut, um den neuesten Stand zu sehen.
