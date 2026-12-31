# Wirkungsgrad und freie Formeln

Öffne **Open HEMS → Konfiguration → Wirkungsgrad**. Wähle **Formel hinzufügen** für eine eigene Rechnung oder **Batteriezyklus hinzufügen** für die vorbereitete Messung mit der konfigurierten Batterieleistung. Beide Varianten lesen nur Messwerte. Sie senden keine Befehle an den Wechselrichter.

## Batteriezyklus messen

1. Wähle **Batteriezyklus hinzufügen**. Die Schaltfläche erscheint, sobald eine Batterieleistung eingerichtet ist. Die Vorlage übernimmt deren Vorzeichen und die hinterlegte SOC-Entität.
2. Gib die gewünschte **SOC-Differenz** je Richtung in Prozentpunkten ein. Möglich sind 0,1 bis 100 Prozentpunkte. Die Vorlage startet mit 10.
3. Prüfe die beiden Bausteine für die Batterieleistung. Die Formel lautet `Entladeenergie ÷ Ladeenergie × 100`. Bei positivem Entladevorzeichen steht die positive Leistung vor dem Divisionszeichen und der Betrag der negativen Leistung danach. Bei umgekehrtem Vorzeichen vertauscht die Vorlage die Auswertungen.
4. Speichere die Formel. Die Zähler **Laden** und **Entladen** sammeln die zurückgelegten SOC-Prozentpunkte und die zugehörigen kWh unabhängig voneinander. Die Messung kann mit jeder Richtung beginnen.

### Beispiel mit 20 Prozentpunkten

| SOC-Verlauf | Laden | Entladen | Stand |
| --- | ---: | ---: | --- |
| 40 → 52 % | 12 / 20 | 0 / 20 | Die Ladung bringt 12 Punkte. |
| 52 → 44 % | 12 / 20 | 8 / 20 | Der Ladestand sinkt um 8 Punkte. |
| 44 → 54 % | 20 / 20 | 8 / 20 | 2 zusätzliche Ladepunkte sind für die nächste Messung vorgemerkt. |
| 54 → 42 % | 20 / 20 | 20 / 20 | Beide Zähler haben das Ziel erreicht. |
| Beginn der nächsten Messung | 2 / 20 | 0 / 20 | Die vorgemerkte Ladeenergie zählt weiter. |

Open HEMS vergleicht jeweils die ersten 20 gemessenen Punkte jeder Richtung. Beträgt die Ladeenergie dafür 3,2 kWh und die Entladeenergie 2,88 kWh, ergibt sich **90 %**. Jeder Punkt fliesst nur einmal in ein Ergebnis ein. Ein Richtungswechsel lässt die bereits gemessenen Teilstrecken bestehen.

In der Systemübersicht siehst du vor dem ersten Ergebnis die beiden Zählerstände. Danach bleibt das letzte Ergebnis sichtbar. Im Editor zeigen zwei Balken den Fortschritt der laufenden Messung und die kWh je Richtung. Klappe **kWh je SOC-Punkt** oder **kWh der letzten Messung** auf, um die Energiemengen pro Punkt zu prüfen. Die Zeilennummer steht für den fortlaufenden Punkt je Richtung. Auch Zehntelpunkte zählen.

### Messgrenzen

- Verwende eine Leistung, die ausschliesslich den Energiefluss der Batterie misst. Eine gemeinsame AC-Leistung von PV und Batterie trennt die beiden Beiträge nicht. Ein DC-Batteriesensor erfasst nur die Verluste zwischen seinen Messpunkten.
- Alternativ kannst du zwei separate, aufwärtszählende Energiezähler mit **Zählerzuwachs (kWh)** verwenden. Ordne die Entladeenergie dem Zähler des Bruchs und die Ladeenergie dem Nenner zu. Beim ersten eindeutigen SOC-Schritt ordnet Open HEMS die Richtung anhand des gestiegenen Energiezählers zu. Sind vorher beide gestiegen, überspringt es den unklaren Abschnitt.
- Bei gleichbleibender SOC-Anzeige sammelt Open HEMS die gemessene Energie bis zum nächsten SOC-Schritt der jeweiligen Richtung. Bei einem Sprung über mehrere Prozentpunkte teilt es die Energie anteilig auf. Ein SOC-Schritt ohne passende Energie trägt keine Punkte bei.
- Der Wert ist eine **Schätzung**. Gleich viele SOC-Punkte können aus verschiedenen Ladezuständen, Leistungen und Temperaturen stammen. Für den Vergleich eines bestimmten Ladebereichs wählst du **Fester SOC-Bereich** mit festen Grenzen. Mit **Vollständiger Zyklus bis zurück zum Start-SOC** erfasst du beide Richtungen.

## Wirkungsgrade für die Akkurestlaufzeit

Öffne **Konfiguration → Batterie → Akkurestlaufzeit**. Die Einstellungen gelten für die Schätzungen bei Grundlast, bei aktueller Last und nach 7-Tage-Profil. Die Berechnung sendet keine Gerätebefehle. Regeln, die eine Laufzeit als Bedingung verwenden, können durch eine geänderte Schätzung früher oder später zutreffen.

### Batterie

| Auswahl | Bedeutung |
| --- | --- |
| Statisch | Der eingetragene Wert gilt je einmal beim Laden und beim Entladen. Bestehende Installationen behalten ihren bisherigen Wert. |
| Dynamisch · Batteriezyklus | Wähle die gespeicherte Prozentformel für Entladeenergie geteilt durch Ladeenergie. Open HEMS nimmt gleiche Wirkungsgrade für beide Richtungen an und berechnet die Quadratwurzel des Zykluswirkungsgrads. 81 % für den Zyklus ergeben 90 % je Richtung. |
| Dynamisch · je Richtung | Die gewählte Formel liefert bereits den Wirkungsgrad einer Richtung in Prozent. Open HEMS verwendet diesen Wert für beide Richtungen. |

Bei DC-seitiger Batteriemessung fehlen die Wandlungsverluste des Wechselrichters im Zykluswert. Dafür kannst du den Wechselrichter separat berücksichtigen. Verwende bei einer Messung, die bereits den gesamten Weg bis AC umfasst, 100 % für den zusätzlichen Wechselrichterfaktor. Sinkende Wirkungsgrade können die Schätzung verkürzen. Ein Kapazitätsverlust durch Alterung lässt sich daraus allein nicht bestimmen. Die Kapazität bei 100 % bleibt eine eigene Eingabe.

### Wechselrichter

- **Statisch** verwendet den eingetragenen Wirkungsgrad für DC → AC. Die Voreinstellung 100 % fügt keine weiteren Verluste hinzu.
- **Dynamisch · AC / DC gesamt** verwendet die momentane AC-Abgabe geteilt durch die DC-Gesamtleistung desselben Wechselrichters. Ordne beide unter **Messungen → Energiefluss** zu. Die DC-Gesamtleistung muss den tatsächlichen Eingang der Wandlung einschliesslich der Batterieflüsse abbilden. Die PV-Eingänge bleiben separat. Die Messung setzt mindestens 100 W positiven DC-Eingang und positive AC-Abgabe voraus. Beide Werte müssen höchstens zwei Minuten alt sein und dürfen höchstens fünf Sekunden auseinanderliegen. Der aktuelle Quotient ist eine Schätzung für die weitere Last.
- **Dynamisch · Messformel** verwendet eine separate Prozentformel, beispielsweise das Verhältnis der über denselben Zeitraum gemessenen AC- und DC-Energie.

Für die Bilanz **PV + Batterie + Netz** sind Wandlungsverluste bei DC-Messung bereits im ermittelten Verbrauch enthalten. Open HEMS lässt den zusätzlichen Wechselrichterfaktor bei dieser Methode im Netzbetrieb aus. Bei **Wechselrichter AC + Netz**, **Direkte Hausmessung** und im aktiven Inselbetrieb verwendet die Schätzung den gewählten Faktor.

### Messseiten und Ersatzwerte

Unter **Messseiten und Umwandlungsverluste** wählst du getrennt, ob die Live-PV-Leistung und die Prognose DC- oder AC-Werte liefern. Voreingestellt sind DC für die PV-Eingänge und AC für die Prognose. Prüfe die Bezugsseite deines Prognoseanbieters. Die Schätzung für einen DC-gekoppelten Speicher rechnet die AC-Hauslast und AC-Erzeugungswerte durch Division durch den Wechselrichterwirkungsgrad auf die DC-Seite um. Die PV-Nachladegrenze gilt dort vor den Ladeverlusten des Akkus.

Beispiel mit 800 W Hausverbrauch, 80 % Wechselrichterwirkungsgrad und 90 % Batteriewirkungsgrad je Richtung

- Der Wechselrichter benötigt 1’000 W DC für das Haus.
- Bei 1’500 W PV auf der DC-Seite und mindestens 500 W erlaubter Nachladung fliessen in einer Stunde 450 Wh zusätzlich in den Speicher.
- Ohne PV reicht 1 kWh gespeicherte Energie oberhalb der Reserve für 54 Minuten.

Dynamische Formeln benötigen die Einheit **%** und mindestens einen Messwert. Open HEMS rechnet vor der Anzeigerundung. Für Live-Formeln gelten zwei Minuten, für abgeschlossene Messfenster 30 Tage ab der letzten gültigen Messung. Werte ausserhalb von 1 bis 100 %, fehlende oder zu alte Ergebnisse führen zum jeweiligen statischen Ersatzwert. Die Übersicht unter **Leistung jetzt → Akkurestlaufzeit** und die Attribute beider Laufzeitsensoren zeigen, welcher Wert verwendet wurde. Wechsle vor dem Löschen einer verwendeten Formel auf eine andere Quelle oder auf **Statisch**. Beim Verwerfen der Quelle im portablen Import wird der betroffene Modus auf statisch gesetzt.

## Eigene Formel erstellen

Gib der Formel einen Namen und wähle bei Bedarf eine Gerätegruppe. Die **Messart** gilt für alle Entitäten einer Formel.

| Messart | Verhalten |
| --- | --- |
| Live-Werte | Die Formel rechnet direkt mit den aktuellen Entitätswerten. Bestehende Formeln bleiben in diesem Modus. |
| Feste Dauer | Sobald alle Werte gültig sind, beginnt ein Intervall von 1 bis 525600 ganzen Minuten. Die Intervalle folgen ohne geplante Pause aufeinander. |
| SOC-Differenz | Für genau zwei Entitätsbausteine mit positiver und negativer Leistung oder zwei Energiezählern gelten die getrennten Zähler. Andere Formeln messen einen zusammenhängenden Anstieg bis zum höchsten erreichten SOC und die Entladung über dieselbe Differenz zurück. |
| Fester SOC-Bereich | Die Messung beginnt beim Durchlaufen des Startwerts in Richtung des Ziels. Optional muss der Ladezustand anschliessend zum Startwert zurückkehren. |

Füge mit **+ Entität** die Messwerte hinzu. Bei einer Zeit- oder SOC-Messung wählst du pro Baustein die **Auswertung**. Du kannst dieselbe Entität mehrmals verwenden.

| Auswertung | Ergebnis |
| --- | --- |
| Differenz | Änderung in der ursprünglichen Einheit. Sie darf negativ sein. |
| Zählerzuwachs | Zunahme eines Energiezählers in Wh, kWh oder MWh, umgerechnet in kWh. Ein Zählerrücksprung unterbricht die Messung. |
| Energie aus Leistung | Zeitlich aufsummierte Leistung in W, kW oder MW mit ihrem Vorzeichen. Das Ergebnis ist in kWh. |
| Positive oder negative Leistung | Nur die gewählte Richtung zählt. Beide Energiemengen werden als positive kWh ausgegeben. |
| Zeitlicher Mittelwert | Mittelwert in der ursprünglichen Einheit, gewichtet nach der Dauer zwischen zwei Abfragen. |
| Startwert oder Endwert | Wert der Entität an der jeweiligen Grenze in ihrer ursprünglichen Einheit. |

Ergänze die Rechenzeichen `+`, `−`, `×`, `÷`, Klammern und bei Bedarf über **+ Zahl** Konstanten. Verschiebe die Bausteine mit dem Griff oder den Pfeilen. Die Formel folgt der Reihenfolge von oben nach unten und berücksichtigt Klammern sowie Punkt vor Strich.

Trage die **Ergebniseinheit** ein und wähle 0 bis 12 Nachkommastellen. Die Einheit beschriftet das Ergebnis. Beim Rechnen mit Live-Werten musst du unterschiedliche Einheiten wie W und kW selbst umrechnen. Die Anzeige rundet standardmässig auf zwei Nachkommastellen. Home Assistant stellt das ungerundete Ergebnis als Sensor am Gerät **Open HEMS** bereit.

## Beispiele

| Anwendung | Messart und Auswertung | Formel |
| --- | --- | --- |
| Wechselrichter | Live-Werte in derselben Leistungseinheit | `AC-Ausgangsleistung ÷ DC-Eingangsleistung × 100` in % |
| Heizwirkung | 60 Minuten, Raumtemperatur als Differenz und Stromzähler als Zählerzuwachs | `Temperaturänderung ÷ elektrische Energie` in K/kWh |
| Heizungs-COP | 24 Stunden (1440 Minuten), Wärme- und Stromzähler jeweils als Zählerzuwachs | `Wärmeenergie ÷ elektrische Energie` |
| Nutzbare Entladeenergie | 80 → 40 %, ohne Rückweg, nur Entladerichtung der Batterieleistung | Ein einzelner Baustein mit Ergebnis in kWh |

## Messbeginn, Unterbrüche und Genauigkeit

- Die Messung läuft nach dem Speichern im Hintergrund. Das Panel darf geschlossen sein. Frühere Werte aus der Home-Assistant-Historie werden nicht nachträglich ausgewertet.
- **Getrennte Zähler** behalten auch angefangene Punkte und vorgemerkte Energie bei Richtungswechseln und beim regulären Neustart. Bei einer Messlücke, einem Zählerrücksprung oder einer ungültigen Quelle entfällt nur der unbelegte Abschnitt einschliesslich noch keinem SOC-Schritt zugeordneter Energie. Die nächste gültige Messung setzt einen neuen Ausgangswert. Der Editor zeigt den letzten Unterbruch bis zum nächsten Ergebnis.
- Die getrennten Zähler puffern pro Richtung höchstens das eingestellte Ziel plus 100 weitere Punkte. Bei lückenlosen Messungen kann der Vorsprung einer Richtung höchstens 100 Punkte betragen. Bei grösserem Vorsprung nach einseitigen Messausfällen meldet der Editor, dass weitere Punkte übersprungen wurden.
- Für **andere SOC-Differenz-Formeln** beginnt bei einem zu kurzen Anstieg oder einem vorzeitigen erneuten Anstieg auf dem Rückweg ein neuer Versuch.
- Bei einem Start mitten im **festen SOC-Bereich** wartet Open HEMS auf den nächsten vollständigen Durchlauf. Kehrt der SOC vor Erreichen des Ziels zum Startwert zurück, wird dieser Versuch verworfen. Bei einem vollständigen Zyklus bleiben Abschnitte jenseits des Ziels unberücksichtigt, etwa eine weitere Ladung von 80 auf 95 % und zurück.
- Open HEMS fragt die Entitäten im normalen Takt von fünf Sekunden ab. Zwischen zwei Abfragen gilt für Leistung und Mittelwert der zuletzt gelesene Wert. Für übersprungene SOC-Grenzen, Zeitgrenzen und Zählerstände schätzt Open HEMS die Zwischenwerte linear. Die Genauigkeit hängt vom Meldeintervall und der Auflösung der Sensoren ab.
- Ein fehlender, ungültiger oder über 120 Sekunden alter Wert sowie eine Abfragelücke von mehr als 15 Sekunden unterbrechen die Messung. Bei zusammenhängenden Messungen verfällt der laufende Abschnitt. Der letzte abgeschlossene Wert bleibt mit seinem Zeitstempel erhalten. Bis zum ersten Abschluss und bei einer Division durch null ist der Formelsensor nicht verfügbar.
- Im Editor siehst du den Messstatus, die Werte der letzten abgeschlossenen Messung und deren Beginn und Ende. Der Sensor enthält die Attribute `measurement_start` und `measurement_end`. Bei getrennten Zählern enthält er zusätzlich `measurement_soc_points`, `measurement_charge_kwh` und `measurement_discharge_kwh`. Bei zusammenhängenden SOC-Differenz-Messungen zeigen `measurement_lower_soc` und `measurement_upper_soc` die Grenzen.
- Abgeschlossene Messwerte bleiben bei einem Neustart erhalten. Ändert sich das Messfenster, die Reihenfolge der Messeingänge, eine Messentität oder deren Auswertung, beginnt die Messung neu. Der Konfigurationsexport enthält die Einstellungen. Messdaten bleiben lokal bei der Installation.

## Meldealter in Regeln

Bei einer Live-Formel zählt die älteste Meldung aller Live-Eingänge. Markiere nur einen fest gespeicherten Ausgangswert als **Historischer Startwert oder Konstante**. Sein Alter bleibt dann bei der Prüfung unberücksichtigt. Die Entität muss weiterhin einen gültigen Zahlenwert liefern. Zahlenbausteine sind automatisch konstant.

Bei abgeschlossenen Messungen zählt der frühere Zeitpunkt aus Messende und ältester Eingangsmeldung bei Abschluss. Ein wiederholt angezeigtes Ergebnis wird dadurch für Regeln nicht künstlich aufgefrischt.

## Wechsel von früheren Versionen

Bestehende Batterieformeln mit SOC-Differenz und den beiden Richtungen der Leistung oder zwei Energiezählern verwenden die getrennten Zähler automatisch. Die eingestellte Differenz und das letzte vollständige Ergebnis bleiben erhalten. Die neuen Zähler starten bei null, da aus einem früheren, noch offenen Zyklus die kWh je Richtung und Punkt nicht zuverlässig hervorgehen.

Beim ersten Start ab **0.12.0** entfernt Open HEMS die bisherigen Wirkungsgradprofile, die zugehörigen Sensoren und die gespeicherten Messdaten des bisherigen Wirkungsgradmoduls. Lade- und Entladeregeln sowie Entladeprofile der Batteriesteuerung bleiben erhalten. Automationen und Dashboards, die einen entfernten Wirkungsgrad-Sensor verwendeten, kannst du auf den entsprechenden neuen Formelsensor umstellen.

## Messverläufe in der Systemübersicht

Öffne die **Akkurestlaufzeit** und tippe auf **i** neben dem jeweiligen Wirkungsgrad. Die Diagramme dienen der Auswertung. Sie ändern weder die gewählten Wirkungsgrade noch die Batteriekapazität oder die Schaltregeln.

### Batteriekapazität

Für jede SOC-Differenzmessung mit getrennten Lade- und Entladezählern erscheint ein eigener Verlauf. Die Anzeige nennt den Fortschritt beider Zähler. Sobald beide die gewählte Distanz erreicht haben, rechnet Open HEMS die gemessene Entladeenergie auf 100 SOC-Prozentpunkte hoch. Bei 1,4 kWh über 10 Punkte ergibt das 14 kWh am Messpunkt. Die Reserve für die Laufzeit wird hier nicht abgezogen.

Die letzten 30 abgeschlossenen Messungen erscheinen in ihrer Reihenfolge. **Messwerte** zeigt Datum und Uhrzeit je Abschluss. Beim Update lässt sich das letzte gespeicherte Ergebnis übernehmen, sofern die getrennten Entladeschritte vorliegen. Ein Wechsel der Messeingänge oder der SOC-Differenz beginnt eine neue Reihe. Kleine SOC-Fenster, gerundete Ladestände und die Verluste bis zum Messpunkt beeinflussen die Hochrechnung. Aus einem einzelnen Rückgang lässt sich keine Batteriealterung ableiten.

### Wirkungsgradkurve

Ordne unter **Messungen → Energiefluss** die AC-Abgabe und die gesamte DC-Eingangsleistung desselben Wechselrichters zu. Open HEMS sammelt gültige Messpaare auch bei statischer Laufzeiteinstellung. Es gelten die oben beschriebenen Grenzen für Alter, Leistung und Zeitversatz. Beide Quellen müssen seit dem letzten gezählten Paar neu gemeldet haben. Statische Ersatzwerte gehen nie in die Kurve ein.

Für Netz und Insel gibt es je sieben Leistungsklassen mit den AC-Untergrenzen 0, 0,5, 1, 2, 4, 6 und 8 kW. Bei ausgeschalteter Erkennung zählt die Anlage als Netzbetrieb. Unklare Zustände und Umschaltzeiten bleiben ausgenommen. Pro Klasse zeigt die Kurve die Summe der AC-Leistungen geteilt durch die Summe der DC-Leistungen. Die Zahlen in Klammern nennen die Anzahl Messpaare. Lücken bleiben offen.

Home Assistant speichert je Eintrag nur die Summen und Anzahlen sowie die letzten Meldezeiten für den Abgleich. Geänderte Quellen oder ein geändertes AC-Vorzeichen starten die Kurve neu. Beim Entfernen des Integrationseintrags werden beide Verläufe gelöscht.
