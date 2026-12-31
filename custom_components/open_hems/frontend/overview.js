const de = {
  island_approved:"Inselfreigabe aktiv", island_measurement:"Inselmessung oder Grenze fehlt", island_paused:"Inselbetrieb · Freigabe gesperrt",
  inverterReserve: "Wechselrichterreserve", available_power: "Verfügbare Leistung",
  island_source_missing: "Verfügbare Leistung fehlt oder ist veraltet", island_power_limit: "Gesamtleistung der Insel reicht nicht",
  islandBudget: "Verbrauchsbudget", islandMargin: "Spielraum",
  overview: "Systemübersicht", runtimeIsland: "Notstrom", islandCurrent: "Aktuelle Last", runtimeProfile: "7-Tage-Profil", runtimeBase: "Grundlast", runtimeNow: "Aktuelle Last",
  health: "Systemstatus", infoLabel: "Info zu", infoClose: "Schliessen",
  help: {
    baseLoad: "Zeitgewichteter Hausverbrauch der letzten bis zu 15 Minuten ohne kurze Lastspitzen. Während einer Spitze bleibt der Wert vorläufig. Unter «Regeln» kannst du die Grundlast als Quelle auswählen.",
    inverterReserve: "Die Gesamtgrenze ist der kleinere Wert aus Dauerleistung und optional nutzbarer PV- und Batterieleistung. Davon zieht Open HEMS den Hausverbrauch ab. L1 bis L3 zeigen die Stromgrenze abzüglich des gemessenen Stroms. Für eine symmetrische Last zählt der kleinere Wert aus der knappsten Phasenreserve und der freien Leistung geteilt durch die Summe der Phasenspannungen. Die Reserven lassen sich nicht addieren. Eine Freigabe ist weiterhin erforderlich.",
    islandBudget: "Die erste Stunde, in der die PV-Prognose den mittleren Notstromverbrauch deckt, bestimmt das Ziel. Open HEMS teilt die Batterieenergie oberhalb der Reserve nach Batterie- und Wechselrichterverlusten durch die Zeit bis dahin. Frühere PV-Erträge bleiben als Puffer. Eine eingetragene Gesamtgrenze der Insel begrenzt den Durchschnittswert. Prüfe zusätzlich die Grenzen je Phase und am Wechselrichter.",
    islandMargin: "Verbrauchsbudget abzüglich der aktuellen Hausleistung. Ein negativer Wert zeigt, um wie viel die Last gerade über dem Budget liegt. Kurze Spitzen sind möglich. Entscheidend ist der Durchschnitt bis zum angegebenen Zeitpunkt. Open HEMS schaltet aufgrund dieses Werts keine Verbraucher.",
    islandCurrent: "Die aktuelle Hausleistung im Inselbetrieb enthält auch Spitzen. Fehlt die Hausmessung, kann die AC-Abgabe eines einzelnen Wechselrichters den Verbrauch für diese Schätzung liefern.",
    runtimeIsland: "Nach fünf gültigen Messminuten zählt der mittlere Verbrauch seit Inselbeginn, ab einer Stunde der Mittelwert der letzten 60 Minuten. Spitzen zählen mit. Aktuelle PV-Leistung, PV-Prognose sowie Batterie- und Wechselrichterverluste fliessen in die Schätzung bis zur Reserve ein.",
    runtimeProfile: "Im Netzbetrieb rechnet Open HEMS bis zur Reserve mit dem jeweiligen Zweistundenmittel aus den letzten sieben Kalendertagen und der erwarteten PV-Erzeugung. Pro Block genügen fünf gemessene Minuten. Für fehlende Blöcke gilt die aktuelle Grundlast. Ohne nutzbaren Profilwert bis zur Reserve bleibt die Schätzung offen. Nach sieben Tagen endet die Berechnung.",
    runtimeBase: "Die geschätzte Akkurestlaufzeit basiert auf der berechneten Grundlast des Hauses. Open HEMS berücksichtigt die aktuelle PV-Leistung und die erwartete PV-Erzeugung bis zum Ende der verfügbaren Prognose. Kurzzeitige Verbrauchsspitzen werden aus der Grundlast herausgerechnet.",
    runtimeNow: "So lange reicht der Akku bis zur Reserve, wenn der momentane Hausverbrauch gleich bleibt. Die Schätzung berücksichtigt die aktuelle PV-Leistung und die erwartete PV-Erzeugung.",
    health: "Hier siehst du fehlende oder veraltete Messwerte, Probleme bei der Steuerung und weitere Auffälligkeiten. Über «Details anzeigen» gelangst du zum betroffenen Punkt.",
    activeRules: "Hier stehen Regeln, die gerade eine Last oder die Batterie steuern, sowie Eingänge, die eine Freigabe sperren.",
    pvGeneration: "Aktuelle Leistung deiner Solaranlage. Wenn mehrere PV-Quellen zugeordnet sind, addiert Open HEMS ihre Leistung.",
    pvSystem: "Zeigt die aktuelle PV-Leistung, den gemessenen Tagesertrag und die Ertragsprognosen.",
    pvYieldToday: "Gemessener Ertrag seit Mitternacht aus den PV-Zählern im Energie-Dashboard von Home Assistant. Der Wert basiert auf den Fünf-Minuten-Daten des Recorders.",
    houseLoad: "Unter Messungen → Energiefluss wählst du die direkte Hausmessung, Wechselrichter AC + Netz oder PV + Batterie + Netz. Die AC-Leistung enthält bereits den Batteriefluss. Im aktiven Inselbetrieb gilt die zugeordnete Hausleistung.",
    battery: "Die Prozentzahl zeigt den Ladezustand. Die Leistung darunter zeigt, wie stark die Batterie gerade lädt oder entlädt.",
    grid: "Zeigt, wie viel Leistung du gerade aus dem Stromnetz beziehst oder ins Netz einspeist.",
    forecastToday: "Geschätzte PV-Energie für den ganzen heutigen Tag in kWh. Open HEMS addiert die Tageswerte der zugeordneten Prognosequellen. Die Warnung zeigt das Alter der ältesten Quelle. Ab 12 Stunden entfällt die Anzeige.",
    forecastTomorrow: "Geschätzte PV-Energie für den ganzen morgigen Tag in kWh. Open HEMS addiert die Tageswerte der zugeordneten Prognosequellen. Die Warnung zeigt das Alter der ältesten Quelle. Ab 12 Stunden entfällt die Anzeige.",
    phaseReserve: "Zeigt für jede Phase den noch freien Anteil des Nennstroms der Hauptsicherung. Ein negativer Wert bedeutet, dass der gemessene Strom darüber liegt.",
    energyCosts: "Vergleicht Stromkosten und geschätzte Einsparungen für den gewählten Zeitraum. Die Abdeckung zeigt, für welchen Anteil Messwerte und Preise vorliegen.",
    costNet: "Kosten für den Netzbezug abzüglich der Vergütung für eingespeisten Strom im gewählten Zeitraum.",
    costPv: "Geschätzte Ersparnis durch PV und Batterie. Als Vergleich dient derselbe Verbrauch, wenn die Energie vollständig aus dem Netz käme. Im Inselbetrieb zählt der gesamte versorgte Hausverbrauch zum jeweiligen Bezugspreis.",
    costShift: "Geschätzte Ersparnis durch verschobene Laststarts. Open HEMS vergleicht die Kosten zur tatsächlichen Startzeit mit der üblichen Startzeit.",
    costTotal: "Summe der geschätzten Beiträge von PV, Batterie und Lastverschiebung. Der Wert erscheint, wenn für die bepreisten Messintervalle genügend Vergleichsdaten vorliegen.",
    mains: "Zeigt die zugeordneten Strom-, Spannungs- und Frequenzmesswerte sowie die Ausgänge, die bei einem Lastabwurf geschaltet werden können.",
    pv: "Zeigt PV-Messpunkte mit auffälligen, fehlenden oder veralteten Werten.",
    battery_cycle: "Zeigt die Batteriemesswerte, den Zustand des Ladezyklus und die Rückmeldung zu gesendeten Befehlen.",
    energy: "Zeigt die zugeordneten Messpunkte zum Netzbezug und zur Einspeisung.",
    wallbox: "Zeigt Ladeanforderung, Ladefreigabe, gemeldete Ströme und den von Open HEMS berechneten Ladestrom.",
    loads: "Zeigt die zugeordneten Verbraucher und den Status ihrer Steuerung, einschliesslich Rückmeldungen zu gesendeten Befehlen.",
    tariff: "Zeigt die aktuelle Preisquelle, den Strompreis und ein günstiges Tariffenster, sofern eines berechnet wurde.",
    efficiency: "Zeigt das Endergebnis deiner hinterlegten Berechnungen. Formeln und Nachkommastellen findest du unter Konfiguration → Wirkungsgrad.",
    measurement: "Zeigt die zugeordneten Messwerte mit Einheit, Zeit der letzten Meldung und Status.",
    input: "Zeigt eingelesene Zustände, die Open HEMS zum Beispiel in Regeln oder für Freigaben verwendet.",
    output: "Zeigt den gemeldeten Zustand der zugeordneten Ausgänge und den letzten Befehl, sofern Open HEMS einen gesendet hat.",
    cost_meters: "Zeigt die zugeordneten Energiezähler für Bezug, Einspeisung, Hausverbrauch und Lasten.",
    group: "Diese Gerätegruppe fasst die zugeordneten Mess- und Schaltpunkte zusammen. Klappe die Gruppe auf, um Werte, Meldungen und Befehle zu sehen.",
  },
  settings: "Konfiguration", loads: "Lasten", measurement: "Messungen", input: "Eingänge", output: "Ausgänge",
  voltage_l1: "Spannung L1", voltage_l2: "Spannung L2", voltage_l3: "Spannung L3", frequency: "Netzfrequenz",
  setpoint_l1: "Sollwert L1", setpoint_l2: "Sollwert L2", setpoint_l3: "Sollwert L3",
  ratio_efficiency: "Wirkungsgrad", useful_power: "Nutzleistung", input_power: "Aufgenommene Leistung",
  inverter_efficiency: "Wechselrichter-Wirkungsgrad", battery_round_trip: "Batterie-Rundlaufwirkungsgrad",
  heating_cop: "Leistungszahl der Heizung", heating_room_response: "Raumtemperaturänderung",
  calculated: "Berechnet", awaiting_calculation: "Wartet auf Messzyklus",
  history: "Letzte Entscheidungen", limited: "Begrenzt", load_disabled: "Laststeuerung deaktiviert",
  no_rule: "Keine aktive Regel trifft zu", override: "Vorübergehende Handvorgabe",
  missing_request: "Keine Ladeanforderung", input_permission: "Eingangsfreigabe fehlt",
  service_overload: "Hauptsicherung überschritten", missing_measurement: "Messung fehlt oder ist veraltet",
  minimum_on: "Mindestlaufzeit", minimum_off: "Mindestpause", unavailable_output: "Ausgang oder Sollwert fehlt",
  measurement_skew: "Netz- und Ladestrom liegen mehr als 5 Sekunden auseinander.",
  incomplete_tariff_day: "Der Tagesplan ist unvollständig. Das Tariffenster ist unbekannt.",
  costNoBuy: "Bezugspreis für gemessene Energie fehlt.",
  costNoSell: "Rückliefertarif für gemessene Energie fehlt.",
  costValued: "Anteil bewerteter Netzenergie",
  costPartial: "Erfasster Teilbetrag",
  phase_limit: "Stromreserve je Aussenleiter reicht nicht", waiting_current: "Wartet auf neue Strommessung",
  waiting_setpoints: "Wartet auf bestätigte Sollwerte", imbalance_or_voltage: "Schieflastgrenze oder Spannungsmessung prüfen",
  phase_confirmation: "Zuordnung der Aussenleiter bestätigen",
  loading: "Open HEMS wird geladen …",
  disconnected: "Die Übersicht kann Home Assistant gerade nicht erreichen.",
  timeout: "Home Assistant hat die Übersicht nach 10 Sekunden noch nicht geliefert.",
  responseError: "Open HEMS konnte die Daten der Übersicht nicht anzeigen.",
  retry: "Erneut laden", retrying: "Open HEMS versucht es automatisch erneut.",
  baseLoad: "Grundlast", provisional: "Vorläufig", basePeriod: "Bis zu 15 Minuten",
  empty: "Keine aktive Open-HEMS-Installation.",
  allOK: "Keine Störung erkannt",
  oneIssue: "1 Auffälligkeit",
  issues: "Auffälligkeiten",
  energy: "Energiemessung",
  energyCosts: "Energiekosten & Ersparnis", costToday: "Heute", costMonth: "Monat", costYear: "Jahr",
  costNet: "Effektive Stromkosten", costImport: "Netzbezug", costExport: "Einspeisung", costFeed: "Vergütung",
  monthlySavings: "Monatsauswertung",
  costPv: "PV & Batterie · geschätzt", costShift: "Open HEMS · geschätzt", costTotal: "Ersparnis gesamt · geschätzt",
  costCoverage: "Mit Messwerten und Preisen erfasst", costReferenceCoverage: "Abdeckung des PV-Vergleichs",
  costEstimatedHouse: "Hausverbrauch aus Leistung geschätzt",
  costEstimatedGrid: "Bezug und Einspeisung aus Netzleistung geschätzt",
  costWaiting: "Wartet auf Messwerte und gültige Preise.",
  costEstimatedTariff: "Zählerdifferenzen über Tarifwechsel wurden zeitanteilig aufgeteilt.",
  costComparisons: "Verglichene Laststarts", costNoComparisons: "Noch kein auswertbarer Lastvergleich in diesem Zeitraum.",
  costMissing: "Vergleiche mit fehlenden Daten", costActualStart: "Tatsächlicher Start", costUsualStart: "Üblicher Start",
  cost_meters: "Energiezähler für Kosten", cost_import_energy: "Bezugszähler", cost_export_energy: "Einspeisezähler",
  cost_house_energy: "Hausverbrauchszähler", cost_load_energy: "Energiezähler der Last",
  pv: "PV-Messpunkte", pvSystem: "PV-Anlage", battery: "Batterie", livePower: "Leistung jetzt",
  pvYieldToday: "PV-Ertrag gesamt heute",
  houseLoad: "Hausverbrauch", grid: "Netz", pvGeneration: "Gesamtleistung jetzt",
  gridImport: "Bezug", gridExport: "Einspeisung", noGridFlow: "Kein Netzfluss",
  chargingWith: "Lädt mit", dischargingWith: "Entlädt mit", batteryIdle: "Batterie ruht",
  serviceEntrance: "Hausanschluss", phaseReserve: "Stromreserve je Phase", tariffTitle: "Stromtarif",
  categories: "Geräte und Messungen", showDetails: "Details anzeigen", pointCount: "Mess- und Schaltpunkte",
  mains: "Messpunkte und Lastabwurf", consumers: "Verbraucher", currentMissing: "Kein Messwert",
  wallbox: "Ladestation",
  tariff: "Tarife und Verbraucher",
  efficiency: "Wirkungsgrad", formula: "Formel", formulaResults: "Ergebnisse", socUp: "Laden", socDown: "Entladen",
  formula_missing_value: "Numerischer Wert fehlt", formula_division_by_zero: "Division durch null",
  formula_invalid_result: "Ergebnis ausserhalb des Zahlenbereichs",
  pv_power: "PV-Leistung",
  pv_power_total: "PV-Leistung gesamt",
  backup_power: "Hausleistung im Inselbetrieb", backup_reading: "Hausmessung", backup_ac: "AC-Schätzung",
  profile_exclusion: "Abzug im Verbrauchsprofil",
  house_dc: "PV + Batterie + Netz", house_ac: "Wechselrichter AC + Netz", house_direct: "Direkte Hausmessung",
  inverter_ac: "Wechselrichter AC", inverter_dc: "Wechselrichter DC gesamt", house_power: "Direkte Hausleistung",
  grid_power: "Netzleistung",
  battery_power: "Batterieleistung",
  battery_soc: "Batterie-Ladezustand",
  forecastAge: "alt", forecastExcluded: "Nur Anzeige", forecastAllowed: "Für Steuerung zugelassen",
  forecastToday: "Prognose heute", forecastTomorrow: "Prognose morgen",
  shedding: "Lastabwurf",
  enable: "Ladefreigabe",
  request: "Ladeanforderung",
  setpoint: "Ladestrom-Sollwert",
  price_sensor: "Tarifsensor",
  price_api: "Tarif-API",
  ac_power: "Wechselrichter AC",
  dc_power: "Wechselrichter DC",
  charge_kwh: "Ladeenergie",
  discharge_kwh: "Entladeenergie",
  electric_kwh: "Stromverbrauch Heizung",
  thermal_kwh: "Abgegebene Wärme",
  room_temperature: "Raumtemperatur",
  fuse: "Hauptsicherung je Phase",
  chargeLimit: "Berechneter Ladestrom",
  price: "Aktueller Tarif",
  window: "Günstiges Tariffenster",
  point: "Mess- und Schaltpunkt",
  feedback: "Wert / Ist-Zustand",
  lastCommand: "Letzter Befehl",
  status: "Status",
  reported: "Letzte Meldung",
  sent: "Gesendet",
  noCommand: "Kein Befehl",
  on: "Ein",
  off: "Aus",
  ok: "Lesbar",
  stale: "Messwert veraltet",
  unavailable: "Nicht verfügbar",
  invalid: "Ungültiger Wert",
  sending: "Wird gesendet",
  pending: "Wartet auf Rückmeldung",
  confirmed: "Rückmeldung stimmt",
  issued: "Taste ausgelöst",
  battery_cycle: "Batteriesteuerung",
  battery_available_pv: "PV-Überschuss für die Batterie",
  battery_phase_charge: "Ladephase",
  battery_phase_discharge: "Nach Ladegrenze",
  battery_tariff_high: "Hochtarif",
  battery_tariff_low: "Niedertarif",
  battery_tariff_unknown: "Tarifstufe unbekannt",
  battery_reserve_active: "Entladung gesperrt",
  battery_reserve_ready: "Reserve eingehalten",
  morning_reserved: "Morgenreserve erreicht",
  morning_no_base: "Grundlast fehlt oder ist veraltet",
  morning_no_floor: "Keine aktive Entladegrenze",
  morning_no_capacity: "Batteriekapazität fehlt",
  morning_no_forecast: "PV-Stundenprognose fehlt oder ist veraltet",
  morning_no_coverage: "PV deckt die Grundlast voraussichtlich nicht",
  battery_priority_ready: "Batterie hat Vorrang",
  battery_priority_done: "Ziel erreicht",
  battery_gate_ready: "PV-Ladung freigegeben",
  battery_dispatch_ready: "Verteilung ausgewählt",
  battery_charging: "Nur PV-Ladung freigegeben",
  battery_discharging: "Entladen für den Hausverbrauch freigegeben",
  battery_waiting_pv: "Wartet auf PV-Freigabe",
  battery_pv_stabilizing: "PV-Freigabe wird geprüft",
  battery_missing_measurement: "PV-Leistung, Netzleistung, Batterieleistung oder Ladezustand fehlt oder ist veraltet",
  battery_grid_measurement_missing: "Strommessung eines Aussenleiters fehlt oder ist veraltet",
  battery_grid_charge_unavailable: "Netzladefreigabe nicht lesbar",
  battery_disabling_grid_charge: "Netzladefreigabe wird vor der Batteriefreigabe ausgeschaltet",
  battery_controls_unavailable: "Fronius-Batteriesteuerung nicht verfügbar",
  battery_applying: "Batteriesteuerung wird aktualisiert",
  battery_unconfirmed: "Fronius-Batteriebefehl noch nicht bestätigt",
  battery_profile_pending: "Leistungslimit wartet auf Rückmeldung",
  battery_profile_active: "Leistungslimit bestätigt",
  battery_profile_invalid: "Leistungslimit ausserhalb des zulässigen Bereichs",
  battery_profile_unavailable: "Fronius-Leistungslimit oder Rückmeldung nicht verfügbar",
  battery_discharge_profile: "Entladeprofil",
  battery_profile_max: "max.", battery_profile_requested: "Vorgabe",
  activeRules: "Aktive Regeln", noActiveRules: "Zurzeit ist keine Regel aktiv.",
  rule_kind_load: "Lastregel", rule_kind_device: "Geräteablauf", rule_kind_permission: "Eingangsfreigabe",
  rule_kind_battery_cycle: "Batterie-Betriebsart", rule_kind_battery_mode: "Batterie-Betriebsart",
  rule_kind_battery_profile: "Batterie-Entladeregel",
  rule_kind_battery_reserve: "Entladegrenze",
  rule_kind_battery_charge_limit: "Ladegrenze",
  rule_kind_battery_release: "PV-Ladefreigabe",
  rule_kind_battery_charge_power: "Ladeleistung",
  rule_kind_battery_discharge_power: "Entladeleistung",
  rule_kind_battery_pv_priority: "PV-Ladepriorität",
  rule_kind_battery_dispatch: "Überschussverteilung",
  battery_limits_conflict: "SOC-Grenzen widersprechen sich",
  rule_inputs_invalid: "Batterie hält wegen fehlender Regelwerte",
  battery_charge_power: "Maximale Ladeleistung",
  battery_auto_cycle: "Batteriesteuerung",
  rule_starting: "Startet", rule_running: "Aktiv", rule_blocking: "Sperrt die Freigabe",
  battery_mode_automatic: "Automatik", battery_mode_hold: "Halten",
  battery_mode_charge_only: "Nur Laden", battery_mode_discharge_only: "Nur Entladen",
  press: "Auslösen",
  changed: "Zustand hat sich seither geändert",
  unconfirmed: "Befehl ohne passende Rückmeldung",
  command_failed: "Befehl fehlgeschlagen",
  update_failed: "Open HEMS konnte die Daten nicht aktualisieren.",
  overload: "Hauptsicherung überschritten.",
  phase_overload: "Phasengrenze überschritten",
  no_current_price: "Kein Preis für das aktuelle Intervall.",
  no_tariff_window: "Kein gültiges Tariffenster für heute.",
  api_cached: "Abruf fehlgeschlagen · gespeicherte Preise",
  api_failed: "Abruf fehlgeschlagen",
  api_waiting: "Wartet auf ersten Abruf",
};

const en = {
  island_approved:"Approved for island operation", island_measurement:"Island readings or limits missing", island_paused:"Island mode · blocked",
  inverterReserve: "Inverter headroom", available_power: "Available power",
  island_source_missing: "Available power is missing or stale", island_power_limit: "Insufficient total backup power",
  islandBudget: "Consumption budget", islandMargin: "Budget margin",
  overview: "System overview", runtimeIsland: "Backup power", islandCurrent: "Current load", runtimeProfile: "7-day profile", runtimeBase: "Baseload", runtimeNow: "Current load",
  health: "System status", infoLabel: "Info about", infoClose: "Close",
  help: {
    baseLoad: "Time-weighted household consumption over the last 15 minutes or less, excluding short peaks. The value is provisional during a peak. Choose Baseload as a source in Rules.",
    inverterReserve: "Total headroom is the lower of continuous rating and optional available solar and battery power, less house demand. L1 to L3 show the current limit minus measured current. Balanced headroom is the smaller of the tightest phase margin and remaining power divided by the sum of phase voltages. These margins cannot be added together. Approval is still required.",
    islandBudget: "The target is the start of the first hour when forecast solar power covers average backup demand. Open HEMS divides battery energy above reserve after battery and inverter losses by the time until then. Earlier solar generation is kept as a buffer. The configured total island limit caps this average. Check inverter and phase limits separately.",
    islandMargin: "Consumption budget minus current home power. A negative value shows how far demand exceeds the budget right now. Brief peaks are possible. What matters is average demand until the target time. This value does not switch any loads.",
    islandCurrent: "Current backup demand includes peaks. If home metering is unavailable, AC output from a sole inverter can provide an estimate for runtime.",
    runtimeIsland: "After five valid minutes, demand is averaged since backup began, then over the last 60 minutes. Peaks count. The estimate to reserve includes live solar power, the solar forecast and separate battery and inverter losses.",
    runtimeProfile: "On grid, Open HEMS combines each two-hour average over the last seven calendar days with expected solar generation until reserve. Each block needs five measured minutes. Missing blocks use current baseload. No estimate is shown if no learned block applies before reserve. The calculation stops after seven days.",
    runtimeBase: "Estimated battery runtime is based on the calculated household baseload. It includes current solar power and expected generation through the available forecast. Short consumption peaks are excluded from the baseload.",
    runtimeNow: "Estimated time until the battery reaches its reserve if current household consumption stays constant. Includes current solar power and expected solar generation.",
    health: "Shows missing or stale measurements, control problems and other issues. Choose Show details to jump to the affected point.",
    activeRules: "Shows rules currently controlling a load or the battery, and inputs currently blocking permission.",
    pvGeneration: "Current power from your solar system. Open HEMS adds the power of all assigned PV sources.",
    pvSystem: "Shows current solar power, measured energy for today and the production forecasts.",
    pvYieldToday: "Measured energy since midnight from the solar meters in the Home Assistant Energy dashboard, based on five-minute Recorder data.",
    houseLoad: "Under Measurements → Energy flow, select direct home metering, inverter AC + grid or PV + battery + grid. Inverter AC power already includes battery flow. Island mode uses the selected house power source.",
    battery: "The percentage is the state of charge. The power below it shows how fast the battery is charging or discharging.",
    grid: "Shows how much power you are currently drawing from the grid or feeding into it.",
    forecastToday: "Estimated solar energy for all of today in kWh. Open HEMS adds the daily estimates from your assigned forecast sources. The warning shows the age of the oldest source. Estimates expire after 12 hours.",
    forecastTomorrow: "Estimated solar energy for all of tomorrow in kWh. Open HEMS adds the daily estimates from your assigned forecast sources. The warning shows the age of the oldest source. Estimates expire after 12 hours.",
    phaseReserve: "Shows how much of the main fuse rating is still available on each phase. A negative value means the measured current exceeds the rating.",
    energyCosts: "Compares energy costs and estimated savings for the selected period. Coverage shows how much of the period has readings and prices.",
    costNet: "Cost of grid imports minus the credit for exported electricity during the selected period.",
    costPv: "Estimated savings from solar and battery use, compared with supplying the same consumption entirely from the grid. During island operation, all supplied household energy is valued at the applicable import price.",
    costShift: "Estimated savings from shifting load starts. Open HEMS compares costs at the actual and usual start times.",
    costTotal: "Combined estimated savings from solar, the battery and shifting loads. A total is shown when there is enough reference data for the priced intervals.",
    mains: "Shows assigned current, voltage and frequency measurements and the outputs that can be switched for load shedding.",
    pv: "Shows PV measurement points with invalid, missing or stale readings.",
    battery_cycle: "Shows the battery measurements, charge cycle status and feedback on sent commands.",
    energy: "Shows the assigned measurement points for grid imports and exports.",
    wallbox: "Shows the charging request, permission, measured currents and charging current calculated by Open HEMS.",
    loads: "Shows assigned loads and their control status, including feedback on sent commands.",
    tariff: "Shows the current price source, electricity price and low-cost window when one has been calculated.",
    efficiency: "Shows the results of your calculations. Manage the formulas and decimal places under Configuration → Efficiency.",
    measurement: "Shows assigned readings with their unit, last report time and status.",
    input: "Shows input states used by Open HEMS, for example in rules or as permissions.",
    output: "Shows the reported status of the assigned outputs and the last command if Open HEMS sent one.",
    cost_meters: "Shows the assigned energy meters for grid imports, exports, household consumption and loads.",
    group: "This device group brings together its assigned measurements and controls. Expand it to see readings, status and commands.",
  },
  settings: "Configuration", loads: "Loads", measurement: "Measurements", input: "Inputs", output: "Outputs",
  voltage_l1: "Voltage L1", voltage_l2: "Voltage L2", voltage_l3: "Voltage L3", frequency: "Mains frequency",
  setpoint_l1: "Setpoint L1", setpoint_l2: "Setpoint L2", setpoint_l3: "Setpoint L3",
  ratio_efficiency: "Efficiency", useful_power: "Useful power", input_power: "Input power",
  inverter_efficiency: "Inverter efficiency", battery_round_trip: "Battery round-trip efficiency",
  heating_cop: "Heating COP", heating_room_response: "Room temperature response",
  calculated: "Calculated", awaiting_calculation: "Waiting for a measurement cycle",
  history: "Recent decisions", limited: "Limited", load_disabled: "Load control is disabled",
  no_rule: "No active rule matches", override: "Temporary manual setting",
  missing_request: "No load request", input_permission: "Input permission missing",
  service_overload: "Main fuse rating exceeded", missing_measurement: "Measurement missing or stale",
  minimum_on: "Minimum run time", minimum_off: "Minimum off time", unavailable_output: "Output or setpoint unavailable",
  measurement_skew: "Grid and charging current readings are more than 5 seconds apart.",
  incomplete_tariff_day: "Incomplete daily prices. The tariff window is unknown.",
  costNoBuy: "Import price missing for metered energy.",
  costNoSell: "Feed-in price missing for metered energy.",
  costValued: "Share of grid energy with a price",
  costPartial: "Partial cost",
  phase_limit: "Insufficient phase headroom", waiting_current: "Waiting for a fresh current measurement",
  waiting_setpoints: "Waiting for setpoint feedback", imbalance_or_voltage: "Check imbalance limit or voltage measurements",
  phase_confirmation: "Confirm phase mapping",
  loading: "Loading Open HEMS …",
  disconnected: "The overview cannot reach Home Assistant.",
  timeout: "Home Assistant has not returned the overview after 10 seconds.",
  responseError: "Open HEMS could not display the overview data.",
  retry: "Retry", retrying: "Open HEMS will retry automatically.",
  baseLoad: "Baseload", provisional: "Provisional", basePeriod: "Up to 15 minutes",
  empty: "No active Open HEMS installation.",
  allOK: "No issues detected",
  oneIssue: "1 issue",
  issues: "issues",
  energy: "Energy monitoring",
  energyCosts: "Energy costs & savings", costToday: "Today", costMonth: "Month", costYear: "Year",
  costNet: "Actual energy cost", costImport: "Grid import", costExport: "Export", costFeed: "Credit",
  monthlySavings: "Monthly breakdown",
  costPv: "PV & battery · estimate", costShift: "Open HEMS · estimate", costTotal: "Total savings · estimate",
  costCoverage: "Covered by meters and prices", costReferenceCoverage: "PV comparison coverage",
  costEstimatedHouse: "Household energy estimated from power",
  costEstimatedGrid: "Import and export estimated from grid power",
  costWaiting: "Waiting for readings and valid prices.",
  costEstimatedTariff: "Meter deltas spanning a tariff change were allocated by elapsed time.",
  costComparisons: "Load start comparisons", costNoComparisons: "No comparable load starts for this period yet.",
  costMissing: "Comparisons with missing data", costActualStart: "Actual start", costUsualStart: "Usual start",
  cost_meters: "Energy cost meters", cost_import_energy: "Import meter", cost_export_energy: "Export meter",
  cost_house_energy: "Household energy meter", cost_load_energy: "Load energy meter",
  pv: "PV measurements", pvSystem: "PV system", battery: "Battery", livePower: "Power now",
  pvYieldToday: "Total PV energy today",
  houseLoad: "Home consumption", grid: "Grid", pvGeneration: "Total power now",
  gridImport: "Import", gridExport: "Export", noGridFlow: "No grid flow",
  chargingWith: "Charging at", dischargingWith: "Discharging at", batteryIdle: "Battery idle",
  serviceEntrance: "Service entrance", phaseReserve: "Current headroom by phase", tariffTitle: "Electricity tariff",
  categories: "Devices and measurements", showDetails: "Show details", pointCount: "measurement and control points",
  mains: "Measurements and load shedding", consumers: "Consumers", currentMissing: "No reading",
  wallbox: "EV charger",
  tariff: "Tariffs and controlled loads",
  efficiency: "Efficiency", formula: "Formula", formulaResults: "results", socUp: "Charge", socDown: "Discharge",
  formula_missing_value: "Numeric reading missing", formula_division_by_zero: "Division by zero",
  formula_invalid_result: "Result outside the numeric range",
  pv_power: "PV power",
  pv_power_total: "Total PV power",
  backup_power: "House power in island mode", backup_reading: "House meter", backup_ac: "AC estimate",
  profile_exclusion: "Profile deduction",
  house_dc: "PV + battery + grid", house_ac: "Inverter AC + grid", house_direct: "Direct home meter",
  inverter_ac: "Inverter AC", inverter_dc: "Total inverter DC", house_power: "Direct home power",
  grid_power: "Grid power",
  battery_power: "Battery power",
  battery_soc: "Battery state of charge",
  forecastAge: "old", forecastExcluded: "Display only", forecastAllowed: "Allowed for control",
  forecastToday: "Forecast today", forecastTomorrow: "Forecast tomorrow",
  shedding: "Load shedding",
  enable: "Charger enable",
  request: "Charge request",
  setpoint: "Charge current setpoint",
  price_sensor: "Tariff sensor",
  price_api: "Tariff API",
  ac_power: "Inverter AC",
  dc_power: "Inverter DC",
  charge_kwh: "Charged energy",
  discharge_kwh: "Discharged energy",
  electric_kwh: "Heating electricity",
  thermal_kwh: "Heat output",
  room_temperature: "Room temperature",
  fuse: "Main fuse per phase",
  chargeLimit: "Calculated charging current",
  price: "Current tariff",
  window: "Low-cost window",
  point: "Measurement and control point",
  feedback: "Reading / actual state",
  lastCommand: "Last command",
  status: "Status",
  reported: "Last reported",
  sent: "Sent",
  noCommand: "No command",
  on: "On",
  off: "Off",
  ok: "Readable",
  stale: "Stale reading",
  unavailable: "Unavailable",
  invalid: "Invalid value",
  sending: "Sending",
  pending: "Awaiting feedback",
  confirmed: "Feedback matches",
  issued: "Button activated",
  battery_cycle: "Battery control",
  battery_available_pv: "PV surplus available to the battery",
  battery_phase_charge: "Charging phase",
  battery_phase_discharge: "After upper charge threshold",
  battery_charging: "PV charging permitted",
  battery_tariff_high: "Peak tariff",
  battery_tariff_low: "Off-peak tariff",
  battery_tariff_unknown: "Tariff level unknown",
  battery_reserve_active: "Discharge blocked",
  battery_reserve_ready: "Above reserve",
  morning_reserved: "Morning reserve reached",
  morning_no_base: "Baseload missing or stale",
  morning_no_floor: "No active discharge floor",
  morning_no_capacity: "Battery capacity missing",
  morning_no_forecast: "Hourly solar forecast missing or stale",
  morning_no_coverage: "Solar generation unlikely to cover baseload",
  battery_priority_ready: "Battery takes priority",
  battery_priority_done: "Target reached",
  battery_gate_ready: "Solar charging allowed",
  battery_dispatch_ready: "Allocation selected",
  battery_discharging: "Discharge for home consumption permitted",
  battery_waiting_pv: "Waiting for PV availability",
  battery_pv_stabilizing: "Verifying PV availability",
  battery_missing_measurement: "PV power, grid power, battery power or state of charge is missing or stale",
  battery_grid_measurement_missing: "Phase current reading missing or stale",
  battery_grid_charge_unavailable: "Grid charging permission unavailable",
  battery_disabling_grid_charge: "Disabling grid charging before enabling the battery",
  battery_controls_unavailable: "Fronius battery control unavailable",
  battery_applying: "Updating battery control",
  battery_unconfirmed: "Fronius battery command not confirmed yet",
  battery_profile_pending: "Power limit awaiting feedback",
  battery_profile_active: "Power limit confirmed",
  battery_profile_invalid: "Power limit outside the allowed range",
  battery_profile_unavailable: "Fronius power limit or feedback unavailable",
  battery_discharge_profile: "Discharge profile",
  battery_profile_max: "max.", battery_profile_requested: "Requested",
  activeRules: "Active rules", noActiveRules: "No rule is currently active.",
  rule_kind_load: "Load rule", rule_kind_device: "Device sequence", rule_kind_permission: "Input permission",
  rule_kind_battery_cycle: "Battery operating mode", rule_kind_battery_mode: "Battery operating mode",
  rule_kind_battery_profile: "Battery discharge rule",
  rule_kind_battery_reserve: "Discharge floor",
  rule_kind_battery_charge_limit: "Charge target",
  rule_kind_battery_release: "Solar charging permission",
  rule_kind_battery_charge_power: "Charge power",
  rule_kind_battery_discharge_power: "Discharge power",
  rule_kind_battery_pv_priority: "Solar charging priority",
  rule_kind_battery_dispatch: "Surplus allocation",
  battery_limits_conflict: "Conflicting SOC limits",
  rule_inputs_invalid: "Battery held because rule inputs are missing",
  battery_charge_power: "Maximum charging power",
  battery_auto_cycle: "Battery control",
  rule_starting: "Starting", rule_running: "Active", rule_blocking: "Blocking permission",
  battery_mode_automatic: "Automatic", battery_mode_hold: "Hold",
  battery_mode_charge_only: "Charge only", battery_mode_discharge_only: "Discharge only",
  press: "Press",
  changed: "State has changed since confirmation",
  unconfirmed: "Command has no matching feedback",
  command_failed: "Command failed",
  update_failed: "Open HEMS could not update its data.",
  overload: "Main fuse rating exceeded.",
  phase_overload: "Phase limit exceeded",
  no_current_price: "No price for the current interval.",
  no_tariff_window: "No valid tariff window today.",
  api_cached: "Fetch failed · using cached prices",
  api_failed: "Fetch failed",
  api_waiting: "Awaiting first fetch",
};

const errors = new Set([
  "stale", "unavailable", "invalid", "command_failed", "unconfirmed",
  "update_failed", "phase_overload", "no_current_price", "api_cached", "api_failed",
  "island_measurement", "island_source_missing", "island_power_limit", "measurement_skew", "incomplete_tariff_day", "missing_measurement", "unavailable_output", "imbalance_or_voltage", "phase_confirmation", "service_overload",
  "battery_missing_measurement", "battery_controls_unavailable", "battery_unconfirmed",
  "morning_no_base", "morning_no_forecast", "morning_no_floor", "morning_no_capacity",
  "battery_grid_measurement_missing", "battery_grid_charge_unavailable",
  "battery_profile_invalid", "battery_profile_unavailable", "battery_limits_conflict", "rule_inputs_invalid",
  "formula_missing_value", "formula_division_by_zero", "formula_invalid_result",
]);

function faultReason(row) {
  return [row.command?.status, row.command_status, row.status, row.load_status?.reason]
    .find(status => errors.has(status));
}

function frontendAsset(path) {
  const module = new URL(import.meta.url);
  const asset = new URL(path, module);
  asset.search = module.search;
  return asset.href;
}

const [{supplyCard, runtimeCard}, charts, {savingsDialog, savingsPeriod}, {pvSummary, morningSummary}] = await Promise.all([
  import(frontendAsset("island.js")),
  import(frontendAsset("runtime-charts.js")),
  import(frontendAsset("savings.js")),
  import(frontendAsset("pv-dispatch.js")),
]);
const template = document.createElement("template");
template.innerHTML = `
  <style>
    :host {
      --hems-background: var(--primary-background-color, light-dark(#fafafa, #111));
      --hems-surface: var(--ha-card-background, var(--card-background-color, light-dark(white, #1c1c1c)));
      --hems-surface-tinted: var(--secondary-background-color, light-dark(#f4f4f4, #262626));
      --hems-line: var(--ha-card-border-color, var(--divider-color, light-dark(#dedede, #383838)));
      --hems-control: var(--input-fill-color, var(--hems-surface));
      --hems-control-line: var(--input-idle-line-color, var(--hems-line));
      --hems-ink: var(--primary-text-color, light-dark(#212121, #e1e1e1));
      --hems-muted: var(--secondary-text-color, light-dark(#616161, #b0b0b0));
      --hems-primary: var(--primary-color, #03a9f4);
      --hems-on-primary: var(--text-primary-color, white);
      --hems-focus: var(--hems-primary);
      --hems-success: var(--success-color, #43a047);
      --hems-error: var(--error-color, #db4437);
      --hems-error-surface: color-mix(in srgb, var(--hems-error) 12%, var(--hems-surface));
      --hems-warning: var(--warning-color, #ffa600);
      --hems-warning-surface: color-mix(in srgb, var(--hems-warning) 12%, var(--hems-surface));
      --hems-radius: var(--ha-card-border-radius, 12px);
      --hems-text-font: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, sans-serif));
      --hems-heading-font: var(--ha-font-family-heading, var(--hems-text-font));
      --hems-heading-weight: var(--ha-font-weight-heading, 600);
      color-scheme: light;
      color: var(--hems-ink);
      background: var(--hems-background);
      display: block;
      height: 100%;
      overflow: auto;
      font: var(--ha-font-weight-body, 400) var(--ha-font-size-m, 14px)/1.5 var(--hems-text-font);
    }
    :host([island]) {
      background-image: repeating-linear-gradient(125deg, transparent 0 40px, rgba(211,35,48,.09) 40px 70px);
      background-attachment: local;
    }
    .supply-card { border-inline-start:4px solid var(--hems-primary); display:grid; gap:9px; margin-block:12px; overflow-wrap:anywhere; }
    :host([island]) .supply-card { border-inline-start-color:var(--hems-error); }
    .supply-card p,.supply-card h2 { margin:0; }
    .supply-card h3 { margin:4px 0 0; font-size:1.1em; }
    .supply-head, .decision { display:flex; gap:10px; align-items:center; flex-wrap:wrap; justify-content:space-between; }
    .duration-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
    @media (min-width:700px) {
      .duration-grid:has(> :last-child:nth-child(3)) { grid-template-columns:repeat(3,minmax(0,1fr)); }
    }
    @media (min-width:900px) {
      .duration-grid:has(> :nth-child(4)) { grid-template-columns:repeat(4,minmax(0,1fr)); }
    }
    @media (max-width:699px) {
      .duration-grid > :first-child:nth-last-child(3) { grid-column:1 / -1; }
    }
    .group > .duration-grid { margin: 8px 12px; }
    .load-profile { padding: 0 12px 12px; font-variant-numeric: tabular-nums; }
    .load-profile > button { float:inline-end; }
    .load-profile p { margin: 6px 0; }
    .load-profile table { width: 100%; border-collapse: collapse; }
    .load-profile :is(th,td) { padding: 5px 3px; text-align: end; font-size: .93em; }
    .load-profile th:first-child { text-align: start; }
    .load-profile tbody tr { border-top: 1px solid var(--hems-line); }
    .load-profile [aria-current] { background: color-mix(in srgb, var(--hems-primary) 12%, transparent); }
    .load-profile .bar { width: 32%; }
    .load-profile .bar span { display: block; background: var(--hems-primary); height: 7px; border-radius: 3px; }
    @media (max-width: 530px) { .load-profile .bar { display: none; } }
    .group:has(> .duration-grid) > :is(p,small) { display:block; margin: 8px 12px; }
    .duration-grid .metric > strong { font-size:1.2em; }
    @media (max-width:350px) { .duration-grid { grid-template-columns:1fr; } }
    .supply-card small { display:block; color:var(--hems-muted); font-weight:400; }
    .decision { padding-block:10px; border-top:1px solid var(--hems-line); }
    .decision strong { flex:1 1 200px; }
    @media (max-width:550px) { .decision strong { flex-basis:100%; } .decision button { flex:1; } }
    .decision button { padding:10px 16px; min-height:44px; font:inherit; cursor:pointer; border:1px solid var(--hems-control-line); background:var(--hems-surface); color:inherit; border-radius:9px; }
    .decision button:first-of-type { color:var(--hems-on-primary); background:var(--hems-primary); }
    :host([dark]) { color-scheme: dark; }
    .header-actions { margin-inline-start: auto; }
    .header-actions button {
      border: 1px solid var(--hems-primary);
      background: var(--hems-primary);
      color: var(--hems-on-primary);
      border-radius: var(--ha-border-radius-md, 8px);
      padding: 8px 12px;
      font: var(--ha-font-weight-action, 500) var(--ha-font-size-m, 14px)/1.2 var(--hems-text-font);
      cursor: pointer;
    }
    .header-actions button:focus-visible { outline: 2px solid var(--hems-focus); outline-offset: 2px; }
    .header-actions button:disabled { opacity: .65; cursor: default; }
    td details { margin-top: 6px; font-size: 12px; }
    td summary { cursor: pointer; }
    header {
      display: flex;
      align-items: center;
      min-height: 56px;
      box-sizing: border-box;
      padding: 0 16px;
      gap: 12px;
      background: var(--app-header-background-color, var(--hems-surface));
      color: var(--app-header-text-color, var(--hems-ink));
      border-bottom: 1px solid var(--divider-color, var(--hems-line));
      font: var(--ha-font-weight-medium, 500) var(--ha-font-size-xl, 20px)/1.2 var(--hems-text-font);
    }
    main { max-width: 1160px; margin: auto; padding: 24px 24px 44px; }
    h1, h2, p { margin: 0; }
    h1, h2 { font: var(--hems-heading-weight) var(--ha-font-size-l, 16px)/1.3 var(--hems-heading-font); }
    h1 { font-size: var(--ha-font-size-3xl, 28px); margin-bottom: 16px; }
    h2 { font-size: var(--ha-font-size-xl, 20px); }
    .installation + .installation { margin-top: 28px; }
    .installation h2 { margin-bottom: 10px; }
    .health {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      min-height: 36px;
      gap: 5px 14px;
      padding: 2px 12px;
      border-inline-start: 4px solid var(--hems-success);
      background: var(--hems-surface);
      border-radius: var(--ha-border-radius-md, 8px);
    }
    .alert { border-inline-start-color: var(--hems-warning); background: var(--hems-warning-surface); }
    .quiet { color: var(--hems-muted); }
    .warning { color: var(--hems-error); font-weight: 700; }
    .positive { color: var(--hems-success); font-weight: 650; }
    .health > .warning { color: var(--hems-ink); }
    .issues-list { flex-basis: 100%; margin: 2px 0 6px; padding: 0; list-style: none; }
    .issues-list li + li { border-top: 1px solid var(--hems-line); }
    .issue-link {
      color: inherit;
      background: transparent;
      border: 0;
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 6px 12px;
      flex-wrap: wrap;
      padding: 7px 0;
      width: 100%;
      text-align: start;
      cursor: pointer;
      font: inherit;
      overflow-wrap: anywhere;
    }
    .issue-link span:last-child { text-decoration: underline; text-underline-offset: 3px; }
    .issue-link:focus-visible { outline: 2px solid var(--hems-focus); outline-offset: 2px; }
    .with-info { position: relative; }
    .with-info > .info-button {
      position: absolute;
      inset-block-start: 2px;
      inset-inline-end: 2px;
      z-index: 1;
    }
    .info-button, open-hems-settings::part(info-button) {
      display: grid;
      place-items: center;
      width: 38px;
      height: 38px;
      padding: 0;
      border: 0;
      border-radius: 50%;
      background: transparent;
      color: var(--hems-primary);
      cursor: pointer;
    }
    .info-button:hover, open-hems-settings::part(info-button):hover { background: var(--hems-surface-tinted); }
    .info-button:focus-visible, .info-close:focus-visible {
      outline: 2px solid var(--hems-focus);
      outline-offset: -2px;
    }
    .info-symbol, open-hems-settings::part(info-symbol) {
      display: grid;
      place-items: center;
      box-sizing: border-box;
      width: 17px;
      height: 17px;
      border: 1.5px solid currentColor;
      border-radius: 50%;
      font: bold 12px/1 var(--hems-text-font);
    }
    .info-dialog {
      box-sizing: border-box;
      width: min(26rem, calc(100% - 32px));
      padding: 0;
      border: 1px solid var(--hems-line);
      border-radius: var(--hems-radius);
      background: var(--hems-surface);
      color: var(--hems-ink);
      box-shadow: 0 12px 36px rgb(0 0 0 / 28%);
      overflow-wrap: anywhere;
    }
    .info-dialog:has(.runtime-chart) { width:min(32rem, calc(100% - 24px)); }
    .runtime-chart { display:block; width:100%; margin-block:6px; font-size:13px; }
    .chart-legend { display:flex; gap:16px; margin:8px 0; font-weight:600; }
    .chart-legend span:first-child::first-letter { color:var(--hems-primary); }
    .chart-legend span:last-child::first-letter { color:var(--hems-error); }
    .chart-values summary { cursor:pointer; padding-block:8px; }
    :is(.chart-values,.load-profile) table { table-layout:auto; }
    :is(.chart-values,.load-profile) :is(th,td):nth-child(n) { width:auto; }
    .chart-values table { width:100%; font-size:13px; border-collapse:collapse; font-variant-numeric:tabular-nums; }
    .chart-values :is(th,td) { border-bottom:1px solid var(--hems-line); padding:5px 2px; text-align:end; }
    .chart-values th:first-child { text-align:start; }
    .runtime-facts { display:grid; grid-template-columns:1fr auto; gap:6px 10px; margin-block:10px; font-variant-numeric:tabular-nums; }
    .runtime-facts dd { text-align:end; font-weight:600; margin:0; }
    .runtime-facts dt { color:var(--hems-muted); }
    .runtime-overview { margin:10px 0; padding:10px 12px; background:var(--hems-surface-tinted); border-radius:10px; }
    .group > .runtime-overview, .group > .runtime-sources { margin-inline:12px; }
    .runtime-overview dl { margin:0; }
    @media (min-width:800px) {
      .runtime-overview dl:has(> :nth-child(6)) { grid-template-columns:repeat(3, 1fr); gap:3px 16px; }
      .runtime-overview dl:has(> :nth-child(6)) dt { grid-row:1; }
      .runtime-overview dl:has(> :nth-child(6)) dd { grid-row:2; text-align:start; font-size:1.15em; }
    }
    .runtime-overview small { display:block; margin-top:5px; }
    .runtime-sources { display:flex; flex-wrap:wrap; gap:0 18px; margin-bottom:5px; }
    .runtime-sources > div { display:flex; align-items:center; }
    .runtime-sources button { flex-shrink:0; }
    .duration-grid .metric > small:first-child { display:block; padding-inline-end:24px; }
    .info-dialog::backdrop { background: rgb(0 0 0 / 47%); }
    .info-dialog > div {
      display: flex;
      flex-direction: column;
      box-sizing: border-box;
      max-height: calc(100dvh - 48px);
      padding: 18px;
    }
    #info-text { overflow-y: auto; overscroll-behavior: contain; }
    .info-dialog p { margin-block: 10px 16px; }
    .info-dialog h3 { font: inherit; font-weight: 600; margin: 14px 0 0; }
    .info-dialog h3 + p { margin-top: 4px; }
    .info-actions { display: flex; justify-content: flex-end; padding-top: 8px; }
    .info-close {
      border: 0;
      border-radius: var(--ha-border-radius-md, 8px);
      padding: 8px 12px;
      background: var(--hems-surface-tinted);
      color: var(--hems-ink);
      font: inherit;
      cursor: pointer;
    }
    .health > strong, .active-rules h2, .cost-heading, .reserve-label {
      padding-inline-end: 30px;
    }
    .metric.with-info > small:first-child {
      display: block;
      min-height: 24px;
      padding-inline-end: 26px;
      overflow-wrap: anywhere;
    }
    .group-card { margin-top: 7px; }
    .group-card .group { margin-top: 0; }
    .group-card .group > summary { padding-inline-end: 42px; }
    .overview-section { margin-top: 18px; }
    .overview-section h2 { margin-bottom: 8px; }
    .metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
    .pv-metrics { padding: 0 12px 12px; }
    .metric {
      background: var(--hems-surface);
      border: 1px solid var(--hems-line);
      padding: 9px 12px;
      border-radius: var(--hems-radius);
    }
    small { color: var(--hems-muted); }
    .metric small { font-size: 12px; font-weight: 550; }
    .open-savings {
      display: block;
      margin-top: 6px;
      padding: 0;
      border: 0;
      font: inherit;
      font-size: 12px;
      color: var(--hems-ink);
      text-align: start;
      background: transparent;
      cursor: pointer;
      text-decoration: underline;
      text-decoration-color: var(--hems-primary);
      text-underline-offset: 3px;
    }
    .open-savings::after {
      content: "";
      position: absolute;
      inset: 0;
      border-radius: var(--hems-radius);
    }
    .open-savings:hover::after, .open-savings:focus-visible::after {
      outline: 2px solid var(--hems-focus);
    }
    .forecast-age { display: block; margin-top: 6px; overflow-wrap: anywhere; }
    .forecast-age span { color: var(--hems-warning); font-size: 1.25em; }
    .metric-detail { display: block; margin-top: 4px; overflow-wrap: anywhere; }
    .active-rules { margin-top: 12px; padding: 12px; }
    .active-rules h2 { margin: 0 0 6px; }
    .rule-list { list-style: none; margin: 0; padding: 0; }
    .rule-list li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 16px; padding: 7px 0; overflow-wrap: anywhere; }
    .rule-list li + li { border-top: 1px solid var(--hems-line); }
    .rule-list small { display: block; margin-top: 2px; }
    .reserve-label { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; }
    .reserve-label strong { font-weight: 650; }
    .phase-reserves {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(min(100%, 74px), 1fr));
      gap: 6px 12px;
      margin-top: 8px;
      font-variant-numeric: tabular-nums;
    }
    .phase-label { display: flex; justify-content: space-between; gap: 4px; font-size: 12px; }
    .phase-track { display: block; width: 100%; height: 6px; margin-top: 4px; border-radius: 6px; overflow: hidden; background: var(--hems-line); }
    .phase-track span { display: block; height: 100%; background: var(--hems-primary); border-radius: inherit; }
    .cost-heading { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px 14px; margin-bottom:8px; }
    .cost-heading h2 { margin:0; }
    .cost-periods { display:flex; gap:5px; }
    .cost-periods button { border:1px solid var(--hems-line); border-radius:7px; background:var(--hems-surface); color:var(--hems-ink); cursor:pointer; font:inherit; padding:5px 9px; }
    .cost-periods button[aria-pressed="true"] { border-color:var(--hems-primary); font-weight:650; }
    .cost-metadata { display:block; margin:8px 0 0; }
    .savings-period { display:flex; flex-wrap:wrap; gap:3px 16px; font-size:13px; margin-bottom:9px; }
    .savings-period:empty { display:none; }
    .savings-period > span { color:var(--hems-muted); }
    .cost-events { margin-top:9px; }
    .cost-events ul { list-style:none; padding:0; margin:6px 0 0; }
    .cost-events li { display:flex; justify-content:space-between; align-items:baseline; flex-wrap:wrap; gap:4px 12px; padding:6px 0; border-top:1px solid var(--hems-line); }
    .cost-events li small { display:block; overflow-wrap:anywhere; }
    .metric > strong {
      display: block;
      margin-top: 3px;
      font: var(--hems-heading-weight) var(--ha-font-size-2xl, 24px)/1.15 var(--hems-heading-font);
      font-variant-numeric: tabular-nums;
      overflow-wrap: anywhere;
    }
    .group {
      margin-top: 7px;
      border: 1px solid var(--hems-line);
      border-radius: var(--hems-radius);
      background: var(--hems-surface);
      overflow: hidden;
    }
    .group > summary {
      display: flex;
      align-items: center;
      gap: 10px;
      min-height: 44px;
      box-sizing: border-box;
      padding: 8px 16px;
      cursor: pointer;
      font: var(--hems-heading-weight) var(--ha-font-size-l, 16px)/1.3 var(--hems-heading-font);
    }
    .group > summary::-webkit-details-marker { display: none; }
    .group > summary:focus-visible { outline: 2px solid var(--hems-focus); outline-offset: -3px; }
    .group > summary::before {
      content: "";
      flex: 0 0 auto;
      width: 7px;
      height: 7px;
      border: solid currentColor;
      border-width: 0 2px 2px 0;
      margin-inline-end: 2px;
      transform: rotate(-45deg);
    }
    .group[open] > summary::before { transform: translateY(-2px) rotate(45deg); }
    .group-title { min-width: 0; overflow-wrap: anywhere; }
    .group-detail { margin-inline-start: auto; font-size: 12px; text-align: end; overflow-wrap: anywhere; }
    .group[data-issue] { border-color: color-mix(in srgb, var(--hems-error) 42%, var(--hems-line)); }
    .group tr:focus { outline: 2px solid var(--hems-focus); outline-offset: -2px; }
    table {
      width: 100%;
      border-collapse: collapse;
      table-layout: fixed;
      font-size: 14px;
    }
    th, td {
      border-top: 1px solid var(--hems-line);
      padding: 9px 10px;
      text-align: start;
      vertical-align: top;
      overflow-wrap: anywhere;
    }
    thead { background: var(--hems-surface-tinted); }
    th { font-size: 12px; font-weight: 650; }
    th:first-child, td:first-child { padding-inline-start: 16px; width: 36%; }
    th:nth-child(2) { width: 20%; }
    th:nth-child(3) { width: 17%; }
    td:first-child > strong { font-weight: 600; }
    td span, td small { display: block; }
    td small, td span + span { margin-top: 3px; }
    tr.problem { background: var(--hems-error-surface); }
    .formula-row td:last-child { white-space: pre-line; text-align: end; font-variant-numeric: tabular-nums; padding-inline-end: 16px; }
    .mobile-label { display: none; }
    @media (max-width: 590px) {
      main { padding: 18px 12px 32px; }
      h1 { font-size: var(--ha-font-size-2xl, 24px); margin-bottom: 12px; }
      .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .group > table, .group > table tbody { display: block; }
      .group > table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
      :where(.group > table) tr {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        padding: 8px 12px;
        gap: 6px 8px;
        border-top: 1px solid var(--hems-line);
      }
      :where(.group > table) td, :where(.group > table) td:first-child { border: 0; padding: 0; width: auto; }
      td:first-child, td:last-child { grid-column: 1 / -1; }
      .formula-row { grid-template-columns: minmax(0, 1fr) minmax(0, auto); }
      .formula-row > td { grid-column: auto; }
      .formula-row td:last-child { padding-inline-end: 0; }
      .mobile-label { display: block; margin: 0 0 3px; }
      .group > table td:empty { display: none; }
    }
  </style>
  <header><ha-menu-button></ha-menu-button><span>Open HEMS</span><div class="header-actions"><button type="button"></button></div></header>
  <main><h1></h1><div id="content"></div></main>
  <dialog class="info-dialog" aria-labelledby="info-title" aria-describedby="info-text">
    <div>
      <h2 id="info-title"></h2>
      <div id="info-text"></div>
      <div class="info-actions"><button type="button" class="info-close" autofocus></button></div>
    </div>
  </dialog>
`;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

class OpenHemsOverview extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).append(template.content.cloneNode(true));
    this.content = this.shadowRoot.querySelector("#content");
    this.menu = this.shadowRoot.querySelector("ha-menu-button");
    this.navigation = this.shadowRoot.querySelector(".header-actions button");
    this.navigation.addEventListener("click", () => this.switchPage());
    this.infoDialog = this.shadowRoot.querySelector(".info-dialog");
    this.infoClose = this.infoDialog.querySelector("button");
    this.infoClose.addEventListener("click", () => this.infoDialog.close());
    this.infoDialog.addEventListener("click", event => {
      if (event.target === this.infoDialog) this.infoDialog.close();
    });
    this.infoDialog.addEventListener("close", () => {
      this.restoreFocus(this.infoSource);
      this.infoSource = undefined;
    });
    this.strings = de;
    this.language = "de-CH";
    this.groupChoices = new Map();
    this.costPeriods = new Map();
    this.resume = event => {
      if (event?.type === "pageshow" && !event.persisted) return;
      if (document.hidden || !this.isConnected) return;
      this.cancelRefresh();
      this.refresh();
    };
  }

  set hass(hass) {
    const connectionChanged = this._hass && this._hass.connection !== hass.connection;
    this._hass = hass;
    this.menu.hass = hass;
    this.toggleAttribute("dark", hass.themes?.darkMode === true);
    if (this.settings) this.settings.context = {hass, entries: this.entries || []};
    const language = hass.language || "en";
    if (this.language !== language) {
      this.language = language;
      this.strings = language.startsWith("de") ? de : en;
      this.render();
    }
    if (this.isConnected && !this.timer) this.start();
    else if (connectionChanged) this.resume();
  }

  set narrow(narrow) {
    this.menu.narrow = narrow;
  }

  connectedCallback() {
    // HA can set these on an unregistered element while the panel imports
    // its modules. Replay those values through the setters and unmask them
    // for subsequent connection and layout updates.
    for (const key of ["narrow", "hass"]) {
      if (!Object.hasOwn(this, key)) continue;
      const value = this[key];
      delete this[key];
      if (value != null) this[key] = value;
    }
    this.render();
    document.addEventListener("visibilitychange", this.resume);
    window.addEventListener("online", this.resume);
    window.addEventListener("pageshow", this.resume);
    if (this._hass && !this.timer) this.start();
    if (!this._hass) this.waitForHass = setTimeout(() => {
      if (!this._hass) this.showError("disconnected");
    }, 10000);
  }

  disconnectedCallback() {
    document.removeEventListener("visibilitychange", this.resume);
    window.removeEventListener("online", this.resume);
    window.removeEventListener("pageshow", this.resume);
    clearTimeout(this.waitForHass);
    this.cancelRefresh();
    clearInterval(this.timer);
    this.timer = undefined;
    this.infoDialog.close();
    this.savings?.close();
  }

  start() {
    clearTimeout(this.waitForHass);
    this.timer = setInterval(() => this.refresh(), 5000);
    this.refresh();
  }

  cancelRefresh() {
    clearTimeout(this.request?.timer);
    this.request = undefined;
  }

  showError(reason) {
    if (this.loadError === reason) return;
    this.loadError = reason;
    this.render();
  }

  async refresh() {
    if (this.request || !this.isConnected || !this._hass || document.hidden) return;
    // A lost WebSocket request can stay pending across a mobile reconnect.
    // Retire only this request and ignore replies from a previous connection.
    const request = {};
    this.request = request;
    request.timer = setTimeout(() => {
      if (this.request !== request) return;
      this.cancelRefresh();
      this.showError("timeout");
    }, 10000);
    try {
      const editor = this.settings;
      const configuration = editor?.config;
      const formulaEntry = editor?.active === "efficiency" && configuration?.formula_readouts
        && editor.work.formulas.some(f => f.window) ? editor.entry : null;
      const entries = await this._hass.callWS({
        type: "open_hems/overview", ...(formulaEntry ? {formula_entry: formulaEntry} : {}),
      });
      if (this.request !== request) return;
      if (!Array.isArray(entries)) {
        this.showError("responseError");
        return;
      }
      if (formulaEntry && this.settings === editor && editor.config === configuration) {
        const readouts = entries.find(row => row.entry === formulaEntry)?.formula_readouts;
        if (readouts) editor.updateMeasurementReadouts(readouts);
      }
      const updated = this.loadError || JSON.stringify(entries) !== JSON.stringify(this.entries);
      this.entries = entries;
      this.loadError = null;
      if (updated) {
        try {
          this.render();
        } catch (error) {
          console.error("Open HEMS overview", error);
          this.entries = undefined;
          this.showError("responseError");
        }
      }
    } catch {
      if (this.request === request) this.showError("disconnected");
    } finally {
      if (this.request === request) this.cancelRefresh();
    }
  }

  async switchPage() {
    if (this.settingsShown) {
      if (this.settings && !await this.settings.confirmDiscard()) return;
      this.settingsShown = false;
      this.settings = undefined;
      this.render();
      return;
    }
    this.settingsShown = true;
    this.render();
    try {
      await import(frontendAsset("settings.js"));
      if (!this.settingsShown) return;
      this.settings = document.createElement("open-hems-settings");
      this.settings.infoButton = (title, sections) => this.infoButton(title, sections);
      this.settings.context = {hass: this._hass, entries: this.entries || []};
      this.render();
    } catch {
      this.settingsShown = false;
      this.render();
      this.content.prepend(element("p", this.strings.disconnected, "warning"));
    }
  }

  get charts() { return charts; }

  time(timestamp, includeDate = false) {
    if (!timestamp) return "–";
    const opts = includeDate
      ? { dateStyle: "short", timeStyle: "short" }
      : { hour: "2-digit", minute: "2-digit" };
    if (this._hass?.config?.time_zone) opts.timeZone = this._hass.config.time_zone;
    return new Intl.DateTimeFormat(this.language, opts).format(new Date(timestamp));
  }

  value(value, unit) {
    if (value === null || value === undefined || value === "unknown" || value === "unavailable") return "–";
    if (value === "on" || value === "off") return this.strings[value];
    return unit ? `${value} ${unit}` : String(value);
  }

  power(watts) {
    if (typeof watts !== "number") return "–";
    const inKilowatts = Math.abs(watts) >= 1000;
    const format = new Intl.NumberFormat(this.language, {maximumFractionDigits: inKilowatts ? 2 : 1});
    return `${format.format(watts / (inKilowatts ? 1000 : 1))} ${inKilowatts ? "kW" : "W"}`;
  }

  percent(value) {
    if (typeof value !== "number") return "–";
    return new Intl.NumberFormat(this.language, {style: "percent", maximumFractionDigits: 1}).format(value / 100);
  }

  infoButton(title, details) {
    const t = this.strings;
    const button = element("button", null, "info-button");
    button.type = "button";
    button.part.add("info-button");
    button.setAttribute("aria-label", t.infoLabel + " " + title);
    button.setAttribute("aria-haspopup", "dialog");
    const symbol = element("span", "i", "info-symbol");
    symbol.part.add("info-symbol");
    symbol.setAttribute("aria-hidden", "true");
    button.append(symbol);
    button.addEventListener("click", () => {
      this.infoSource = button.dataset.focusKey;
      this.infoDialog.querySelector("#info-title").textContent = title;
      const body = this.infoDialog.querySelector("#info-text");
      if (typeof details === "function") body.replaceChildren(details());
      else body.replaceChildren(...(Array.isArray(details)
        ? details.flatMap(([heading, text]) => [element("h3", heading), element("p", text)])
        : [element("p", details)]));
      this.infoClose.textContent = t.infoClose;
      this.infoDialog.showModal();
      body.scrollTop = 0;
    });
    return button;
  }

  withInfo(card, entry, key, title = this.strings[key], content) {
    const button = this.infoButton(title, content || this.strings.help[key] || this.strings.help.group);
    button.dataset.focusKey = JSON.stringify([entry, "info", key]);
    card.classList.add("with-info");
    card.append(button);
    return card;
  }

  metric(entry, key, value, detail, content) {
    const node = element("div", null, "metric");
    node.append(element("small", this.strings[key]), element("strong", value));
    if (detail) node.append(element("small", detail, "metric-detail"));
    return this.withInfo(node, entry, key, this.strings[key], content);
  }

  savingsMetric(entry, key, value, metric) {
    const card = this.metric(entry, key, value);
    const button = element("button", this.strings.monthlySavings + " ›", "open-savings");
    button.type = "button";
    button.dataset.focusKey = JSON.stringify([entry, "savings", key]);
    button.setAttribute("aria-haspopup", "dialog");
    button.setAttribute("aria-label", [this.strings.monthlySavings, this.strings[key], value].join(" · "));
    button.addEventListener("click", () => {
      const dialog = savingsDialog(this._hass, entry, this.language, metric, element);
      this.savings = dialog;
      dialog.addEventListener("close", () => {
        dialog.remove();
        this.savings = undefined;
        this.restoreFocus(button.dataset.focusKey);
      }, {once: true});
      this.shadowRoot.append(dialog);
      dialog.showModal();
    });
    card.append(button);
    return card;
  }

  restoreFocus(key) {
    if (!key) return;
    const target = [...this.content.querySelectorAll("[data-focus-key]")]
      .find(item => item.dataset.focusKey === key);
    target?.focus({preventScroll: true});
  }

  render() {
    const t = this.strings;
    for (const group of this.content.querySelectorAll("details[data-group-key]")) {
      const key = group.dataset.groupKey;
      const previous = this.groupChoices.get(key) ?? group.hasAttribute("data-issue");
      if (group.open !== previous) this.groupChoices.set(key, group.open);
    }
    this.toggleAttribute("island", !!this.entries?.some(e=>e.supply?.mode==="island"));
    this.navigation.textContent = this.settingsShown ? t.overview : t.settings;
    this.navigation.disabled = !this.entries?.length && !this.settingsShown;
    this.shadowRoot.querySelector("h1").textContent = this.settingsShown ? t.settings : t.overview;
    if (this.settingsShown) {
      if (this.settings && this.content.firstChild !== this.settings) this.content.replaceChildren(this.settings);
      else if (!this.settings) this.content.replaceChildren(element("p", t.loading));
      return;
    }
    const focusedKey = this.shadowRoot.activeElement?.dataset.focusKey;
    if (this.loadError) {
      const warning = element("p", t[this.loadError] + " " + t.retrying, "warning");
      warning.setAttribute("role", "alert");
      const retry = element("button", t.retry);
      retry.type = "button";
      retry.addEventListener("click", () => {
        if (this._hass) this.resume();
        else window.location.reload();
      });
      this.content.replaceChildren(warning, retry);
      return;
    }
    if (!this.entries?.length) {
      this.content.replaceChildren(element("p", this.entries ? t.empty : t.loading));
      return;
    }
    this.content.replaceChildren(...this.entries.map(entry => this.renderInstallation(entry)));
    this.restoreFocus(focusedKey);
  }

  section(title, ...content) {
    const section = element("section", null, "overview-section");
    section.append(element("h2", title), ...content);
    return section;
  }

  gridDirection(watts) {
    const t = this.strings;
    if (typeof watts !== "number") return null;
    return watts < 0 ? t.gridExport : watts > 0 ? t.gridImport : t.noGridFlow;
  }

  renderActiveRules(entry, rules) {
    const t = this.strings;
    const card = this.withInfo(element("section", null, "metric active-rules"), entry, "activeRules");
    card.append(element("h2", t.activeRules));
    if (!rules.length) {
      card.append(element("p", t.noActiveRules, "quiet"));
      return card;
    }
    const list = element("ul", null, "rule-list");
    for (const rule of rules) {
      const item = element("li");
      const heading = element("div");
      const status = element("div");
      heading.append(element("strong", rule.name || t.battery_auto_cycle));
      heading.append(element("small", [t[`rule_kind_${rule.kind}`], t[`battery_tariff_${rule.tariff_level}`], rule.target].filter(Boolean).join(" · ")));
      if (rule.morning) heading.append(element("small", morningSummary(rule.morning, t === de)));
      if (t[rule.status]) status.append(element("span", t[rule.status], errors.has(rule.status) ? "warning" : "quiet"));
      if (rule.reason && t[rule.reason]) {
        status.append(element("small", t[rule.reason], errors.has(rule.reason) ? "warning" : "quiet"));
      }
      if (t[rule.command_status]) {
        status.append(element("small", t[rule.command_status], errors.has(rule.command_status) ? "warning" : "quiet"));
      }
      item.append(heading, status);
      list.append(item);
    }
    card.append(list);
    return card;
  }

  renderPower(entry, summary, supply) {
    const t = this.strings;
    const {house_load, grid_power, battery_power, battery_soc} = summary;
    const batteryDetail = battery_power < 0 ? `${t.chargingWith} ${this.power(-battery_power)}`
      : battery_power > 0 ? `${t.dischargingWith} ${this.power(battery_power)}`
        : battery_power === 0 ? t.batteryIdle : null;
    const metrics = element("div", null, "metrics");
    metrics.append(
      this.metric(entry, "houseLoad", this.power(house_load), supply?.paused ? (house_load == null ? null : supply.estimated ? t.backup_ac : t.backup_reading) : (t["house_" + summary.house_method] ?? t.calculated)),
      this.metric(entry, "baseLoad", this.power(supply?.base_load), supply?.base_load == null ? t.unavailable : supply.provisional ? t.provisional : t.basePeriod),
      this.metric(entry, "battery", this.percent(battery_soc), batteryDetail),
      this.metric(entry, "grid", this.power(typeof grid_power === "number" ? Math.abs(grid_power) : null), this.gridDirection(grid_power)),
    );
    const section = this.section(t.livePower, metrics);
    if (supply?.profile) section.append(this.renderProfile(entry, supply.profile));
    if (supply?.runtime_reserve != null && ["disabled", "grid"].includes(supply.mode)) {
      section.append(runtimeCard(this, entry, supply, house_load));
    }
    return section;
  }

  renderProfile(entry, profile) {
    const t = (deText, enText) => this.strings === de ? deText : enText;
    const {blocks, current, status, exclusions} = profile;
    const hour = n => String(n * 2).padStart(2, "0");
    const period = n => hour(n) + "–" + hour(n + 1);
    const waiting = t("Lernt", "Learning");
    const currentValue = blocks[current].watts;
    const detail = status === "paused" ? t("Pausiert", "Paused")
      : period(current) + t(" Uhr · ", " h · ") + (currentValue == null ? waiting : this.power(currentValue));
    const card = this.groupDisclosure(JSON.stringify([entry, "profile"]),
      t("7-Tage-Verbrauchsprofil", "7-day consumption profile"), detail);
    const body = element("div", null, "load-profile");
    body.append(element("p", t("Heute und sechs Vortage im Netzbetrieb. Jeder Mittelwert erscheint ab fünf gemessenen Minuten. Diese Mittelwerte bestimmen die Restlaufzeit nach Profil.",
      "Today and the previous six days on grid. Each average appears after five measured minutes. These averages determine the profile runtime estimate.")));
    if (exclusions) body.append(element("p", t("Abgezogene Verbraucher", "Subtracted loads") + " · " + exclusions));
    const reason = {
      paused: t("Erfassung bis zum bestätigten Netzbetrieb pausiert.", "Recording paused until grid operation is confirmed."),
      missing: t("Hausleistung fehlt. Diese Zeit bleibt offen.", "Missing home power. This interval is skipped."),
      excluded_load_invalid: t("Abzug fehlt oder passt nicht zur Hausleistung. Diese Zeit bleibt offen.", "Missing or inconsistent load deduction. This interval is skipped."),
    }[status];
    if (reason) body.append(element("p", reason, "warning"));
    const table = element("table");
    const head = table.createTHead().insertRow();
    head.append(element("th", t("Uhr", "Hours")), element("th", "", "bar"),
      element("th", t("Mittel", "Mean")), element("th", t("Tage", "Days")), element("th", t("Erfasst", "Recorded")));
    const rows = table.createTBody();
    const peak = Math.max(1, ...blocks.map(item => item.watts ?? 0));
    blocks.forEach(({watts, days, minutes}, i) => {
      const row = rows.insertRow();
      if (i === current) row.setAttribute("aria-current", "time");
      const bar = element("td", null, "bar");
      const fill = element("span");
      fill.style.width = (watts ?? 0) / peak * 100 + "%";
      bar.append(fill);
      const time = Math.floor(minutes / 60) + ":" + String(minutes % 60).padStart(2, "0") + " h";
      row.append(element("th", period(i)), bar, element("td", watts == null ? "–" : this.power(watts)),
        element("td", days + "/7"), element("td", time));
    });
    const info = this.infoButton(t("Verbrauchsprofil", "Consumption profile"), () => charts.profileChart(this, t, profile));
    info.dataset.focusKey = JSON.stringify([entry, "info", "profileChart"]);
    body.prepend(info);
    body.append(table);
    card.append(body);
    return card;
  }

  renderPv(entry, power, todayYield, forecast) {
    const t = this.strings;
    const formatter = new Intl.NumberFormat(this.language, {maximumFractionDigits: 2});
    const energy = value => typeof value === "number"
      ? this.value(formatter.format(value), "kWh")
      : t.unavailable;
    const daily = (day, key) => {
      const card = this.metric(entry, key, energy(forecast?.[day]));
      const warning = forecast?.[day + "_warning"];
      if (warning) {
        const minutes = Math.floor(warning.age_seconds / 60);
        const age = Math.floor(minutes / 60) + " h " + (minutes % 60) + " min " + t.forecastAge;
        const note = element("small", null, "forecast-age");
        const icon = element("span", "⚠︎");
        icon.setAttribute("aria-hidden", "true");
        note.append(icon, " " + age, element("br"), warning.excluded ? t.forecastExcluded : t.forecastAllowed);
        card.append(note);
      }
      return card;
    };
    const metrics = element("div", null, "metrics pv-metrics");
    metrics.append(
      this.metric(entry, "pvGeneration", power == null ? t.unavailable : this.power(power)),
      this.metric(entry, "pvYieldToday", energy(todayYield)),
      daily("today", "forecastToday"),
      daily("tomorrow", "forecastTomorrow"),
    );
    const key = JSON.stringify([entry, "pvSystem"]);
    const group = this.groupDisclosure(key, t.pvSystem, this.power(power));
    group.append(metrics);
    const card = element("div", null, "group-card");
    card.append(group);
    return this.withInfo(card, entry, "pvSystem");
  }

  renderReserve(entry, summary) {
    const t = this.strings;
    const card = element("div", null, "metric");
    const label = element("div", null, "reserve-label");
    label.append(element("strong", t.phaseReserve), element("small", `${t.fuse} · ${this.value(summary.fuse, "A")}`));
    const phases = element("div", null, "phase-reserves");
    const amps = new Intl.NumberFormat(this.language, {maximumFractionDigits: 2});
    for (const phase of ["l1", "l2", "l3"]) {
      const value = summary.phase_reserve_percent?.[phase];
      const current = summary.phase_current_a?.[phase];
      const node = element("div");
      const caption = element("div", null, "phase-label");
      caption.append(element("span", phase.toUpperCase()), element("strong", this.percent(value), value < 0 ? "warning" : null));
      const track = element("span", null, "phase-track");
      track.setAttribute("aria-hidden", "true");
      if (typeof value === "number") {
        const bar = element("span");
        bar.style.width = `${Math.max(0, Math.min(value, 100))}%`;
        track.append(bar);
      }
      const measurement = typeof current === "number"
        ? this.value(amps.format(Math.abs(current)), "A")
        : t.currentMissing;
      node.append(caption, track, element("small", measurement, "metric-detail"));
      phases.append(node);
    }
    card.append(label, phases);
    return this.withInfo(card, entry, "phaseReserve");
  }

  formulaResult(row) {
    if (row.soc_progress) {
      const {charge, discharge, target} = row.soc_progress;
      const fmt = new Intl.NumberFormat(this.language, {maximumFractionDigits:3});
      const distance = v => fmt.format(v) + "/" + fmt.format(target);
      return this.strings.socUp + " " + distance(charge) + "\n" + this.strings.socDown + " " + distance(discharge);
    }
    if (row.status === "awaiting_calculation") return this.strings.awaiting_calculation;
    if (typeof row.value !== "number") return faultReason(row) ? this.strings.unavailable : "–";
    const places = row.decimals ?? 2;
    const formatted = new Intl.NumberFormat(this.language, {
      minimumFractionDigits: places, maximumFractionDigits: places,
    }).format(row.value);
    return this.value(formatted, row.unit);
  }

  categoryStatus(id, rows, summary) {
    const t = this.strings;
    switch (id) {
      case "battery_cycle": {
        const cycle = rows.find(row => row.role === "battery_cycle");
        const profile = rows.find(row => row.role === "battery_discharge_profile");
        const mode = t[cycle?.value] || t[cycle?.status];
        const limit = typeof profile?.value === "number" ? `${t.battery_profile_max} ${this.power(profile.value)}` : null;
        return [mode, limit].filter(Boolean).join(" · ") || this.percent(summary.battery_soc);
      }
      case "mains": return this.percent(summary.reserve_percent);
      case "energy": return typeof summary.grid_power === "number"
        ? `${this.power(Math.abs(summary.grid_power))} · ${this.gridDirection(summary.grid_power)}` : "–";
      case "wallbox": return this.value(summary.charge_limit, "A");
      case "tariff": return this.value(summary.price, "CHF/kWh");
      case "efficiency": return rows.length === 1 ? this.formulaResult(rows[0]) : `${rows.length} ${t.formulaResults}`;
      default: return `${rows.length} ${t.pointCount}`;
    }
  }

  renderEnergyCosts(entry, data) {
    const t = this.strings;
    const selected = this.costPeriods.get(entry) || "today";
    const period = data.periods[selected];
    const heading = element("div", null, "cost-heading");
    const card = element("section", null, "overview-section metric");
    const selector = element("div", null, "cost-periods");
    for (const [key, name] of [["today", t.costToday], ["month", t.costMonth], ["year", t.costYear]]) {
      const button = element("button", name);
      button.type = "button";
      button.setAttribute("aria-pressed", String(selected === key));
      button.dataset.focusKey = JSON.stringify([entry, "cost-period", key]);
      button.addEventListener("click", () => {
        this.costPeriods.set(entry, key);
        this.render();
      });
      selector.append(button);
    }
    heading.append(element("h2", t.energyCosts), selector);
    card.append(heading, savingsPeriod(period.starts, this.language, element, data.starts));
    const chf = new Intl.NumberFormat(this.language, {style:"currency", currency:"CHF"});
    const money = value => typeof value === "number" ? chf.format(value) : "–";
    const kwh = new Intl.NumberFormat(this.language, {maximumFractionDigits:2});
    const energy = value => typeof value === "number" ? kwh.format(value) + " kWh" : "–";
    const metrics = element("div", null, "metrics");
    metrics.append(
      this.metric(entry, "costNet", money(period.cost)),
      this.savingsMetric(entry, "costPv", money(period.pv_saving), "pv_saving"),
      this.savingsMetric(entry, "costShift", money(period.shift_saving), "shift_saving"),
      this.savingsMetric(entry, "costTotal", money(period.total_saving), "total_saving"),
    );
    card.append(metrics);
    if (period.imported != null) {
      card.append(element("small", [
        t.costImport + " " + energy(period.imported) + " · " + money(period.import_cost),
        t.costExport + " " + energy(period.exported) + " · " + t.costFeed + " " + money(period.feed_credit),
      ].join("  |  "), "cost-metadata"));
    }
    const notes = [];
    if (period.missing_buy) notes.push(t.costNoBuy);
    if (period.missing_sell) notes.push(t.costNoSell);
    if (notes.length && period.cost != null) notes.unshift(t.costPartial);
    if (period.imported == null) notes.push(t.costWaiting);
    else notes.push(t.costCoverage + " " + this.percent(period.coverage));
    if (period.price_coverage != null && period.price_coverage < 100) {
      notes.push(t.costValued + " " + this.percent(period.price_coverage));
    }
    if (period.cost != null && period.reference_coverage < 99.99) {
      notes.push(t.costReferenceCoverage + " " + this.percent(period.reference_coverage));
    }
    if (period.estimated_grid) notes.push(t.costEstimatedGrid);
    if (period.estimated_house) notes.push(t.costEstimatedHouse);
    if (period.estimated_tariff) notes.push(t.costEstimatedTariff);
    card.append(element("small", notes.join(" · "), "cost-metadata"));
    const events = element("details", null, "cost-events");
    events.dataset.groupKey = JSON.stringify([entry, "cost-events"]);
    events.open = this.groupChoices.get(events.dataset.groupKey) ?? false;
    const eventsHeading = element("summary", t.costComparisons);
    eventsHeading.dataset.focusKey = events.dataset.groupKey;
    events.append(eventsHeading);
    if (period.missing_comparisons) events.append(element("small", t.costMissing + " · " + period.missing_comparisons));
    if (!period.events.length) events.append(element("p", t.costNoComparisons));
    else {
      const list = element("ul");
      for (const event of period.events) {
        const item = element("li");
        const description = element("div");
        description.append(element("strong", event.name), element("small", [
          t.costActualStart + " " + this.time(new Date(event.actual * 1000), true),
          t.costUsualStart + " " + this.time(new Date(event.reference * 1000), true),
          energy(event.energy),
        ].join(" · ")));
        item.append(description, element("strong", money(event.saved)));
        list.append(item);
      }
      events.append(list);
    }
    card.append(events);
    return this.withInfo(card, entry, "energyCosts");
  }

  renderInstallation({ entry, title, groups, group_names = {}, notices, active_rules, energy_costs, pv_forecast, summary, supply, notifications }) {
    const t = this.strings;
    const installation = element("article", null, "installation");
    if (this.entries.length > 1) installation.append(element("h2", title));
    if (supply && supply.mode!=="disabled") installation.append(supplyCard(this,entry,supply,notifications,summary.house_load));
    const virtual = (role, value, unit, status) => ({role, value, unit, virtual: true, status: status ?? "calculated"});
    const rowsByGroup = {...groups};
    if (summary.wallbox) {
      rowsByGroup.wallbox = [...(groups.wallbox || []), virtual("chargeLimit", summary.charge_limit, "A")];
    }
    if (summary.tariff) {
      const window = summary.window_start && summary.window_end
        ? `${this.time(summary.window_start)} – ${this.time(summary.window_end)}` : null;
      rowsByGroup.tariff = [...(groups.tariff || []),
        virtual("price", summary.price, "CHF/kWh", summary.price == null ? "no_current_price" : null),
        virtual("window", window, null, window === null ? "no_tariff_window" : null)];
    }
    const titles = {...t, battery_cycle: t.battery, energy: t.grid, tariff: t.tariffTitle, ...group_names};
    const order = new Set(["mains", "pv", "battery_cycle", "wallbox", "tariff", ...Object.keys(group_names), ...Object.keys(rowsByGroup)]);
    const categories = [];
    const consumers = [];
    const issues = [];
    for (const id of order) {
      const rows = rowsByGroup[id]?.filter(row =>
        row.role !== "pv_power_total" && (row.role !== "pv_power" || faultReason(row)));
      if (!rows?.length) continue;
      const key = JSON.stringify([entry, id]);
      const groupTitle = titles[id] || id;
      const category = this.renderGroup(key, groupTitle, rows, this.categoryStatus(id, rows, summary));
      const card = element("div", null, "group-card");
      card.toggleAttribute("data-issue", category.hasAttribute("data-issue"));
      card.append(category);
      this.withInfo(card, entry, id, groupTitle);
      if (id === "wallbox" || id === "loads") consumers.push(card);
      else categories.push(card);
      rows.forEach((row, index) => {
        const reason = faultReason(row);
        if (!reason) return;
        const name = row.name || t[row.role] || row.role;
        issues.push({reason, name, groupTitle, category, index});
      });
    }
    installation.append(this.renderHealth(entry, issues, notices));
    if (summary.mains) installation.append(this.section(t.serviceEntrance, this.renderReserve(entry, summary)));
    installation.append(this.renderPower(entry, summary, supply));
    if (active_rules) installation.append(this.renderActiveRules(entry, active_rules));
    if (energy_costs) installation.append(this.renderEnergyCosts(entry, energy_costs));
    if (consumers.length) installation.append(this.section(t.consumers, ...consumers));
    const list = element("div");
    list.append(this.renderPv(entry, summary.pv_power, summary.pv_yield_today, pv_forecast),
      ...categories.filter(category => category.hasAttribute("data-issue")),
      ...categories.filter(category => !category.hasAttribute("data-issue")));
    installation.append(this.section(t.categories, list));
    return installation;
  }

  renderHealth(entry, issues, notices) {
    const t = this.strings;
    const shownNotices = notices.filter(notice => !issues.some(issue =>
      issue.reason === notice || (notice === "overload" && issue.reason === "phase_overload")));
    const faults = issues.length + shownNotices.length;
    const health = this.withInfo(element("div", null, faults ? "health alert" : "health"), entry, "health");
    const label = faults === 0 ? t.allOK : faults === 1 ? t.oneIssue : `${faults} ${t.issues}`;
    const count = element("strong", label, faults ? "warning" : "positive");
    count.setAttribute("role", "status");
    health.append(count);
    if (faults === 0) return health;
    const list = element("ul", null, "issues-list");
    for (const {name, groupTitle, reason, category, index} of issues) {
      const issue = element("li");
      const button = element("button", null, "issue-link");
      const row = category.querySelector("tbody").rows[index];
      button.type = "button";
      button.dataset.focusKey = `${row.dataset.focusKey}:issue`;
      button.append(element("span", `${name === groupTitle ? name : `${groupTitle} · ${name}`} · ${t[reason] || reason}`),
        element("span", t.showDetails));
      button.addEventListener("click", () => {
        category.open = true;
        this.groupChoices.set(category.dataset.groupKey, true);
        row.focus({preventScroll: true});
        row.scrollIntoView({block: "nearest"});
      });
      issue.append(button);
      list.append(issue);
    }
    for (const notice of shownNotices) list.append(element("li", t[notice] || notice, "warning"));
    health.append(list);
    return health;
  }

  groupDisclosure(key, title, detail, faults = 0) {
    const t = this.strings;
    const group = element("details", null, "group");
    group.dataset.groupKey = key;
    group.toggleAttribute("data-issue", faults > 0);
    group.open = this.groupChoices.get(key) ?? (faults > 0);
    const summary = element("summary");
    summary.dataset.focusKey = key;
    summary.append(element("span", title, "group-title"));
    if (faults) {
      summary.append(element("span", faults === 1 ? t.oneIssue : `${faults} ${t.issues}`, "group-detail warning"));
    } else if (detail) {
      summary.append(element("span", detail, "group-detail quiet"));
    }
    group.append(summary);
    return group;
  }

  renderGroup(key, title, rows, detail) {
    const t = this.strings;
    const group = this.groupDisclosure(key, title, detail, rows.filter(faultReason).length);
    const table = element("table");
    table.setAttribute("aria-label", title);
    const head = element("thead");
    const headings = element("tr");
    for (const label of [t.point, t.feedback, t.lastCommand, t.status]) {
      const cell = element("th", label);
      cell.scope = "col";
      headings.append(cell);
    }
    head.append(headings);
    const body = element("tbody");
    for (const [index, row] of rows.entries()) {
      const problem = faultReason(row);
      const tr = element("tr", null, problem ? "problem" : null);
      if (problem) {
        tr.tabIndex = -1;
        tr.dataset.focusKey = JSON.stringify([key, row.role, row.entity, row.name, index]);
      }
      if (row.role === "formula") {
        tr.classList.add("formula-row");
        const name = element("td");
        name.append(element("strong", row.name));
        const result = element("td", this.formulaResult(row), problem ? "warning" : null);
        result.colSpan = 3;
        tr.append(name, result);
        body.append(tr);
        continue;
      }
      const point = element("td");
      const role = t[row.role] || row.role.toUpperCase();
      point.append(element("strong", row.name || role));
      if (row.name && row.name !== role) point.append(element("small", role));
      if (typeof row.requested_watts === "number") {
        point.append(element("small", `${t.battery_profile_requested} · ${this.power(row.requested_watts)}`));
      }
      if (row.entity && row.entity !== row.name) point.title = row.entity;
      const reading = element("td");
      if (row.entity || row.reported_at || row.virtual) {
        reading.append(element("small", t.feedback, "mobile-label"));
        if (row.entity || row.virtual) {
          const value = row.role === "battery_cycle" && row.value ? t[row.value] : row.value;
          reading.append(element("span", this.value(value, row.unit)));
        }
        if (row.reported_at) {
          reading.append(element("small", `${t.reported} ${this.time(row.reported_at, true)}`));
        }
      }
      const lastCommand = element("td");
      if (row.actuator) {
        lastCommand.append(element("small", t.lastCommand, "mobile-label"));
        lastCommand.append(element("span", row.command
          ? row.command.target === "press"
            ? t.press
            : this.value(row.command.target, typeof row.command.target === "number" ? row.unit : null)
          : t.noCommand));
        if (row.command) lastCommand.append(element("small", `${t.sent} ${this.time(row.command.sent_at, true)}`));
      }
      const status = element("td");
      status.append(element("span", t[row.status], errors.has(row.status) ? "warning" : "quiet"));
      if (row.dispatch) status.append(element("small", pvSummary(row.dispatch, this.language, t)));
      if (row.detail) status.append(element("small", row.detail));
      if (row.command_status) {
        status.append(element("span", t[row.command_status], errors.has(row.command_status) ? "warning" : "quiet"));
      }
      if (row.command) {
        const commandStatus = row.command.status;
        status.append(element("span", t[commandStatus], errors.has(commandStatus) ? "warning" : "quiet"));
      }
      if (row.load_status) {
        const reason = row.load_status.reason;
        status.append(element("span", t[reason] || reason, errors.has(reason) ? "warning" : "quiet"));
        const targets = Object.entries(row.load_status.targets || {});
        if (targets.length) status.append(element("small", targets.map(([p, amps]) => p.toUpperCase() + " " + amps + " A").join(" · ")));
        const limited = Object.entries(row.load_status.limited || {});
        if (limited.length) status.append(element("small", t.limited + " · " + limited.map(([p, max]) => p.toUpperCase() + " " + max + " → " + row.load_status.targets[p] + " A").join(" · ")));
      }
      if (row.history?.length) {
        const details = element("details");
        details.append(element("summary", t.history));
        for (const decision of row.history) {
          details.append(element("small", this.time(decision.at, true) + " · " + t[decision.action] + " · " + (t[decision.reason] || decision.reason)));
        }
        status.append(details);
      }
      tr.append(point, reading, lastCommand, status);
      body.append(tr);
    }
    if (rows.some(row => row.role !== "formula")) table.append(head);
    table.append(body);
    group.append(table);
    return group;
  }
}

if (!customElements.get("open-hems-overview")) {
  customElements.define("open-hems-overview", OpenHemsOverview);
}
