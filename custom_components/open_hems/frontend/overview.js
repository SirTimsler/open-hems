const de = {
  overview: "Systemübersicht",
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
  phase_limit: "Stromreserve je Aussenleiter reicht nicht", waiting_current: "Wartet auf neue Strommessung",
  waiting_setpoints: "Wartet auf bestätigte Sollwerte", imbalance_or_voltage: "Schieflastgrenze oder Spannungsmessung prüfen",
  phase_confirmation: "Zuordnung der Aussenleiter bestätigen",
  loading: "Open HEMS wird geladen …",
  disconnected: "Die Übersicht kann Home Assistant gerade nicht erreichen.",
  empty: "Keine aktive Open-HEMS-Installation.",
  allOK: "Keine Störung erkannt",
  oneIssue: "1 Auffälligkeit",
  issues: "Auffälligkeiten",
  energy: "Energiemessung",
  mains: "Hausanschluss und Lastabwurf",
  wallbox: "Ladestation",
  tariff: "Tarife und Verbraucher",
  efficiency: "Wirkungsgrad und Heizung",
  pv_power: "PV-Leistung",
  pv_power_total: "PV-Leistung gesamt",
  grid_power: "Netzleistung",
  battery_power: "Batterieleistung",
  battery_soc: "Batterie-Ladezustand",
  forecast_power: "PV-Prognose",
  forecast_remaining: "Prognostizierter PV-Restertrag",
  forecast_tomorrow: "Prognostizierter PV-Ertrag morgen",
  forecast_tomorrow_total: "PV-Ertrag morgen gesamt",
  shedding: "Lastabwurf",
  enable: "Ladefreigabe",
  request: "Ladeanforderung",
  setpoint: "Ladestrom-Sollwert",
  tariff_switch: "Tarifverbraucher",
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
  margin: "Stromreserve zur Hauptsicherung",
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
  battery_phase_discharge: "Entladephase",
  battery_charging: "Nur PV-Ladung freigegeben",
  battery_discharging: "Entladen für den Hausverbrauch freigegeben",
  battery_waiting_pv: "Wartet auf PV-Freigabe",
  battery_pv_stabilizing: "PV-Freigabe wird geprüft",
  battery_missing_measurement: "PV-Leistung, Netzleistung, Batterieleistung oder Ladezustand fehlt oder ist veraltet",
  battery_grid_measurement_missing: "Strommessung eines Aussenleiters fehlt oder ist veraltet",
  battery_grid_charge_unavailable: "Netzladefreigabe nicht lesbar",
  battery_disabling_grid_charge: "Netzladefreigabe wird vor dem PV-Laden ausgeschaltet",
  battery_controls_unavailable: "Fronius-Batteriesteuerung nicht verfügbar",
  battery_applying: "Batteriesteuerung wird aktualisiert",
  battery_unconfirmed: "Fronius-Batteriebefehl noch nicht bestätigt",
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
  overview: "System overview",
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
  phase_limit: "Insufficient phase headroom", waiting_current: "Waiting for a fresh current measurement",
  waiting_setpoints: "Waiting for setpoint feedback", imbalance_or_voltage: "Check imbalance limit or voltage measurements",
  phase_confirmation: "Confirm phase mapping",
  loading: "Loading Open HEMS …",
  disconnected: "The overview cannot reach Home Assistant.",
  empty: "No active Open HEMS installation.",
  allOK: "No issues detected",
  oneIssue: "1 issue",
  issues: "issues",
  energy: "Energy monitoring",
  mains: "Service entrance and load shedding",
  wallbox: "EV charger",
  tariff: "Tariffs and controlled loads",
  efficiency: "Efficiency and heating",
  pv_power: "PV power",
  pv_power_total: "Total PV power",
  grid_power: "Grid power",
  battery_power: "Battery power",
  battery_soc: "Battery state of charge",
  forecast_power: "PV forecast",
  forecast_remaining: "Remaining forecast PV energy",
  forecast_tomorrow: "Forecast PV energy tomorrow",
  forecast_tomorrow_total: "Total forecast PV energy tomorrow",
  shedding: "Load shedding",
  enable: "Charger enable",
  request: "Charge request",
  setpoint: "Charge current setpoint",
  tariff_switch: "Tariff load",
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
  margin: "Current headroom to the main fuse limit",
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
  battery_phase_discharge: "Discharging phase",
  battery_charging: "PV charging permitted",
  battery_discharging: "Discharge for home consumption permitted",
  battery_waiting_pv: "Waiting for PV availability",
  battery_pv_stabilizing: "Verifying PV availability",
  battery_missing_measurement: "PV power, grid power, battery power or state of charge is missing or stale",
  battery_grid_measurement_missing: "Phase current reading missing or stale",
  battery_grid_charge_unavailable: "Grid charging permission unavailable",
  battery_disabling_grid_charge: "Disabling grid charging before allowing PV charging",
  battery_controls_unavailable: "Fronius battery control unavailable",
  battery_applying: "Updating battery control",
  battery_unconfirmed: "Fronius battery command not confirmed yet",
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
  "missing_measurement", "unavailable_output", "imbalance_or_voltage", "phase_confirmation", "service_overload",
  "battery_missing_measurement", "battery_controls_unavailable", "battery_unconfirmed",
  "battery_grid_measurement_missing", "battery_grid_charge_unavailable",
]);

function hasFault(row) {
  return [row.status, row.command_status, row.command?.status, row.load_status?.reason]
    .some(status => errors.has(status));
}

function frontendAsset(path) {
  const module = new URL(import.meta.url);
  const asset = new URL(path, module);
  asset.search = module.search;
  return asset.href;
}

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
    .alert { border-inline-start-color: var(--hems-error); background: var(--hems-error-surface); }
    .quiet { color: var(--hems-muted); }
    .warning { color: var(--hems-error); font-weight: 700; }
    .positive { color: var(--hems-success); font-weight: 650; }
    .health .quiet { font-size: 13px; }
    .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 155px), 1fr)); gap: 8px; margin-top: 12px; }
    .metric {
      background: var(--hems-surface);
      border: 1px solid var(--hems-line);
      padding: 9px 12px;
      border-radius: var(--hems-radius);
    }
    small { color: var(--hems-muted); }
    .metric small { font-size: 12px; font-weight: 550; }
    .phase-reserves {
      display: flex;
      flex-wrap: wrap;
      gap: 4px 12px;
      margin-top: 6px;
      font-variant-numeric: tabular-nums;
    }
    .metric strong {
      display: block;
      margin-top: 3px;
      font: var(--hems-heading-weight) var(--ha-font-size-2xl, 24px)/1.15 var(--hems-heading-font);
      font-variant-numeric: tabular-nums;
      overflow-wrap: anywhere;
    }
    .group {
      margin-top: 14px;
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
    .group-issues { margin-inline-start: auto; font-size: 12px; text-align: end; }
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
    .mobile-label { display: none; }
    @media (max-width: 590px) {
      main { padding: 18px 12px 32px; }
      h1 { font-size: var(--ha-font-size-2xl, 24px); margin-bottom: 12px; }
      table, tbody { display: block; }
      thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
      tr {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        padding: 8px 12px;
        gap: 6px 8px;
        border-top: 1px solid var(--hems-line);
      }
      td, td:first-child { border: 0; padding: 0; width: auto; }
      td:first-child, td:last-child { grid-column: 1 / -1; }
      .mobile-label { display: block; margin: 0 0 3px; }
      td:empty { display: none; }
    }
  </style>
  <header><ha-menu-button></ha-menu-button><span>Open HEMS</span><div class="header-actions"><button type="button"></button></div></header>
  <main><h1></h1><div id="content"></div></main>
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
    this.strings = de;
    this.language = "de-CH";
    this.collapsedGroups = new Set();
  }

  set hass(hass) {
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
  }

  set narrow(narrow) {
    this.menu.narrow = narrow;
  }

  connectedCallback() {
    this.render();
    if (this._hass && !this.timer) this.start();
  }

  disconnectedCallback() {
    clearInterval(this.timer);
    this.timer = undefined;
  }

  start() {
    this.timer = setInterval(() => this.refresh(), 5000);
    this.refresh();
  }

  async refresh() {
    if (this.refreshing) return;
    this.refreshing = true;
    try {
      const entries = await this._hass.callWS({ type: "open_hems/overview" });
      const updated = this.disconnected || JSON.stringify(entries) !== JSON.stringify(this.entries);
      this.entries = entries;
      this.disconnected = false;
      if (updated) this.render();
    } catch {
      if (!this.disconnected) {
        this.disconnected = true;
        this.render();
      }
    } finally {
      this.refreshing = false;
    }
  }

  async switchPage() {
    if (this.settingsShown) {
      if (this.settings?.dirty && !window.confirm("Ungespeicherte Änderungen verwerfen?")) return;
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
      this.settings.context = {hass: this._hass, entries: this.entries || []};
      this.render();
    } catch {
      this.settingsShown = false;
      this.render();
      this.content.prepend(element("p", this.strings.disconnected, "warning"));
    }
  }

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

  metric(label, value, unit) {
    const node = element("div", null, "metric");
    node.append(element("small", label), element("strong", this.value(value, unit)));
    return node;
  }

  render() {
    const t = this.strings;
    for (const summary of this.content.querySelectorAll("summary[data-group-key]")) {
      if (summary.parentElement.open) this.collapsedGroups.delete(summary.dataset.groupKey);
      else this.collapsedGroups.add(summary.dataset.groupKey);
    }
    this.navigation.textContent = this.settingsShown ? t.overview : t.settings;
    this.navigation.disabled = !this.entries?.length && !this.settingsShown;
    this.shadowRoot.querySelector("h1").textContent = this.settingsShown ? t.settings : t.overview;
    if (this.settingsShown) {
      if (this.settings && this.content.firstChild !== this.settings) this.content.replaceChildren(this.settings);
      else if (!this.settings) this.content.replaceChildren(element("p", t.loading));
      return;
    }
    const focusedGroup = this.shadowRoot.activeElement?.dataset.groupKey;
    if (this.disconnected || !this.entries?.length) {
      this.content.replaceChildren(element("p", this.disconnected ? t.disconnected : this.entries ? t.empty : t.loading));
      return;
    }
    this.content.replaceChildren(...this.entries.map(entry => this.renderInstallation(entry)));
    if (focusedGroup) {
      const summary = [...this.content.querySelectorAll("summary[data-group-key]")]
        .find(item => item.dataset.groupKey === focusedGroup);
      summary?.focus({preventScroll: true});
    }
  }

  renderInstallation({ entry, title, groups, group_names = {}, notices, summary }) {
    const t = this.strings;
    const installation = element("article", null, "installation");
    if (this.entries.length > 1) installation.append(element("h2", title));
    const faults = Object.values(groups).flat().filter(hasFault).length
      + notices.filter(notice => errors.has(notice)).length;
    const health = element("div", null, faults ? "health alert" : "health");
    health.setAttribute("role", "status");
    const label = faults === 0 ? t.allOK : faults === 1 ? t.oneIssue : `${faults} ${t.issues}`;
    health.append(element("strong", label, faults ? "warning" : "positive"));
    for (const notice of notices) {
      health.append(element("span", t[notice], errors.has(notice) || notice === "overload" ? "warning" : "quiet"));
    }
    installation.append(health);

    const metrics = element("div", null, "metrics");
    if (summary.mains) {
      const format = new Intl.NumberFormat(this.language, {style: "percent", maximumFractionDigits: 1});
      const percent = value => typeof value === "number" ? format.format(value / 100) : "–";
      const reserve = this.metric(t.margin, percent(summary.reserve_percent));
      const phases = element("div", null, "phase-reserves");
      for (const [phase, value] of Object.entries(summary.phase_reserve_percent || {})) {
        phases.append(element("small", `${phase.toUpperCase()} ${percent(value)}`));
      }
      if (phases.childElementCount) reserve.append(phases);
      metrics.append(this.metric(t.fuse, summary.fuse, "A"), reserve);
    }
    if (summary.wallbox) metrics.append(this.metric(t.chargeLimit, summary.charge_limit, "A"));
    if (summary.tariff) {
      const window = summary.window_start
        ? `${this.time(summary.window_start)} – ${this.time(summary.window_end)}`
        : null;
      metrics.append(this.metric(t.price, summary.price, "CHF/kWh"), this.metric(t.window, window));
    }
    if (metrics.childElementCount) installation.append(metrics);
    const groupsInOrder = new Set(["mains", ...Object.keys(group_names), "loads", "wallbox", "tariff", "energy", "efficiency", ...Object.keys(groups)]);
    for (const group of groupsInOrder) {
      if (groups[group]?.length) {
        const key = JSON.stringify([entry, group]);
        installation.append(this.renderGroup(key, group_names[group] || t[group] || group, groups[group]));
      }
    }
    return installation;
  }

  renderGroup(key, title, rows) {
    const t = this.strings;
    const group = element("details", null, "group");
    group.open = !this.collapsedGroups.has(key);
    const summary = element("summary");
    summary.dataset.groupKey = key;
    summary.append(element("span", title, "group-title"));
    const faults = rows.filter(hasFault).length;
    if (faults) {
      summary.append(element("span", faults === 1 ? t.oneIssue : `${faults} ${t.issues}`, "group-issues warning"));
    }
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
    for (const row of rows) {
      const problem = hasFault(row);
      const tr = element("tr", null, problem ? "problem" : null);
      const point = element("td");
      const role = t[row.role] || row.role.toUpperCase();
      point.append(element("strong", row.name || role));
      if (row.name && row.name !== role) point.append(element("small", role));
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
    table.append(head, body);
    group.append(summary, table);
    return group;
  }
}

if (!customElements.get("open-hems-overview")) {
  customElements.define("open-hems-overview", OpenHemsOverview);
}
