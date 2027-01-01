const moduleUrl = new URL(import.meta.url);
const pvUrl = new URL("pv-dispatch.js", moduleUrl);
pvUrl.search = moduleUrl.search;
const {pvButton, pvLoadCard, pvRule, pvSummary, morningSummary} = await import(pvUrl.href);
const islandUrl = new URL("island.js",moduleUrl);
islandUrl.search=moduleUrl.search;
const {autonomySettings,islandSettings,notificationSettings}=await import(islandUrl.href);
const pickerUrl = new URL("entity-search.js", moduleUrl);
pickerUrl.search = moduleUrl.search;
const {entityField, loadEntityPicker} = await import(pickerUrl.href);

const formulaUrl = new URL("formula-windows.js", moduleUrl);
formulaUrl.search = moduleUrl.search;
const {batteryFormula, defaultMethod, measuredName, measurementResult, methodOptions, windowFields} = await import(formulaUrl.href);

const vseViewUrl = new URL("vse-view.js", moduleUrl);
vseViewUrl.search = moduleUrl.search;
const {displayVseStatus} = await import(vseViewUrl.href);

const vseComponents = {
  electricity: "Energielieferung",
  grid: "Netznutzung",
  metering: "Messung",
  regional_fees: "Abgaben und Zuschläge",
};

const formulaSigns = {"+":"+", "-":"−", "*":"×", "/":"÷", "(":"(", ")":")"};
const formatMeasuredNumber = new Intl.NumberFormat("de-CH", {maximumSignificantDigits:6});
const formatFormulaNumber = new Intl.NumberFormat("de-CH", {maximumSignificantDigits:12});

function formulaTokenName(token, hass) {
  if (token.kind === "operator") return formulaSigns[token.value];
  if (token.kind === "number") return String(token.value ?? "Zahl");
  return hass?.states?.[token.entity]?.attributes?.friendly_name || token.entity || "Entität wählen";
}

const tabs = [
  ["start", "Start"], ["grid", "Zuleitung"], ["rules", "Regeln"],
  ["loads", "Lasten"], ["measurements", "Messungen"], ["forecasts", "PV-Prognosen"],
  ["efficiency", "Wirkungsgrad"],
  ["battery", "Batterie"], ["notifications", "Benachrichtigungen"],
  ["inputs", "Eingänge"], ["outputs", "Ausgänge"], ["tariffs", "Stromtarife"], ["costs", "Energiekosten"],
];
const englishTabNames = {
  start: "Start", grid: "Service entrance", rules: "Rules", loads: "Loads",
  measurements: "Measurements", forecasts: "PV forecasts", efficiency: "Efficiency",
  battery: "Battery", notifications: "Notifications", inputs: "Inputs", outputs: "Outputs",
  tariffs: "Electricity tariffs", costs: "Energy costs",
};
const backupMessages = {
  de: {
    title: "Sichern und wiederherstellen",
    full: "Vollständige Sicherung erstellen",
    analysis: "Vollständige Analyse- und Simulationsdaten mitsichern",
    log: "Betriebsprotokoll mitsichern",
    restoreAnalysis: "Analyse- und Simulationsdaten samt Kostenhistorie ersetzen",
    restoreLog: "Bisheriges Betriebsprotokoll ersetzen",
    archiveHint: "Analyse und Protokoll erzeugen eine ZIP-Datei. Die Analyse enthält immer die zugehörige Kostenhistorie. Die vollständige Sicherung enthält alle Bereiche mit Entitätszuordnungen.",
    analysisStaged: "Viertelstunden, Regelversionen, Simulation, Minutenpuffer und offene Lastvergleiche werden ersetzt.",
    resetDetails: "Die bisherigen Analysedaten, Minutenpuffer und offenen Lastvergleiche werden dabei gelöscht.",
    logStaged: "Das Betriebsprotokoll wird durch die noch gültigen Einträge der Sicherung ersetzt.",
    archiveError: "ZIP nicht verfügbar. Prüfe Datei, gewählte Bereiche, Speicherplatz und Tarif-URLs ohne Zugangsdaten oder Abfrageparameter.",
    unchanged: "Nicht ausgewählte Historien bleiben erhalten, soweit die neue Konfiguration dazu passt.",
    zipReview: "ZIP-Entwurf innerhalb von 30 Minuten speichern. Nur für dieselbe Anlage verwenden.",
    export: "Einstellungen exportieren",
    import: "Einstellungen importieren",
    help: "Der Export enthält die gespeicherten Einstellungen. Ein Import ersetzt sie erst beim Speichern.",
    exportFailed: "Export fehlgeschlagen.",
    importFailed: "Import fehlgeschlagen.",
    invalidFile: "Wähle eine unterstützte Open-HEMS-Sicherungsdatei.",
    invalidJson: "Die Datei enthält kein gültiges JSON.",
    replaceDraft: "Ungespeicherte Änderungen durch die importierten Einstellungen ersetzen?",
    draftReady: "Import als Entwurf geladen. Prüfe die Einstellungen und speichere danach.",
    checkPhases: "Prüfe und bestätige unter Lasten die Zuordnung der Aussenleiter.",
    saveImport: "Import speichern",
    importScope: "Dieser Import ersetzt die Einstellungen aller Reiter.",
    withEntities: "Mit Entitätszuordnungen",
    withoutEntities: "Ohne Entitätszuordnungen",
    exportCosts: "Kostenhistorie mitsichern",
    exportLearning: "Lerndaten mitsichern",
    restoreLearning: "Bisherige Lerndaten durch die Sicherung ersetzen",
    learningStaged: "Beim Speichern werden Verbrauchsprofil, Wechselrichterkurve und Kapazitätsverläufe ersetzt. Prüfe, ob die Messpunkte zur selben Anlage gehören.",
    learningHint: "Lerndaten enthalten Verbrauchswerte und Zeitangaben, auch in Vorlagen. Übernimm sie nur für dieselbe Anlage.",
    restoreCosts: "Bisherige Kostenhistorie durch die Sicherung ersetzen",
    costsStaged: "Beim Speichern ersetzt die Sicherung auch die bisherige Kostenhistorie.",
    remap: "Vorhandene Entitätszuordnungen beim Import ersetzen",
    map: "Entitäten zuordnen",
    next: "Weiter",
    back: "Zurück",
    discard: "Einstellung verwerfen",
    discarded: "Verworfen oder deaktiviert",
    discardedSetting: "Zum Verwerfen markiert",
    cancel: "Import abbrechen",
    review: "Entwurf prüfen",
    reviewHelp: "Prüfe die Zuordnungen. Du kannst zurückgehen und sie korrigieren.",
    forecastEntry: "PV-Prognose auswählen",
    scope: {
      pv_power_entity:"PV-Leistung", grid_power_entity:"Netzleistung", battery_power_entity:"Batterieleistung",
      battery_soc_entity:"Ladezustand", forecast_power_entity:"PV-Prognoseleistung", forecast_remaining_entity:"PV-Restertrag",
      grid_limits:"Zuleitung", wallbox:"Ladestation", price_source:"Tarifsensor", voltage:"Netzspannungen",
      battery_efficiency_mode:"Batteriewirkungsgrad", inverter_efficiency_mode:"Wechselrichterwirkungsgrad",
      profile_exclusions:"Vom Verbrauchsprofil abziehen",
      energy_flow:"Energiefluss", inverter_ac:"AC-Leistung des Wechselrichters", inverter_dc:"DC-Gesamtleistung des Wechselrichters",
      available_power:"Verfügbare Leistung", island:"Inselbetrieb", notifications:"Benachrichtigungen", recipients:"Empfänger", contact:"Stellungssignal", house_power:"Hausleistung",
      frequency:"Netzfrequenz", battery_cycle:"Batteriesteuerung", energy_costs:"Energiekosten",
      forecasts:"PV-Prognose", points:"Entität", loads:"Last", permissions:"Eingangsfreigabe",
      rules:"Regel", device_rules:"Geräteablauf", battery_rules:"Batterieregel", formulas:"Formel",
    },
    roles: {
      entity:"Entität", entry:"Prognoseeintrag", power:"PV-Prognoseleistung", today:"Gesamtertrag heute",
      remaining:"Restertrag heute", tomorrow:"Gesamtertrag morgen", l1:"L1", l2:"L2", l3:"L3",
      ev_l1:"Ladestrom L1", ev_l2:"Ladestrom L2", ev_l3:"Ladestrom L3", current:"Verbraucherstrom", output:"Strom-Sollwert",
      switch:"Freigabeschalter", enable_switch:"Ladefreigabe", shed_switches:"Lastabwurf",
      request:"Anforderung", common_output:"Gemeinsamer Strom-Sollwert", current_number:"Ladestrom-Sollwert",
      cost_energy:"Energiezähler", import_energy:"Bezugszähler", export_energy:"Einspeisezähler", house_energy:"Hausverbrauchszähler",
      mode_entity:"Betriebsart", grid_charge_switch:"Netzladefreigabe",
    },
  },
  en: {
    title: "Back up and restore",
    full: "Create full backup",
    analysis: "Include complete analysis and simulation data",
    log: "Include operating log",
    restoreAnalysis: "Replace analysis and simulation data including cost history",
    restoreLog: "Replace existing operating log",
    archiveHint: "Analysis and log exports use ZIP. Analysis always includes its cost history. A full backup includes every section and entity assignments.",
    analysisStaged: "Quarter hours, historical rules, simulation, minute buffers and pending load comparisons will be replaced.",
    resetDetails: "Existing analysis data, minute buffers and pending load comparisons will be deleted.",
    logStaged: "The operating log will be replaced with entries still within retention.",
    archiveError: "ZIP unavailable. Check the file, selected sections, free space and tariff URLs without credentials or query parameters.",
    unchanged: "Unselected histories are kept where compatible with the new settings.",
    zipReview: "Save this ZIP draft within 30 minutes. Only restore to the same installation.",
    export: "Export settings",
    import: "Import settings",
    help: "The export contains the saved settings. An import replaces them when you save.",
    exportFailed: "Export failed.",
    importFailed: "Import failed.",
    invalidFile: "Choose a supported Open HEMS backup file.",
    invalidJson: "The file does not contain valid JSON.",
    replaceDraft: "Replace unsaved changes with the imported settings?",
    draftReady: "Backup loaded as a draft. Review the settings and then save.",
    checkPhases: "Check and confirm the phase assignments under Loads.",
    saveImport: "Save import",
    importScope: "This import replaces the settings on all tabs.",
    withEntities: "With entity assignments",
    withoutEntities: "Without entity assignments",
    exportCosts: "Include cost history",
    restoreCosts: "Replace the existing cost history with the backup",
    exportLearning: "Include learning data",
    restoreLearning: "Replace existing learning data with the backup",
    learningStaged: "Saving replaces the load profile, inverter curve and capacity histories. Check that the meters belong to the same installation.",
    learningHint: "Learning data contains consumption values and timestamps, including in templates. Restore it only for the same installation.",
    costsStaged: "Saving also replaces the existing cost history with the backup.",
    remap: "Replace existing entity assignments during import",
    map: "Assign entities",
    next: "Next",
    back: "Back",
    discard: "Discard setting",
    discarded: "Discarded or disabled",
    discardedSetting: "Marked for discard",
    cancel: "Cancel import",
    review: "Review draft",
    reviewHelp: "Review the assignments. You can go back to change them.",
    forecastEntry: "Select a PV forecast",
    scope: {
      pv_power_entity:"PV power", grid_power_entity:"Grid power", battery_power_entity:"Battery power",
      battery_soc_entity:"State of charge", forecast_power_entity:"Forecast PV power", forecast_remaining_entity:"Remaining PV forecast",
      grid_limits:"Service entrance", wallbox:"EV charger", price_source:"Tariff sensor", voltage:"Grid voltages",
      battery_efficiency_mode:"Battery efficiency", inverter_efficiency_mode:"Inverter efficiency",
      profile_exclusions:"Subtract from consumption profile",
      energy_flow:"Energy flow", inverter_ac:"Inverter AC power", inverter_dc:"Total inverter DC power",
      available_power:"Available power", island:"Island operation", notifications:"Notifications", recipients:"Recipients", contact:"Position", house_power:"House power",
      frequency:"Grid frequency", battery_cycle:"Battery control", energy_costs:"Energy costs",
      forecasts:"PV forecast", points:"Entity", loads:"Load", permissions:"Input permission",
      rules:"Rule", device_rules:"Device sequence", battery_rules:"Battery rule", formulas:"Formula",
    },
    roles: {
      entity:"Entity", entry:"Forecast entry", power:"Forecast PV power", today:"Total production today",
      remaining:"Remaining production today", tomorrow:"Total production tomorrow", l1:"L1", l2:"L2", l3:"L3",
      ev_l1:"Charging current L1", ev_l2:"Charging current L2", ev_l3:"Charging current L3", current:"Load current", output:"Current setpoint",
      switch:"Enable switch", enable_switch:"Charge enable", shed_switches:"Load shedding",
      request:"Request", common_output:"Shared current setpoint", current_number:"Charging current setpoint",
      cost_energy:"Energy meter", import_energy:"Import meter", export_energy:"Export meter", house_energy:"House consumption meter",
      mode_entity:"Operating mode", grid_charge_switch:"Grid charging permission",
    },
  },
};
const phases = ["l1", "l2", "l3"];
const binaryDomains = ["binary_sensor", "input_boolean", "switch"];
const contactTypes = [["true", "Schliesser (aktiv bei Ein)"], ["false", "Öffner (aktiv bei Aus)"]];
const deviceActions = {
  turn_on: ["switch", "Schalter einschalten"],
  turn_off: ["switch", "Schalter ausschalten"],
  set_value: ["number", "Zahlenwert setzen"],
  select_option: ["select", "Auswahl setzen"],
  press: ["button", "Taste auslösen"],
};
const batteryModes = [["automatic", "Automatik"], ["hold", "Halten"], ["charge_only", "Nur Laden"], ["discharge_only", "Nur Entladen"]];
const batteryModesEn = [["automatic", "Automatic"], ["hold", "Hold"], ["charge_only", "Charge only"], ["discharge_only", "Discharge only"]];
const batteryRulesUnavailable = "Der laufende Open-HEMS-Stand unterstützt Batterieregeln hier noch nicht. Aktualisiere Open HEMS und starte Home Assistant vollständig neu.";
const days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
const ruleTypes = german => [
  ["rules", "Last schalten"], ["device_rules", "Geräteablauf"],
  ["battery_mode", german ? "Batterie-Betriebsart" : "Battery mode"],
  ["battery_charge_limit", german ? "Batterie-Ladegrenze" : "Battery charge target"],
  ["battery_reserve", german ? "Batterie-Entladegrenze" : "Battery discharge floor"],
  ["battery_release", german ? "PV-Ladefreigabe" : "Solar charging permission"],
  ["battery_charge_power", german ? "Batterie-Ladeleistung" : "Battery charge power"],
  ["battery_discharge_power", german ? "Batterie-Entladeleistung" : "Battery discharge power"],
  ["battery_profile", german ? "Batterie-Entladeprofil" : "Battery discharge profile"],
  ["battery_pv_priority", german ? "PV-Ladepriorität" : "Solar charging priority"],
  ["battery_dispatch", german ? "PV-Überschussverteilung" : "Solar surplus allocation"],
  ["permissions", "Eingangsfreigabe"], ["fronius", "Fronius-Ladevorlage"],
];
const conditionLogic = [
  ["all", "AND (UND) · Alle treffen zu"], ["any", "OR (ODER) · Mindestens eine trifft zu"],
  ["nand", "NAND · Mindestens eine trifft nicht zu"], ["nor", "NOR · Keine trifft zu"],
  ["xor", "XOR · Ungerade Anzahl trifft zu"], ["xnor", "XNOR (XAND) · Gerade Anzahl trifft zu"],
  ["one", "Genau eine trifft zu"],
];
const comparisons = [
  ["eq", "Gleich (=)"], ["ne", "Ungleich (≠)"], ["lt", "Kleiner (<)"],
  ["le", "Kleiner oder gleich (≤)"], ["gt", "Grösser (>)"], ["ge", "Grösser oder gleich (≥)"],
];
const conditionSources = [
  ["supply", "Versorgungsart"],
  ["entity", "Entität"], ["calculation", "Mehrere Entitäten berechnen"],
  ["price", "Aktueller Strompreis"], ["tariff_level", "Tarifstufe"], ["window", "Tariffenster"], ["time", "Uhrzeit"],
  ["time_range", "Zeitfenster"], ["weekday", "Wochentage"],
];
const calculations = [
  ["sum", "Summe (+)"], ["difference", "Differenz (−)"], ["average", "Mittelwert"],
  ["min", "Kleinster Wert"], ["max", "Grösster Wert"], ["product", "Produkt (×)"], ["quotient", "Quotient (÷)"],
];
const rulePriorityLimit = 10000;
const ruleBuckets = ["permissions", "rules", "device_rules", "battery_rules"];

const fallbackWarning = "Die Aussenleiter von Netz-Messpunkten, Verbraucher-Messpunkten und Sollwerten müssen physisch übereinstimmen. L1 muss an allen Geräten derselbe Aussenleiter sein, ebenso L2 und L3.";
const labels = {
  grid_power_entity: "Netzleistung",
  battery_power_entity: "Batterieleistung", battery_soc_entity: "Batterie-Ladezustand",
  grid_positive_is_import: "Positive Netzleistung bedeutet Bezug",
  battery_positive_is_discharge: "Positive Batterieleistung bedeutet Entladen",
  export_limit_w: "Einspeiselimit (W)", washer_power_w: "Waschmaschine (W)",
  washer_min_window_min: "Waschmaschine – Überschussdauer (min)",
  notify_enabled: "Waschmaschinen-Hinweis aktivieren",
};
const energyKeys = ["grid_power_entity", "battery_power_entity", "battery_soc_entity"];
const controlReasons = {
  island_paused: "Automatische Steuerung pausiert · Versorgungsart prüfen",
  measurement_skew: "Netz- und Ladestrom liegen mehr als 5 Sekunden auseinander.",
  minimum_on: "Mindestlaufzeit", minimum_off: "Mindestpause",
  phase_limit: "Stromreserve je Aussenleiter reicht nicht", waiting_current: "Wartet auf neue Strommessung",
  waiting_setpoints: "Wartet auf bestätigte Sollwerte", unavailable_output: "Ausgang oder Sollwert fehlt",
  imbalance_or_voltage: "Schieflastgrenze oder Spannungsmessung prüfen", phase_confirmation: "Zuordnung der Aussenleiter bestätigen",
};
const controlReasonsEn = {
  battery_profile_idle: "Only applies in Discharge only",
  battery_missing_measurement: "Battery reading missing or stale",
  morning_no_forecast: "Target day forecast unavailable",
  morning_no_peak: "The tariff schedule has no confirmed start of peak hours",
  rule_tariff_level_unavailable: "No unambiguous peak or off-peak tariff",
  battery_grid_measurement_missing: "A phase reading is missing or stale",
  rule_inputs_invalid: "Condition unavailable", device_rule_matches: "Conditions met",
  device_rule_disabled: "Rule disabled", device_rule_no_match: "Conditions not met",
  device_rule_priority: "A higher rule takes precedence", battery_rule_outside_time: "Outside time range",
  battery_rule_outside_tariff: "Outside the selected tariff period",
  battery_limits_conflict: "The discharge floor must be below the charge target",
  battery_cycle_priority: "Battery rules reserve this output",
  island_paused: "Control paused until grid operation is confirmed",
  measurement_skew: "Grid and charging current readings are more than 5 seconds apart.",
  minimum_on: "Minimum run time", minimum_off: "Minimum off time", missing_request: "No load request",
  phase_limit: "Insufficient phase headroom", waiting_current: "Waiting for a fresh current measurement",
  waiting_setpoints: "Waiting for setpoint feedback", unavailable_output: "Output or setpoint unavailable",
  imbalance_or_voltage: "Check imbalance limit or voltage measurements", phase_confirmation: "Confirm phase mapping",
  input_permission: "Input permission missing", service_overload: "Main fuse rating exceeded",
  missing_measurement: "Measurement missing or stale", load_disabled: "Load control is disabled",
  no_rule: "No matching rule", override: "Temporary manual setting",
};
const reasonLabels = {
  ...controlReasons,
  load_disabled: "Laststeuerung deaktiviert", no_rule: "Keine aktive Regel trifft zu", override: "Vorübergehende Handvorgabe",
  missing_request: "Keine Ladeanforderung", input_permission: "Eingangsfreigabe fehlt",
  service_overload: "Hauptsicherung überschritten", missing_measurement: "Strommessung fehlt oder ist veraltet",
  device_rule_disabled: "Regel deaktiviert", device_rule_no_match: "Bedingungen nicht erfüllt",
  device_rule_priority: "Eine andere Regel hat Vorrang", device_rule_matches: "Bedingungen erfüllt",
  battery_cycle_priority: "Batterieregeln belegen diesen Ausgang",
  battery_profile_idle: "Wirkt nur bei «Nur Entladen»",
  battery_missing_measurement: "Batteriemesswert fehlt oder ist veraltet",
  morning_no_forecast: "Aktuelle PV-Prognose für den Zieltag fehlt",
  morning_no_peak: "Der nächste HT-Beginn ist im Tarifplan nicht durchgehend erfasst",
  battery_grid_measurement_missing: "Phasenstrom fehlt oder ist veraltet",
  battery_limits_conflict: "Die Entladegrenze muss unter der Ladegrenze liegen",
  battery_rule_outside_time: "Ausserhalb des eingestellten Zeitfensters",
  battery_rule_outside_tariff: "Ausserhalb der gewählten Tarifstufe",
  rule_inputs_invalid: "Bedingung konnte nicht ausgewertet werden",
  rule_input_stale: "Letzte Meldung ist älter als das erlaubte Meldealter",
  rule_input_unavailable: "Entität nicht verfügbar",
  rule_input_invalid: "Wert fehlt oder ist ungültig",
  rule_unit_mismatch: "Einheiten passen für die Berechnung nicht zusammen",
  rule_division_zero: "Division durch null",
  rule_price_unavailable: "Aktueller Strompreis fehlt",
  rule_tariff_level_unavailable: "Tarifstufe ist nicht eindeutig verfügbar",
};

function el(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function forecastOption(entry) {
  const provider = entry.domain === "swiss_solar_forecast" ? "Swiss Solar Forecast" : "Forecast.Solar";
  return [entry.id, entry.title === provider ? provider : `${provider} · ${entry.title}`];
}

function finiteNumber(value) {
  if (typeof value !== "number" && (typeof value !== "string" ||
      !/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?$/i.test(value.trim()))) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function priorityAfterMove(rows, to) {
  const priorities = rows.map(row => row.priority);
  const highest = row => rulePriorityLimit + (row.bucket === "battery_rules" ? 1 : 0);
  // A migrated cycle can sit between two adjacent whole-number priorities.
  // All other rows must still have integer priorities after a move.
  const ceiling = Math.min(highest(rows[to]), Math.ceil(priorities[to - 1] ?? Infinity) - 1);
  const floor = Math.floor(priorities[to + 1] ?? -rulePriorityLimit - 1) + 1;
  if (floor <= ceiling) {
    priorities[to] = Math.max(floor, Math.min(ceiling, priorities[to]));
    return priorities;
  }

  const above = priorities.slice();
  above[to] = floor;
  for (let i = to - 1; i >= 0 && above[i] <= above[i + 1]; i--) {
    above[i] = above[i + 1] + 1;
  }
  const below = priorities.slice();
  below[to] = ceiling;
  for (let i = to + 1; i < rows.length && below[i] >= below[i - 1]; i++) {
    below[i] = below[i - 1] - 1;
  }
  const change = values => values.reduce((total, value, i) => {
    if (i === to || value === priorities[i]) return total;
    const shiftsPermission = rows[i].bucket === "permissions" &&
      (value >= 0) !== (priorities[i] >= 0);
    return total + Math.abs(value - priorities[i]) + (shiftsPermission ? rulePriorityLimit : 0);
  }, 0);
  const valid = [above, below].filter(values =>
    values.every((value, index) => value <= highest(rows[index]) && value >= -rulePriorityLimit));
  return valid.sort((a, b) => change(a) - change(b))[0];
}

const style = `
  :host { display: block; }
  nav { position: relative; display: flex; flex-wrap: wrap; gap: 5px; padding-bottom: 10px; border-bottom: 1px solid var(--hems-line); }
  button, input, select { font: inherit; }
  button {
    cursor: pointer;
    background: var(--hems-surface);
    color: var(--hems-ink);
    border: 1px solid var(--hems-line);
    border-radius: var(--ha-border-radius-md, 8px);
    padding: 7px 11px;
    min-height: 36px;
    font-weight: var(--ha-font-weight-action, 500);
  }
  button:hover:not(:disabled) { border-color: var(--hems-focus); }
  button:focus-visible, input:focus-visible, select:focus-visible {
    outline: 2px solid var(--hems-focus);
    outline-offset: 2px;
  }
  button.primary, button[aria-current="page"] {
    background: var(--hems-primary);
    color: var(--hems-on-primary);
    border-color: transparent;
  }
  button:disabled { opacity: .65; cursor: default; }
  section { margin: 16px 0; }
  h2, h3, p { margin: 0 0 8px; }
  h2, h3, legend { font: var(--hems-heading-weight) var(--ha-font-size-l, 16px)/1.3 var(--hems-heading-font); }
  h2 { font-size: var(--ha-font-size-2xl, 24px); margin-top: 16px; }
  p, small { color: var(--hems-muted); }
  fieldset, .card { background: var(--hems-surface); border: 1px solid var(--hems-line); border-radius: var(--hems-radius); margin: 10px 0; padding: 13px; min-inline-size: 0; }
  legend { padding: 0 5px; }
  .rule-condition[data-result="true"] { border-color: var(--success-color, #39994a); }
  .rule-condition[data-result="false"] { border-color: var(--error-color, #db4437); }
  .rule-condition-status { display: block; margin-bottom: 8px; }
  .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 10px; align-items: start; }
  label { display: grid; gap: 5px; min-width: 0; }
  label.check { display: flex; gap: 7px; align-items: flex-start; padding: 7px 0; font-weight: 500; }
  label.check { overflow-wrap:anywhere; }
  label.check input { width: auto; margin-top: 3px; accent-color: var(--hems-primary); }
  .reserve-option { display: flex; align-items: center; gap: 4px; }
  .reserve-option button { flex: none; }
  input, select {
    box-sizing: border-box;
    width: 100%;
    min-width: 0;
    padding: 7px;
    color: var(--hems-ink);
    background: var(--hems-control);
    border: 1px solid var(--hems-control-line);
    border-radius: 5px;
  }
  ha-entity-picker { display: block; width: 100%; min-width: 0; }
  .entity-search { position: relative; }
  .entity-search:focus-within { z-index: 2; }
  .entity-results {
    position: absolute;
    inset: calc(100% + 4px) 0 auto;
    max-height: min(260px, 34vh);
    overflow: auto;
    min-width: 0;
    color: var(--hems-ink);
    background: var(--hems-surface);
    border: 1px solid var(--hems-line);
    border-radius: var(--hems-radius);
    box-shadow: var(--ha-card-box-shadow, 0 2px 8px #0003);
  }
  .entity-results.above { inset: auto 0 calc(100% + 4px); }
  .entity-results [role="option"] { display: grid; padding: 8px 12px; cursor: pointer; overflow-wrap: anywhere; }
  .entity-results [role="option"]:hover,
  .entity-results [aria-selected="true"] { background: var(--hems-surface-tinted); }
  .entity-results > small:not(:empty) { display: block; padding: 10px 12px; }
  .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 9px 0; }
  .warning { padding: 10px; border-inline-start: 4px solid var(--hems-warning); background: var(--hems-warning-surface); margin: 8px 0; }
  .warning p { color: var(--hems-ink); }
  input[aria-invalid="true"] { border-color: var(--hems-error); outline: 2px solid var(--hems-error); }
  .error, .discard-dialog .discard {
    color: var(--hems-error);
    color: color-mix(in srgb, var(--hems-error) 78%, var(--hems-ink));
  }
  small.error { font-size: 0.95em; }
  legend, .warning, .footer { overflow-wrap: anywhere; }
  .discard-dialog {
    box-sizing: border-box; width: min(26rem, calc(100% - 32px)); padding: 18px;
    background: var(--hems-surface); color: var(--hems-ink); border: 1px solid var(--hems-line);
    border-radius: var(--hems-radius); box-shadow: 0 12px 36px rgb(0 0 0 / 28%);
  }
  .discard-dialog::backdrop { background: rgb(0 0 0 / 47%); }
  .discard-dialog .actions { justify-content: flex-end; margin: 18px 0 0; }
  details { margin: 8px 0; }
  summary { cursor: pointer; font-weight: 550; }
  .summary { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr)); }
  .rule-item { position: relative; margin: 8px 0; }
  .rule-item details { margin: 0; border: 1px solid var(--hems-line); border-radius: var(--ha-border-radius-md, 8px); }
  .rule-item summary { padding: 9px 100px 9px 52px; min-height: 30px; line-height: 1.35; overflow-wrap: anywhere; }
  .rule-item summary small { display: block; margin-inline-start: 1em; }
  .rule-item .battery-decision { font-weight: 400; }
  .rule-body { padding: 0 12px 12px; }
  .rule-grip, .rule-arrows { position: absolute; inset-block-start: 7px; }
  .rule-grip { inset-inline-start: 7px; cursor: grab; touch-action: none; }
  .formula-grid { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); gap: 12px; margin: 10px 0; align-items: start; }
  .formula-expression, .formula-result { border: 1px solid var(--hems-line); border-radius: var(--hems-radius); padding: 10px; overflow-wrap: anywhere; }
  .formula-expression { min-height: 34px; background: var(--hems-background); font-weight: 600; }
  .formula-result { background: var(--hems-surface-tinted); }
  .formula-value { display: block; font-size: 1.45rem; font-weight: 650; margin: 4px 0; color: var(--hems-ink); }
  .formula-value.error { color: var(--hems-error); font-size: 1rem; }
  .formula-numbers { display: block; margin-bottom: 8px; }
  .formula-blocks { padding: 0; margin: 7px 0; list-style: none; }
  .formula-block { position: relative; display: grid; grid-template-columns: 38px minmax(0, 1fr) auto auto; gap: 5px; align-items: center; border: 1px solid var(--hems-line); border-radius: 7px; min-height: 39px; padding: 3px; margin: 4px 0; }
  .formula-block[data-target] { outline: 2px solid var(--hems-focus); outline-offset: -2px; }
  .formula-block .rule-grip { position: static; padding: 2px 5px; }
  .formula-block label { margin: 0; }
  .formula-block label > span { font-size: 0.8em; }
  .formula-row-actions { grid-column: 4; display: flex; gap: 2px; }
  .formula-reference { grid-column: 2 / -1; overflow-wrap: anywhere; }
  .formula-help, .formula-status { display: block; white-space: pre-line; margin: 6px 0 10px; line-height: 1.5; }
  .formula-status:empty, .soc-counters:empty { display: none; }
  .soc-counters { display: grid; gap: 10px; margin-block: 12px; font-variant-numeric: tabular-nums; }
  .soc-counters progress { display: block; width: 100%; height: 10px; margin: 3px 0; accent-color: var(--primary-color); }
  .soc-counters summary { cursor: pointer; color: var(--primary-color); font-size: .9em; }
  .soc-counters table { width: 100%; margin-block: 6px; font-size: .85em; }
  .soc-counters th, .soc-counters td { text-align: end; padding: 3px; }
  .soc-counters tr > :first-child { text-align: start; }
  .soc-counters tfoot th { border-top: 1px solid var(--hems-line); }
  .formula-reading:empty { display: none; }
  .formula-row-actions button { padding: 3px 6px; min-width: 29px; }
  .formula-reading { text-align: end; overflow-wrap: anywhere; max-width: 10ch; }
  @media (max-width: 750px) {
    .formula-grid { grid-template-columns: minmax(0, 1fr); }
    .formula-result { grid-row: 1; }
    .formula-block { grid-template-columns: 31px minmax(0, 1fr) auto; }
    .formula-row-actions { grid-column: 3; grid-row: 1; }
    .formula-reference { grid-row: 3; }
    .formula-reading:not(:empty) { grid-row: 2; grid-column: 2; text-align: start; max-width: none; }
    .formula-block .rule-grip { min-width: 29px; }
  }
  .rule-grip:active { cursor: grabbing; }
  .rule-arrows { inset-inline-end: 7px; display: flex; gap: 4px; }
  .rule-grip, .rule-arrows button { padding: 4px 8px; min-width: 35px; min-height: 35px; }
  .rule-item[data-target] details { outline: 2px solid var(--hems-focus); background: var(--hems-surface-tinted); }
  .rule-readout { display: block; margin: 6px 0 10px; overflow-wrap: anywhere; }
  .rule-days { display: flex; flex-wrap: wrap; gap: 0 12px; }
  .vse-source-status { display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: center; color: var(--hems-muted); margin-block: 12px; }
  .vse-source-status strong { color: var(--hems-ink); }
  .vse-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 190px), 1fr)); gap: 8px; }
  .vse-card { margin: 0; display: grid; gap: 4px; }
  .vse-card strong { font-size: 1.25rem; }
  .vse-prices { display: grid; grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr); gap: 10px; }
  .vse-components { display: grid; grid-template-columns: minmax(0, 1fr) max-content; gap: 6px; margin-block: 10px; }
  .vse-components dt { overflow-wrap: anywhere; }
  .vse-components dd { margin: 0; text-align: end; }
  .vse-chart { width: 100%; display: block; color: var(--hems-muted); }
  .vse-chart text { fill: currentColor; font-size: 16px; }
  .vse-line { stroke: var(--hems-focus); stroke-width: 3; fill: none; }
  .vse-grid { stroke: var(--hems-line); }
  @media (max-width: 620px) { .vse-prices { grid-template-columns: 1fr; } }
  .tariff-preview { margin: 8px 0 0; padding-inline-start: 22px; }
  .empty { padding: 12px; }
  .footer { position: sticky; bottom: 0; padding: 6px 0; background: var(--hems-background); z-index: 1; }
  @media (max-width: 620px) { nav { flex-wrap: nowrap; overflow: auto; } nav button { flex: none; } }
`;

export class OpenHemsSettings extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    const css = el("style", style);
    this.content = el("div");
    this.shadowRoot.append(css, this.content);
    this.active = "start";
    this.confirmations = new Set();
    this.openRules = new Set();
    this.fixedWindows = new WeakMap();
    this.conditionReadouts = [];
    this.formulaReadouts = [];
    this.message = "";
  }

  set context(context) {
    this.hass = context.hass;
    for (const picker of this.content.querySelectorAll("ha-entity-picker")) {
      if ("hass" in picker) picker.hass = this.hass;
    }
    this.entries = context.entries;
    this.updateConditionValues();
    for (const refresh of this.formulaReadouts) refresh();
    if (!this.entry && this.entries.length) this.open(this.entries[0].entry);
  }

  discardArchive(draft = this.transfer?.archiveDraft || this.archiveDraft) {
    // The server also expires abandoned uploads if the client disconnects.
    if (draft) this.archiveRequest(this.entry, this.config.revision, "discard", {token: draft.token}).catch(() => {});
  }

  async open(entry) {
    this.discardArchive();
    this.archiveDraft = null;
    this.entry = entry;
    this.transfer = null;
    this.savedConfig = null;
    this.imported = false;
    this.setMessage("");
    this.costHistory = null;
    this.learning = null;
    this.openRules.clear();
    this.vseCatalog = null;
    this.vseStatus = null;
    this.vseMessage = "";
    this.config = null;
    this.dirty = false;
    this.confirmations.clear();
    this.render();
    try {
      const loadPicker = loadEntityPicker();
      const [result] = await Promise.all([
        this.hass.callWS({type: "open_hems/settings", entry}),
        loadPicker ? Promise.race([loadPicker, new Promise(resolve => setTimeout(resolve, 800))]) : undefined,
      ]);
      if (this.entry === entry) this.apply(result);
    } catch (error) {
      if (this.entry === entry) this.setMessage(error.message || "Konfiguration konnte nicht geladen werden.", true);
    }
  }

  apply(result, {imported = false} = {}) {
    // Only a server read or successful save can replace the shared baseline.
    // Each tab edits a fresh copy, including values shared by Rules and Battery.
    if (!imported) this.savedConfig = result;
    this.imported = imported;
    this.archiveDraft = imported ? result.archiveDraft : null;
    this.config = structuredClone(result);
    this.costHistory = imported ? result.cost_history : null;
    delete this.config.cost_history;
    delete this.config.archiveDraft;
    this.learning = imported ? result.learning : null;
    delete this.config.learning;
    this.config.options.workspace ||= {};
    this.config.options.grid_limits ||= {};
    this.config.options.wallbox ||= {};
    this.config.options.tariff ||= {};
    const work = this.config.options.workspace;
    for (const key of ["groups", "points", "loads", "rules", "device_rules", "permissions", "weekly"]) work[key] ||= [];
    if (this.config.formulas_supported) work.formulas ||= [];
    work.battery_cycle ||= {};
    work.battery_rules ||= [];
    work.forecasts ||= [];
    const data = this.config.data;
    if (!Array.isArray(data.pv_power_entity)) {
      data.pv_power_entity = data.pv_power_entity ? [data.pv_power_entity] : [];
    }
    work.voltage ||= {};
    this.confirmations.clear();
    this.dirty = imported;
    this.render();
    this.initialState = JSON.stringify(this.payload());
  }

  get german() {
    return (this.hass.language || "de").startsWith("de");
  }

  get activeName() {
    return this.tabName(...tabs.find(([key]) => key === this.active));
  }

  async confirmDiscard() {
    if (this.busy) return false;
    if (!this.dirty && !this.transfer) return true;
    const de = this.german;
    const dialog = el("dialog", null, "discard-dialog");
    const title = el("h3", de ? "Ungespeicherte Änderungen" : "Unsaved changes");
    title.id = "discard-title";
    dialog.setAttribute("aria-labelledby", title.id);
    const message = this.imported || this.transfer
      ? (de ? "Beim Wechsel wird der gesamte Importentwurf verworfen." : "Leaving discards the entire pending import.")
      : (de ? `Beim Wechsel gehen deine Änderungen im Reiter «${this.activeName}» verloren.`
        : `Leaving discards your changes on the “${this.activeName}” tab.`);
    const description = el("p", message);
    description.id = "discard-description";
    dialog.setAttribute("aria-describedby", description.id);
    const actions = el("div", null, "actions");
    const back = this.button(de ? "Zurück" : "Back", () => dialog.close());
    const discard = this.button(de ? "Änderungen verwerfen" : "Discard changes", () => dialog.close("discard"));
    discard.className = "discard";
    actions.append(back, discard);
    dialog.append(title, description, actions);
    this.shadowRoot.append(dialog);
    return new Promise(resolve => {
      dialog.addEventListener("close", () => {
        dialog.remove();
        resolve(dialog.returnValue === "discard");
      }, {once: true});
      dialog.showModal();
    });
  }

  async switchTab(key) {
    if (key === this.active) return true;
    if (!await this.confirmDiscard()) return false;
    this.active = key;
    this.vseCatalog = null;
    this.vseStatus = null;
    this.vseMessage = "";
    this.setMessage("");
    this.discardArchive();
    this.apply(this.savedConfig);
    return true;
  }

  openSection(key) {
    if (!this.imported) return this.switchTab(key);
    this.reviewSection = key;
    this.render();
    return true;
  }

  setMessage(message, error = false) {
    this.message = message;
    this.messageError = error;
    if (this.messageNode) {
      this.messageNode.textContent = message;
      this.messageNode.className = error ? "error" : "";
    }
  }

  profileError(error) {
    const field = {discharge_profile_name: "name", discharge_profile_watts: "watts"}[error.translation_key];
    const position = Number(error.translation_placeholders?.profile);
    if (!field || !Number.isInteger(position) || position < 1) return null;
    const translated = this.hass.localize?.(
      `component.open_hems.exceptions.${error.translation_key}.message`, error.translation_placeholders);
    const fallback = this.german ? (error.message || error.error)
      : `Battery → Discharge profile ${position} · ` + (field === "name"
        ? "Enter a profile name with 1 to 100 characters." : "Enter a maximum discharge power of 1 to 1,000,000 W.");
    return {id: `profile-${position}-${field}`, message: translated || fallback};
  }

  focusProfile({id, message}) {
    const input = this.shadowRoot.getElementById(id);
    if (!input) return false;
    if (!input.hasAttribute("aria-invalid")) {
      const hint = el("small", message, "error");
      hint.id = id + "-error";
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", hint.id);
      input.after(hint);
      input.addEventListener("input", () => {
        input.removeAttribute("aria-invalid");
        input.removeAttribute("aria-describedby");
        hint.remove();
      }, {once: true});
    }
    input.focus({preventScroll: true});
    input.scrollIntoView({block: "center"});
    return true;
  }

  profileLink(issue) {
    return this.button(this.german ? "Zum Feld" : "Go to field", async () => {
      if (await this.openSection("battery")) this.focusProfile(issue);
    });
  }

  showSaveError(error) {
    if (error.translation_key?.startsWith("morning_")) {
      this.setMessage(this.hass.localize?.("component.open_hems.exceptions." + error.translation_key + ".message") || error.message, true);
      return;
    }
    if (error.translation_key === "formula_window") {
      const translated = this.hass.localize?.("component.open_hems.exceptions.formula_window.message", error.translation_placeholders);
      this.setMessage(translated || (this.german ? error.message : "Check duration, SOC difference, SOC limits and formula inputs."), true);
      return;
    }
    const issue = this.profileError(error);
    if (issue && this.focusProfile(issue)) return;
    this.setMessage(issue?.message || error.message || "Speichern fehlgeschlagen.", true);
    if (issue) this.messageNode.append(" ", this.profileLink(issue));
  }

  changed() {
    this.dirty = this.imported || JSON.stringify(this.payload()) !== this.initialState;
    if (this.saveButton) this.saveButton.disabled = !this.dirty || this.busy;
    this.setMessage("");
    if (this.rulePreview) {
      this.rulePreview.revision++;
      this.scheduleRulePreview();
    }
  }

  payload() {
    const options = {...this.config.options, workspace: {...this.work}};
    if (!options.workspace.profile_exclusions?.length) delete options.workspace.profile_exclusions;
    if (!options.workspace.battery_rules.length) delete options.workspace.battery_rules;
    return {entry: this.entry, configuration: {data: this.config.data, options}, confirmations: [...this.confirmations]};
  }

  async save() {
    if (this.busy || !this.dirty) return;
    this.setMessage("");
    this.busy = true;
    this.content.inert = true;
    this.saveButton.disabled = true;
    let result, failure;
    try {
      result = await this.hass.callWS({
        type: "open_hems/settings/save", revision: this.config.revision, ...this.payload(),
        ...(this.archiveDraft ? {archive: this.archiveDraft.token} : {}),
        ...(this.costHistory ? {cost_history: this.costHistory} : {}),
        ...(this.learning ? {learning: this.learning} : {}),
      });
    } catch (error) {
      failure = error;
    } finally {
      this.content.inert = false;
      this.busy = false;
      this.saveButton.disabled = !this.dirty;
    }
    if (failure) {
      this.showSaveError(failure);
      return;
    }
    this.setMessage(this.german ? "Gespeichert" : "Saved");
    this.apply(result);
  }

  get backupText() {
    return this.hass.language && !this.hass.language.startsWith("de")
      ? backupMessages.en : backupMessages.de;
  }

  archiveRequest(entry, revision, action, options = {}) {
    return this.hass.callWS({type: "open_hems/settings/archive", entry, revision, action, ...options});
  }

  async downloadZip(entry, revision, options) {
    const {token, size} = await this.archiveRequest(entry, revision, "download", options);
    const parts = [];
    for (let offset = 0; offset < size;) {
      const result = await this.archiveRequest(entry, revision, "chunk", {token, offset});
      parts.push(Uint8Array.from(atob(result.data), c => c.charCodeAt(0)));
      offset = result.offset;
    }
    return new Blob(parts, {type: "application/zip"});
  }

  async uploadZip(file, entry, revision, options) {
    if (file.size > 128 * 1024 ** 2) throw new Error(this.backupText.invalidFile);
    const {token, chunk} = await this.archiveRequest(entry, revision, "upload");
    for (let offset = 0; offset < file.size; offset += chunk) {
      const bytes = new Uint8Array(await file.slice(offset, offset + chunk).arrayBuffer());
      let binary = "";
      for (let i = 0; i < bytes.length; i += 8192) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      }
      await this.archiveRequest(entry, revision, "chunk", {token, offset, data: btoa(binary)});
    }
    return this.archiveRequest(entry, revision, "prepare", {token, offset: file.size, ...options});
  }

  async exportSettings(includeEntities, includeCosts, includeLearning, analysis, log) {
    const entry = this.entry;
    if (this.busy) return;
    this.busy = true;
    this.content.inert = true;
    try {
      const options = {include_entities: includeEntities,
        ...(includeCosts ? {include_cost_history: true} : {}),
        ...(includeLearning ? {include_learning: true} : {})};
      const zip = analysis || log;
      let file;
      if (zip) {
        file = await this.downloadZip(entry, this.config.revision, {...options, analysis, log});
      } else {
        const backup = await this.hass.callWS({type: "open_hems/settings/export", entry, ...options});
        file = new Blob([JSON.stringify(backup, null, 2) + "\n"], {type: "application/json"});
      }
      const url = URL.createObjectURL(file);
      const link = el("a");
      link.href = url;
      link.download = zip ? "open-hems.zip" : includeEntities ? "open-hems-einstellungen.json" : "open-hems-vorlage.json";
      this.content.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      if (this.entry === entry) this.setMessage(["archive_error", "unsafe_export"].includes(error.code)
        ? this.backupText.archiveError : error.message || this.backupText.exportFailed, true);
    } finally {
      this.busy = false;
      this.content.inert = false;
    }
  }

  async importSettings(file, remap, includeCosts, includeLearning, analysis, log) {
    if (!file || this.busy) return;
    const entry = this.entry;
    const revision = this.config.revision;
    const t = this.backupText;
    this.busy = true;
    this.render();
    let pending;
    try {
      const zip = file.name.toLowerCase().endsWith(".zip");
      if (!zip && (analysis || log || file.size > 8 * 1024 ** 2)) throw new Error(t.invalidFile);
      const upload = zip && await this.uploadZip(file, entry, revision, {
        include_cost_history: includeCosts, include_learning: includeLearning, analysis, log,
      });
      pending = upload?.token;
      const archiveDraft = zip ? {token: upload.token, ...upload.sections} : null;
      const backup = zip ? upload.backup : JSON.parse(await file.text());
      if (backup?.format !== "open_hems" || ![1, 2].includes(backup.version)) {
        throw new Error(t.invalidFile);
      }
      if (!includeCosts) delete backup.cost_history;
      if (!includeLearning) delete backup.learning;
      const result = await this.hass.callWS({type: "open_hems/settings/import", entry, revision, backup, remap});
      if (this.entry !== entry || !this.isConnected) return;
      if (this.dirty && !window.confirm(t.replaceDraft)) return;
      pending = null;
      if (result.settings) {
        this.transfer = {
          archiveDraft, backup: result.backup, settings: result.settings, entry, revision,
          index: 0, assignments: Object.create(null), discarded: new Set(),
        };
        this.setMessage("");
      } else {
        this.applyImportedSettings({...result, archiveDraft});
      }
    } catch (error) {
      if (this.entry === entry) {
        this.setMessage(error.code === "archive_error" ? t.archiveError : error instanceof SyntaxError ? t.invalidJson : this.profileError(error)?.message || error.message || t.importFailed, true);
      }
    } finally {
      if (pending) this.archiveRequest(entry, revision, "discard", {token: pending}).catch(() => {});
      this.busy = false;
      if (this.isConnected) this.render();
    }
  }

  applyImportedSettings(result) {
    this.transfer = null;
    this.vseCatalog = null;
    this.vseStatus = null;
    this.vseMessage = "";
    this.setMessage("");
    this.reviewSection = result.options.workspace.loads.some(load => load.mode === "asymmetric" && !load.phase_confirmed)
      ? "loads" : "start";
    this.apply(result, {imported: true});
  }

  importReview() {
    const t = this.backupText;
    const review = this.box(t.review, el("strong", t.importScope));
    if (this.costHistory || this.archiveDraft?.cost_history) {
      review.append(el("p", t.costsStaged), el("p", this.archiveDraft?.analysis ? t.analysisStaged : t.resetDetails));
    }
    if (this.archiveDraft?.log) review.append(el("p", t.logStaged));
    if (this.archiveDraft) review.append(el("p", t.zipReview));
    review.append(el("p", t.unchanged));
    if (this.learning) review.append(el("p", t.learningStaged));
    if (this.config.omitted?.length) review.append(el("p",
      t.discarded + " · " + this.config.omitted.map(item => this.importSettingName(item)).join(", ")));
    const pending = this.work.loads.some(load => load.mode === "asymmetric" && !load.phase_confirmed);
    review.append(el("p", pending ? t.checkPhases : t.draftReady),
      this.field(this.german ? "Bereich prüfen" : "Review section", this, "reviewSection",
        tabs.map(([key, name]) => [key, this.tabName(key, name)]), {changeDraft: false, render: true}),
      this.button(t.cancel, async () => {
        if (!await this.confirmDiscard()) return;
        this.setMessage("");
        this.discardArchive();
        this.apply(this.savedConfig);
      }));
    return review;
  }

  importSettingName(setting) {
    const scope = this.backupText.scope[setting.kind] || setting.kind;
    return setting.name ? scope + " · " + setting.name : scope;
  }

  async finishSettingsImport() {
    const transfer = this.transfer;
    if (this.busy) return;
    this.busy = true;
    this.render();
    try {
      const result = await this.hass.callWS({
        type: "open_hems/settings/import",
        entry: transfer.entry, revision: transfer.revision, backup: transfer.backup,
        assignments: transfer.assignments, discarded: [...transfer.discarded],
      });
      if (this.transfer === transfer && this.isConnected) this.applyImportedSettings({...result, archiveDraft: transfer.archiveDraft});
    } catch (error) {
      this.setMessage(this.profileError(error)?.message || error.message || this.backupText.importFailed, true);
    } finally {
      this.busy = false;
      if (this.isConnected) this.render();
    }
  }

  renderSettingsImport() {
    const t = this.backupText;
    const draft = this.transfer;
    const setting = draft.settings[draft.index];
    const page = el("section");
    page.append(el("h2", t.map));
    if (setting) page.append(el("p", (draft.index + 1) + " / " + draft.settings.length));
    const actions = el("div", null, "actions");
    const move = offset => {
      draft.index += offset;
      this.setMessage("");
      this.render();
    };
    const cancel = this.button(t.cancel, () => {
      this.discardArchive();
      this.transfer = null;
      this.setMessage("");
      this.render();
    });
    const back = this.button(t.back, () => move(-1));
    back.disabled = !draft.index || this.busy;
    cancel.disabled = this.busy;
    if (setting) {
      const form = this.box(this.importSettingName(setting));
      if (draft.discarded.has(setting.id)) form.append(el("p", t.discardedSetting));
      const ready = () => setting.fields.every(field => draft.assignments[field.slot]);
      const next = this.button(t.next, () => {
        draft.discarded.delete(setting.id);
        move(1);
      }, true);
      next.disabled = !ready();
      const fields = setting.fields.map(field => {
        const label = field.uses.map(({role, context}) =>
          [t.roles[role] || t.scope[role] || role, ...context].join(" · ")
        ).join(" / ");
        const update = value => {
          draft.assignments[field.slot] = value;
          next.disabled = !ready();
        };
        if (field.domain === "notify") {
          const choices = [["","–"],...(this.config.notify_services || []).map(id=>[id,id])];
          return this.field(label,{selected:draft.assignments[field.slot]},"selected",choices,{after:update,changeDraft:false});
        }
        if (field.domain !== "forecast_solar_entry") {
          return entityField(() => this.hass, label, draft.assignments[field.slot] || "", [field.domain], update);
        }
        const entries = [["", t.forecastEntry], ...(this.config.forecast_solar_entries || []).map(forecastOption)];
        const selected = {entry: draft.assignments[field.slot]};
        return this.field(label, selected, "entry", entries, {after: update, changeDraft: false});
      });
      form.append(this.fields(...fields));
      const discard = this.button(t.discard, () => {
        draft.discarded.add(setting.id);
        move(1);
      });
      actions.append(back, next, discard, cancel);
      page.append(form);
    } else {
      page.append(el("p", t.reviewHelp));
      if (draft.discarded.size) {
        const list = el("ul");
        for (const item of draft.settings) {
          if (draft.discarded.has(item.id)) list.append(el("li", this.importSettingName(item)));
        }
        page.append(el("strong", t.discarded), list);
      }
      const review = this.button(t.review, () => this.finishSettingsImport(), true);
      review.disabled = this.busy;
      actions.append(back, review, cancel);
    }
    this.messageNode = el("p");
    this.messageNode.setAttribute("role", "status");
    page.append(actions, this.messageNode);
    this.content.append(page);
    this.setMessage(this.message, this.messageError);
  }

  async preview(parent, type, args, display) {
    parent.replaceChildren(el("p", "Wird geprüft …"));
    try {
      const result = await this.hass.callWS({type, ...args});
      parent.replaceChildren(...display(result));
    } catch (error) {
      parent.replaceChildren(el("p", error.message || "Prüfung fehlgeschlagen.", "error"));
    }
  }

  button(label, callback, primary = false) {
    const button = el("button", label, primary ? "primary" : "");
    button.type = "button";
    button.addEventListener("click", callback);
    return button;
  }

  field(label, object, key, type = "text", options = {}) {
    const update = value => {
      if (value === "" && !options.keepEmpty) delete object[key];
      else object[key] = value;
      options.after?.(value);
      if (options.changeDraft !== false) this.changed();
      if (options.render) this.render();
    };
    if (type === "entity") {
      return entityField(() => this.hass, label, object[key] ?? "", options.domains || ["sensor"], update);
    }
    const field = el("label", null, type === "checkbox" ? "check" : null);
    const caption = el("span", label);
    let input;
    if (Array.isArray(type)) {
      input = el("select");
      input.setAttribute("aria-label", label);
      for (const [value, name] of type) {
        const option = el("option", name);
        option.value = value;
        input.append(option);
      }
    } else {
      input = el("input");
      input.type = type;
      if (type === "number") {
        input.step = options.step || "any";
        if (options.placeholder != null) input.placeholder = String(options.placeholder);
        if (options.min != null) input.min = options.min;
        if (options.max != null) input.max = options.max;
      }
    }
    if (type === "checkbox") input.checked = object[key] ?? options.default ?? false;
    else input.value = object[key] ?? options.default ?? "";
    if (options.id) input.id = options.id;
    if (options.required) input.required = true;
    input.addEventListener(options.event || (type === "checkbox" || Array.isArray(type) ? "change" : "input"), () => {
      let value = type === "checkbox" ? input.checked : input.value;
      if ((type === "number" || options.numeric) && value !== "") value = Number(value);
      if (options.boolean) value = value === "true";
      update(value);
    });
    if (type === "checkbox") field.append(input, caption);
    else field.append(caption, input);
    return field;
  }

  optionsForGroups() {
    return [["", "Ohne Gruppe"], ...this.work.groups.map(item => [item.id, item.name])];
  }

  fields(...fields) {
    const node = el("div", null, "fields");
    node.append(...fields);
    return node;
  }

  box(title, ...nodes) {
    const box = el("fieldset");
    box.append(el("legend", title), ...nodes);
    return box;
  }

  advanced(title, ...nodes) {
    const box = el("details");
    box.append(el("summary", title), ...nodes);
    return box;
  }

  removeButton(list, item, title = "Entfernen") {
    return this.button(title, () => {
      list.splice(list.indexOf(item), 1);
      this.changed();
      this.render();
    });
  }

  add(list, item, created) {
    const id = [...crypto.getRandomValues(new Uint32Array(4))].map(part => part.toString(16).padStart(8, "0")).join("");
    list.push({id, ...item});
    created?.(id);
    this.changed();
    this.render();
  }

  get work() { return this.config.options.workspace; }

  invalidate(load) {
    if (load.mode !== "asymmetric") return;
    load.phase_confirmed = false;
    this.confirmations.delete(load.id);
    const current = this.shadowRoot.getElementById("confirm-" + load.id);
    if (current) current.querySelector("input").checked = false;
  }

  phaseConfirmation(load) {
    const warning = el("div", null, "warning");
    warning.setAttribute("role", "alert");
    warning.append(el("p", this.config.phase_warning || fallbackWarning));
    const confirmation = this.field(this.german ? "Ich habe die physische Zuordnung von L1, L2 und L3 geprüft."
      : "I have checked the physical assignments of L1, L2 and L3.", load, "phase_confirmed", "checkbox", {
      after: checked => { if (checked) this.confirmations.add(load.id); else this.confirmations.delete(load.id); },
    });
    confirmation.id = "confirm-" + load.id;
    warning.append(confirmation);
    return warning;
  }

  pendingPhases() {
    // A changed grid mapping must be confirmed before leaving this tab.
    return this.work.loads.filter(load => load.mode === "asymmetric" &&
      (!load.phase_confirmed || this.confirmations.has(load.id))).map(load => this.box(load.name,
        ...load.phases.map(row => el("p", [row.phase.toUpperCase(), this.config.options.grid_limits[row.phase],
          this.work.voltage[row.phase], row.current, row.output].filter(Boolean).join(" · "))),
        this.phaseConfirmation(load)));
  }

  connectedCallback() {
    this.scheduleRulePreview();
  }

  disconnectedCallback() {
    clearInterval(this.vseTimer);
    clearTimeout(this.rulePreviewTimer);
  }

  tabName(key, name) {
    return this.german ? name : englishTabNames[key];
  }

  render() {
    clearInterval(this.vseTimer);
    clearTimeout(this.rulePreviewTimer);
    this.rulePreview = null;
    this.cancelRuleDrag?.();
    for (const details of this.content.querySelectorAll("details[data-rule-key]")) {
      if (details.open) this.openRules.add(details.dataset.ruleKey);
      else this.openRules.delete(details.dataset.ruleKey);
    }
    this.conditionReadouts = [];
    this.formulaReadouts = [];
    this.content.replaceChildren();
    if (!this.config) {
      this.messageNode = el("p", this.message || "Konfiguration wird geladen …", this.messageError ? "error" : "");
      this.content.append(this.messageNode);
      return;
    }
    if (this.transfer) {
      this.renderSettingsImport();
      return;
    }
    if (this.entries.length > 1) {
      const current = {entry: this.entry};
      const selector = this.field("Installation", current, "entry",
        this.entries.map(entry => [entry.entry, entry.title]), {changeDraft: false, after: async id => {
          if (await this.confirmDiscard()) this.open(id);
          else selector.querySelector("select").value = this.entry;
        }});
      this.content.append(selector);
    }
    const nav = el("nav");
    nav.setAttribute("aria-label", "Konfigurationsreiter");
    for (const [key, name] of tabs) {
      const btn = this.button(this.tabName(key,name), () => this.switchTab(key));
      if (this.active === key) btn.setAttribute("aria-current", "page");
      nav.append(btn);
    }
    this.content.append(nav);
    const selected = nav.querySelector('[aria-current="page"]');
    nav.scrollLeft = selected.offsetLeft + (selected.offsetWidth - nav.clientWidth) / 2;
    const page = el("section");
    page.append(el("h2", this.activeName));
    const renderers = {
      start: () => this.start(), grid: () => this.grid(), rules: () => this.rules(), loads: () => this.loads(),
      measurements: () => this.points("measurement"), forecasts: () => this.forecasts(),
      efficiency: () => this.efficiency(),
      battery: () => this.batteryCycle(),
      inputs: () => this.points("input"), outputs: () => this.points("output"), tariffs: () => this.tariffs(),
      costs: () => this.energyCosts(), notifications: () => notificationSettings(this),
    };
    if (this.imported) page.append(this.importReview());
    page.append(...renderers[this.imported ? this.reviewSection : this.active]());
    this.content.append(page);
    const footer = el("div", null, "actions footer");
    const saveLabel = this.imported ? this.backupText.saveImport
      : this.german ? `«${this.activeName}» speichern` : `Save “${this.activeName}”`;
    this.saveButton = this.button(saveLabel, () => this.save(), true);
    this.saveButton.disabled = !this.dirty || this.busy;
    this.messageNode = el("span");
    this.messageNode.setAttribute("role", "status");
    footer.append(this.saveButton, this.messageNode);
    this.content.append(footer);
    this.setMessage(this.message, this.messageError);
    this.scheduleRulePreview();
  }

  decisionLog() {
    const de = this.german;
    const entry = this.entry;
    const zone = this.config.log_timezone;
    const field = title => {
      const label = el("label", title);
      const input = el("input");
      input.type = "datetime-local";
      label.append(input);
      return {label, input};
    };
    const from = field(de ? "Von" : "From");
    const to = field(de ? "Bis einschliesslich" : "Through");
    const status = el("span");
    status.setAttribute("role", "status");
    const invalid = de ? "Prüfe Datum, Uhrzeit und Reihenfolge." : "Check the dates, times and their order.";
    const download = this.button(de ? "Protokoll exportieren (JSON)" : "Export log (JSON)", async () => {
      const start = from.input.value, end = to.input.value;
      if (!from.input.checkValidity() || !to.input.checkValidity() || (start && end && start > end)) {
        status.textContent = invalid;
        return;
      }
      download.disabled = from.input.disabled = to.input.disabled = true;
      const parts = ['{"format":"open_hems_log","version":1,"timezone":', JSON.stringify(zone), ',"events":[\n'];
      let count = 0, after = 0, through = 0;
      try {
        do {
          status.textContent = de ? `Lade Protokoll … ${count} Einträge` : `Loading log … ${count} entries`;
          const page = await this.hass.callWS({type:"open_hems/settings/log", entry, start, end, after, through});
          if (this.entry !== entry || !download.isConnected) return;
          if (page.events.length) {
            if (count) parts.push(",\n");
            parts.push(page.events.map(event => JSON.stringify(event)).join(",\n"));
            count += page.events.length;
          }
          through = page.through;
          after = page.next;
        } while (after != null);
        if (!count) {
          status.textContent = de ? "Keine Einträge im gewählten Zeitraum." : "No entries in this period.";
          return;
        }
        parts.push("\n]}\n");
        const url = URL.createObjectURL(new Blob(parts, {type:"application/json"}));
        const link = el("a");
        link.download = `open-hems-log-${(start || "14d").replace(":", "")}-${(end || "now").replace(":", "")}.json`;
        link.href = url;
        this.content.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
        status.textContent = de ? `${count} Einträge exportiert.` : `Exported ${count} entries.`;
      } catch (error) {
        status.textContent = error.code === "invalid_period" ? invalid : this.backupText.exportFailed;
      } finally {
        download.disabled = from.input.disabled = to.input.disabled = false;
      }
    });
    const actions = el("div", null, "actions");
    actions.append(download, status);
    return this.box(de ? "Betriebsprotokoll" : "Operating log",
      el("p", de
        ? `Tarife, Regelentscheidungen, Messwerte und Befehle der letzten 14 Tage. Für den gesamten Zeitraum beide Felder leer lassen. Zeitzone von Home Assistant (${zone}).`
        : `Tariffs, rule decisions, readings and commands from the last 14 days. Leave both fields empty for the full period. Home Assistant time zone (${zone}).`),
      this.fields(from.label, to.label), actions,
      el("small", de ? "Die Datei enthält Verbrauchsdaten. Prüfe sie vor dem Teilen." : "The file contains consumption data. Review it before sharing."));
  }

  settingsBackup() {
    const t = this.backupText;
    const file = el("input");
    file.type = "file";
    file.accept = ".json,.zip,application/json,application/zip";
    file.hidden = true;
    const remap = {enabled: false};
    const costs = {export: false, restore: false};
    const analysis = {export: false, restore: false};
    const log = {export: false, restore: false};
    const learning = {export: false, restore: false};
    file.addEventListener("change", () => {
      this.importSettings(file.files[0], remap.enabled, costs.restore, learning.restore, analysis.restore, log.restore);
      file.value = "";
    });
    const exportButton = this.button(t.withEntities, () => this.exportSettings(true, costs.export, learning.export, analysis.export, log.export));
    const templateButton = this.button(t.withoutEntities, () => this.exportSettings(false, costs.export, learning.export, analysis.export, log.export));
    const importButton = this.button(t.import, () => file.click());
    exportButton.disabled = templateButton.disabled = importButton.disabled = this.busy;
    const exports = el("div", null, "actions");
    const full = this.button(t.full, () => this.exportSettings(true, true, true, true, true));
    full.disabled = this.busy;
    exports.append(exportButton, templateButton, full);
    const imports = el("div", null, "actions");
    imports.append(importButton, file);
    const remapField = this.field(t.remap, remap, "enabled", "checkbox", {changeDraft: false});
    const exportCosts = this.field(t.exportCosts, costs, "export", "checkbox", {changeDraft: false});
    const restoreCosts = this.field(t.restoreCosts, costs, "restore", "checkbox", {changeDraft: false});
    const exportLearning = this.field(t.exportLearning, learning, "export", "checkbox", {changeDraft: false});
    const restoreLearning = this.field(t.restoreLearning, learning, "restore", "checkbox", {changeDraft: false});
    const option = (label, row, key) => this.field(label, row, key, "checkbox", {changeDraft: false});
    return this.box(t.title, el("strong", t.export), exportCosts, exportLearning,
      option(t.analysis, analysis, "export"), option(t.log, log, "export"), el("small", t.archiveHint), exports,
      el("strong", t.import), remapField, restoreCosts, restoreLearning,
      option(t.restoreAnalysis, analysis, "restore"), option(t.restoreLog, log, "restore"), imports, el("small", t.help + " " + t.learningHint));
  }

  start() {
    const intro = el("p", "Richte die Zuleitung ein. Benenne deine Geräte und Entitäten und ordne sie Gruppen zu. Regeln verbinden deine Messwerte und Eingänge mit Lasten und Ausgängen.");
    const summary = el("div", null, "summary");
    for (const [title, status, tab] of [
      ["Zuleitung", phases.map(p => this.config.options.grid_limits[p]).filter(Boolean).length + " Strommesspunkte", "grid"],
      ["Lasten", this.work.loads.length + " konfiguriert", "loads"],
      ["Regeln", ([...this.work.rules, ...this.work.device_rules, ...this.work.battery_rules].filter(row => row.enabled).length) + " aktiv", "rules"],
      ["Stromtarife", this.work.tariff_mode === "vse" ? "JSON / VSE-Standard" : this.work.tariff_mode === "weekly" ? "Wochentarif" : this.config.options.tariff.price_url || this.config.options.tariff.price_source ? "Preisquelle zugeordnet" : "Keine Preisquelle", "tariffs"],
    ]) {
      const card = el("div", null, "card");
      card.append(el("h3", title), el("p", status), this.button("Öffnen", () => this.openSection(tab)));
      summary.append(card);
    }
    const groups = this.box("Gerätegruppen");
    groups.append(el("p", "Gruppen wie Wechselrichter oder Ladestation erscheinen automatisch in der Systemübersicht."));
    for (const item of this.work.groups) {
      const group = el("div", null, "actions");
      group.append(this.field("Gruppenname", item, "name"), this.removeButton(this.work.groups, item));
      groups.append(group);
    }
    groups.append(this.button("Gruppe hinzufügen", () => this.add(this.work.groups, {name: ""})));
    return [intro, summary, ...(this.imported ? [] : [this.settingsBackup(), ...(this.config.log_timezone ? [this.decisionLog()] : [])]), groups,
      el("small", "Beim Speichern lädt Home Assistant den Eintrag neu. Gesteuerte Lasten können dabei kurz pausieren.")];
  }

  grid() {
    const grid = this.config.options.grid_limits;
    const pending = el("div");
    pending.append(...this.pendingPhases());
    const invalidateAll = () => {
      this.work.loads.forEach(load => this.invalidate(load));
      pending.replaceChildren(...this.pendingPhases());
    };
    return [
      el("p", "Die gemessenen Netzströme begrenzen die Laststeuerung. Die Spannungsmessung wird zusätzlich für die asymmetrische Regelung verwendet."),
      this.box("Hausanschluss", this.fields(
        this.field("Hauptsicherung je Aussenleiter (A)", grid, "fuse_a", "number", {default: 25, min: 1}),
        this.field("Stromreserve (A)", grid, "reserve_a", "number", {default: 2, min: 0}),
        this.field("Zulässige Schieflast am Netzanschluss (VA)", this.work, "imbalance_va", "number", {min: 1}),
        this.field("Netzfrequenz", this.work, "frequency", "entity"),
      ), this.field("Vorzeichen bestätigt: Positiv ist Netzbezug", grid, "import_positive", "checkbox"),
      this.field("Bei Überlast oder fehlender Messung melden", grid, "notify", "checkbox", {default: true})),
      ...phases.map(phase => this.box(phase.toUpperCase(), this.fields(
        this.field("Netzstrom " + phase.toUpperCase(), grid, phase, "entity", {after: invalidateAll}),
        this.field("Netzspannung " + phase.toUpperCase(), this.work.voltage, phase, "entity", {after: invalidateAll}),
      ))),
      this.advanced("Lastabwurf bei Überlast", this.entityList(grid, "shed_switches")),
      ...islandSettings(this, invalidateAll),
      pending,
    ];
  }

  entityList(object, key, {label = "Schalter", domain = "switch", add = "Schalter hinzufügen", remove = "Entfernen"} = {}) {
    object[key] ||= [];
    const parent = el("div");
    for (const [index, value] of object[key].entries()) {
      const local = {entity: value};
      const row = el("div", null, "actions");
      row.append(this.field(label, local, "entity", "entity", {
        domains: [domain], after: entity => { object[key][index] = entity; },
      }), this.button(remove, () => { object[key].splice(index, 1); this.changed(); this.render(); }));
      parent.append(row);
    }
    parent.append(this.button(add, () => { object[key].push(""); this.changed(); this.render(); }));
    return parent;
  }

  energyFlow() {
    const t = (de, en) => this.german ? de : en;
    const flow = this.work.energy_flow || {};
    const after = () => { this.work.energy_flow = flow; };
    const method = flow.method || "dc";
    const methods = [
      ["dc", t("PV + Batterie + Netz", "PV + battery + grid")],
      ["ac", t("Wechselrichter AC + Netz", "Inverter AC + grid")],
      ["direct", t("Direkte Hausmessung", "Direct home meter")],
    ];
    const help = {
      dc: t("Bei DC-Messungen enthält der berechnete Verbrauch auch die Umwandlungsverluste.", "With DC measurements, calculated consumption includes conversion losses."),
      ac: t("Wähle die gesamte AC-Wirkleistung des Wechselrichters. Netzbezug kommt dazu, Einspeisung wird abgezogen. PV und Batterie sind bereits im AC-Wert enthalten.", "Select total inverter AC active power. Grid imports are added and exports subtracted. AC power already includes solar and battery contributions."),
      direct: t("Wähle die gesamte Hausleistung in W oder kW. Der Netzanschlusspunkt allein misst nur den Austausch mit dem Netz.", "Select total household power in W or kW. The grid meter alone only measures grid exchange."),
    };
    const fields = [this.field(t("Hausverbrauch im Netzbetrieb", "Grid-connected home consumption"), flow, "method", methods, {default: "dc", after, render: true})];
    if (method === "direct" || flow.house_power) fields.push(
      this.field(t("Direkte Hausleistung", "Direct home power"), flow, "house_power", "entity", {after}),
      this.field(t("Hausverbrauch ist negativ", "Consumption is negative"), flow, "invert_house_power", "checkbox", {after}),
    );
    fields.push(
      this.field(t("AC-Leistung des Wechselrichters", "Inverter AC power"), flow, "inverter_ac", "entity", {after}),
      this.field(t("AC-Abgabe ist negativ", "AC output is negative"), flow, "invert_inverter_ac", "checkbox", {after}),
      this.field(t("DC-Gesamtleistung (optional)", "Total DC power (optional)"), flow, "inverter_dc", "entity", {after}),
    );
    return this.box(t("Energiefluss", "Energy flow"),
      el("p", help[method]), this.fields(...fields),
      el("p", t("Nur die gewählte Methode bestimmt den Hausverbrauch. Die DC-Gesamtleistung dient der Diagnose und kann Batterieflüsse enthalten. Für die PV-Erzeugung bleiben die PV-Eingänge massgebend.", "Only the selected method determines consumption. Total DC power is for diagnostics and may include battery flows. Use the PV inputs for solar generation.")),
    );
  }

  profileSettings() {
    const t = (de, en) => this.german ? de : en;
    const group = this.advanced(t("7-Tage-Verbrauchsprofil", "7-day consumption profile"),
      el("p", t("Open HEMS erfasst den Hausverbrauch im Netzbetrieb automatisch. Abzüge wie die Wallbox gelten für das Profil und die daraus berechnete Restlaufzeit.",
        "Open HEMS automatically records grid-connected home consumption. Subtracting loads such as an EV charger affects the profile and its runtime estimate.")),
      el("p", t("Wähle je Verbraucher eine positive Leistung in W oder kW. Vermeide überlappende Messungen. Bei fehlenden Werten pausiert die Erfassung. Eine andere Hausmessung oder Auswahl startet das Profil neu.",
        "Select positive power in W or kW for each load. Avoid overlapping meters. Missing readings pause recording. Changing the home meter or exclusions restarts the profile.")),
      this.entityList(this.work, "profile_exclusions", {
        domain: "sensor", label: t("Leistung des Verbrauchers", "Load power"),
        add: t("Verbraucher abziehen", "Subtract load"), remove: t("Entfernen", "Remove"),
      }),
    );
    group.open = this.work.profile_exclusions.length > 0;
    return group;
  }

  points(kind) {
    const core = this.config.data;
    const legacyWasherFields = ["washer_power_w", "washer_min_window_min", "notify_enabled"];
    const domainMap = {measurement: ["sensor"], input: ["sensor", "binary_sensor", "input_boolean", "switch", "number", "select"], output: ["switch", "number", "select", "button"]};
    const existing = kind === "measurement" ? [this.box("PV-Erzeugung",
      el("p", "Wähle je PV-Erzeuger oder MPPT einen Leistungssensor in W oder kW. Open HEMS summiert die Beiträge."),
      this.entityList(core, "pv_power_entity", {label: "PV-Leistung", domain: "sensor", add: "PV-Erzeugung hinzufügen", remove: "PV-Erzeugung entfernen"}),
    ), this.box("Energiemessung", this.fields(
      ...energyKeys.map(key => this.field(labels[key], core, key, "entity")),
      ...["grid_positive_is_import", "battery_positive_is_discharge"].map(key => this.field(labels[key], core, key, "checkbox", {default: true})),
      this.field(labels.export_limit_w, core, "export_limit_w", "number"),
    ))] : kind === "input" ? [el("p", "Ordne Eingänge zu und wähle bei binären Signalen die Kontaktart.")] : [el("p", "Ordne Schaltern, Sollwerten, Betriebsarten und Tasten Namen und Gerätegruppen zu. Unter Regeln kannst du diese Entitäten direkt ansteuern.")];
    if (kind === "measurement") existing.push(this.energyFlow(), this.profileSettings());
    if (kind === "measurement" && legacyWasherFields.some(key => Object.hasOwn(core, key))) {
      existing.push(this.advanced("Bestehende Waschmaschinen-Empfehlung", this.fields(
        this.field(labels.washer_power_w, core, "washer_power_w", "number", {default: 2000}),
        this.field(labels.washer_min_window_min, core, "washer_min_window_min", "number", {default: 30}),
        this.field(labels.notify_enabled, core, "notify_enabled", "checkbox", {default: true}),
      )));
    }
    const extras = [];
    for (const item of this.work.points.filter(item => item.kind === kind)) {
      const contact = kind === "input" &&
        binaryDomains.includes(item.entity?.split(".")[0]);
      extras.push(this.box(item.name || "Entität", this.fields(
        this.field("Home-Assistant-Entität", item, "entity", "entity", {
          domains: domainMap[kind], render: kind === "input", event: "change",
          after: value => { if (!binaryDomains.includes(value.split(".")[0])) delete item.active_on; },
        }),
        this.field("Anzeigename", item, "name"), this.field("Gruppe", item, "group", this.optionsForGroups()),
        ...(contact ? [this.field("Kontaktart", item, "active_on", contactTypes, {default: true, boolean: true})] : []),
      ), this.removeButton(this.work.points, item)));
    }
    const selected = new Set(this.work.points.map(point => point.entity));
    const references = this.references(kind);
    const alreadyMapped = el("div", null, "actions");
    for (const entity of references.filter(entity => !selected.has(entity))) {
      const name = this.hass.states?.[entity]?.attributes?.friendly_name || entity;
      alreadyMapped.append(this.button(name, () => this.add(this.work.points, {kind, entity, name})));
    }
    if (alreadyMapped.childElementCount) extras.push(this.advanced("Bereits verwendete Entitäten benennen und gruppieren", alreadyMapped));
    return [...existing, ...extras, this.button("Entität hinzufügen", () => this.add(this.work.points, {kind, name: ""}))];
  }

  references(kind) {
    const {data, options} = this.config;
    const {grid_limits: grid, wallbox, tariff} = options;
    if (kind === "measurement") return [...new Set([
      ...data.pv_power_entity, ...energyKeys.map(key => data[key]),
      ...Object.values(this.work.energy_flow || {}), ...(this.work.profile_exclusions || []),
      data.forecast_power_entity, data.forecast_remaining_entity,
      ...this.work.forecasts.flatMap(row => [row.power, row.today, row.remaining, row.tomorrow]), ...phases.map(phase => grid[phase]),
      ...Object.values(this.work.voltage), this.work.frequency, tariff.price_source,
      ...phases.map(phase => wallbox["ev_" + phase]),
      ...this.work.loads.flatMap(load => [load.power, ...load.phases.map(row => row.current)]),
      ...(this.work.formulas || []).flatMap(formula => [formula.window?.battery_soc_entity, ...formula.tokens.map(token => token.entity)]),
      ...Object.values(options.inverter || {}), ...Object.values(options.battery || {}), ...Object.values(options.heating || {}),
      ...[...this.work.rules, ...this.work.device_rules, ...this.work.battery_rules].flatMap(rule => rule.conditions.map(condition => condition.entity)),
    ].filter(value => typeof value === "string" && value.startsWith("sensor.")))];
    if (kind === "input") return [...new Set([wallbox.request, ...this.work.permissions.map(rule => rule.entity), ...this.work.loads.map(row => row.request),
      ...[...this.work.rules, ...this.work.device_rules, ...this.work.battery_rules].flatMap(rule => rule.conditions.map(condition => condition.entity))].filter(Boolean))];
    return [...new Set([
      ...this.work.device_rules.flatMap(rule => [...rule.start, ...rule.stop].map(step => step.entity)),
      this.work.battery_cycle.mode_entity, this.work.battery_cycle.grid_charge_switch,
      wallbox.enable_switch, wallbox.current_number, ...(grid.shed_switches || []),
      ...(tariff.switches || []), ...this.work.loads.flatMap(load =>
        [load.switch, load.output, load.common_output, ...load.phases.map(row => row.output)])].filter(Boolean))];
  }

  forecasts() {
    const t = (de, en) => this.german ? de : en;
    // Migrate legacy sources only when the user edits the forecast settings.
    const data = this.config.data;
    const previous = {};
    for (const [legacy, field] of [["forecast_power_entity", "power"], ["forecast_remaining_entity", "remaining"]]) {
      if (data[legacy]) previous[field] = data[legacy];
      delete data[legacy];
    }
    const forecasts = this.work.forecasts;
    if (Object.keys(previous).length && !forecasts.length) {
      forecasts.push({id: "previous-forecast", name: t("Bestehende PV-Prognose", "Existing PV forecast"), ...previous});
    }
    const entries = this.config.forecast_solar_entries || [];
    const rows = forecasts.map(row => {
      const current = entries.find(item => item.id === row.entry);
      const available = entries.filter(item => !forecasts.some(other => other !== row && other.entry === item.id));
      const choices = [["", t("Einzelne Sensoren", "Individual sensors")], ...available.map(forecastOption)];
      if (row.entry && !current) choices.push([row.entry, t("Prognoseeintrag nicht verfügbar", "Forecast entry unavailable")]);
      const sensors = row.entry ? [] : [
        this.field(t("PV-Leistung jetzt (W oder kW)", "PV power now (W or kW)"), row, "power", "entity"),
        this.field(t("PV-Gesamtertrag heute (Wh oder kWh)", "Total energy today (Wh or kWh)"), row, "today", "entity"),
        this.field(t("PV-Restertrag heute (Wh oder kWh)", "Remaining energy today (Wh or kWh)"), row, "remaining", "entity"),
        this.field(t("PV-Ertrag morgen (Wh oder kWh)", "Energy tomorrow (Wh or kWh)"), row, "tomorrow", "entity"),
      ];
      const fields = this.fields(
        this.field("Name", row, "name"),
        this.field(t("Quelle", "Source"), row, "entry", choices, {render: true, after: entry => {
          if (!entry) return;
          for (const key of ["power", "today", "remaining", "tomorrow"]) delete row[key];
          if (!row.name || row.name === current?.title) row.name = entries.find(item => item.id === entry)?.title || "";
        }}),
        ...sensors,
      );
      const card = this.box(row.name || t("PV-Prognose", "PV forecast"), fields);
      if (current?.domain === "swiss_solar_forecast") {
        card.append(el("p", current.run_entity
          ? t("Open HEMS prüft zusätzlich das Alter des Prognoselaufs.", "Open HEMS also checks the age of the forecast run.")
          : t("Aktiviere bei Swiss Solar Forecast den Diagnosesensor «Prognoselauf», damit Open HEMS auch ältere Wetterdaten erkennt. Bis dahin gilt das Meldealter der Sensoren.",
              "Enable the forecast run diagnostic sensor in Swiss Solar Forecast to detect outdated weather data. Until then, Open HEMS checks sensor report times.")));
      }
      card.append(this.removeButton(forecasts, row, t("Entfernen", "Remove")));
      return card;
    });
    return [
      this.fields(this.field(t("Maximales Prognosealter für die Steuerung", "Maximum forecast age for control"),
        this.work, "forecast_rule_hours", Array.from({length: 12}, (_, i) => [i + 1, (i + 1) + " h"]),
        {numeric: true, default: 2})),
      el("p", t("Standard sind 2 Stunden. Ältere Tageswerte bleiben mit Warnung sichtbar, bis sie 12 Stunden alt sind. Eigene Zeitgrenzen in einzelnen Regelbedingungen haben Vorrang.",
                "The default is 2 hours. Older daily estimates remain visible with a warning until they reach 12 hours. Explicit age limits in individual conditions take precedence.")),
      el("p", t("Wähle eine Anlage aus Swiss Solar Forecast oder Forecast.Solar oder ordne einzelne Sensoren zu. Open HEMS addiert alle Quellen. Erfasse jede Dachfläche nur einmal.",
                "Select a plant from Swiss Solar Forecast or Forecast.Solar, or assign individual sensors. Open HEMS adds all sources. Include each roof plane only once.")),
      ...rows,
      this.button(t("PV-Prognose hinzufügen", "Add PV forecast"), () => this.add(forecasts, {name: ""})),
    ];
  }

  loads() {
    const cards = this.work.loads.map(load => {
      if (load.mode === "pv") return pvLoadCard(this, load);
      const boxes = [this.fields(
        this.field("Name der Last", load, "name"), this.field("Gruppe", load, "group", this.optionsForGroups()),
        this.field("Last aktiv steuern", load, "enabled", "checkbox"),
        this.field("Freigabeschalter", load, "switch", "entity", {domains: ["switch"], after: () => this.invalidate(load)}),
        this.field("Ladeanforderung / Freigabeeingang (optional)", load, "request", "entity", {domains: ["sensor", "binary_sensor", "input_boolean"]}),
        this.field("Stromvorgabe", load, "mode", [["switch", "Ein / Aus"], ["symmetric", "Symmetrisch"], ["asymmetric", "Asymmetrisch steuern"]], {
          render: true, after: () => {load.phase_confirmed = false; this.confirmations.delete(load.id);},
        }),
      )];
      if (load.mode === "symmetric") boxes.push(this.field("Gemeinsamer Strom-Sollwert", load, "common_output", "entity", {domains: ["number"]}));
      if (load.mode !== "switch") boxes.push(this.field("Mindeststrom pro aktiver Phase (A)", load, "minimum", "number", {min: 0, default: 0}));
      for (const phase of phases) {
        const row = load.phases.find(item => item.phase === phase);
        const toggle = {used: !!row};
        boxes.push(this.field("Aussenleiter " + phase.toUpperCase(), toggle, "used", "checkbox", {render: true, after: enabled => {
          this.invalidate(load);
          if (enabled) load.phases.push({phase, maximum: 6});
          else load.phases.splice(load.phases.indexOf(row), 1);
        }}));
        if (!row) continue;
        const phaseFields = [this.field("Maximaler Strom " + phase.toUpperCase() + " (A)", row, "maximum", "number", {min: 0.01})];
        if (load.mode !== "switch") phaseFields.push(this.field("Verbraucherstrom " + phase.toUpperCase(), row, "current", "entity", {after: () => this.invalidate(load)}));
        if (load.mode === "asymmetric") phaseFields.push(this.field("Strom-Sollwert " + phase.toUpperCase(), row, "output", "entity", {domains: ["number"], after: () => this.invalidate(load)}));
        boxes.push(this.fields(...phaseFields));
      }
      if (load.mode === "asymmetric") boxes.push(this.phaseConfirmation(load));
      const override = el("div", null, "actions");
      for (const [action, title] of [["on", "30 Minuten freigeben"], ["off", "30 Minuten sperren"], ["", "Handvorgabe aufheben"]]) {
        override.append(this.button(title, () => {
          if (action) {
            load.override = action;
            load.override_until = new Date(Date.now() + 30 * 60000).toISOString();
          } else {
            delete load.override;
            delete load.override_until;
          }
          this.changed();
          this.render();
        }));
      }
      if (load.override_until) override.append(el("small", "Vorgabe " + load.override + " bis " + new Date(load.override_until).toLocaleString()));
      boxes.push(this.advanced("Mindestzeiten und Handvorgabe",
        this.fields(this.field("Mindestlaufzeit (min)", load, "min_on", "number", {min: 0, default: 0}),
          this.field("Mindestpause (min)", load, "min_off", "number", {min: 0, default: 0})), override));
      boxes.push(this.removeButton(this.work.loads, load, "Last entfernen"));
      return this.box(load.name || "Neue Last", ...boxes);
    });
    const wallbox = this.config.options.wallbox;
    return [
      el("p", "Wähle Ein/Aus, einen gemeinsamen Strom-Sollwert oder unabhängige Sollwerte je Aussenleiter. Aktiviere die Laststeuerung, sobald Messpunkte und Ausgänge korrekt zugeordnet sind."),
      ...cards,
      ...(this.config.pv_dispatch_supported ? [pvButton(this)] : []),
      this.button("Last hinzufügen", () => this.add(this.work.loads, {name: "", mode: "switch", phases: []})),
      this.advanced("Bestehenden Wallbox-Regler konfigurieren",
        this.fields(
          this.field("Ladefreigabe", wallbox, "enable_switch", "entity", {domains: ["switch"]}),
          this.field("Ladeanforderung", wallbox, "request", "entity", {domains: ["binary_sensor", "input_boolean"]}),
          this.field("Gemeinsamer Ladestrom-Sollwert", wallbox, "current_number", "entity", {domains: ["number"]}),
          ...phases.map(phase => this.field("Ladestrom " + phase.toUpperCase(), wallbox, "ev_" + phase, "entity")),
          this.field("Mindestladestrom (A)", wallbox, "minimum_a", "number", {default: 6, min: 1}),
          this.field("Maximalladestrom (A)", wallbox, "maximum_a", "number", {default: 16, min: 1}),
        )),
    ];
  }

  rules() {
    if (this.config.independent_battery_rules !== true) {
      return [el("p", "Für den neuen Regeleditor muss die aktuelle Open-HEMS-Version laufen. Starte Home Assistant nach der Aktualisierung vollständig neu.")];
    }
    const result = el("div");
    result.append(el("p", this.rulePreviewText.checking));
    this.rulePreview = {result, conditions: [], battery: new Map(), revision: 0, output: null};
    const rows = this.ruleRows();
    const list = el("div");
    list.append(...rows.map((row, index) => this.ruleCard(rows, row, index, list)));
    const choice = {kind: "rules"};
    return [
      el("p", (this.hass.language || "de").startsWith("de")
        ? "Verschiebe Regeln am Griff oder mit den Pfeilen. Pro Funktion gilt die oberste passende Regel. Die Entladegrenze gilt auch bei Automatik."
        : "Drag rules by their handles or use the arrows. The first matching rule for each function wins. Automatic mode still respects the discharge floor."),
      list,
      this.box("Regel hinzufügen",
        this.field("Aktion der neuen Regel", choice, "kind", ruleTypes(this.german), {changeDraft: false}),
        this.button("Regel hinzufügen", () => this.addRule(choice.kind)),
        this.button(this.german ? "HT- und NT-Regeln anlegen" : "Add peak and off-peak rules", () => {
          for (const [level, name, target] of [
            ["high", this.german ? "Hochtarif" : "Peak", "automatic"],
            ["low", this.german ? "Niedertarif" : "Off-peak", "charge_only"],
          ]) this.addRule("battery_mode", {name, target, conditions: [{source:"tariff_level", op:"eq", value:level}]});
        })),
      this.box("Regelvorschau", el("p", this.rulePreviewText.help), result),
    ];
  }

  get rulePreviewText() {
    return (this.hass?.language || "de").startsWith("de") ? {
      true: "Erfüllt", false: "Nicht erfüllt", unknown: "Nicht auswertbar",
      checking: "Wird geprüft …", unavailable: "Die Regelvorschau ist zurzeit nicht verfügbar.",
      help: "Prüft Bedingungen und geplante Entscheidungen automatisch mit aktuellen Werten. Die Vorschau schaltet keine Geräte.",
    } : {
      true: "Met", false: "Not met", unknown: "Cannot evaluate",
      checking: "Checking …", unavailable: "The rule preview is currently unavailable.",
      help: "Checks conditions and planned decisions automatically using current values. The preview does not switch any devices.",
    };
  }

  markRuleCondition(box, draft) {
    const status = el("small", this.rulePreviewText.checking, "rule-condition-status");
    box.classList.add("rule-condition");
    box.insertBefore(status, box.children[1] || null);
    this.rulePreview.conditions.push({box, status, draft});
    return box;
  }

  scheduleRulePreview(delay = 250) {
    clearTimeout(this.rulePreviewTimer);
    if (this.rulePreview && this.isConnected) {
      this.rulePreviewTimer = setTimeout(() => this.refreshRulePreview(), delay);
    }
  }

  async refreshRulePreview() {
    const view = this.rulePreview;
    if (!view || !this.isConnected || this.rulePreviewBusy) return;
    this.rulePreviewBusy = true;
    const revision = view.revision;
    const checks = view.conditions.filter(({box}) => box.closest("details[data-rule-key]")?.open);
    const current = () => this.isConnected && this.rulePreview === view && view.revision === revision;
    const setConditions = values => {
      const labels = this.rulePreviewText;
      checks.forEach(({box, status}, index) => {
        const value = values[index];
        const result = typeof value === "boolean" ? String(value) : "unknown";
        box.dataset.result = result;
        status.textContent = labels[result];
      });
    };
    try {
      const preview = await this.hass.callWS({
        type: "open_hems/settings/preview",
        ...this.payload(),
        condition_checks: checks.map(({draft}) => draft()),
      });
      if (!current()) return;
      setConditions(preview.conditions);
      const output = JSON.stringify([preview.rows, preview.error]);
      if (output !== view.output) {
        view.output = output;
        for (const node of view.battery.values()) node.textContent = "";
        for (const row of preview.rows || []) {
          const node = view.battery.get(row.id);
          if (!node || row.reason === "device_rule_disabled") continue;
          const t = (de, en) => this.german ? de : en;
          const reasons = this.german ? reasonLabels : {...reasonLabels, ...controlReasonsEn};
          node.textContent = row.overridden_by ? t("Übersteuert durch ", "Overridden by ") + row.overridden_by
            : row.constrained_by ? t("Begrenzt durch ", "Limited by ") + row.constrained_by
            : row.action === "blocked" ? reasons[row.reason] || t("Wartet", "Waiting")
            : t("Ausgewählt", "Selected");
          if (row.morning) node.textContent = morningSummary(row.morning, this.german, true);
        }
        const issue = preview.error && this.profileError(preview);
        const message = preview.translation_key?.startsWith("morning_")
          ? this.hass.localize?.("component.open_hems.exceptions." + preview.translation_key + ".message") : "";
        const rows = preview.error ? [el("p", message || issue?.message || preview.error, "error")] : this.rulePreviewRows(preview.rows);
        if (issue) rows.push(this.profileLink(issue));
        view.result.replaceChildren(...rows);
      }
    } catch {
      if (!current()) return;
      setConditions([]);
      view.output = null;
      for (const node of view.battery.values()) node.textContent = "";
      view.result.replaceChildren(el("p", this.rulePreviewText.unavailable, "error"));
    } finally {
      this.rulePreviewBusy = false;
      this.scheduleRulePreview(current() ? 5000 : 250);
    }
  }

  rulePreviewRows(rows) {
    if (!rows.length) return [el("p", "Noch keine Regel eingerichtet.")];
    const german = (this.hass?.language || "de").startsWith("de");
    const reasons = german ? reasonLabels : {...reasonLabels, ...controlReasonsEn};
    const states = {on: german ? "Ein" : "On", off: german ? "Aus" : "Off", sequence: "Ablauf starten",
      blocked: german ? "Wartet" : "Waiting", ...Object.fromEntries(ruleTypes(german))};
    const tariffs = german ? {high:"Hochtarif", low:"Niedertarif", unknown:"Tarifstufe unbekannt"}
      : {high:"Peak tariff", low:"Off-peak tariff", unknown:"Tariff level unknown"};
    return [...rows].sort((a, b) => b.priority - a.priority).map(row => {
      const preview = el("div");
      preview.append(el("p", row.name + " · " + (states[row.action] || row.action) + " · " + (reasons[row.reason] || row.reason)));
      if (row.tariff_peak) {
        const start = row.tariff_peak.slice(0, 10).split("-");
        const date = german ? start.reverse().join(".") : start.join("-");
        preview.append(el("p", (german ? "Nächster Hochtarif" : "Next peak period") +
          " · " + date + ", " + row.tariff_peak.slice(11, 16), "tariff-peak"));
      }
      if (row.morning) preview.append(el("p", morningSummary(row.morning, german), "morning-summary"));
      if (row.dispatch) preview.append(el("p", pvSummary(row.dispatch, this.hass.language, reasons)));
      const targets = Object.entries(row.targets || {});
      if (targets.length) preview.append(el("small", targets.map(([phase, amps]) => phase.toUpperCase() + " " + amps + " A").join(" · ")));
      if (row.overridden_by) preview.append(el("small", (german ? "Übersteuert durch " : "Overridden by ") + row.overridden_by));
      if (row.constrained_by) preview.append(el("small", (german ? "Begrenzt durch " : "Limited by ") + row.constrained_by));
      if (row.effective_mode) {
        const mode = (german ? batteryModes : batteryModesEn).find(([value]) => value === row.effective_mode)?.[1];
        preview.append(el("small", (german ? "Wirksame Betriebsart · " : "Effective mode · ") + mode));
      }
      if (row.condition_issues?.length) {
        const issues = el("ul");
        issues.append(...row.condition_issues.map(issue => {
          const entity = this.hass?.states?.[issue.entity]?.attributes?.friendly_name || issue.entity;
          return el("li", [entity, reasons[issue.reason]].filter(Boolean).join(" · "));
        }));
        preview.append(issues);
      }
      if (row.battery_target) {
        const modes = german ? batteryModes : batteryModesEn;
        const target = row.battery_watts != null ? `${row.battery_target} · ${row.battery_watts} W` : modes.find(([key]) => key === row.battery_target)?.[1] || row.battery_target;
        preview.append(el("small", [tariffs[row.tariff_level], target].filter(Boolean).join(" · ")));
      }
      for (const [label, steps] of [["Start", row.steps], ["Ende", row.stop_steps]]) {
        if (!steps?.length) continue;
        const detail = steps.map(step => deviceActions[step.service][1] + " " + step.entity + (step.value === undefined ? "" : " → " + step.value));
        preview.append(el("small", label + " · " + detail.join(" → ")));
      }
      return preview;
    });
  }

  ruleRows() {
    const rows = ruleBuckets.flatMap(bucket => this.work[bucket].map(rule => ({
      bucket, rule, key: bucket + ":" + rule.id,
      priority: rule.priority ?? (bucket === "permissions" ? rulePriorityLimit : 0),
      tie: bucket === "permissions" ? 3 : bucket === "rules" && rule.action === "off" ? 1 : 0,
    })));
    return rows.sort((a, b) => b.priority - a.priority || b.tie - a.tie);
  }

  addRule(kind, values = {}) {
    const base = {name: "", enabled: false, priority: 0, conditions: []};
    const bucket = kind.startsWith("battery_") ? "battery_rules" : kind === "fronius" ? "device_rules" : kind;
    const defaults = {
      rules: {...base, action: "on"},
      device_rules: {...base, start: [{service: "set_value"}], stop: []},
      battery_mode: {...base, action: "mode"},
      battery_profile: {...base, action: "profile"},
      battery_reserve: {...base, action: "reserve", lower_soc: 35},
      battery_charge_limit: {...base, action: "charge_limit", upper_soc: 80, after_upper_soc_mode: "unchanged"},
      battery_release: {...base, action: "release", pv_release: "thresholds"},
      battery_charge_power: {...base, action: "charge_power"},
      battery_discharge_power: {...base, action: "discharge_power"},
      battery_pv_priority: {...base, action: "pv_priority", strategy: "fast", deadline: "16:00"},
      battery_dispatch: {...base, action: "dispatch", loads: []},
      permissions: {name: "", enabled: false, priority: rulePriorityLimit, state: "on"},
      fronius: {
        ...base, name: "Fronius im günstigen Tariffenster laden",
        conditions: [{source: "window", op: "eq", value: "on"}],
        start: [{service: "set_value", value: 50}, {service: "set_value", value: -200}],
        stop: [{service: "select_option", value: "automatic"}],
      },
    };
    this.add(this.work[bucket], {...defaults[kind], ...values}, id => this.openRules.add(bucket + ":" + id));
  }

  ruleCard(rows, row, index, list) {
    const {bucket, rule, key} = row;
    const card = el("article", null, "rule-item");
    const kind = bucket === "battery_rules" ? "battery_" + rule.action : bucket;
    const name = rule.name || (this.german ? "Neue Regel" : "New rule");
    const type = ruleTypes(this.german).find(([value]) => value === kind)[1];
    const title = el("span", name);
    const subtitle = el("small", type + (rule.enabled ? "" : this.german ? " · Deaktiviert" : " · Disabled"));
    const details = el("details");
    const summary = el("summary");
    details.dataset.ruleKey = key;
    details.open = this.openRules.has(key);
    summary.append(title, subtitle);
    if (bucket === "battery_rules") {
      const status = el("small", null, "battery-decision");
      summary.append(status);
      this.rulePreview.battery.set(rule.id, status);
    }
    const body = el("div", null, "rule-body");
    const build = () => {
      if (!details.open || body.childNodes.length) return;
      body.append(this.fields(
        this.field("Regelname", rule, "name", "text", {after: value => { title.textContent = value || "Neue Regel"; }}),
        this.field("Regel aktiv", rule, "enabled", "checkbox", {after: enabled => { subtitle.textContent = type + (enabled ? "" : " · Deaktiviert"); }}),
      ), ...this.ruleEditor(row));
      if (bucket === "battery_rules") body.append(this.button(this.german ? "Regel duplizieren" : "Duplicate rule", () => {
        const copy = structuredClone(rule);
        delete copy.id;
        copy.name = ((copy.name || name).slice(0, 90) + (this.german ? " (Kopie)" : " (copy)")).trim();
        copy.enabled = false;
        this.add(this.work[bucket], copy, id => this.openRules.add(bucket + ":" + id));
      }));
      body.append(this.removeButton(this.work[bucket], rule, "Regel entfernen"));
    };
    details.append(summary, body);
    build();
    details.addEventListener("toggle", () => {
      if (!details.isConnected || !details.open) return;
      build();
      this.rulePreview.revision++;
      this.scheduleRulePreview();
    });
    const grip = this.button("⠿", () => {});
    grip.className = "rule-grip";
    grip.setAttribute("aria-label", name + " · Ziehen zum Verschieben");
    grip.title = "Ziehen zum Verschieben";
    grip.tabIndex = -1;
    grip.disabled = rows.length < 2;
    grip.addEventListener("pointerdown", event => this.startListDrag(event, list, index, grip, target => this.moveRule(rows, index, target)));
    const arrows = el("div", null, "rule-arrows");
    for (const [direction, label, arrow] of [[-1, "Nach oben", "↑"], [1, "Nach unten", "↓"]]) {
      const target = index + direction;
      const button = this.button(arrow, () => this.moveRule(rows, index, target, direction));
      button.title = label;
      button.setAttribute("aria-label", name + " · " + label);
      button.dataset.direction = direction;
      button.disabled = target < 0 || target >= rows.length;
      arrows.append(button);
    }
    card.append(details, grip, arrows);
    return card;
  }

  moveRule(rows, from, to, focusDirection) {
    if (from === to) return;
    const reordered = rows.slice();
    const [moved] = reordered.splice(from, 1);
    reordered.splice(to, 0, moved);
    const priorities = priorityAfterMove(reordered, to);
    if (!priorities) return;
    for (const [index, row] of reordered.entries()) {
      if (row.priority === priorities[index]) continue;
      row.rule.priority = priorities[index];
    }
    this.changed();
    this.render();
    const details = [...this.content.querySelectorAll("details[data-rule-key]")]
      .find(node => node.dataset.ruleKey === moved.key);
    if (!details) return;
    if (focusDirection) {
      const button = details.parentElement.querySelector(`button[data-direction="${focusDirection}"]`);
      (button.disabled ? details.firstChild : button).focus({preventScroll: true});
    }
    details.firstChild.scrollIntoView({block: "nearest"});
  }

  startListDrag(event, list, origin, grip, onMove) {
    if (!event.isPrimary || event.button !== 0) return;
    event.preventDefault();
    grip.setPointerCapture(event.pointerId);
    const cards = [...list.children];
    const scroller = this.getRootNode().host;
    let target = origin;
    let y = event.clientY;
    let distance = 0;
    let frame;
    const highlight = () => {
      const destination = cards.findIndex(card => card.getBoundingClientRect().bottom >= y);
      const next = destination === -1 ? cards.length - 1 : destination;
      if (next === target) return;
      cards[target].removeAttribute("data-target");
      target = next;
      cards[target].setAttribute("data-target", "");
    };
    const scroll = () => {
      if (scroller && distance > 5) {
        const bounds = scroller.getBoundingClientRect();
        if (y < bounds.top + 50) scroller.scrollTop -= 14;
        if (y > bounds.bottom - 50) scroller.scrollTop += 14;
        highlight();
      }
      frame = requestAnimationFrame(scroll);
    };
    const move = next => {
      if (next.pointerId !== event.pointerId) return;
      y = next.clientY;
      distance = Math.max(distance, Math.abs(y - event.clientY));
      if (distance > 5) highlight();
    };
    const finish = end => {
      if (end.pointerId !== event.pointerId) return;
      if (end.type === "pointerup") move(end);
      cleanup();
      if (end.type === "pointerup" && distance > 5) onMove(target);
    };
    const cleanup = () => {
      cancelAnimationFrame(frame);
      cards[target].removeAttribute("data-target");
      grip.removeEventListener("pointermove", move);
      for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) grip.removeEventListener(type, finish);
      if (grip.hasPointerCapture(event.pointerId)) grip.releasePointerCapture(event.pointerId);
      this.cancelRuleDrag = null;
    };
    this.cancelRuleDrag = cleanup;
    cards[origin].setAttribute("data-target", "");
    grip.addEventListener("pointermove", move);
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) grip.addEventListener(type, finish);
    frame = requestAnimationFrame(scroll);
  }

  ruleEditor({bucket, rule}) {
    if (bucket === "permissions") {
      return [
        el("p", (this.hass.language || "de").startsWith("de")
          ? "Fehlt die Freigabe, pausieren die darunterstehenden Regeln. Das optionale Meldealter ist für Eingänge mit regelmässigen Aktualisierungen."
          : "A missing permission pauses the rules below it. Set a maximum age only for inputs that report regularly."),
        this.markRuleCondition(this.box("Bedingung", this.fields(
          this.field("Eingang", rule, "entity", "entity", {domains: binaryDomains, after: () => this.updateConditionValues()}),
          this.field("Erforderlicher Zustand", rule, "state", [["on", "Aktiv"], ["off", "Inaktiv"]], {default: "on"}),
          this.field("Maximales Meldealter (s)", rule, "max_age", "number", {min: 1, max: 86400}),
        ), this.conditionReadout(rule)), () => ({
          source: "permission", entity: rule.entity, state: rule.state, max_age: rule.max_age,
        })),
      ];
    }
    const conditions = this.conditionsEditor(rule);
    if (bucket === "rules") {
      const targets = [["", "Last auswählen"], ...this.work.loads.filter(load => load.mode !== "pv").map(load => [load.id, load.name])];
      if (this.config.options.wallbox.enable_switch && this.config.wallbox_rule_target) {
        targets.push([this.config.wallbox_rule_target, "Ladestation"]);
      }
      return [this.fields(
        this.field("Last", rule, "load", targets),
        this.field("Aktion", rule, "action", [["on", "Einschalten"], ["off", "Ausschalten"]]),
      ), conditions];
    }
    if (bucket === "device_rules") {
      return [
        this.field("Gerätegruppe", rule, "group", this.optionsForGroups()),
        conditions,
        this.sequence(rule.start, "Beim Start"), this.sequence(rule.stop, "Beim Ende (optional)"),
      ];
    }
    return [...this.batteryRule(rule), ...this.batteryWindow(rule), conditions];
  }

  conditionsEditor(owner, group = false, rule = owner) {
    const append = condition => {
      owner.conditions.push(condition);
      this.changed();
      this.render();
    };
    const add = this.button("Bedingung hinzufügen", () => append({source: "entity", op: "eq", value: ""}));
    add.disabled = owner.conditions.length >= 12;
    const actions = el("div", null, "actions");
    actions.append(add);
    if (!group) {
      const groups = this.button("Bedingungsgruppe hinzufügen", () => append({
        source: "group", logic: "all", conditions: [{source: "entity", op: "eq", value: ""}],
      }));
      groups.disabled = add.disabled;
      actions.append(groups);
    }
    if (group) actions.append(this.removeButton(group, owner, "Gruppe entfernen"));
    const box = this.box(group ? "Bedingungsgruppe" : "Bedingungen",
      ...(owner.conditions.length ? [this.field("Logik", owner, "logic", conditionLogic, {default: "all"})]
        : [el("small", rule.tariff_window || rule.start_time
          ? (this.german ? "Ohne weitere Bedingung gilt die Regel im ganzen Zeitfenster." : "With no further conditions the rule applies throughout this window.")
          : (this.german ? "Ohne Bedingung gilt die Regel jederzeit." : "With no conditions this rule always applies."))]),
      ...owner.conditions.map(condition => condition.source === "group"
        ? this.conditionsEditor(condition, owner.conditions, rule)
        : this.conditionEditor(owner.conditions, condition, !group || owner.conditions.length > 1, rule)),
      actions);
    return group ? this.markRuleCondition(box, () => ({...owner, morning_start:rule.morning_start})) : box;
  }

  conditionEditor(list, condition, removable, rule) {
    const source = condition.source;
    // These shortcuts select ordinary HA sensors from the active installation.
    // Keep existing conditions and portable backups in the same entity format.
    const estimates = this.config.rule_estimate_entities || {};
    const names = this.german
      ? {
        base_load: "Grundlast (W)",
        load_profile: "Verbrauchsprofil aktueller Block (W)",
        runtime_now: "Restlaufzeit bei aktueller Last (h)",
        runtime_base: "Restlaufzeit bei Grundlast (h)",
        runtime_profile: "Restlaufzeit nach 7-Tage-Profil (h)",
        runtime_island: "Restlaufzeit bei Notstromverbrauch (h)",
        island_budget: "Verbrauchsbudget im Inselbetrieb (W)",
        island_margin: "Spielraum im Inselbetrieb (W)",
        runtime_dynamic: "Dynamische Akkurestlaufzeit (h)",
        runtime_current: "Restlaufzeit bei momentaner Last inkl. Notstrom (h)",
        battery_energy: "Batterieenergie über Reserve (kWh)",
        runtime_pv_energy: "PV-Erzeugung bis zur Reserve DC (kWh)",
        runtime_reserve_soc: "Reserve-SOC der Schätzung (%)",
        battery_efficiency: "Batteriewirkungsgrad je Richtung (%)",
        inverter_efficiency: "Angerechneter Wechselrichterwirkungsgrad (%)",
        inverter_measured_efficiency: "Gemessener Wechselrichterwirkungsgrad (%)",
        inverter_loss: "Gemessene Wechselrichterverluste (W)",
        profile_progress: "Lernfortschritt Verbrauchsprofil (%)",
        capacity_progress: "Fortschritt Kapazitätsmessung (%)",
        learned_capacity: "Hochgerechnete Batteriekapazität (kWh)",
        active_min_soc: "Wirksamer Mindest-SOC (%)",
        morning_available: "Verfügbare Energie über Morgenreserve (kWh)",
        island_average: "Mittlerer Notstromverbrauch (W)",
        island_current: "Aktueller Notstromverbrauch (W)",
        island_progress: "Messfortschritt Notstromverbrauch (%)",
        island_remaining_w: "Wechselrichterreserve gesamt (W)",
        island_symmetric_a: "Symmetrische Wechselrichterreserve je Phase (A)",
        island_remaining_l1: "Wechselrichterreserve L1 (A)",
        island_remaining_l2: "Wechselrichterreserve L2 (A)",
        island_remaining_l3: "Wechselrichterreserve L3 (A)",
      }
      : {
        base_load: "Baseload (W)",
        load_profile: "Current profile block (W)",
        runtime_now: "Runtime at current load (h)",
        runtime_base: "Runtime at baseload (h)",
        runtime_profile: "Runtime by 7-day profile (h)",
        runtime_island: "Runtime at backup demand (h)",
        island_budget: "Island consumption budget (W)",
        island_margin: "Island budget margin (W)",
        runtime_dynamic: "Dynamic battery runtime (h)",
        runtime_current: "Runtime at current load including backup (h)",
        battery_energy: "Battery energy above reserve (kWh)",
        runtime_pv_energy: "DC solar generation to reserve (kWh)",
        runtime_reserve_soc: "Runtime reserve SOC (%)",
        battery_efficiency: "Battery efficiency per direction (%)",
        inverter_efficiency: "Applied inverter efficiency (%)",
        inverter_measured_efficiency: "Measured inverter efficiency (%)",
        inverter_loss: "Measured inverter losses (W)",
        profile_progress: "Consumption profile progress (%)",
        capacity_progress: "Capacity measurement progress (%)",
        learned_capacity: "Extrapolated battery capacity (kWh)",
        active_min_soc: "Effective minimum SOC (%)",
        morning_available: "Energy above morning reserve (kWh)",
        island_average: "Average backup demand (W)",
        island_current: "Current backup demand (W)",
        island_progress: "Backup demand measurement progress (%)",
        island_remaining_w: "Total inverter headroom (W)",
        island_symmetric_a: "Balanced inverter headroom per phase (A)",
        island_remaining_l1: "Inverter headroom L1 (A)",
        island_remaining_l2: "Inverter headroom L2 (A)",
        island_remaining_l3: "Inverter headroom L3 (A)",
      };
    const shortcuts = Object.entries(estimates).map(([key, id]) => {
      // HA can expose a user-selected unit for numeric comparisons.
      const unit = this.hass.states[id]?.attributes?.unit_of_measurement;
      const name = names[key] || id;
      return [key, unit ? name.replace(/\([^()]+\)$/, () => "(" + unit + ")") : name];
    });
    if (rule.morning_start !== undefined || ["morning_kwh", "morning_peak_kw"].includes(source)) {
      shortcuts.push(
        ["morning_kwh", this.german ? "PV-Ertrag am Zieltag (kWh)" : "Target day solar energy (kWh)"],
        ["morning_peak_kw", this.german ? "PV-Spitzenleistung am Zieltag (kW)" : "Target day peak solar power (kW)"],
      );
    }
    const selected = source === "entity" && !condition.attribute
      ? Object.keys(estimates).find(key => estimates[key] === condition.entity) : null;
    const choices = [...conditionSources.slice(0, 2), ...shortcuts, ...conditionSources.slice(2)];
    const fields = [this.field(this.german ? "Quelle" : "Source", {source: selected || source}, "source", choices, {render: true, after: next => {
      condition.source = estimates[next] ? "entity" : next;
      for (const key of ["entity", "attribute", "max_age", "end_time", "calculation", "operands"]) delete condition[key];
      if (estimates[next]) condition.entity = estimates[next];
      condition.op = "eq";
      condition.value = {supply:"island", window: "on", tariff_level: "low", time: "00:00", time_range: "00:00", weekday: []}[next] ?? "";
      if (next === "calculation") {
        condition.calculation = "sum";
        condition.operands = [{}, {}];
      }
    }})];
    if (source === "entity") fields.push(this.conditionEntity(condition), this.conditionReadout(condition));
    if (source === "calculation") fields.push(this.calculationEditor(condition));
    if (source === "weekday") {
      const weekdays = el("div", null, "rule-days");
      weekdays.append(...days.map((day, index) => this.field(day, {selected: condition.value.includes(index)}, "selected", "checkbox", {
        after: checked => { condition.value = checked ? [...condition.value, index] : condition.value.filter(value => value !== index); },
      })));
      fields.push(weekdays);
    } else if (source === "time_range") {
      fields.push(this.fields(this.field("Von", condition, "value", "time", {keepEmpty: true}), this.field("Bis", condition, "end_time", "time")));
    } else {
      const types = {
        supply: [["island","Inselbetrieb"],["grid","Netzbetrieb"],["uncertain","Versorgung unklar"]],
        window: [["on", "Aktiv"], ["off", "Inaktiv"]],
        tariff_level: [["high", "Hochtarif"], ["low", "Niedertarif"]],
        price: "number", calculation: "number", time: "time",
        morning_kwh: "number", morning_peak_kw: "number",
      };
      fields.push(this.fields(
        this.field("Vergleich", condition, "op", ["window", "tariff_level","supply"].includes(source) ? comparisons.slice(0, 2) : comparisons),
        this.field("Vergleichswert", condition, "value", types[source] || "text", {keepEmpty: true}),
      ));
    }
    return this.markRuleCondition(
      this.box("Bedingung", ...fields, ...(removable ? [this.removeButton(list, condition, "Bedingung entfernen")] : [])),
      () => ({...condition, morning_start:rule.morning_start}),
    );
  }

  conditionEntity(operand) {
    const entity = this.field("Entität", operand, "entity", "entity", {domains: [], render: true, after: () => {
      delete operand.attribute;
      delete operand.max_age;
    }});
    if (!operand.entity) return entity;
    const attributes = this.hass?.states?.[operand.entity]?.attributes || {};
    const keys = new Set(Object.keys(attributes).filter(key => ["number", "string", "boolean"].includes(typeof attributes[key])));
    if (operand.attribute) keys.add(operand.attribute);
    const attribute = this.field("Wertquelle", operand, "attribute", [["", "Zustand der Entität"], ...[...keys].sort().map(key => [key, key])],
      {after: () => this.updateConditionValues()});
    const maxAge = this.defaultConditionAge(operand.entity);
    const age = this.field("Maximales Meldealter (s)", operand, "max_age", "number", {
      min: 1, max: 86400, after: () => this.updateConditionValues(),
    });
    if (maxAge != null) age.querySelector("input").placeholder = maxAge;
    return this.fields(entity, attribute, age);
  }

  calculationEditor(condition) {
    const add = this.button("Entität hinzufügen", () => {
      condition.operands.push({});
      this.changed();
      this.render();
    });
    add.disabled = condition.operands.length >= 12;
    return this.box("Berechnung",
      this.field("Rechenart", condition, "calculation", calculations, {after: () => this.updateConditionValues()}),
      ...condition.operands.map((operand, index) => {
        const remove = this.removeButton(condition.operands, operand, "Entität entfernen");
        remove.disabled = condition.operands.length <= 2;
        return this.box("Wert " + (index + 1), this.conditionEntity(operand), this.conditionReadout(operand), remove);
      }), add, this.conditionReadout(condition, true));
  }

  conditionReadout(row, calculation = false) {
    const node = el("small", null, "rule-readout");
    this.conditionReadouts.push({row, node, calculation});
    this.updateConditionValue({row, node, calculation});
    return node;
  }

  defaultConditionAge(entity) {
    if (!entity.startsWith("sensor.")) return null;
    return this.config.rule_forecast_entities?.includes(entity)
      ? (this.work.forecast_rule_hours * 3600 || this.config.rule_forecast_age_seconds) : this.config.rule_sample_age_seconds;
  }

  reportedConditionAt(entity, state) {
    const reported = Date.parse(state.last_reported);
    if (Number.isFinite(reported)) return reported;
    const entry = this.entries?.find(value => value.entry === this.entry);
    const point = Object.values(entry?.groups ?? {}).flat().find(row => row.entity === entity);
    const fromOverview = Date.parse(point?.reported_at);
    const updated = Date.parse(state.last_updated);
    return Number.isFinite(fromOverview) && Number.isFinite(updated)
      ? Math.max(fromOverview, updated) : fromOverview;
  }

  currentConditionValue(row) {
    if (!row.entity) return {status: "Entität auswählen"};
    const state = this.hass?.states?.[row.entity];
    if (!state || ["unknown", "unavailable"].includes(state.state)) return {status: "Nicht verfügbar"};
    const value = row.attribute ? state.attributes?.[row.attribute] : state.state;
    const unit = row.attribute ? "" : state.attributes?.unit_of_measurement || "";
    if (!["number", "string", "boolean"].includes(typeof value)) return {status: "Wert fehlt"};
    const maxAge = row.max_age ?? this.defaultConditionAge(row.entity);
    const age = (Date.now() - this.reportedConditionAt(row.entity, state)) / 1000;
    const run = this.config.rule_forecast_runs?.[row.entity];
    const runAge = run ? (Date.now() - Date.parse(this.hass.states[run]?.state)) / 1000 : 0;
    return {value, unit, stale: maxAge != null && (age > maxAge || !Number.isFinite(runAge) || runAge < 0 || runAge > maxAge)};
  }

  updateConditionValues() {
    for (const readout of this.conditionReadouts) this.updateConditionValue(readout);
  }

  updateConditionValue({row, node, calculation}) {
    let text;
    if (calculation) {
      text = "Ergebnis · " + this.calculationValue(row);
    } else {
      const {value, unit, stale, status} = this.currentConditionValue(row);
      const inputs = this.work.points;
      const inverted = !row.attribute && inputs.some(point => point.kind === "input" && point.entity === row.entity && point.active_on === false);
      const logical = inverted && ["on", "off"].includes(value) ? (value === "off" ? " · logisch aktiv" : " · logisch inaktiv") : "";
      text = "Aktueller Wert · " + (status ?? (value + (unit ? " " + unit : "") + logical + (stale ? " · veraltet" : "")));
    }
    if (node.textContent !== text) node.textContent = text;
  }

  calculationValue(row) {
    const units = this.config.rule_calculation_units ?? {};
    const samples = row.operands.map(operand => this.currentConditionValue(operand));
    const normalized = [];
    for (const sample of samples) {
      const value = finiteNumber(sample.value);
      if (sample.status || sample.stale || value === null) return "Aktuelle Zahlenwerte fehlen";
      const [unit, factor] = Object.hasOwn(units, sample.unit) ? units[sample.unit] : [sample.unit, 1];
      normalized.push({value: value * factor, unit});
    }
    const [first, ...rest] = normalized;
    const product = row.calculation === "product";
    const quotient = row.calculation === "quotient";
    if (!product && !quotient && rest.some(item => item.unit !== first.unit)) return "Unterschiedliche Einheiten";
    if (quotient && rest.some(item => item.value === 0)) return "Division durch null";
    const values = normalized.map(item => item.value);
    const sum = items => items.reduce((total, value) => total + value, 0);
    const operations = {
      sum: () => sum(values),
      difference: () => first.value - sum(values.slice(1)),
      average: () => sum(values) / values.length,
      min: () => Math.min(...values),
      max: () => Math.max(...values),
      product: () => values.reduce((total, value) => total * value, 1),
      quotient: () => values.slice(1).reduce((total, value) => total / value, first.value),
    };
    const value = operations[row.calculation]();
    if (!Number.isFinite(value)) return "Ergebnis ausserhalb des Zahlenbereichs";
    const denominator = rest.map(item => item.unit).filter(Boolean);
    const unit = product ? normalized.map(item => item.unit).filter(Boolean).join(" × ")
      : quotient && denominator.length ? (denominator.length === 1 && denominator[0] === first.unit ? "" : (first.unit || "1") + " / " + denominator.join(" / "))
        : first.unit;
    const formatted = new Intl.NumberFormat("de-CH", {maximumSignificantDigits: 12}).format(value);
    return formatted + (unit ? " " + unit : "");
  }

  sequence(steps, heading) {
    const rows = steps.map((step, index) => {
      const type = deviceActions[step.service];
      const state = this.hass.states?.[step.entity];
      const fields = [
        this.field("Aktion", step, "service", Object.entries(deviceActions).map(([key, target]) => [key, target[1]]), {
          render: true, after: () => { delete step.entity; delete step.value; },
        }),
        this.field("Zielentität", step, "entity", "entity", {
          domains: [type[0]],
          after: () => {
            const selected = this.hass.states?.[step.entity];
            if (step.service === "select_option" && selected?.attributes?.options?.includes(step.value) === false) {
              delete step.value;
            }
          },
          render: true, event: "change",
        }),
      ];
      if (step.service === "set_value") {
        const unit = state?.attributes?.unit_of_measurement;
        fields.push(this.field(unit ? "Wert (" + unit + ")" : "Wert", step, "value", "number"));
      } else if (step.service === "select_option") {
        const options = state?.attributes?.options;
        const choices = options?.length
          ? [["", "Auswahl treffen"], ...options.map(value => [value, this.hass.formatEntityState?.(state, value) || value])]
          : "text";
        fields.push(this.field("Option", step, "value", choices));
      }
      const actions = el("div", null, "actions");
      for (const [offset, label] of [[-1, "Nach oben"], [1, "Nach unten"]]) {
        const move = this.button(label, () => {
          const to = index + offset;
          [steps[index], steps[to]] = [steps[to], steps[index]];
          this.changed();
          this.render();
        });
        move.disabled = !steps[index + offset];
        actions.append(move);
      }
      actions.append(this.removeButton(steps, step, "Aktion entfernen"));
      return this.box("Aktion " + (index + 1), this.fields(...fields), actions);
    });
    return this.box(heading, ...rows, this.button("Aktion hinzufügen", () => {
      steps.push({service: "set_value"});
      this.changed();
      this.render();
    }));
  }

  useFixedWindow(rule, reserve) {
    delete rule.tariff_window;
    const saved = this.fixedWindows.get(rule);
    const window = rule.conditions.find(c => c.source === "time_range" && c.value > c.end_time);
    if (saved?.start_time) rule.start_time = saved.start_time;
    if (saved?.end_time) rule.end_time = saved.end_time;
    if (reserve) {
      rule.start_time ||= window?.value || "21:00";
      rule.end_time ||= window?.end_time || "06:00";
      rule.morning_start = saved?.morning_start || "07:00";
    }
    this.fixedWindows.delete(rule);
  }

  batteryWindow(rule) {
    const t = (de, en) => this.german ? de : en;
    const night = rule.morning_start !== undefined;
    const choices = [
      ["time", t("Feste Uhrzeiten", "Fixed times")],
      ["low", t("Tarifwechsel · NT → HT", "Tariff · Off-peak to peak")],
    ];
    if (!night) choices.push(["high", t("Tarifwechsel · HT → NT", "Tariff · Peak to off-peak")]);
    const mode = {source: rule.tariff_window || "time"};
    const selector = this.field(t("Zeitfenster", "Time window"), mode, "source", choices, {
      render:true, after: value => {
        if (value === "time") {
          this.useFixedWindow(rule, night);
          return;
        }
        // Remember manual edits only while editing. Save exactly one schedule.
        if (!rule.tariff_window) this.fixedWindows.set(rule, {
          start_time:rule.start_time, end_time:rule.end_time, morning_start:rule.morning_start,
        });
        delete rule.start_time;
        delete rule.end_time;
        rule.tariff_window = value;
        if (night) rule.morning_start = "tariff";
      },
    });
    if (rule.tariff_window) return [selector];
    const times = [
      this.field(night ? t("Nachtfreigabe von", "Night discharge from") : t("Von (optional)", "From (optional)"), rule, "start_time", "time", {required:night}),
      this.field(night ? t("Nachtfreigabe bis", "Night discharge until") : t("Bis (optional)", "Until (optional)"), rule, "end_time", "time", {required:night}),
    ];
    if (night) times.push(this.field(t("Beginn des Hochtarifs", "Start of peak hours"), rule, "morning_start", "time",
      {required:true, keepEmpty:true}));
    return [selector, this.fields(...times)];
  }

  morningSettings(rule) {
    if (!["automatic", "discharge_only"].includes(rule.target)) return [];
    const t = (de, en) => this.german ? de : en;
    const option = {enabled: rule.morning_start !== undefined};
    const title = t("Morgenreserve für den Hochtarif", "Morning reserve for peak hours");
    const toggle = this.field(title, option, "enabled", "checkbox", {render:true, after: checked => {
      if (!checked) delete rule.morning_start;
      else if (rule.tariff_window) rule.morning_start = "tariff";
      else this.useFixedWindow(rule, true);
    }});
    toggle.querySelector("input").disabled = rule.tariff_window === "high";
    const row = el("div", null, "reserve-option");
    row.append(toggle, this.infoButton(title, this.german ? [
      ["Woher kommt der Mindest-SOC?", "Er stammt aus der obersten aktuell passenden Regel «Batterie-Entladegrenze». Open HEMS liest den Mindest-SOC des Wechselrichters nicht aus."],
      ["Wie viel bleibt im Akku?", "Zusätzlich zum Mindest-SOC bleibt die volle Grundlast ab HT-Beginn reserviert, bis die PV sie laut Prognose deckt. Bei 500 W von 07:00 bis 11:00 sind das 2 kWh. Frühere PV-Erträge bleiben als Puffer."],
      ["Wann darf der Akku entladen?", "Wähle feste Uhrzeiten oder die Zeit vom Beginn des Niedertarifs (NT) bis zum nächsten Hochtarif (HT). Das kann auch das ganze Wochenende sein."],
      ["Welche Prognose gilt?", "Wähle als Bedingung den PV-Ertrag (kWh) oder die PV-Spitzenleistung (kW) am Zieltag. Das ist der Tag, an dem der HT beginnt. Er bleibt über Mitternacht gleich."],
      ["Wann bleibt die Entladung gesperrt?", "Fehlen Entladegrenze, Kapazität, aktueller SOC, Grundlast, ein eindeutiger HT-Beginn oder eine ausreichende PV-Stundenprognose, gibt die Regel keine Energie frei."],
    ] : [
      ["Where does minimum SOC come from?", "Open HEMS uses the highest-priority matching battery discharge floor rule. It does not read minimum SOC from the inverter."],
      ["How much energy is reserved?", "The full baseload from the start of peak hours to the first hour of sufficient solar generation is added to the discharge floor. At 500 W from 07:00 to 11:00 this adds 2 kWh. Earlier generation is a buffer."],
      ["When is discharge allowed?", "Choose fixed times or the interval from the start of off-peak to the next actual start of peak hours, even across a long weekend."],
      ["Which forecast applies?", "You can use solar energy (kWh) or peak solar power (kW) on the target day as a condition. The target is the day peak hours start. It stays the same across midnight."],
      ["When is discharge blocked?", "This rule only releases energy above the reserve. It needs an active discharge floor, capacity, current baseload and SOC, and sufficient hourly solar generation. Tariff mode also requires a confirmed start of peak hours."],
    ]));
    return [row];
  }

  batteryRule(rule) {
    const t = (de, en) => this.german ? de : en;
    const modes = this.german ? batteryModes : batteryModesEn;
    const field = (label, key, type, options) => this.field(label, rule, key, type, options);
    const hint = (de, en) => el("p", t(de, en));
    const unchanged = ["unchanged", t("Betriebsartregeln folgen", "Follow mode rules")];
    const profiles = (this.work.battery_cycle.discharge_profiles || []).map(profile => [profile.id, profile.name + " · " + profile.watts + " W"]);
    const choose = ["", t("Auswählen", "Select")];
    switch (rule.action) {
      case "mode":
        return [field(t("Betriebsart", "Mode"), "target", [choose, ...modes], {
          render: true, after: value => {
            if (!["automatic", "discharge_only"].includes(value)) delete rule.morning_start;
          },
        }),
          hint("Automatik erlaubt PV-Laden und Entladen. Nur Laden sperrt die Entladung. Die Netzladung bleibt aus.",
            "Automatic allows solar charging and discharging. Charge only blocks discharge. Grid charging stays off."),
          ...this.morningSettings(rule)];
      case "profile":
        return [field(t("Entladeprofil", "Discharge profile"), "target", [choose, ...profiles]),
          hint("Wirkt bei «Nur Entladen». Profil und Entladeleistung teilen sich die Priorität.",
            "Applies in Discharge only. Profiles and discharge power compete for the same limit.")];
      case "reserve":
        return [field(t("Untere SOC-Grenze (%)", "Lower SOC limit (%)"), "lower_soc", "number", {min:0, max:100}),
          hint("An und unter dieser Grenze bleibt die Entladung gesperrt. Die PV-Ladung bleibt möglich.",
            "At or below this level discharge is blocked. Solar charging is still possible.")];
      case "charge_limit":
        return [this.fields(
          field(t("Laden bis (%)", "Charge to (%)"), "upper_soc", "number", {min:0, max:100}),
          field(t("Bis zur Ladegrenze", "Before the target"), "before_upper_soc_mode", [unchanged, modes[2]], {default:"unchanged"}),
          field(t("Betriebsart nach der Ladegrenze", "Mode after the target"), "after_upper_soc_mode", [unchanged, ...modes], {default:"unchanged"}),
        ), hint("Das Ziel gilt auch für die PV-Ladepriorität. Bei aktiver Entladegrenze startet die nächste Ladephase dort. Automatik kann über das Ziel hinaus laden.",
          "Solar charging priority uses this target. A discharge floor starts the next charge phase. Automatic may charge beyond the target.")];
      case "charge_power":
      case "discharge_power":
        return [field(rule.action === "charge_power" ? t("Maximale Ladeleistung (W)", "Maximum charge power (W)") :
          t("Maximale Entladeleistung (W)", "Maximum discharge power (W)"), "watts", "number", {min:1,max:1000000}),
          hint("Begrenzt die Leistung in der erlaubten Richtung. Fehlt die Fronius-Rückmeldung, fordert Open HEMS Halten an.",
            "Caps power in the permitted direction. Missing Fronius feedback requests Hold.")];
      case "release":
        return [field(t("PV-Freigabe", "Solar permission"), "pv_release", [
          ["thresholds", t("Nach PV-Schwellen", "Solar thresholds")],
          ["none", t("Ohne zusätzliche Freigabe", "No additional condition")],
        ], {default:"thresholds",render:true}), ...(rule.pv_release === "none" ? [] : [
          this.fields(
            field(t("Mindest-PV-Überschuss (W)", "Minimum solar surplus (W)"), "min_surplus_w", "number", {min:1}),
            field(t("Mindest-PV-Leistung (W)", "Minimum solar power (W)"), "min_pv_w", "number", {min:1}),
            field(t("Schwellen verknüpfen", "Combine thresholds"), "combination", [
              ["all", t("Beide (UND)", "Both (AND)")], ["any", t("Mindestens eine (ODER)", "At least one (OR)")],
            ], {default:"all"}),
            field(t("PV-Freigabe stabil für (s)", "Condition sustained for (s)"), "stability_seconds", "number", {default:30,min:0,max:3600})),
          field(t("Nur während der Ladephase prüfen", "Only check during the charging phase"), "charge_phase_only", "checkbox"),
          hint("Gib mindestens eine Schwelle ein. Für den Überschuss braucht es auch Netz- und Batterieleistung.",
            "Enter at least one threshold. Surplus also requires grid and battery power readings."),
        ])];
      default:
        return [pvRule(this, rule)];
    }
  }

  batteryCycle() {
    const cycle = this.work.battery_cycle;
    const t = (de, en) => this.german ? de : en;
    return [
      this.box(t("Fronius-Anbindung", "Fronius connection"),
        this.fields(
          this.field(t("Fronius Betriebsart", "Fronius operating mode"), cycle, "mode_entity", "entity", {domains: ["select"]}),
          this.field(t("Fronius Netzladefreigabe", "Fronius grid charging permission"), cycle, "grid_charge_switch", "entity", {domains: ["switch"]}),
        ),
        el("p", t("Open HEMS schaltet «Netzladen erlauben» aus und wartet vor der Ladefreigabe auf die Bestätigung von Fronius.",
          "Open HEMS switches off grid charging and waits for Fronius to confirm before allowing the battery to charge.")),
        this.button(t("Zu den Batterieregeln", "Go to battery rules"), async () => {
          if (!await this.openSection("rules")) return;
          const node = this.content.querySelector('[data-rule-key^="battery_rules:"] summary') ||
            this.content.querySelector('[aria-label="Aktion der neuen Regel"]');
          node?.focus();
        }),
      ),
      this.box(t("Batteriedaten für die PV-Planung", "Battery ratings for solar planning"),
        this.fields(
          this.field(t("Nutzbare Batteriekapazität (kWh)", "Usable capacity (kWh)"), cycle, "capacity_kwh", "number", {min:0.1,max:10000}),
          this.field(t("Maximale Ladeleistung laut Datenblatt (W)", "Rated charge power (W)"), cycle, "charge_w", "number", {min:1,max:1000000})),
        el("p", t("Die Kapazität gilt für Morgenreserve und PV-Ladepriorität. Eine Leistungsbegrenzung richtest du unter Regeln ein.",
          "Capacity is used for morning reserve and solar priority. Configure actual power limits under Rules."))),
      autonomySettings(this),
      this.config.battery_rules_supported === true ? this.box(this.german ? "Entladeprofile" : "Discharge profiles",
        el("p", this.german
          ? "Gib pro Profil einen Namen und die maximale Entladeleistung ein. Nach dem Speichern kannst du es unter Regeln auswählen."
          : "Enter a name and maximum discharge power for each profile. Save it before selecting it under Rules."),
        ...(cycle.discharge_profiles || []).map((profile, index) => this.box(
          [this.german ? `Entladeprofil ${index + 1}` : `Discharge profile ${index + 1}`, profile.name].filter(Boolean).join(" · "),
          this.fields(
            this.field(this.german ? "Profilname" : "Profile name", profile, "name", "text",
              {id: `profile-${index + 1}-name`, required: true}),
            this.field(this.german ? "Maximale Entladeleistung (W)" : "Maximum discharge power (W)", profile, "watts", "number",
              {id: `profile-${index + 1}-watts`, required: true, min: 1, max: 1000000}),
          ), this.removeButton(cycle.discharge_profiles, profile, this.german ? "Entladeprofil entfernen" : "Remove discharge profile"))),
        this.button(this.german ? "Entladeprofil hinzufügen" : "Add discharge profile", () => this.add(cycle.discharge_profiles ||= [], {name: ""})),
      ) : this.box("Entladeprofile",
        el("p", batteryRulesUnavailable),
      ),
    ];
  }

  efficiency() {
    if (this.config.formulas_supported !== true) {
      return [el("p", "Der laufende Open-HEMS-Stand unterstützt freie Formeln noch nicht. Starte Home Assistant nach dem Update neu.")];
    }
    const buttons = el("div", null, "actions");
    buttons.append(this.button(this.german ? "Formel hinzufügen" : "Add formula", () =>
      this.add(this.work.formulas, {name:this.german ? "Neue Formel" : "New formula", tokens:[]})));
    if (this.config.formula_readouts && this.config.data.battery_power_entity) {
      const preset = this.button(this.german ? "Batteriezyklus hinzufügen" : "Add battery cycle", () =>
        this.add(this.work.formulas, batteryFormula(this.config.data, this.german)));
      buttons.append(preset);
    }
    return [...this.work.formulas.map(formula => this.formulaEditor(formula)), buttons];
  }

  updateMeasurementReadouts(readouts) {
    if (JSON.stringify(this.config.formula_readouts) === JSON.stringify(readouts)) return;
    this.config.formula_readouts = readouts;
    this.savedConfig.formula_readouts = readouts;
    for (const refresh of this.formulaReadouts) refresh();
  }

  formulaEditor(formula) {
    const t = (de, en) => this.german ? de : en;
    const methods = methodOptions(this.german);
    const status = el("small", null, "formula-status");
    const counters = el("div", null, "soc-counters");
    const list = el("ol", null, "formula-blocks");
    const expression = el("div", null, "formula-expression");
    const numbers = el("small", null, "formula-numbers");
    const value = el("output", null, "formula-value");
    value.setAttribute("aria-live", "polite");
    const readings = new Map();
    const update = () => this.updateFormula({formula, expression, numbers, value, readings, status, counters});
    this.formulaReadouts.push(update);
    const move = (from, to, direction) => {
      if (from === to || to < 0 || to >= formula.tokens.length) return;
      formula.tokens.splice(to, 0, ...formula.tokens.splice(from, 1));
      this.changed();
      this.render();
      const row = this.content.querySelector(`[data-formula-id="${formula.id}"]`)?.querySelectorAll("li")[to];
      if (direction && row) {
        const arrow = row.querySelector(`[data-direction="${direction}"]`);
        (arrow.disabled ? row.querySelector(".rule-grip") : arrow).focus({preventScroll:true});
      }
      row?.scrollIntoView({block:"nearest"});
    };
    for (const [index, token] of formula.tokens.entries()) {
      const row = el("li", null, "formula-block");
      const label = formulaTokenName(token, this.hass);
      const grip = this.button("⠿", () => {});
      grip.className = "rule-grip";
      grip.setAttribute("aria-label", label + t(" ziehen", " · Drag"));
      grip.disabled = formula.tokens.length < 2;
      grip.addEventListener("pointerdown", event => this.startListDrag(event, list, index, grip, target => move(index, target)));
      const content = token.kind === "entity"
        ? this.field(t("Entität", "Entity"), token, "entity", "entity", {domains:[], after:entity => {
          if (formula.window && entity && !token.measurement) {
            token.measurement = defaultMethod(this.hass, entity);
            this.render();
          } else update();
        }})
        : token.kind === "number"
          ? this.field(t("Zahl", "Number"), token, "value", "number", {after:update})
          : el("strong", formulaSigns[token.value]);
      const reading = el("small", null, "formula-reading");
      if (token.kind === "entity") readings.set(token, reading);
      const actions = el("div", null, "formula-row-actions");
      for (const [dir, icon, title] of [[-1,"↑",t("Nach oben", "Move up")],[1,"↓",t("Nach unten", "Move down")]]) {
        const button = this.button(icon, () => move(index, index + dir, dir));
        button.title = title;
        button.setAttribute("aria-label", title + " · " + label);
        button.dataset.direction = dir;
        button.disabled = index + dir < 0 || index + dir >= formula.tokens.length;
        actions.append(button);
      }
      const remove = this.removeButton(formula.tokens, token, "×");
      remove.setAttribute("aria-label", label + t(" entfernen", " · Remove"));
      actions.append(remove);
      row.append(grip, content, reading, actions);
      if (token.kind === "entity" && formula.window) {
        const method = this.field(t("Auswertung", "Method"), token, "measurement", methods, {after:update, render:formula.window.mode === "soc_delta"});
        method.classList.add("formula-reference");
        row.append(method);
      } else if (token.kind === "entity") {
        const german = this.german;
        const reference = this.field(german ? "Historischer Startwert oder Konstante" : "Historical baseline or constant", token, "reference", "checkbox");
        reference.classList.add("formula-reference");
        reference.title = german ? "Regeln prüfen das Meldealter nur für Live-Werte. Ein Zahlenwert bleibt erforderlich." : "Rules check freshness only for live inputs. A numeric value is still required.";
        row.append(reference);
      }
      list.append(row);
    }
    const add = (label, token) => {
      const button = this.button(label, () => {
        formula.tokens.push(token);
        this.changed();
        this.render();
        const row = this.content.querySelector(`[data-formula-id="${formula.id}"]`)?.querySelector("li:last-child");
        row?.scrollIntoView({block:"nearest"});
      });
      button.disabled = formula.tokens.length >= 150;
      return button;
    };
    const tools = el("div", null, "actions");
    tools.append(add(t("+ Entität", "+ Entity"), {kind:"entity"}), add(t("+ Zahl", "+ Number"), {kind:"number", value:1}),
      ...Object.entries(formulaSigns).map(([operator, sign]) => add(sign, {kind:"operator", value:operator})));
    const result = el("div", null, "formula-result");
    const heading = formula.window ? t("Letztes Ergebnis", "Last result") : t("Live-Ergebnis", "Live result");
    result.append(el("strong", heading), value, numbers, counters, status,
      this.field(t("Ergebniseinheit", "Result unit"), formula, "unit", "text", {after:update}));
    const precision = this.config.formula_decimals;
    if (precision) {
      const choices = Array.from({length: precision.maximum + 1}, (_, places) => [places, String(places)]);
      result.append(this.field(t("Nachkommastellen", "Decimal places"), formula, "decimals", choices,
        {numeric:true, default:precision.default, after:update}));
    }
    const editor = el("div", null, "formula-grid");
    const blocks = el("div");
    blocks.dataset.formulaId = formula.id;
    blocks.append(expression, list, tools);
    editor.append(blocks, result);
    update();
    const {fields, hints} = windowFields(this, formula, update);
    return this.box(formula.name || t("Neue Formel", "New formula"), this.fields(
      this.field(t("Name der Formel", "Formula name"), formula, "name"),
      this.field(t("Gruppe", "Group"), formula, "group", this.optionsForGroups()),
      ...fields,
    ), ...hints, editor,
      this.removeButton(this.work.formulas, formula, t("Formel entfernen", "Remove formula")));
  }

  updateFormula({formula, expression, numbers, value, readings, status, counters}) {
    const measurement = formula.window ? measurementResult(this, formula, status, counters) : null;
    let index = 0;
    const resolved = formula.tokens.map(token => {
      if (token.kind === "operator") return formulaSigns[token.value];
      if (token.kind === "number") return finiteNumber(token.value) === null ? "—" : formatFormulaNumber.format(token.value);
      const state = this.hass?.states?.[token.entity];
      const number = finiteNumber(measurement ? measurement.last?.values[index] : state?.state);
      const reading = readings.get(token);
      const unit = measurement ? measurement.last?.units[index++] : state?.attributes?.unit_of_measurement;
      const missing = measurement ? "—" : (this.german ? "Wert fehlt" : "Missing value");
      const display = number === null ? null : (measurement ? formatMeasuredNumber : formatFormulaNumber).format(number);
      const text = display === null ? (token.entity ? missing : "") : [display, unit].filter(Boolean).join(" ");
      if (reading && reading.textContent !== text) reading.textContent = text;
      return display ?? "—";
    });
    const formulaText = formula.tokens.map(token => {
      const name = formulaTokenName(token, this.hass);
      return token.measurement ? measuredName(this, token, name) : name;
    }).join(" ");
    if (expression.textContent !== formulaText) expression.textContent = formulaText;
    const resolvedText = resolved.join(" ");
    if (numbers.textContent !== resolvedText) numbers.textContent = resolvedText;
    let resultText;
    try {
      const precision = this.config.formula_decimals;
      const places = formula.decimals ?? precision?.default;
      const formatter = places == null ? formatFormulaNumber : new Intl.NumberFormat(this.hass?.language || "de-CH", {
        minimumFractionDigits: places, maximumFractionDigits: places,
      });
      if (measurement?.error) throw Error(measurement.error);
      const result = measurement ? measurement.value : this.evaluateFormula(formula.tokens);
      resultText = result == null ? "—" : [formatter.format(result), formula.unit].filter(Boolean).join(" ");
      value.classList.remove("error");
    } catch (error) {
      resultText = error.message;
      value.classList.add("error");
    }
    if (value.textContent !== resultText) value.textContent = resultText;
  }

  evaluateFormula(tokens) {
    const hass = this.hass;
    let index = 0;
    const op = () => tokens[index]?.kind === "operator" ? tokens[index].value : null;
    function factor() {
      const operator = op();
      const token = tokens[index++];
      if (operator === "(") {
        const value = expression();
        if (op() !== ")") throw Error("Schliessende Klammer fehlt.");
        index++;
        return value;
      }
      if (operator === "-" || operator === "+") return (operator === "-" ? -1 : 1) * factor();
      if (!token || operator) throw Error("Eine Entität, Zahl oder Klammer erwartet.");
      const value = finiteNumber(token.kind === "number" ? token.value : hass?.states?.[token.entity]?.state);
      if (value === null) throw Error(token.kind === "number" ? "Zahl eingeben." : "Numerischer Wert fehlt · " + formulaTokenName(token, hass));
      return value;
    }
    function product() {
      let value = factor();
      while (op() === "*" || op() === "/") {
        const operator = tokens[index++].value;
        const right = factor();
        if (operator === "/" && right === 0) throw Error("Division durch null.");
        value = operator === "*" ? value * right : value / right;
        if (!Number.isFinite(value)) throw Error("Ergebnis ausserhalb des Zahlenbereichs.");
      }
      return value;
    }
    function expression() {
      let value = product();
      while (op() === "+" || op() === "-") {
        const operator = tokens[index++].value;
        const right = product();
        value = operator === "+" ? value + right : value - right;
        if (!Number.isFinite(value)) throw Error("Ergebnis ausserhalb des Zahlenbereichs.");
      }
      return value;
    }
    if (!tokens.length) throw Error("Füge eine Entität oder Zahl hinzu.");
    const value = expression();
    if (index !== tokens.length) throw Error("Rechenzeichen fehlt oder Klammer ist überzählig.");
    return value;
  }

  energyCosts() {
    if (this.config.energy_costs_supported !== true) {
      return [el("p", "Starte Home Assistant nach der Aktualisierung neu, um die Energiekosten einzurichten.")];
    }
    const costs = this.work.energy_costs || {};
    const t = (de, en) => this.german ? de : en;
    const runtime = this.work.island || {};
    const cycle = this.work.battery_cycle || {};
    const optional = (label, key, max, fallback, min = 0) => this.field(label, costs, key, "number", {min, max, after: store, placeholder: fallback});
    const store = () => {
      if (Object.keys(costs).length) this.work.energy_costs = costs;
      else delete this.work.energy_costs;
    };
    const vse = this.work.tariff_mode === "vse";
    const source = {mode: costs.grid_source ||
      (costs.import_energy || costs.export_energy ? "counters" : "power")};
    const grid = this.config.data.grid_power_entity;
    const gridName = this.hass?.states?.[grid]?.attributes?.friendly_name;
    const positive = this.config.data.grid_positive_is_import ?? true;
    const gridFields = source.mode === "power"
      ? [el("p", grid ? [
        "Netzleistung aus Messungen",
        gridName && gridName !== grid ? gridName + " (" + grid + ")" : grid,
        positive ? "+ Bezug / − Einspeisung" : "+ Einspeisung / − Bezug",
      ].join(" · ") : "Wähle unter Messungen den Netzleistungssensor und sein Vorzeichen."),
      el("small", "Open HEMS schätzt Bezug und Einspeisung in kWh aus der Netzleistung.")]
      : [this.fields(
        this.field("Zähler für Netzbezug", costs, "import_energy", "entity", {after: store}),
        this.field("Zähler für Einspeisung", costs, "export_energy", "entity", {after: store}),
      ), el("small", "Die beiden Zähler liefern fortlaufende Messwerte in Wh, kWh oder MWh.")];
    return [
      this.box("Kosten erfassen",
        this.field("Energiekosten erfassen", costs, "enabled", "checkbox", {after: store}),
        this.field("Messquelle für Bezug und Einspeisung", source, "mode",
          [["power", "Konfigurierte Netzleistung übernehmen"], ["counters", "Separate Energiezähler verwenden"]], {
            render: true, after: mode => { costs.grid_source = mode; store(); },
          }),
        ...gridFields,
        this.fields(
          this.field("Hausverbrauch als Energiezähler (optional)", costs, "house_energy", "entity", {after: store}),
          this.field(vse && costs.use_imported_feed ? "Manueller Ersatzwert Rücklieferung (CHF/kWh)" : "Rückliefertarif (CHF/kWh)",
            costs, "feed_price", "number", {min:-10, max:100, after:store}),
          ...(vse ? [] : [
            this.field("Fester Bezugstarif für die Auswertung (optional, CHF/kWh)", costs, "fixed_buy_price", "number", {min:-10, max:100, after:store}),
          ]),
        ),
        ...(vse ? [
          this.field("Importierten Rückliefertarif verwenden", costs, "use_imported_feed", "checkbox", {after: store, render: true}),
          el("p", "Die Auswertung verwendet den zum Bezugszeitpunkt gültigen VSE-Tarif."),
        ] : []),
        el("p", "Trag 0 als Rückliefertarif ein, wenn du keine Vergütung erhältst."),
        el("p", "Ohne Hausverbrauchszähler schätzt Open HEMS die verbrauchte Energie aus der gemessenen Hausleistung."),
      ),
      this.box(t("Vergleichsbatterie", "Reference battery"),
        this.field(t("Batteriebetrieb vergleichen", "Compare battery operation"), costs, "comparison_mode", [
          ["auto", t("Bei aktiver Batteriesteuerung", "When battery control is active")],
          ["on", t("Immer im Netzbetrieb", "Whenever on grid")],
          ["off", t("Nur Laststarts vergleichen", "Compare load starts only")],
        ], {default:"auto", after:store, render:true}),
        ...(costs.comparison_mode === "off" ? [] : [
          el("p", t("Die Vergleichsanlage deckt den Hausverbrauch zuerst mit PV und dann mit dem Akku. Nur PV-Überschuss lädt den Akku. Die Einstellungen gelten ausschliesslich für die Berechnung.",
            "The reference system serves demand from solar first, then the battery. Only excess solar charges the battery. Settings apply only to this estimate.")),
          el("small", t("Kapazität und Wirkungsgrade wie unter Batterie. Leere Felder übernehmen die angezeigten Vorgaben.", "Capacity and efficiency follow Battery settings. Empty fields use the displayed defaults.")),
          this.fields(
            optional(t("Mindest-SOC ohne Open HEMS (%)", "Minimum SOC without Open HEMS (%)"), "comparison_min_soc", 99.9, runtime.reserve_soc ?? 10),
            optional(t("Max. Ladeleistung DC (W)", "Max. DC charging power (W)"), "comparison_charge_w", 1000000, cycle.charge_w || runtime.charge_w || t("Ohne Begrenzung", "Unlimited")),
            optional(t("Max. Entladeleistung DC (W)", "Max. DC discharge power (W)"), "comparison_discharge_w", 1000000, t("Ohne Begrenzung", "Unlimited")),
            optional(t("Wert gespeicherter Energie (CHF/kWh)", "Stored energy value (CHF/kWh)"), "comparison_value", 100, t("Erster Bezugspreis nach Verlusten", "Initial import rate after losses"), -10),
          ),
          el("small", t("Der feste Wert gleicht unterschiedliche Ladestände aus. Ohne Vorgabe gilt der erste gültige Bezugspreis multipliziert mit den Wirkungsgraden für Entladung und Wechselrichter.", "A fixed value accounts for differences in stored energy. The default is the first valid import price multiplied by discharge and inverter efficiencies.")),
        ]),
      ),
      this.box("Übliche Startzeiten",
        el("p", "Ordne einer gesteuerten Last ihren eigenen Energiezähler und die übliche Startzeit zu. Dadurch lässt sich der tatsächliche Start mit der üblichen Zeit desselben Tages vergleichen."),
        ...this.work.loads.filter(load => load.mode !== "pv").map(load => this.box(load.name || "Last", this.fields(
          this.field("Energiezähler der Last (optional)", load, "cost_energy", "entity"),
          this.field("Übliche Startzeit (optional)", load, "cost_reference_time", "time"),
        ))),
      ),
    ];
  }

  async vseRequest(action, config, entry) {
    const type = "open_hems/settings/vse_" + action;
    const message = {type, entry};
    if (config) message.configuration = config;
    return this.hass.callWS(message);
  }

  async testVse(config, expectedOperator) {
    const entry = this.entry;
    const draft = structuredClone(config);
    this.vseMessage = "Verbindung wird geprüft …";
    this.render();
    try {
      const catalog = await this.vseRequest("test", draft, entry);
      if (this.entry !== entry || config !== this.work.vse || config.url !== draft.url) return;
      if (expectedOperator && expectedOperator !== catalog.number) {
        config.url = this.previousVseUrl;
        this.vseMessage = "Die Adresse meldet eine andere Netzbetreiber-ID.";
        this.render();
        return;
      }
      if (config.operator && config.operator !== catalog.number) {
        this.vseMessage = "Andere Netzbetreiber-ID erkannt. Wähle das Produkt des neuen Versorgers erneut.";
        delete config.product;
        config.components = {};
        delete config.municipality;
        delete config.canton;
        delete config.vat;
        config.fees_confirmed = false;
        config.fees_in_grid = false;
      } else {
        this.vseMessage = catalog.selection_error ||
          `Verbunden · ${catalog.name} · ${catalog.products.length} Tarifbestandteile erkannt`;
      }
      config.operator = catalog.number;
      config.name ||= catalog.name;
      this.vseCatalog = catalog;
      this.vseCatalogUrl = config.url;
      this.changed();
      this.render();
    } catch (error) {
      if (this.entry !== entry || config !== this.work.vse) return;
      this.vseMessage = error.message || "Verbindung konnte nicht geprüft werden.";
      this.render();
    }
  }

  vseTariffSettings() {
    const config = this.work.vse ||= {components: {}};
    config.components ||= {};
    const entry = this.entry;
    const preview = el("div");
    const candidate = el("div", null, "actions");
    const actions = el("div", null, "actions");
    const message = el("p", this.vseMessage);
    message.setAttribute("role", "status");
    const applyStatus = result => {
      this.vseStatus = result;
      displayVseStatus(preview, result, el, this.german);
      candidate.replaceChildren();
      if (result?.candidate) {
        const use = this.button("Adresse prüfen", () => {
          this.previousVseUrl = config.url;
          config.url = result.candidate;
          this.changed();
          this.testVse(config, config.operator);
        });
        candidate.append(el("span", "Adresse gemäss ElCom " + result.candidate), use);
      }
    };
    const refresh = this.button("Jetzt aktualisieren", async () => {
      refresh.disabled = true;
      try {
        const result = await this.vseRequest("refresh", null, entry);
        if (preview.isConnected) applyStatus(result);
      } catch (error) {
        message.textContent = error.message || "Tarif konnte nicht aktualisiert werden.";
      } finally {
        refresh.disabled = false;
      }
    });
    actions.append(this.button("Verbindung testen", () => this.testVse(config)), refresh);

    const catalog = this.vseCatalogUrl === config.url ? this.vseCatalog : null;
    const products = catalog?.products || [];
    const selectedLabel = id => id ? "Gespeicherte Auswahl" : "Nach Verbindungstest wählen";
    const choices = (items, value, emptyLabel) => [
      ["", emptyLabel],
      ...(value && !items.some(item => item.id === value) ? [[value, selectedLabel(value)]] : []),
      ...items.map(item => [item.id, [item.name, item.customer, item.standard ? "Standard" : ""].filter(Boolean).join(" · ")]),
    ];
    const vatField = this.field("MWST der publizierten Preise", config, "vat",
      [["", "Steuerbasis auswählen"], ["gross", "MWST enthalten"], ["net", "MWST ergänzen"]],
      {render: true});
    const product = this.field("Tarifprodukt", config, "product",
      choices(products.filter(item => item.type === "electricity" || item.type === "grid"),
        config.product, "Tarifprodukt wählen"), {
        render: true,
        after: id => {
          config.components = {...products.find(item => item.id === id)?.suggestions};
          config.fees_confirmed = false;
        },
      });
    const branchChoices = (items, value, label) => [["", label],
      ...(!items.length && value ? [[value, String(value)]] : []), ...items];
    displayVseStatus(preview, this.vseStatus, el, this.german);
    const status = async () => {
      try {
        const result = await this.vseRequest("status", null, entry);
        if (!preview.isConnected || this.entry !== entry) return;
        if (!catalog && result?.catalog && !this.dirty && result.catalog.number === config.operator) {
          this.vseCatalog = result.catalog;
          this.vseCatalogUrl = config.url;
          this.vseStatus = result;
          this.render();
          return;
        }
        applyStatus(result);
      } catch (error) {
        if (preview.isConnected) message.textContent = error.message || "Tarifstatus ist nicht verfügbar.";
      }
    };
    queueMicrotask(status);
    this.vseTimer = setInterval(status, 15000);

    return [
      this.box("Tarifquelle",
        this.fields(this.field("Name des Energieversorgers", config, "name"), product,
          this.field("Aktualisierung alle (Stunden)", config, "refresh_hours", "number",
            {default: 24, min: 1, max: 168, step: 1})),
        this.field("HTTPS-URL der JSON-Datei", config, "url", "url"),
        this.fields(vatField,
          ...(config.vat === "net" ? [this.field("MWST-Satz (%)", config, "vat_rate", "number", {min: 0, max: 100})] : []),
        ),
        ...(products.find(item => item.id === config.product)?.note
          ? [el("p", "Hinweis des Versorgers · " + products.find(item => item.id === config.product).note)] : []),
        actions, message, candidate,
      ),
      this.advanced("Preiskomponenten und Abgaben",
        this.fields(...Object.entries(vseComponents).map(([kind, label]) => this.field(
          label, config.components, kind,
          choices(products.filter(item => item.type === kind), config.components[kind], "Keine Auswahl"),
        ))),
        this.fields(
          this.field("Gemeinde für Abgaben", config, "municipality", branchChoices(
            [[0, "Keine Gemeindeabgabe gemäss Tarif"], ...Object.entries(catalog?.municipalities || {})],
            config.municipality, "Automatisch bei eindeutiger Gemeinde"
          ), {numeric: true}),
          this.field("Kanton für Abgaben", config, "canton", branchChoices(
            (catalog?.cantons || []).map(value => [value, value]), config.canton, "Automatisch bei eindeutigem Kanton"
          )),
        ),
        this.field("Unter kantonalen Abgaben aufgeführte Zuschläge sind im Netzpreis enthalten", config, "fees_in_grid", "checkbox"),
        this.field("Ohne ausgewählte Abgaben sind alle Abgaben bereits enthalten oder entfallen", config, "fees_confirmed", "checkbox"),
      ),
      preview,
      this.advanced("Ersatzwert und weitere Preisquellen",
        this.fields(
          this.field("Manueller Ersatzwert für Bezug (CHF/kWh)", config, "fallback", "number", {min: -10, max: 100}),
          this.field("Bestätigte externe URL für dynamische Bezugspreise", config, "dynamic_url", "url"),
          this.field("HTTPS-API für Rücklieferpreise", config, "feed_url", "url"),
        ),
        el("p", "Der Ersatzwert gilt für Preisgrenzen. Für die Wahl eines günstigen Zeitfensters braucht Open HEMS gültige Tarifintervalle."),
      ),
    ];
  }

  tariffs() {
    const tariff = this.config.options.tariff;
    const mode = this.work.tariff_mode || (tariff.price_url ? "api" : tariff.price_source ? "sensor" : "off");
    const type = {mode: mode === "legacy" ? (tariff.price_url ? "api" : tariff.price_source ? "sensor" : "off") : mode};
    const sources = [["off", "Aus"], ["weekly", "Manuelle Tariferfassung"]];
    if (this.config.vse_tariffs_supported) sources.push(["vse", "JSON / VSE-Standard"]);
    sources.push(["api", "Weitere Quelle · HTTPS-API"], ["sensor", "Weitere Quelle · Home-Assistant-Tarifsensor"]);
    const fields = [this.field("Preisquelle", type, "mode", sources, {
      render: true, after: mode => { this.work.tariff_mode = mode; },
    })];
    if (type.mode === "vse") fields.push(...this.vseTariffSettings());
    if (type.mode === "api") {
      const result = el("div");
      fields.push(this.field("HTTPS-URL der Tarif-API", tariff, "price_url", "url"),
        this.button("API prüfen", () => this.preview(result, "open_hems/settings/test_tariff", {entry: this.entry, url: tariff.price_url || ""}, data => [
          el("p", data.count + " gültige Intervalle · Aktueller Preis " + (data.price === null ? "fehlt" : data.price + " CHF/kWh")),
          el("p", new Date(data.from).toLocaleString() + " – " + new Date(data.until).toLocaleString()),
        ])), result);
    }
    if (type.mode === "sensor") fields.push(this.field("Sensor mit Preisintervallen", tariff, "price_source", "entity"));
    if (type.mode === "weekly") {
      fields.push(el("p", "Erfasse mehrere Start- und Endzeiten je Wochentag. Für die automatische Tagesplanung braucht Open HEMS einen lückenlosen Tarif für den betreffenden Tag."));
      for (const row of this.work.weekly) {
        fields.push(this.box(days[row.day], this.fields(
          this.field("Wochentag", row, "day", days.map((day, index) => [index, day]), {numeric: true, render: true}),
          this.field("Von (HH:MM)", row, "start"), this.field("Bis (HH:MM, Tagesende 24:00)", row, "end"),
          this.field("Preis (CHF/kWh)", row, "price", "number"),
        ), this.removeButton(this.work.weekly, row)));
      }
      fields.push(this.button("Tarifzeit hinzufügen", () => {
        this.work.weekly.push({day: 0, start: "00:00", end: "24:00", price: 0.20}); this.changed(); this.render();
      }));
      const day = {value: this.previewDay ?? (new Date().getDay() + 6) % 7};
      fields.push(this.box("Tagesvorschau", this.field("Wochentag", day, "value", days.map((name, index) => [index, name]), {
        numeric: true, render: true, changeDraft: false, after: value => { this.previewDay = value; },
      }), ...this.work.weekly.filter(row => row.day === day.value).sort((a, b) => a.start.localeCompare(b.start))
        .map(row => el("p", row.start + " – " + row.end + " · " + row.price + " CHF/kWh"))));
    }
    return [...fields, this.box("Günstigstes Zeitfenster", this.fields(
      this.field("Dauer (min)", tariff, "duration_minutes", "number", {default: 120, min: 15, step: 15}),
      this.field("Höchstpreis (CHF/kWh)", tariff, "maximum_price", "number"),
    ), el("p", "Unter Regeln kannst du das Tariffenster oder die Tarifstufe als Bedingung für eine Last verwenden."))];
  }
}

if (!customElements.get("open-hems-settings")) customElements.define("open-hems-settings", OpenHemsSettings);
