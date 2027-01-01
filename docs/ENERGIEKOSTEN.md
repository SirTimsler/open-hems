# Energiekosten und Ersparnis

Mit [JSON / VSE](STROMTARIFE.md) verwendet die Kostenrechnung die zum Messzeitpunkt gültige Tarifrevision. Unter **Energiekosten** lässt sich zusätzlich ein importierter Rückliefertarif mit optionalem manuellem Ersatzwert auswählen. Bestehende feste Bezugspreise gelten weiterhin in den anderen Quellenmodi.

## Einrichtung

1. Öffne **Open HEMS → Konfiguration → Energiekosten** und aktiviere die Erfassung.
2. Die Standardauswahl **Konfigurierte Netzleistung übernehmen** verwendet die Netzleistung aus **Messungen**. Open HEMS übernimmt dort auch die Einstellung **Positive Netzleistung bedeutet Bezug**. In der Kostenkonfiguration siehst du den verwendeten Sensor und welche Richtung das positive Vorzeichen hat. Mit **Separate Energiezähler verwenden** kannst du je einen fortlaufenden Zähler für Bezug und Einspeisung auswählen. Bereits zugeordnete Energiezähler bleiben nach dem Update ausgewählt. Unterstützt werden Wh, kWh und MWh.
3. Gib den Rückliefertarif in CHF/kWh ein oder aktiviere den importierten Rückliefertarif. Verwende bei einer Anlage ohne Vergütung den Wert 0.
4. Verwende den Bezugstarif aus **Stromtarife**. Bei manuellen Tarifen und bisherigen API- oder Sensorquellen kannst du auch einen festen Bezugstarif für diese Auswertung eingeben. Die zeitabhängigen Preise müssen im verwendeten Intervall vorliegen. Gib die verbrauchsabhängigen Preisanteile ein, die du berücksichtigen möchtest.
5. Ordne optional einen Energiezähler für den gesamten Hausverbrauch zu. Ohne diesen Zähler schätzt Open HEMS die verbrauchte Energie aus der unter [Messungen → Energiefluss](KONFIGURATION.md#hausverbrauch-im-netzbetrieb) gewählten Hausleistung. Die Kachel kennzeichnet diese Schätzung.

Für eine Last kannst du zusätzlich ihren eigenen fortlaufenden Energiezähler und ihre übliche Startzeit eingeben. Open HEMS erfasst vollständige Vorgänge, die eine Lastregel startet und deren Freigabeschalter den Start bestätigt. Der Vergleich verwendet die übliche Startzeit am selben lokalen Kalendertag und die gemessene Dauer und Energieverteilung des Vorgangs.

## Vergleichsbatterie

Unter **Energiekosten → Vergleichsbatterie** ist **Bei aktiver Batteriesteuerung** voreingestellt. Sobald eine aktive Batterieregel über die reine Profilauswahl hinausgeht, läuft der Vergleich automatisch. Du kannst ihn auch **Immer im Netzbetrieb** einschalten oder auf **Nur Laststarts vergleichen** beschränken. Diese Auswahl hat keinen Einfluss auf den Wechselrichter.

1. Prüfe unter **Messungen** die PV-Leistung und den Batterie-SOC. Verwende als PV-Quelle die tatsächliche Solarproduktion. Die DC-Gesamtleistung eines Hybridwechselrichters kann bereits Batteriestrom enthalten.
2. Prüfe unter **Batterie → Akkurestlaufzeit** die Kapazität, die Seite der PV-Messung und die [Wirkungsgrade](WIRKUNGSGRAD.md#wirkungsgrade-für-die-akkurestlaufzeit). Ohne eigene Kapazitätsangabe gilt der Wert der Batteriesteuerung. Bei der DC-Hausbilanz sind die Wechselrichterverluste schon enthalten. Ein direkter Hauszähler oder die Bilanz aus AC-Abgabe und Netzleistung erleichtert den Vergleich.
3. Trage den **Mindest-SOC ohne Open HEMS** ein, der im normalen Eigenverbrauchsbetrieb gelten würde. Ohne Angabe gilt die Reserve der Laufzeitschätzung. Eine durch eine Regel angehobene Morgenreserve gehört nicht in diesen Wert.
4. Prüfe die maximalen DC-Leistungen für Laden und Entladen. Das leere Ladefeld übernimmt die Ladeleistung der Batterie oder eine positive PV-Nachladegrenze der Schätzung. Fehlt eine Vorgabe, gilt in dieser Richtung keine zusätzliche Leistungsgrenze. Eine eingetragene 0 sperrt die jeweilige Richtung im Modell.
5. Optional kannst du den **Wert gespeicherter Energie** in CHF pro gespeicherter kWh festlegen. Der Standard ist der erste gültige Bezugspreis eines zusammenhängenden Vergleichs multipliziert mit Batterie- und Wechselrichterwirkungsgrad der Entladung. Der Wert bleibt über Tarifwechsel konstant. Du kannst ihn z. B. auf den erwarteten Wert einer späteren Entladung nach Verlusten setzen.

### Wie die Vergleichsanlage arbeitet

Die virtuelle Batterie startet beim gemessenen SOC. Die gemessene PV-Produktion versorgt zuerst das Haus, Überschüsse laden den Speicher bis zur Kapazitätsgrenze. Bei fehlender Leistung entlädt die Batterie bis zum Mindest-SOC. Den Rest kauft die Vergleichsanlage ein oder speist ihn ein. Sie lädt nicht aus dem Netz. Die Simulation berücksichtigt die Wirkungsgrade und Leistungsgrenzen. Sie bildet eine Eigenverbrauchsautomatik näherungsweise ab. Eine herstellerspezifische Regelung, tatsächliche Abregelungsverluste und der Verbrauch ohne angeschlossene Messgeräte lassen sich daraus nicht exakt ableiten.

Für vollständig gemessene, regelgesteuerte Laststarts verschiebt Open HEMS das gemessene Verbrauchsprofil auf die konfigurierte übliche Startzeit. Anschliessend berechnet es die virtuelle Batterie ab der ersten betroffenen Minute erneut. Das kann auch spätere Ergebnisse und die Monatsauswertung verändern. Der Vorteil der Lastverschiebung ist in diesem Vergleich bereits enthalten. Verbraucher ohne auswertbares Vergleichsprofil bleiben zur tatsächlichen Zeit im Hausverbrauch.

Die Rechnung verwendet die tatsächlich gemessene PV-Erzeugung in beiden Fällen. Die Auswertung beziffert einen geschätzten Unterschied. Sie kann für sich allein keine Fehlentscheidung einer einzelnen Regel nachweisen.

### Unterschiedliche Ladestände

Ein voller realer Akku und ein leerer Vergleichsakku haben unterschiedliche Energievorräte. Open HEMS bewertet die **Änderung** der Differenz zwischen realem und virtuellem Energieinhalt. Ist am Ende relativ zum Beginn eine zusätzliche kWh im echten Akku vorhanden, erhöht sich der Open-HEMS-Anteil um den angesetzten Wert. Fehlt sie, sinkt er entsprechend. Bei unveränderter Differenz entsteht keine weitere Buchung. Bei groben SOC-Schritten oder verzögerten Sensoren können kurze Zeiträume deutlich schwanken.

## Meldezeiten und Preislücken

Open HEMS verwendet bei Energiezählern die Meldezeit in Home Assistant. Ein erneut gemeldeter identischer Zählerstand bestätigt einen Verbrauch von null. Das erneute Abfragen eines alten Zustands liefert keinen neuen Messwert. Zeitversetzte Zähler werden bis zum letzten gemeinsam belegten Zeitpunkt ausgewertet. Bei mehr als 120 Sekunden zwischen Meldungen oder bei einem Rücksprung beginnt die Erfassung mit einem neuen Ausgangswert. Über einen Tarifwechsel verteilt Open HEMS die Differenz zeitanteilig und kennzeichnet die Schätzung.

Für Bezug und Einspeisung zählt jeweils der Preis der geflossenen Energie. Bei reinem Bezug reicht der Bezugspreis für die effektiven Kosten. Fehlt er, bleibt der Betrag ohne andere bewertbare Energie unverfügbar. Ein expliziter Tarif von 0 CHF/kWh ist gültig. Bei teilweise bewertbarer Energie zeigt die Kachel den Teilbetrag und den fehlenden Tarif. Ein Vergleich mit reinem Netzbezug erfordert zusätzlich einen gültigen Bezugspreis.

## Ersparnis im Inselbetrieb

Im [bestätigten Inselbetrieb](INSELBETRIEB.md) berechnet Open HEMS den vermiedenen Netzbezug weiter. Für jedes Zeitintervall gilt die versorgte Hausenergie in kWh multipliziert mit dem zu diesem Zeitpunkt gültigen Bezugspreis. Verbraucht das Haus beispielsweise 2 kWh bei 0,30 CHF/kWh, steigt die Gesamtersparnis bei vollständiger Vergleichsbasis um 0,60 CHF. **Davon durch Open HEMS** erhält dafür keine zusätzliche Gutschrift. Für das Intervall fallen 0 CHF Netzkosten an.

Open HEMS integriert die konfigurierte Insel-Hausleistung zwischen zwei Messmeldungen. Fehlt die Leistung, verwendet es den zugeordneten Hausenergiezähler, sofern dieser noch gültige Messwerte liefert. Für die Ersparnis zählen auch Verbrauchsspitzen. Die Grundlast und die PV-Prognose dienen der separaten Laufzeitschätzung.

Die Tarifregeln bleiben pausiert. Der Bezugspreis dient ausschliesslich der Bewertung. Netzseitige Zähler, Einspeisevergütungen und Vergleiche verschobener Laststarts bleiben für Inselzeiten ausser Betracht. Bei Wechsel der Versorgung oder Messquelle beginnt ein neues Messintervall. Fehlen Messwerte oder der Bezugspreis, bleibt die Zeit offen. Der bisher erfasste Betrag bleibt erhalten.

## Kachel und Berechnung

Wähle in der Systemübersicht **Heute**, **Monat** oder **Jahr**. Unter **Ersparnis ab** steht der Beginn des ersten auswertbaren Vergleichs im gewählten Zeitraum. Dazu zählt auch eine berechnete Ersparnis von 0 CHF. Liegt der erste erfasste Vergleich vor diesem Zeitraum, siehst du zusätzlich dessen Datum.

Der **Messbeginn** kann früher liegen. Wenn beispielsweise die ersten Messwerte am 14. Dezember vorliegen, der Hausverbrauch und ein gültiger Bezugspreis aber erst ab dem 15. Dezember gemeinsam verfügbar sind, beginnt der Hausvergleich am 15. Dezember. Auch ein ausgewerteter Lastvergleich zählt für den Beginn der Ersparnis. Open HEMS speichert für neue Intervalle die Uhrzeit in der lokalen Zeit der Anlage. Für ältere Tageswerte zeigt es nur das Datum.

Die Abdeckung zeigt, für welchen Anteil des Kalenderzeitraums Energie und gültige Preise vorliegen. Bei Verwendung der Netzleistung kennzeichnet die Kachel die umgerechneten kWh als Schätzung. Ist die Abdeckung unvollständig, stellen die angezeigten Beträge die erfassten Teilwerte dar. Zähler-Resets, längere Messlücken und Tarifintervalle ohne Preis bleiben offen. Die Rechnung erfasst die verbrauchsabhängigen Kosten. Grundgebühren, Leistungspreise und andere feste Rechnungspositionen können separat anfallen.

| Anzeige | Berechnung |
| --- | --- |
| Effektive Stromkosten | Summe aus Netzbezug × Bezugspreis abzüglich Einspeisung × Rückliefertarif je Preisintervall. Open HEMS teilt Zählerdifferenzen an Tarifgrenzen zeitanteilig auf. Bei Netzleistung schätzt es den Verlauf zwischen zwei Messwerten und erfasst Bezug und Einspeisung bei einem Vorzeichenwechsel separat. |
| Ersparnis gesamt | Kosten für denselben Hausverbrauch bei reinem Netzbezug zu üblichen Startzeiten abzüglich effektiver Netzkosten. Bei Lücken zeigt das Panel die Ersparnis der vergleichbaren Zeiträume als **Teilbetrag**. |
| Davon durch Open HEMS | Netzkosten der Vergleichsanlage abzüglich tatsächlicher Netzkosten für dieselben Intervalle, mit Ausgleich für unterschiedliche Ladestände. Ausserhalb der Simulation zählen nur auswertbare Lastverschiebungen. |

Bei gleichen Vergleichszeiträumen ist **Davon durch Open HEMS** in der Gesamtersparnis enthalten. Bei Lücken können sich die erfassten Zeiten unterscheiden. Addiere die beiden Beträge nicht. Ein negativer Open-HEMS-Beitrag bedeutet, dass die Vergleichsanlage günstiger gewesen wäre. Eine positive Gesamtersparnis ist dann weiterhin möglich.

### Beispiel mit Hoch- und Niedertarif

Das Haus verbraucht in beiden Tarifzeiten je 1 kWh. Aus dem Speicher ist nach Verlusten noch 1 kWh nutzbar. Es gibt keine PV-Produktion während der beiden Stunden. Die Vergleichsanlage entlädt bei der ersten Nachfrage im Niedertarif. Open HEMS hält die Energie bis zum Hochtarif zurück.

| Szenario | Niedertarif 20 Rp./kWh | Hochtarif 30 Rp./kWh | Kosten |
| --- | ---: | ---: | ---: |
| Reiner Netzbezug | 1 kWh | 1 kWh | 0.50 CHF |
| Eigenverbrauchsautomatik | 0 kWh | 1 kWh | 0.30 CHF |
| Betrieb mit Open HEMS | 1 kWh | 0 kWh | 0.20 CHF |

Beide Akkus haben am Ende denselben Ladestand. Die **Ersparnis gesamt** beträgt 0.50 − 0.20 = **0.30 CHF**. **Davon durch Open HEMS** sind 0.30 − 0.20 = **0.10 CHF**. Dafür ist keine Wallbox erforderlich.

## Monatliche Ersparnis nachvollziehen

Tippe unter **Systemübersicht → Energiekosten & Ersparnis** auf die Monatsauswertung einer der beiden Ersparnisse. Wechsle zwischen Jahren und den beiden Kennzahlen. Ein Tipp auf einen Balken oder Monat öffnet den Rechenweg mit dem Messbeginn. **Batterievergleich ab** zeigt den ersten gültigen Vergleich mit Speicher. Frühere Monate behalten ihre historischen Werte aus den damals erfassten Lastvergleichen.

Bei einem späteren Messbeginn steht unter dem Monatsnamen beispielsweise **ab 15.12.**. Fehlt bei gültigen Netzkosten zeitweise der Hausverbrauch oder der passende Bezugspreis, weist Open HEMS die Ersparnis für vergleichbare Zeiträume als **Teilbetrag** aus. Dieser Wert steht in der Übersicht für heute, den Monat und das Jahr sowie in der Monatsliste. Der Monatsbalken ist schraffiert. Der Rechenweg nennt die Dauer ohne Hausvergleich, auch wenn die Abdeckung gerundet 100 % beträgt. Bei vollständig fehlendem Vergleich bleibt der Strich. Die Sensoren für die vollständige und die vergleichbare Ersparnis bleiben getrennt.

- Der Anteil **Batterievergleich** bezieht sich auf die bepreiste Messzeit. Fehlen PV, SOC, Hausverbrauch, Kapazität oder einer der beiden Tarife, bleibt die betroffene Zeit ausserhalb der Batteriesimulation. Ohne verwertbaren Batterie- oder Lastvergleich zeigt die zweite Kachel einen Strich.
- Der virtuelle Ladestand läuft über Tages-, Monats- und Jahresgrenzen weiter. Bei gleichbleibender Kapazität und einer Unterbrechung bis 120 Sekunden kann er nach einem Neuladen wiederverwendet werden. Während der Unterbrechung werden keine Kosten geschätzt. Nach längeren Lücken, ungültigen Messintervallen oder Inselbetrieb startet der nächste Vergleich beim gemessenen SOC.
- Die Zeitabdeckung bezieht sich auf den Kalendermonat, im laufenden Monat bis zum Öffnen der Auswertung. Ein später Messbeginn und Lücken verringern die Abdeckung. Open HEMS rechnet fehlende Zeit nicht hoch.
- Ein Strich bedeutet, dass der Vergleich fehlt. Ein Punkt auf der Nulllinie steht für einen ermittelten Nullbetrag. Negative Werte liegen unter der Nulllinie. Die Anzeige rundet auf Rappen.
- Nach rund 400 Tagen behält Open HEMS die Monatssummen und den ersten Messtag beim Archivieren der Tageswerte. Beide bleiben in Sicherungen mit Kostenhistorie erhalten. Liegen aus einer früheren Version nur undatierte Summen vor, zeigt das Popup **Messbeginn unbekannt** und das erste verfügbare Datum der Monatsdaten. Die undatierten Beträge bleiben in den kumulierten Sensoren enthalten.

## Ursachenanalyse

Öffne **Systemübersicht → Davon durch Open HEMS → Monatsauswertung**. Tippe auf den Monat, öffne **Ursachenanalyse** und wähle den Tag. Die Liste zeigt die Summe der erfassten Werte pro Tag. Sie zählt nur Viertelstunden mit mindestens einem Rappen Mehrkosten.

Positive und negative Abweichungen unter 1 Rappen pro Viertelstunde erscheinen gemeinsam als Tagessaldo. Beispielsweise ergeben −0.003 CHF und +0.002 CHF zusammen −0.001 CHF. Fällt eine Last weg, kann der Wechselrichter kurz ins Netz einspeisen, bis er seine Leistung angepasst hat. Die Viertelstundenwerte allein belegen die Ursache nicht. Mit **Alle Viertelstunden anzeigen** kannst du die Einzelwerte neutral einblenden. Der Filter ändert weder die Kosten und Ersparnisse noch die Regelsimulation oder das Betriebsprotokoll.

1. Öffne die erste Viertelstunde. Die Liste beginnt mit den grössten Mehrkosten. Die Kurzbeschreibung nennt den grössten negativen Beitrag.
2. Vergleiche die tatsächlichen Netzkosten und den Ladezustand mit der Vergleichsanlage. Alle Beiträge haben das Vorzeichen ihres Einflusses auf die Ersparnis. Mehr Bezugskosten, weniger Vergütung und ein relativ sinkender Energievorrat können den Betrag verringern. Verglichene Laststarts ausserhalb der Batteriesimulation stehen separat im Rechenweg.
3. Blende bei Bedarf alle Viertelstunden ein. Wechsle zu **Zeitlicher Verlauf** und prüfe die Viertelstunden vor und nach dem Minus. Sie zeigen, wann die Ladestände auseinanderliefen und ob sich der Nachteil später wieder ausgeglichen hat. Bei einem Tageswechsel wähle auch den Nachbartag.
4. Vergleiche die zu Beginn ausgewählten Batterieregeln, ihre Positionen und Prioritäten, SOC-Grenzen und die Morgenreserve mit den damals angeforderten und gemeldeten Betriebsarten. Bei Änderungen innerhalb der Viertelstunde oder einem unbestätigten Befehl öffne das [Betriebsprotokoll](KONFIGURATION.md#betriebsprotokoll-exportieren). Die Reihenfolge der Regeln kann sich seitdem geändert haben.

### Beispiel ohne Wettereinfluss

Von 21:00 bis 21:15 Uhr liefert der echte Akku 0,25 kWh. Die Vergleichsanlage hat diese Energie bereits früher genutzt und muss nun 0,25 kWh zu 20 Rp./kWh kaufen. Open HEMS vermeidet dadurch 5 Rp. Bezugskosten. Gleichzeitig sinkt der relative Energievorrat um 0,25 kWh. Mit einem festen Speicherwert von 30 Rp./kWh ergibt das −7,5 Rp. Der Beitrag dieser Viertelstunde beträgt **−2,5 Rp.** In diesem vereinfachten Beispiel treten keine Umwandlungsverluste auf.

Das Minus erscheint beim Entladen. Die Entscheidung, den Akku zuvor bei einem höheren Bezugspreis zurückzuhalten, kann schon Stunden zurückliegen. Prüfe dort die Entladegrenze und die damals gewählte Betriebsart. Eine zeitgleich aktive Regel ist allein kein Beweis für die Ursache.

### Prognose und Messqualität

- Die Analyse integriert die zu Messbeginn verfügbare PV-Leistungsprognose. Fehlt sie, kann die gültige Stundenkurve einspringen. Die Abweichung ist die gemessene Energie abzüglich der Prognose für dieselben Messabschnitte. Eine fehlende Prognose zählt nie als 0 kWh. Die Anzeige nennt die gemeinsame Messdauer.
- Bei vorhandener Prognose für morgen bleibt der zum Beginn des Vergleichs bekannte Wert erhalten. Der Vergleich mit dem gemessenen Ertrag erscheint erst nach einem vollständig erfassten Folgetag. Eine Messlücke verhindert diese Tagesauswertung. Der Tag der Zeitumstellung kann 23 oder 25 Stunden dauern.
- Die Analyse rechnet die PV-Werte auf die AC-Seite um. Die angegebenen Wirkungsgrade sind zeitlich gemittelte Modellwerte. Beobachte neben der PV-Abweichung auch den tatsächlichen Hausverbrauch. Aus den Zahlen allein lässt sich weder das Wetter noch eine fehlerhafte Regel als Ursache beweisen. Die Analyse zieht keinen pauschalen Wetterbetrag ab.
- Die Vergleichsdauer kann bei Messlücken, fehlenden Tarifen, Inselbetrieb oder beim ersten Start unter 15 Minuten liegen. Die Auswertung erfindet keine fehlenden Beträge. Bei reinen Lastvergleichen fehlen die Angaben zum Batterieverlauf. Nachträglich bestätigte Laststarts können frühere Ergebnisse verändern.

### Aufbewahrung und Export

Die Detailansicht umfasst die letzten 14 × 24 Stunden ab Beginn der Aufzeichnung. Sie enthält nur auswertbare Abschnitte im gewählten Monat. Für ältere Tage und nach dem Wiederherstellen einer Kostenhistorie können daher Tages- oder Monatssummen ohne Details vorliegen. Der bestehende Verlauf der Summen bleibt erhalten. Die Detaildaten werden in der [lokalen Kostendatenbank](KOSTENSPEICHER.md) gespeichert und sind von der einfachen JSON-Kostenhistorie ausgenommen.

Im JSON-Betriebsprotokoll steht `cost_interval` für den Stand einer Viertelstunde. `time` bezeichnet deren Beginn, `start` und `end` begrenzen die erfassten Werte. Nach dem Abschluss, beim Entladen der Integration oder bei einer späteren Korrektur kann ein Stand geschrieben werden. Bei derselben Viertelstunde ersetzt der letzte Eintrag alle vorherigen. Die laufende Viertelstunde ist in der Detailansicht bereits sichtbar.

| Feld | Bedeutung |
| --- | --- |
| `saving` und `driver` | Geschätzter Beitrag in CHF und bei einem Minus der grösste negative Posten. |
| `import_delta`, `credit_delta`, `stock`, `outside_shift` | Vorzeichenbehaftete Beiträge aus Bezug, Einspeisung, Vorratsänderung und Laststarts ausserhalb der Simulation. Nur vorhandene Beiträge addieren. |
| `decision` und `decision_changed` | Regelpositionen, Prioritäten, Betriebsarten und Grenzen am Anfang der Messung sowie Hinweis auf einen späteren Wechsel. |
| `forecast_seconds`, `forecast`, `matched_pv`, `pv_delta` | Gemeinsame Dauer in Sekunden, prognostizierte und gemessene PV-Energie sowie Abweichung in kWh. |
| `starts` und `load_priorities` | Bis zu acht tatsächliche und übliche Startzeitpaare sowie die erfassten Lastregelprioritäten. |

## Regelsimulation

Öffne in der **Ursachenanalyse** die **Regelsimulation**. Wähle den Zeitraum und eine damals passende Regel. Tippe auf **Ohne Regel simulieren**. Die Simulation ändert weder Einstellungen noch Gerätebefehle oder gebuchte Beträge.

Bei einer Nachtregel lohnt sich ein Zeitraum vom Vorabend bis zum Ende des folgenden Hochtarifs. So siehst du, ob die gesparte Batterieladung später tatsächlich teuren Netzbezug ersetzt hätte. Beide Modellläufe beginnen mit demselben gemessenen Ladezustand und verwenden dieselbe gemessene PV-Produktion, denselben Energiebedarf und dieselben Tarife. Im zweiten Lauf entfällt die ausgewählte Regel. Eine damals ebenfalls passende Batterieregel mit tieferer Priorität kann übernehmen.

### Ergebnis lesen

- **Netzkosten mit Regel** und **Netzkosten ohne Regel** sind Modellwerte. Vergleiche den ersten mit den **gemessenen Netzkosten**. Eine grosse Abweichung schränkt die Aussagekraft ein.
- Die geschätzte Ersparnis entspricht den Netzkosten ohne Regel abzüglich der Netzkosten mit Regel, korrigiert um den Wert des unterschiedlichen Energievorrats. Ein negatives Ergebnis wird als **Mehrkosten** angezeigt. Der Rechenweg zeigt die Beiträge aus Netzbezug, Einspeisung und Batterie.
- Die **erste Abweichung** zeigt, wann sich die Vorgaben oder Lastzeiten im Modell erstmals unterscheiden. Der grösste finanzielle Beitrag kann erst später entstehen. Er liefert einen Hinweis auf die Ursache.
- Beispiel mit gleichem Endladestand und ohne Verluste. Hält die Regel 1 kWh für später zurück, kostet der frühere Netzbezug 20 Rp. und spart später 30 Rp. Der Vorteil beträgt 10 Rp. Bei umgekehrten Preisen entstehen 10 Rp. Mehrkosten.

Mehrere Regeln können sich gegenseitig ersetzen oder beeinflussen. Addiere die Ergebnisse einzelner Simulationen weder untereinander noch zu **Davon durch Open HEMS**.

### Voraussetzungen und Grenzen

- Die lokale Aufzeichnung beginnt mit dem Update und umfasst höchstens die letzten 14 × 24 Stunden. Ältere Summen bleiben erhalten. Die zusätzlichen Daten sind vom einfachen JSON-Kostenexport und Betriebsprotokoll ausgenommen. Eine inzwischen geänderte oder gelöschte Regel erscheint als **Frühere Regel** mit damaliger Position und Funktion.
- Mit eingerichteter Vergleichsbatterie lassen sich Betriebsart, Reserve, Ladeziel, Ladefreigabe, Leistungsgrenzen und Entladeprofile untersuchen. Die Simulation berechnet Prioritäten und Batterieverlauf neu. Sie übernimmt die damaligen Ergebnisse der Regelbedingungen, auch wenn ein anderer SOC eine Bedingung später verändert hätte. Schutzsperren bleiben berücksichtigt.
- Bei einem bestätigten Laststart mit Verbrauchsmessung verschiebt das Modell denselben Verbrauch auf die hinterlegte übliche Startzeit. Schliesse beide Zeitfenster vollständig ein. Ohne Batterievergleich werden nur die betroffenen Netzflüsse ausgewertet. Ob eine andere Regel die Last gestartet hätte, bleibt offen. Die übrigen Lasten bleiben unverändert. Die PV-Priorisierung und die automatische Lastzuteilung sind daher nicht separat auswählbar.
- Prüfe die **erfasste Zeit**. Die Simulation fasst Messwerte für bis zu fünf Minuten zusammen. Bei Lücken oder geänderter Kapazität starten beide Läufe wieder mit dem gemessenen SOC. Kurze Leistungsspitzen und Folgen über eine Messlücke hinweg lassen sich so nur eingeschränkt beurteilen.

## Externe Auswertungen

Für eine Amortisationsrechnung kannst du die kumulierten CHF-Sensoren in Home Assistant verwenden. **Ersparnis durch Open HEMS kumuliert** enthält den gemeinsamen Vergleich. Die bisherigen Sensoren für PV und Batterie sowie die reine Lastverschiebung bleiben für bestehende Auswertungen erhalten. Sie verwenden weiterhin die bisherige Aufteilung. Addiere sie nicht zum neuen Sensor.

| Sensor | Bedeutung |
| --- | --- |
| Ersparnis in vergleichbaren Zeiträumen kumuliert | Summe der Ersparnisse in den auswertbaren Zeiträumen mit Hausverbrauch und gültigen Preisen. Bei vollständiger Vergleichsbasis entspricht sie der Gesamtersparnis. Fehlende Zeiträume werden nicht hochgerechnet. |
| Anteil bewerteter Netzenergie | Anteil der gemessenen kWh mit gültigem Preis in der jeweiligen Richtung, bezogen auf die Summe von Bezug und Einspeisung. |
| Abdeckung des Kostenvergleichs | Anteil der bepreisten Zeit mit verwertbarer Hausverbrauchsmessung oder Schätzung und gültigem Bezugspreis. |

Der bisherige Sensor **Gesamtersparnis kumuliert** bleibt bei einer unvollständigen Vergleichsbasis unverfügbar. Für ältere Sicherungen mit Preislücken fehlen teilweise die bepreisten kWh und die zeitliche Zuordnung von Lastverschiebungen. Open HEMS erhält die alten Beträge und weist nur belegbare Anteile aus.

Unter **Konfiguration → Start → Sichern und wiederherstellen** kannst du die [Kostenhistorie mitsichern](KONFIGURATION.md#einstellungen-sichern-und-wiederherstellen). Sie enthält die bisherigen Summen, die neuen Vergleiche und bei laufender Simulation den letzten virtuellen Energieinhalt, seine Bewertung und den Zeitpunkt. Für offene Lastvergleiche, Minutenverlauf, Detaildaten und historische Regelversionen wähle zusätzlich **Vollständige Analyse- und Simulationsdaten mitsichern** oder erstelle die vollständige ZIP-Sicherung. Übernimm die Kostenhistorie nur für dieselbe Anlage. Eine ältere Sicherung ohne Vergleichsbatterie bleibt lesbar.
