# Akkurestlaufzeit prüfen

Wenn die Restlaufzeit unerwartet kurz ist, öffne **Systemübersicht → Leistung jetzt → Akkurestlaufzeit**. Im aktiven Inselbetrieb steht die Karte direkt bei der Versorgung. Prüfe zuerst das Lastmodell und dann unter **i** den Vergleich **Ohne PV**. So siehst du, wie viel der Prognose auf dem gespeicherten Strom beruht und welchen Beitrag die Sonne leistet.

## Drei Werte für unterschiedliche Fragen

| Frage | Anzeige | Worauf es ankommt |
| --- | --- | --- |
| Wann erreicht der Akku die Reserve? | **Dynamische Akkurestlaufzeit** in h | Im Netzbetrieb zählt das Verbrauchsprofil mit Grundlast für noch offene Blöcke. Im Inselbetrieb zählt der gemessene mittlere Notstromverbrauch. |
| Wie viel darf das Haus bis zur nächsten ausreichenden PV-Stunde im Mittel verbrauchen? | **Verbrauchsbudget** in W | Der Akku muss bis zum Beginn dieser Stunde reichen. Frühere PV-Erträge bleiben für das Budget als Puffer. |
| Wie viel Leistung kann der Wechselrichter momentan noch liefern? | **Wechselrichterreserve** in W und A | Gesamtleistung und die Stromgrenze jedes Aussenleiters gelten gleichzeitig. Für eine Last gelten zusätzlich die [Freigabebedingungen](INSELBETRIEB.md#freigaben-und-benachrichtigungen). |

## Zwei Morgen mit derselben PV-Prognose

In den folgenden Simulationen versorgt eine 10-kWh-Batterie eine konstante Last von 400 W. Die Werte dienen als Rechenbeispiel. Die Reserve beträgt 10 %. Von der gespeicherten Energie oberhalb dieser Reserve kommen nach Batterie und Wechselrichter 90 % × 80 % = 72 % im Haus an. Für das Beispiel ist die PV-Nachladung auf 0 W eingestellt. Die PV versorgt das Haus direkt.

Um **06:05:20 Uhr** liegen fünf gültige Messminuten im bestätigten Inselbetrieb vor. Die simulierte Stundenprognose liefert von 08:00 bis 09:00 Uhr 200 W und von 09:00 bis 10:00 Uhr 500 W auf der AC-Seite. Erstmals um 09:00 Uhr reichen die erwarteten 500 W für die Last. Bis dahin bleiben 2 Stunden, 54 Minuten und 40 Sekunden.

| Ergebnis um 06:05:20 Uhr | 20 % SOC | 30 % SOC |
| --- | ---: | ---: |
| Gespeicherte Energie über Reserve | 1 kWh | 2 kWh |
| Im Haus nutzbare Energie aus dem Akku | 720 Wh | 1’440 Wh |
| Verbrauchsbudget bis 09:00 Uhr, abgerundet | 247 W | 494 W |
| Spielraum bei 400 W Last | −153 W | +94 W |
| Laufzeit ohne PV | 1 h 48 min | 3 h 36 min |
| Laufzeit mit PV | 1 h 48 min | 5 h 6 min |
| Reserve erreicht um | 07:53:20 | 11:11:20 |

**Bei 20 % SOC** reichen 720 Wh geteilt durch 400 W für 1,8 Stunden. Die Reserve ist bereits vor der ersten Solarproduktion erreicht. Die Sonne ab 08:00 Uhr verlängert die Schätzung deshalb nicht. Um bis 09:00 Uhr allein mit der Batterie auszukommen, müsste der Verbrauch im Mittel um rund 153 W sinken.

**Bei 30 % SOC** reicht der Akku bis in die Sonnenstunden. Das Haus nutzt in der ersten Stunde 200 Wh aus der PV und in der zweiten 400 Wh. Die übrigen 100 Wh verlängern die Laufzeit bei ausgeschalteter Nachladung nicht. Aus 1’440 Wh und 600 Wh werden bei 400 W Last 5,1 Stunden. **PV bis Reserve (DC)** zeigt die gesamte Erzeugung vor dem Wechselrichter. Bei 80 % Wirkungsgrad entsprechen 700 Wh AC insgesamt 875 Wh DC.

In beiden Fällen kann gleichzeitig eine **Gesamtreserve von 5’000 W** angezeigt werden. Im Beispiel liefern 6’000 W verfügbare Batterieleistung bei 90 % nutzbarem Anteil eine Leistungsgrenze von 5’400 W. Nach Abzug von 400 W bleiben 5’000 W. Diese Angabe sagt nichts darüber aus, wie lange der Akku die zusätzliche Last tragen würde.

## Was beim Versorgungswechsel sichtbar ist

Dieser separate Test beginnt um 06:00 Uhr ohne PV-Prognose. Die Batterie steht bei 20 % SOC. Alle zehn Sekunden trifft eine neue Messung ein. Die Simulation hält den SOC konstant, um allein die Wirkung des Lastmodells zu zeigen.

| Zeitpunkt | Messung | Erwartete Anzeige |
| --- | --- | --- |
| 06:01:00 | Der Netzbetrieb ist bestätigt. Das Haus benötigt 600 W. | Die Grundlast ergibt 1 h 12 min. |
| 06:06:00 | Fünf Minuten Profil sind erfasst. Ein separat gemessener Verbraucher mit 200 W wird abgezogen. | Mit 400 W im Profil steigt die dynamische Laufzeit auf 1 h 48 min. Die Bedingung «Laufzeit über 1,5 h» trifft jetzt zu. |
| 06:06:10 | Die Frequenz steigt auf 51 Hz. Der Netzsensor fällt aus. | Während der Prüfung ist die Laufzeit unbekannt. Die Bedingung erhält keinen gültigen Zahlenwert. |
| 06:06:30 | Die dritte passende Meldung bestätigt den Inselbetrieb. | Die Messzeit beginnt bei fünf Minuten. Das Netzprofil pausiert. |
| 06:11:30 | Nach fünf Minuten mit 400 W steigt die Last auf 800 W. | Der bisherige Mittelwert ergibt 1 h 48 min. Bei der momentanen Last bleiben 54 min. |
| 06:11:40 | Der Netzsensor meldet wieder, die Frequenz beträgt noch 51 Hz. | Die Insel bleibt bestätigt. Die zehn Sekunden mit 800 W zählen zum Mittelwert. |
| 06:11:50 bis 06:13:00 | Bei 50 Hz fehlt zuerst der Netzwert. Ab 06:12:00 treffen wieder gültige Netzwerte ein. | Die Schätzung pausiert, bis die Netzprüfung abgeschlossen ist. |
| 06:13:00 | Der Netzbetrieb ist wieder bestätigt. | Das frühere Profil gilt erneut. Bis 08:00 Uhr zählen 400 W. Für den nächsten, noch offenen Block gelten 600 W Grundlast. Die Reserve wird um 08:00:40 Uhr erreicht. |

## Wenn ein Wert fehlt

| Beobachtung | Was du prüfen kannst |
| --- | --- |
| Die Laufzeit erscheint nach einem Neuladen erst später. | Die Versorgung muss erneut bestätigt werden. Im aktiven Inselbetrieb beginnen die fünf Messminuten von vorn. Die gespeicherten Netzblöcke bleiben erhalten. |
| Die Laufzeit ist vorhanden, das Budget fehlt. | Prüfe das Alter der Stundenprognose und die erste Stunde mit ausreichender Deckung. Eine Tagesprognose allein ergibt keinen Zielzeitpunkt. |
| Eine AC-Schätzung erscheint, die Gesamtreserve fehlt. | Prüfe die zugeordnete Hausmessung und die verfügbaren Leistungsquellen. Der automatische Ersatz durch die AC-Abgabe dient nur der Laufzeitschätzung. |
| Trotz positivem Budget stehen symmetrisch 0 A zur Verfügung. | Vergleiche L1, L2 und L3. Im Test ergeben 17 A bei 16 A Grenze auf L1 eine Reserve von −1 A. |
| Die dynamische Laufzeit ist nicht verfügbar. | Prüfe SOC, Kapazität, Hausleistung und die Versorgungsanzeige. Bei **≥ 7 Tage** ist der genaue Zeitpunkt ausserhalb des Profilhorizonts. Bei erreichter Reserve und positiver Last sind dagegen 0 h ein gültiger Wert. |

Unter **Konfiguration → Start → Betriebsprotokoll** kannst du den Zeitraum vor und nach dem Wechsel [als JSON exportieren](KONFIGURATION.md#betriebsprotokoll-exportieren). Prüfe in `runtime` zuerst `supply` und `model`, dann `missing`, `house_source`, `budget_status` und `reserve_reason`. Vergleiche die Uhrzeiten mit `system`, `battery` und `command`, wenn es um eine konkrete Schaltung geht. Die [Lerndaten](KONFIGURATION.md#lerndaten-sichern) kannst du unabhängig vom Protokoll sichern.

## Simulationen wiederholen

Die Tests verwenden simulierte Entitäten in einer temporären Home-Assistant-Umgebung. Für den Durchlauf ist kein Eingriff an der Anlage erforderlich. Führe im Repository mit den [Testabhängigkeiten](../.github/workflows/validate.yml) der jeweiligen [Home-Assistant-Version](../CONTRIBUTING.md) folgende Befehle aus.

```sh
python -m unittest tests.test_runtime_scenarios tests.test_profile_runtime -v
python -m unittest discover -s tests -v
```

[Die drei Abläufe](../tests/test_runtime_scenarios.py) prüfen den Wechsel der Versorgung, Ausfälle von Messquellen, eine veraltete Prognose und das Neuladen der Integration. Die Sensoren werden mit der Systemübersicht und der Bedingungsvorschau verglichen. Das Betriebsprotokoll hält den Modellwechsel fest.

[Der Profiltest](../tests/test_profile_runtime.py) vergleicht die berechnete Laufzeit mit einer unabhängigen Energiebilanz pro Minute. Für einen Speicher mit 15,8 kWh und 10 % Reserve ergeben sich 144 Kombinationen.

| Grösse | Varianten |
| --- | --- |
| Start um 01:30 Uhr in Zürich | 29. März, 25. Oktober und 30. Dezember 2026, einschliesslich beider Zeitumstellungen |
| Anfangs-SOC | 10, 20, 60 und 99 % |
| Maximale PV-Nachladung | 0, 500 und 4’000 W |
| Wirkungsgrad Batterie je Richtung und Wechselrichter | 100 % und 100 % oder 90 % und 95 % |
| PV-Verlauf | Ohne PV oder mit ansteigender und wieder sinkender Leistung |

Die [Browsertests](../tests/browser_settings.py) prüfen zusätzlich das Panel mit Playwright und Chromium. Bei einem bereits installierten Chromium kannst du den Pfad zur ausführbaren Datei über `HEMS_BROWSER` angeben.

```sh
python -m unittest tests.browser_settings -v
```

Die Simulationen prüfen die Software mit vorgegebenen Messwerten. Die Messpunktzuordnung, Meldezeiten und Vorzeichen der eigenen Anlage prüfst du im [Beobachtungsmodus](INSELBETRIEB.md#zuerst-beobachten).
