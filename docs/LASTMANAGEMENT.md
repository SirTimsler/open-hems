# Hausanschluss, Ladestation und Stromtarife

Für maschinenlesbare Schweizer Tarifdateien siehe [JSON / VSE-Standard und das TBW-Beispiel](STROMTARIFE.md).

Öffne **Einstellungen → Geräte & Dienste → Open HEMS → Konfigurieren**. Die drei Bereiche sind optional. Du kannst mit der Anzeige am Hausanschluss und einer Meldung beginnen und die Schaltfunktionen später aktivieren.

## Hausanschluss und Lastabwurf

| Einstellung | Beispiel für einen Drehstromanschluss |
| --- | --- |
| Netzstrom L1, L2, L3 | Drei unterschiedliche Stromsensoren am Netzanschlusspunkt in A oder mA. Bei einem einphasigen Anschluss nur L1 auswählen. |
| Hauptsicherung je Phase | Den tatsächlichen Nennstrom des Anschlusses setzen, zum Beispiel 25 A bei 3 × 25 A. |
| Stromreserve für die Regelung | Bei 25 A und 2 A Reserve plant Open HEMS bis 23 A pro Phase. Der eingestellte Nennstrom bleibt die Meldeschwelle. |
| Schaltbefehle erlauben | Bei einem bekannten Netzbezug und bei Einspeisung an allen verwendeten Phasen prüfen, dass positive Werte Bezug und negative Werte Einspeisung bedeuten. Erst dann bestätigen. |
| Schalter für Lastabwurf | Optional. Nur Verbraucher aufnehmen, die die Anlage gezielt unterbrechen darf. Bei Überschreitung durch Netzbezug werden sie ausgeschaltet und können anschliessend manuell wieder freigegeben werden. |

Für den Hausanschluss eignen sich vorhandene Messwerte, etwa vom Fronius Smart Meter oder Shelly Pro 3EM, sofern Messpunkt, Phase, Vorzeichen und Aktualisierung passen. Für die reine Meldung verwendet Open HEMS den Betrag. Die Messentitäten müssen auch bei gleichbleibendem Strom mindestens alle 15 Sekunden gültige Werte melden. Open HEMS meldet die Überschreitung einer beliebigen Phase in Home Assistant. Fehlen Messwerte, pausieren die gesteuerte Ladestation und die Tarifverbraucher.

Eine eingerichtete Eingangsfreigabe kann Ladestation und Tarifverbraucher auch bei günstigen Preisen pausieren. Dies gilt auch, wenn der erforderliche Eingangszustand fehlt. Die Sicherung und die für den Anschluss zulässige Schutz- und Steuereinrichtung übernehmen die elektrische Absicherung. Bei Kommunikationsausfall muss die Ladestation vor Ort auf einen sicheren Wert begrenzen oder die Ladung unterbrechen können. [WV-CH 2025, Kap. 12.1](https://www.strom.ch/de/media/13359/download#page=41)

Unter **Aktive Regeln** siehst du auch, wenn eine erfüllte Regel wegen der Phasengrenze, der Mindestlaufzeit oder der Mindestpause noch nicht schalten darf. Bei einer Planungsgrenze von 23 A und einem Bezug von 20 A auf L1 bleibt ein zusätzlicher Verbraucher mit 5 A auf L1 ausgeschaltet. Vorschau und Systemübersicht nennen die Phasengrenze als Grund.

## Ladestation

Binde die Station möglichst über ihre bestehende Home-Assistant-Integration ein. Open HEMS verwaltet eine Ladestation pro Integrationseintrag und benötigt folgende Entitäten.

| Entität | Funktion |
| --- | --- |
| `switch` für Ladefreigabe | `off` stoppt oder pausiert das Laden an der Station. |
| `number` für den Ladestrom | Einstellbarer Grenzwert pro Phase in A. Die Entität meldet den aktuellen Sollwert, ihren Wertebereich und ihre Schrittweite. |
| `binary_sensor` oder `input_boolean` | Bestehende Ladeanforderung, etwa eine Entität für angeschlossenes Fahrzeug oder die eigene Ladefreigabe. `on` erlaubt das Laden. |
| Stromsensoren der Station | Tatsächlich gemessener Ladestrom in A oder mA pro verwendeter Phase. Die Zuordnung L1, L2 und L3 muss am Hausanschluss und an der Station übereinstimmen. |

Die Messungen am Hausanschluss und an der Ladestation müssen je Phase höchstens 15 Sekunden alt sein und dürfen höchstens fünf Sekunden auseinanderliegen. Bei grösserem Versatz pausiert Open HEMS die Ladestation. Die Vorschau und die Systemübersicht zeigen den Grund. Sobald die Messungen wieder zusammenpassen, berechnet Open HEMS den Sollwert erneut.

Gib den zulässigen Mindest- und Höchststrom der Station an. Open HEMS verwendet die kleinste verfügbare Reserve der Ladephasen für den gemeinsamen Sollwert. Wenn der zulässige Ladestrom unter das Minimum fällt, pausiert die Station. Unter **Regeln → Last schalten → Ladestation** legst du die Ladefreigabe fest. Verwende beispielsweise **Tariffenster gleich Aktiv** oder **Tarifstufe gleich Niedertarif**. Vor der Inbetriebnahme lade mit begrenztem Sollwert und prüfe Reduktion, Stopp und Wiederanlauf sowie den lokalen Rückfall bei Ausfall von Home Assistant.

Bei Modbus TCP legst du den Freigabeschalter und die Stromsensoren in der Home-Assistant-Modbus-Integration an. Für den A-Sollwert kannst du eine Template-Number verwenden, die das Rückleseregister anzeigt und über `modbus.write_register` schreibt. Adresse, Einheit, Skalierung und Zugriffsrechte stammen aus der Registertabelle der konkreten Ladestation. Prüfe, ob die Freigabe den Ladevorgang tatsächlich stoppt und die Station vor Ort einen sicheren Rückfall hat. [Home Assistant Modbus](https://www.home-assistant.io/integrations/modbus/) · [Template-Number](https://www.home-assistant.io/integrations/template/#number) · [Modbus-Schreibaktion](https://www.home-assistant.io/actions/modbus.write_register/)

## Tarifgesteuerte Verbraucher

1. Wähle eine HTTPS-Tarif-API oder einen bestehenden Home-Assistant-Sensor mit Tarifintervallen. Open HEMS zeigt den Preis des aktuellen Intervalls und berechnet aus dem lückenlosen Tagesprofil das günstigste zusammenhängende Fenster. Die Home-Assistant-Zeitzone bestimmt den Kalendertag.
2. Gib die Dauer in Minuten ein. Optional begrenzt du den Preis jedes verwendeten Intervalls. Zum Beispiel plant Open HEMS für 120 Minuten und höchstens 0.25 CHF/kWh nur Stunden oder Teilstunden ein, die unter oder auf der Grenze liegen.
3. Ordne unter **Lasten** den Schalter und den Strombedarf zu. Lege die Schaltung unter **Regeln → Last schalten** an. Als Bedingung kannst du **Tariffenster gleich Aktiv** oder bei einem Zweistufentarif **Tarifstufe gleich Niedertarif** wählen.

Bei fehlendem oder lückenhaftem Tagesplan ist das Tariffenster unbekannt. Damit geben weder **gleich Inaktiv** noch **ungleich Aktiv** eine Last frei. Wenn ein vollständiger Tagesplan wegen der Preisobergrenze kein passendes Fenster enthält, ist das Fenster inaktiv. Wer nur zu günstigen Zeiten laden möchte, verwendet **gleich Aktiv**.

Das günstige Tariffenster gilt für den aktuellen Kalendertag und setzt ein lückenloses Tagesprofil voraus. Es kann auch aus dynamischen Stunden- oder Viertelstundenpreisen berechnet werden. Die Tarifstufe verwendet dagegen die Preise des aktiven Saisonplans. Anschlussreserve, Eingangsfreigaben und Ladeanforderung bleiben Teil der Steuerung.

### Preisquelle anbinden

Die direkte HTTPS-URL wird alle fünf Minuten abgefragt. Der JSON-Body enthält oben das Array `prices`. Jeder Eintrag hat Anfang, Ende und Preis. Zeiten brauchen einen UTC-Offset, damit die Sommerzeit eindeutig bleibt. Dieser Ausschnitt zeigt ein einzelnes Intervall.

```json
{
  "prices": [
    {
      "start": "2026-12-05T00:00:00+01:00",
      "end": "2026-12-05T01:00:00+01:00",
      "price": 0.192
    }
  ]
}
```

Hat dein Anbieter eine andere Antwortstruktur oder verlangt er eine Authentifizierung, verwende seine bestehende Home-Assistant-Integration oder einen REST-Sensor und stelle ein Attribut `prices` in diesem Format bereit. Ein REST-Sensor für einen bereits passenden JSON-Body kann so aussehen. URL und bei Bedarf Authentifizierungsdaten lassen sich mit `!secret` aus `secrets.yaml` lesen. [Home Assistant REST](https://www.home-assistant.io/integrations/rest/)

```yaml
rest:
  - resource: !secret open_hems_tariff_url
    scan_interval: 300
    sensor:
      - name: Open HEMS Tarife
        value_template: "{{ now().isoformat() }}"
        json_attributes:
          - prices
```

Wähle anschliessend diesen Sensor in Open HEMS. Bei der direkten API verwendet Open HEMS zuletzt erfolgreich geladene Preise bis zu 30 Minuten. Beim Sensor muss eine gültige Meldung der letzten 30 Minuten vorliegen. Für einen Tarif ohne Abruf während des Tages kann die HA-Quelle denselben gültigen Preisplan regelmässig melden.

## Anzeigen in Home Assistant

| Anzeige | Wert |
| --- | --- |
| Stromreserve zur Hauptsicherung | Die Übersicht zeigt die freie Reserve pro Phase in Prozent des Nennstroms. Der Hauptwert ist die kleinste Phasenreserve. |
| Hauptsicherung überschritten | Wird aktiv, sobald eine gemessene Phase über dem eingestellten Nennstrom liegt. |
| Berechneter Ladestrom | Berechneter Sollwert pro Phase. Den tatsächlichen Ladestrom zeigen die Eingänge der Station. |
| Aktueller Stromtarif | Preis des aktuellen Preisintervalls in CHF/kWh. |
| Start, Ende und Status des günstigen Tariffensters | Planungswerte. Die tatsächliche Freigabe berücksichtigt zusätzlich Anschlussreserve, aktuelle Messung und konfigurierte Eingangsfreigaben. |

Bei einer Hauptsicherung von 25 A und Phasenströmen von 25 A, 0 A und 0 A zeigt die Übersicht 0 % als kleinste Reserve und 0 %, 100 % und 100 % pro Phase. Der Nennstrom gilt für jede Phase einzeln. Fehlt eine gültige Messung einer eingerichteten Phase, erscheint für den Hauptwert ein Strich. Bei Überschreitung des Nennstroms wird der Abstand als negativer Prozentwert angezeigt. Der unter **Zuleitung** eingestellte Puffer dient weiterhin der Lastregelung.
