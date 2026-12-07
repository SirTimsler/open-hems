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
  missing_request: "Keine Ladeanforderung", ew_lock: "EW-Sperre hat Vorrang",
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
  energy: "Energiemessung und EW-Signal",
  mains: "Hausanschluss und Lastabwurf",
  wallbox: "Ladestation",
  tariff: "Tarife und Verbraucher",
  efficiency: "Wirkungsgrad und Heizung",
  pv_power: "PV-Leistung",
  grid_power: "Netzleistung",
  battery_power: "Batterieleistung",
  battery_soc: "Batterie-Ladezustand",
  forecast_power: "PV-Prognose",
  forecast_remaining: "Prognostizierter PV-Restertrag",
  forecast_tomorrow: "Prognostizierter PV-Ertrag morgen",
  forecast_tomorrow_total: "PV-Ertrag morgen gesamt",
  utility_lock: "EW-Sperre",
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
  margin: "Stromreserve",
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
  battery_missing_measurement: "Batterie- oder PV-Messwert fehlt",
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
  missing_request: "No load request", ew_lock: "Utility lockout has priority",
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
  energy: "Energy monitoring and utility lockout",
  mains: "Service entrance and load shedding",
  wallbox: "EV charger",
  tariff: "Tariffs and controlled loads",
  efficiency: "Efficiency and heating",
  pv_power: "PV power",
  grid_power: "Grid power",
  battery_power: "Battery power",
  battery_soc: "Battery state of charge",
  forecast_power: "PV forecast",
  forecast_remaining: "Remaining forecast PV energy",
  forecast_tomorrow: "Forecast PV energy tomorrow",
  forecast_tomorrow_total: "Total forecast PV energy tomorrow",
  utility_lock: "Utility lockout",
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
  margin: "Current headroom",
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
  battery_missing_measurement: "Battery or PV reading missing",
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
]);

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
      --hems-navy: #122550;
      --hems-accent: #49c7ff;
      --hems-primary: #1456dc;
      --hems-on-primary: #fff;
      --hems-background: #edf4ff;
      --hems-surface: #fff;
      --hems-surface-tinted: #e5efff;
      --hems-line: #d0dff8;
      --hems-control-line: #7a90b5;
      --hems-ink: var(--hems-navy);
      --hems-muted: #465c7e;
      --hems-focus: var(--hems-primary);
      --hems-success: #176548;
      --hems-error: #b42332;
      --hems-error-surface: #fff2f2;
      --hems-warning: #b54708;
      --hems-warning-surface: #fff1db;
      --hems-display-font: "Open HEMS Display", "Arial Narrow", system-ui, sans-serif;
      --hems-text-font: "Open HEMS Text", system-ui, sans-serif;
      color-scheme: light;
      color: var(--hems-ink);
      background: var(--hems-background);
      display: block;
      height: 100%;
      overflow: auto;
      font-family: var(--hems-text-font);
    }
    :host([dark]) {
      --hems-background: #101b33;
      --hems-surface: #182641;
      --hems-surface-tinted: #1e3154;
      --hems-line: #33486e;
      --hems-control-line: #8098bf;
      --hems-ink: #f0f5ff;
      --hems-muted: #b1c4e4;
      --hems-focus: var(--hems-accent);
      --hems-success: #75deb5;
      --hems-error: #ffadb6;
      --hems-error-surface: #432733;
      --hems-warning: #ffbb7e;
      --hems-warning-surface: #3a2c22;
      color-scheme: dark;
    }
    .header-actions { margin-inline-start: auto; }
    .header-actions button {
      border: 1px solid var(--hems-primary);
      background: var(--hems-primary);
      color: var(--hems-on-primary);
      border-radius: 6px;
      padding: 8px 12px;
      font: 650 13px/1.2 var(--hems-text-font);
      cursor: pointer;
    }
    .header-actions button:focus-visible { outline: 2px solid var(--hems-accent); outline-offset: 2px; }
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
      background: var(--hems-navy);
      color: var(--hems-on-primary);
      border-bottom: 2px solid var(--hems-accent);
      font: 800 26px/1.1 var(--hems-display-font);
      letter-spacing: .3px;
    }
    main { max-width: 1160px; margin: auto; padding: 24px 24px 44px; }
    h1, h2, h3, p { margin: 0; }
    h1, h2, h3 { font: 800 23px/1.1 var(--hems-display-font); }
    h1 { font-size: 42px; margin-bottom: 16px; }
    h2 { font-size: 26px; }
    h3 { padding: 10px 16px; }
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
      border-radius: 6px;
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
      border-radius: 7px;
    }
    .metric:nth-child(even) { background: var(--hems-surface-tinted); }
    small { color: var(--hems-muted); }
    .metric small { font-size: 12px; font-weight: 550; }
    .metric strong {
      display: block;
      margin-top: 3px;
      font: 800 29px/1.05 var(--hems-display-font);
      font-variant-numeric: tabular-nums;
      overflow-wrap: anywhere;
    }
    .group {
      margin-top: 14px;
      border: 1px solid var(--hems-line);
      border-radius: 9px;
      background: var(--hems-surface);
      overflow: hidden;
    }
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
      h1 { font-size: 33px; margin-bottom: 12px; }
      .metric strong { font-size: 25px; }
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
    this.navigation.textContent = this.settingsShown ? t.overview : t.settings;
    this.navigation.disabled = !this.entries?.length && !this.settingsShown;
    this.shadowRoot.querySelector("h1").textContent = this.settingsShown ? t.settings : t.overview;
    if (this.settingsShown) {
      if (this.settings && this.content.firstChild !== this.settings) this.content.replaceChildren(this.settings);
      else if (!this.settings) this.content.replaceChildren(element("p", t.loading));
      return;
    }
    this.content.replaceChildren();
    if (this.disconnected || !this.entries?.length) {
      this.content.append(element("p", this.disconnected ? t.disconnected : this.entries ? t.empty : t.loading));
      return;
    }
    for (const entry of this.entries) this.renderInstallation(entry);
  }

  renderInstallation({ title, groups, group_names = {}, notices, summary }) {
    const t = this.strings;
    const installation = element("article", null, "installation");
    if (this.entries.length > 1) installation.append(element("h2", title));
    const faults = Object.values(groups).flat().filter(
      (row) => errors.has(row.status) || errors.has(row.command?.status) || errors.has(row.load_status?.reason),
    ).length + notices.filter((notice) => errors.has(notice)).length;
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
      metrics.append(this.metric(t.fuse, summary.fuse, "A"), this.metric(t.margin, summary.margin, "A"));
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
      if (groups[group]?.length) installation.append(this.renderGroup(group_names[group] || t[group] || group, groups[group]));
    }
    this.content.append(installation);
  }

  renderGroup(title, rows) {
    const t = this.strings;
    const group = element("section", null, "group");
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
      const problem = errors.has(row.status) || errors.has(row.command?.status) || errors.has(row.load_status?.reason);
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
    group.append(element("h3", title), table);
    return group;
  }
}

if (!customElements.get("open-hems-overview")) {
  for (const [family, file, weight] of [
    ["Open HEMS Display", "barlow-semi-condensed-800.woff2", "800"],
    ["Open HEMS Text", "dm-sans.woff2", "100 1000"],
  ]) {
    document.fonts.add(new FontFace(family, `url("${frontendAsset(`fonts/${file}`)}") format("woff2")`, {
      display: "swap",
      weight,
    }));
  }
  customElements.define("open-hems-overview", OpenHemsOverview);
}
