const moduleUrl = new URL(import.meta.url);
const pickerUrl = new URL("entity-search.js", moduleUrl);
pickerUrl.search = moduleUrl.search;
const {entityField, loadEntityPicker} = await import(pickerUrl.href);

const tabs = [
  ["start", "Start"], ["grid", "Zuleitung"], ["rules", "Regeln"],
  ["loads", "Lasten"], ["measurements", "Messungen"], ["forecasts", "PV-Prognosen"],
  ["efficiency", "Wirkungsgrad"],
  ["battery", "Batterie"],
  ["inputs", "Eingänge"], ["outputs", "Ausgänge"], ["tariffs", "Stromtarife"],
];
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
const batteryRulesUnavailable = "Der laufende Open-HEMS-Stand unterstützt Batterieregeln hier noch nicht. Aktualisiere Open HEMS und starte Home Assistant vollständig neu.";
const days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];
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
const reasonLabels = {
  load_disabled: "Laststeuerung deaktiviert", no_rule: "Keine aktive Regel trifft zu", override: "Vorübergehende Handvorgabe",
  missing_request: "Keine Ladeanforderung", input_permission: "Eingangsfreigabe fehlt",
  service_overload: "Hauptsicherung überschritten", missing_measurement: "Strommessung fehlt oder ist veraltet",
  device_rule_disabled: "Regel deaktiviert", device_rule_no_match: "Bedingungen nicht erfüllt",
  device_rule_priority: "Eine andere Regel hat Vorrang", device_rule_matches: "Bedingungen erfüllt",
  battery_cycle_priority: "Die PV-Batteriesteuerung hat Vorrang",
};

function el(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

const style = `
  :host { display: block; }
  nav { display: flex; flex-wrap: wrap; gap: 5px; padding-bottom: 10px; border-bottom: 1px solid var(--hems-line); }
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
  .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 10px; align-items: start; }
  label { display: grid; gap: 5px; min-width: 0; }
  label.check { display: flex; gap: 7px; align-items: flex-start; padding: 7px 0; font-weight: 500; }
  label.check input { width: auto; margin-top: 3px; accent-color: var(--hems-primary); }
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
  .error { color: var(--hems-error); }
  details { margin: 8px 0; }
  summary { cursor: pointer; font-weight: 550; }
  .summary { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr)); }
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
    this.message = "";
  }

  set context(context) {
    this.hass = context.hass;
    for (const picker of this.content.querySelectorAll("ha-entity-picker")) {
      if ("hass" in picker) picker.hass = this.hass;
    }
    this.entries = context.entries;
    if (!this.entry && this.entries.length) this.open(this.entries[0].entry);
  }

  async open(entry) {
    this.entry = entry;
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
      this.setMessage(error.message || "Konfiguration konnte nicht geladen werden.", true);
    }
  }

  apply(result) {
    this.config = structuredClone(result);
    this.config.options.workspace ||= {};
    this.config.options.grid_limits ||= {};
    this.config.options.wallbox ||= {};
    this.config.options.tariff ||= {};
    const work = this.config.options.workspace;
    for (const key of ["groups", "points", "loads", "rules", "device_rules", "permissions", "profiles", "weekly"]) work[key] ||= [];
    work.battery_cycle ||= {};
    work.battery_rules ||= [];
    work.forecasts ||= [];
    const data = this.config.data;
    if (!Array.isArray(data.pv_power_entity)) {
      data.pv_power_entity = data.pv_power_entity ? [data.pv_power_entity] : [];
    }
    const previous = {};
    for (const [legacy, field] of [["forecast_power_entity", "power"], ["forecast_remaining_entity", "remaining"]]) {
      if (data[legacy]) previous[field] = data[legacy];
      delete data[legacy];
    }
    if (Object.keys(previous).length && !work.forecasts.length) {
      work.forecasts.push({id: "previous-forecast", name: "Bestehende PV-Prognose", ...previous});
    }
    work.voltage ||= {};
    this.confirmations.clear();
    this.dirty = false;
    this.render();
  }

  setMessage(message, error = false) {
    this.message = message;
    this.messageError = error;
    if (this.messageNode) {
      this.messageNode.textContent = message;
      this.messageNode.className = error ? "error" : "";
    }
  }

  changed() {
    this.dirty = true;
    if (this.saveButton) this.saveButton.disabled = this.busy;
    this.setMessage("");
  }

  payload() {
    const options = {...this.config.options, workspace: {...this.work}};
    if (!options.workspace.battery_rules.length) delete options.workspace.battery_rules;
    return {entry: this.entry, configuration: {data: this.config.data, options}, confirmations: [...this.confirmations]};
  }

  async save() {
    if (this.busy) return;
    this.busy = true;
    this.saveButton.disabled = true;
    try {
      const result = await this.hass.callWS({type: "open_hems/settings/save", revision: this.config.revision, ...this.payload()});
      this.message = "Gespeichert";
      this.messageError = false;
      this.apply(result);
    } catch (error) {
      this.setMessage(error.message || "Speichern fehlgeschlagen.", true);
    } finally {
      this.busy = false;
      this.saveButton.disabled = !this.dirty;
    }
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
      this.changed();
      options.after?.(value);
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
        if (options.min != null) input.min = options.min;
        if (options.max != null) input.max = options.max;
      }
    }
    if (type === "checkbox") input.checked = object[key] ?? options.default ?? false;
    else input.value = object[key] ?? options.default ?? "";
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

  add(list, item, tab) {
    const id = [...crypto.getRandomValues(new Uint32Array(4))].map(part => part.toString(16).padStart(8, "0")).join("");
    list.push({id, ...item});
    this.changed();
    if (tab) this.active = tab;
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

  render() {
    this.content.replaceChildren();
    if (!this.config) {
      this.messageNode = el("p", this.message || "Konfiguration wird geladen …", this.messageError ? "error" : "");
      this.content.append(this.messageNode);
      return;
    }
    if (this.entries.length > 1) {
      const current = {entry: this.entry};
      this.content.append(this.field("Installation", current, "entry",
        this.entries.map(entry => [entry.entry, entry.title]), {after: id => {
          if (!this.dirty || window.confirm("Ungespeicherte Änderungen verwerfen?")) this.open(id);
          else this.render();
        }}));
    }
    const nav = el("nav");
    nav.setAttribute("aria-label", "Konfigurationsreiter");
    for (const [key, name] of tabs) {
      const btn = this.button(name, () => { this.active = key; this.render(); });
      if (this.active === key) btn.setAttribute("aria-current", "page");
      nav.append(btn);
    }
    this.content.append(nav);
    const page = el("section");
    page.append(el("h2", tabs.find(([key]) => key === this.active)[1]));
    const renderers = {
      start: () => this.start(), grid: () => this.grid(), rules: () => this.rules(), loads: () => this.loads(),
      measurements: () => this.points("measurement"), forecasts: () => this.forecasts(),
      efficiency: () => this.efficiency(),
      battery: () => this.batteryCycle(),
      inputs: () => this.points("input"), outputs: () => this.points("output"), tariffs: () => this.tariffs(),
    };
    page.append(...renderers[this.active]());
    this.content.append(page);
    const footer = el("div", null, "actions footer");
    this.saveButton = this.button("Änderungen speichern", () => this.save(), true);
    this.saveButton.disabled = !this.dirty || this.busy;
    this.messageNode = el("span");
    this.messageNode.setAttribute("role", "status");
    footer.append(this.saveButton, this.messageNode);
    this.content.append(footer);
    this.setMessage(this.message, this.messageError);
  }

  start() {
    const intro = el("p", "Richte die Zuleitung ein. Benenne deine Geräte und Entitäten und ordne sie Gruppen zu. Regeln verbinden deine Messwerte und Eingänge mit Lasten und Ausgängen.");
    const summary = el("div", null, "summary");
    for (const [title, status, tab] of [
      ["Zuleitung", phases.map(p => this.config.options.grid_limits[p]).filter(Boolean).length + " Strommesspunkte", "grid"],
      ["Lasten", this.work.loads.length + " konfiguriert", "loads"],
      ["Regeln", ([...this.work.rules, ...this.work.device_rules, ...this.work.battery_rules].filter(row => row.enabled).length + Number(Boolean(this.work.battery_cycle.enabled))) + " aktiv", "rules"],
      ["Stromtarife", this.work.tariff_mode === "weekly" ? "Wochentarif" : this.config.options.tariff.price_url || this.config.options.tariff.price_source ? "Preisquelle zugeordnet" : "Keine Preisquelle", "tariffs"],
    ]) {
      const card = el("div", null, "card");
      card.append(el("h3", title), el("p", status), this.button("Öffnen", () => { this.active = tab; this.render(); }));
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
    return [intro, summary, groups, el("small", "Beim Speichern lädt Home Assistant den Eintrag neu. Gesteuerte Lasten können dabei kurz pausieren.")];
  }

  grid() {
    const grid = this.config.options.grid_limits;
    const invalidateAll = () => this.work.loads.forEach(load => this.invalidate(load));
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

  points(kind) {
    const core = this.config.data;
    const domainMap = {measurement: ["sensor"], input: ["sensor", "binary_sensor", "input_boolean", "switch", "number", "select"], output: ["switch", "number", "select", "button"]};
    const existing = kind === "measurement" ? [this.box("PV-Erzeugung",
      el("p", "Wähle je PV-Erzeuger oder MPPT einen Leistungssensor in W oder kW. Open HEMS summiert die Beiträge."),
      this.entityList(core, "pv_power_entity", {label: "PV-Leistung", domain: "sensor", add: "PV-Erzeugung hinzufügen", remove: "PV-Erzeugung entfernen"}),
    ), this.box("Energiemessung", this.fields(
      ...energyKeys.map(key => this.field(labels[key], core, key, "entity")),
      ...["grid_positive_is_import", "battery_positive_is_discharge"].map(key => this.field(labels[key], core, key, "checkbox", {default: true})),
    ), this.advanced("PV- und Waschmaschinen-Einstellungen", this.fields(
      ...["export_limit_w", "washer_power_w", "washer_min_window_min"].map(key => this.field(labels[key], core, key, "number")),
      this.field(labels.notify_enabled, core, "notify_enabled", "checkbox", {default: true}),
    )))] : kind === "input" ? [el("p", "Ordne Eingänge zu und wähle bei binären Signalen die Kontaktart.")] : [el("p", "Ordne Schaltern, Sollwerten, Betriebsarten und Tasten Namen und Gerätegruppen zu. Unter Regeln kannst du diese Entitäten direkt ansteuern.")];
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
      ...this.work.forecasts.flatMap(row => [row.power, row.remaining, row.tomorrow]), ...phases.map(phase => grid[phase]),
      ...Object.values(this.work.voltage), this.work.frequency, tariff.price_source,
      ...phases.map(phase => wallbox["ev_" + phase]),
      ...this.work.loads.flatMap(load => load.phases.map(row => row.current)),
      ...this.work.profiles.flatMap(profile => ["ac", "dc", "power", "soc", "charged", "discharged", "electric", "thermal", "room"].map(key => profile[key])),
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
        [load.switch, load.common_output, ...load.phases.map(row => row.output)])].filter(Boolean))];
  }

  forecasts() {
    const entries = this.config.forecast_solar_entries || [];
    const choices = [["", "Einzelne Sensoren"], ...entries.map(entry => [entry.id, entry.title])];
    const rows = this.work.forecasts.map(row => {
      const available = row.entry && !entries.some(entry => entry.id === row.entry)
        ? [...choices, [row.entry, "Forecast.Solar-Eintrag nicht verfügbar"]] : choices;
      const sensors = row.entry ? [] : [
        this.field("PV-Leistung jetzt (W oder kW)", row, "power", "entity"),
        this.field("PV-Restertrag heute (Wh oder kWh)", row, "remaining", "entity"),
        this.field("PV-Ertrag morgen (Wh oder kWh)", row, "tomorrow", "entity"),
      ];
      return this.box(row.name || "PV-Prognose", this.fields(
        this.field("Name", row, "name"),
        this.field("Quelle", row, "entry", available, {render: true, after: entry => {
          if (!entry) return;
          delete row.power;
          delete row.remaining;
          delete row.tomorrow;
          row.name ||= entries.find(item => item.id === entry)?.title || "Forecast.Solar";
        }}),
        ...sensors,
      ), this.removeButton(this.work.forecasts, row));
    });
    return [
      el("p", "Wähle pro Anlage einen Forecast.Solar-Eintrag oder einzelne Prognosesensoren. Die Werte der Quellen werden addiert."),
      ...rows,
      this.button("PV-Prognose hinzufügen", () => this.add(this.work.forecasts, {name: ""})),
    ];
  }

  loads() {
    const cards = this.work.loads.map(load => {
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
      if (load.mode === "asymmetric") {
        const warning = el("div", null, "warning");
        warning.setAttribute("role", "alert");
        warning.append(el("p", this.config.phase_warning || fallbackWarning));
        const confirmation = this.field("Ich habe die physische Zuordnung von L1, L2 und L3 geprüft.", load, "phase_confirmed", "checkbox", {
          after: checked => { if (checked) this.confirmations.add(load.id); else this.confirmations.delete(load.id); },
        });
        confirmation.id = "confirm-" + load.id;
        warning.append(confirmation);
        boxes.push(warning);
      }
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
      this.button("Last hinzufügen", () => this.add(this.work.loads, {name: "", mode: "switch", phases: []})),
      this.advanced("Bestehenden Wallbox-Regler konfigurieren",
        this.fields(
          this.field("Ladefreigabe", wallbox, "enable_switch", "entity", {domains: ["switch"]}),
          this.field("Ladeanforderung", wallbox, "request", "entity", {domains: ["binary_sensor", "input_boolean"]}),
          this.field("Gemeinsamer Ladestrom-Sollwert", wallbox, "current_number", "entity", {domains: ["number"]}),
          ...phases.map(phase => this.field("Ladestrom " + phase.toUpperCase(), wallbox, "ev_" + phase, "entity")),
          this.field("Mindestladestrom (A)", wallbox, "minimum_a", "number", {default: 6, min: 1}),
          this.field("Maximalladestrom (A)", wallbox, "maximum_a", "number", {default: 16, min: 1}),
          this.field("Nur im günstigen Tariffenster laden", wallbox, "follow_tariff", "checkbox"),
        )),
    ];
  }

  rules() {
    const result = el("div");
    const preview = this.button("Mit aktuellen Werten prüfen", () => this.preview(result, "open_hems/settings/preview", this.payload(), rows => {
      if (!rows.length) return [el("p", "Noch keine Regel eingerichtet.")];
      const states = {on: "Ein", off: "Aus", sequence: "Ablauf starten", blocked: "Wartet", battery_cycle: "Automatischer Wechsel der Betriebsart", battery_mode: "Betriebsart", battery_profile: "In der Entladephase wirksam"};
      return rows.map(row => {
        const preview = el("div");
        preview.append(el("p", row.name + " · " + (states[row.action] || row.action) + " · " + (reasonLabels[row.reason] || row.reason)));
        if (row.battery_target) {
          const target = row.battery_watts != null ? `${row.battery_target} · ${row.battery_watts} W` : batteryModes.find(([key]) => key === row.battery_target)?.[1] || row.battery_target;
          preview.append(el("small", target));
        }
        for (const [label, steps] of [["Start", row.steps], ["Ende", row.stop_steps]]) {
          if (!steps?.length) continue;
          const detail = steps.map(step => deviceActions[step.service][1] + " " + step.entity + (step.value === undefined ? "" : " → " + step.value));
          preview.append(el("small", label + " · " + detail.join(" → ")));
        }
        return preview;
      });
    }));
    const cards = this.work.rules.map(rule => {
      return this.box(rule.name || "Neue Regel", this.fields(
        this.field("Regelname", rule, "name"),
        this.field("Last", rule, "load", [["", "Last auswählen"], ...this.work.loads.map(load => [load.id, load.name])]),
        this.field("Aktion", rule, "action", [["on", "Einschalten"], ["off", "Ausschalten"]]),
        this.field("Priorität", rule, "priority", "number", {step: 1, default: 0}),
        this.field("Regel aktiv", rule, "enabled", "checkbox"),
      ), ...this.ruleConditions(rule), this.addCondition(rule),
      this.removeButton(this.work.rules, rule, "Regel entfernen"));
    });
    return [
      el("p", "Eine Regel greift, wenn alle Bedingungen erfüllt sind. Höhere Zahlen haben Vorrang. Bei Lastregeln geht bei gleicher Priorität Ausschalten vor."),
      this.batteryRules(),
      this.box("Eingangsfreigaben",
        el("p", "Eine aktive Freigaberegel pausiert die Steuerung bis zu ihrer Priorität, sobald der Eingang fehlt oder den erforderlichen Zustand nicht meldet."),
        ...this.work.permissions.map(rule => this.box(rule.name || "Freigaberegel", this.fields(
          this.field("Name", rule, "name"),
          this.field("Eingang", rule, "entity", "entity", {domains: binaryDomains}),
          this.field("Erforderlicher Zustand", rule, "state", [["on", "Aktiv"], ["off", "Inaktiv"]], {default: "on"}),
          this.field("Priorität", rule, "priority", "number", {step: 1, min: -10000, max: 10000, default: 10000}),
          this.field("Maximales Meldealter (s, optional)", rule, "max_age", "number", {min: 1, max: 86400}),
          this.field("Regel aktiv", rule, "enabled", "checkbox", {default: true}),
        ), this.removeButton(this.work.permissions, rule, "Freigaberegel entfernen"))),
        this.button("Freigaberegel hinzufügen", () => this.add(this.work.permissions, {name: "", enabled: true})),
      ),
      ...cards,
      this.button("Regel für Last hinzufügen", () => this.add(this.work.rules, {name: "", action: "on", priority: 0, enabled: false, conditions: []})),
      ...this.work.device_rules.map(rule => this.deviceRule(rule)),
      this.button("Geräteablauf hinzufügen", () => this.add(this.work.device_rules, {name: "", priority: 0, enabled: false, conditions: [], start: [{service: "set_value"}], stop: []})),
      this.button("Fronius-Ladevorlage", () => this.add(this.work.device_rules, {
        name: "Fronius im günstigen Tariffenster laden", enabled: false, priority: 0,
        conditions: [{source: "window", op: "eq", value: "on"}],
        start: [{service: "set_value", value: 50}, {service: "set_value", value: -200}],
        stop: [{service: "select_option", value: "automatic"}],
      })),
      this.box("Regelvorschau", el("p", "Zeigt die geplante Regelentscheidung und erkannte Sperren. Die Vorschau schaltet keine Last."),
        preview, result),
    ];
  }

  batteryRules() {
    if (this.config.battery_rules_supported !== true) {
      return this.box("Batterieregeln", el("p", batteryRulesUnavailable));
    }
    const cycle = this.work.battery_cycle;
    const profiles = cycle.discharge_profiles || [];
    const automatic = cycle.enabled ? [this.box("Batteriezyklus nach Ladezustand",
      el("p", `Automatisch · Höchste Priorität für die Betriebsart · Laden bis ${cycle.upper_soc ?? 80} %, Entladen bis ${cycle.lower_soc ?? 35} %`),
      this.field("Prioritätsgrenze für Eingangsfreigaben", cycle, "priority", "number", {default: 0, min: -10000, max: 10000, step: 1}),
    )] : [];
    const cards = this.work.battery_rules.map(rule => this.box(rule.name || "Neue Batterieregel", this.fields(
      this.field("Regelname", rule, "name"),
      this.field("Aktion", rule, "action", [["mode", "Betriebsart"], ["profile", "Entladeprofil"]], {render: true, after: () => { delete rule.target; }}),
      this.field(rule.action === "mode" ? "Betriebsart" : "Entladeprofil", rule, "target", [["", "Auswählen"], ...(rule.action === "mode" ? batteryModes : profiles.map(profile => [profile.id, `${profile.name} · ${profile.watts} W`]))]),
      this.field("Priorität", rule, "priority", "number", {default: 0, min: -10000, max: 10000, step: 1}),
      this.field("Von (optional)", rule, "start_time", "time"),
      this.field("Bis (optional)", rule, "end_time", "time"),
      this.field("Regel aktiv", rule, "enabled", "checkbox"),
    ), ...this.ruleConditions(rule), this.addCondition(rule),
    this.removeButton(this.work.battery_rules, rule, "Batterieregel entfernen")));
    return this.box("Batterieregeln",
      el("p", "Die Betriebsart entscheidet, ob entladen werden darf. Das passende Entladeprofil begrenzt die Leistung. Zeitfenster können über Mitternacht laufen."),
      ...automatic, ...cards,
      this.button("Batterieregel hinzufügen", () => this.add(this.work.battery_rules, {name: "", action: profiles.length ? "profile" : "mode", enabled: false, conditions: []})),
    );
  }

  ruleConditions(rule) {
    return rule.conditions.map(condition => this.box("Bedingung", this.fields(
        this.field("Quelle", condition, "source", [["entity", "Entität"], ["price", "Aktueller Strompreis"], ["window", "Tariffenster"], ["time", "Uhrzeit"]], {
          render: true, after: source => {
            delete condition.entity;
            condition.value = source === "window" ? "on" : source === "time" ? "00:00" : "";
            if (source === "window") condition.op = "eq";
          },
        }),
        ...(condition.source === "entity" ? [this.field("Entität", condition, "entity", "entity", {domains: ["sensor", "binary_sensor", "input_boolean", "switch", "number", "select"]})] : []),
        this.field("Vergleich", condition, "op", (condition.source === "window" ? [["eq", "Gleich"], ["ne", "Ungleich"]] :
          [["eq", "Gleich"], ["ne", "Ungleich"], ["lt", "Kleiner"], ["le", "Kleiner oder gleich"], ["gt", "Grösser"], ["ge", "Grösser oder gleich"]])),
        this.field("Vergleichswert", condition, "value", condition.source === "window" ? [["on", "Aktiv"], ["off", "Inaktiv"]] : condition.source === "price" ? "number" : "text", {keepEmpty: true}),
      ), this.removeButton(rule.conditions, condition, "Bedingung entfernen")));
  }

  addCondition(rule) {
    return this.button("Bedingung hinzufügen", () => {
      rule.conditions.push({source: "entity", op: "eq", value: ""});
      this.changed();
      this.render();
    });
  }

  deviceRule(rule) {
    return this.box(rule.name || "Neuer Geräteablauf", this.fields(
      this.field("Regelname", rule, "name"),
      this.field("Gerätegruppe", rule, "group", this.optionsForGroups()),
      this.field("Priorität", rule, "priority", "number", {step: 1, default: 0}),
      this.field("Geräteablauf aktiv", rule, "enabled", "checkbox"),
    ), el("p", "Startaktionen laufen einmal je erfüllter Bedingung. Ende-Aktionen laufen, wenn die Regel nicht mehr gilt."),
    ...this.ruleConditions(rule), this.addCondition(rule),
    this.sequence(rule.start, "Beim Start"),
    this.sequence(rule.stop, "Beim Ende (optional)"),
    this.removeButton(this.work.device_rules, rule, "Geräteablauf entfernen"));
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

  batteryCycle() {
    const cycle = this.work.battery_cycle;
    const thresholds = cycle.pv_release !== "none";
    return [
      el("p", "Open HEMS lädt bis zur oberen Grenze. Danach versorgt die Batterie den Hausverbrauch bis zur unteren Grenze."),
      this.box("Steuerung",
        this.field("PV-Batteriesteuerung aktiv", cycle, "enabled", "checkbox"),
        this.fields(
          this.field("Fronius Betriebsart", cycle, "mode_entity", "entity", {domains: ["select"]}),
          this.field("Fronius Netzladefreigabe", cycle, "grid_charge_switch", "entity", {domains: ["switch"]}),
        ),
        el("p", "Open HEMS schaltet vor der Ladefreigabe die Netzladung aus und prüft die Rückmeldung von Fronius."),
      ),
      this.box("Ladezustand", this.fields(
        this.field("Laden bis (%)", cycle, "upper_soc", "number", {default: 80, min: 0, max: 100}),
        this.field("Entladen bis (%)", cycle, "lower_soc", "number", {default: 35, min: 0, max: 100}),
      )),
      this.box("PV-Freigabe",
        this.field("Zusätzliche PV-Freigabe", cycle, "pv_release", [["thresholds", "Nach PV-Schwellen"], ["none", "Ohne zusätzliche Freigabe"]], {default: "thresholds", render: true}),
        ...(thresholds ? [this.fields(
          this.field("Mindest-PV-Überschuss (W)", cycle, "min_surplus_w", "number", {min: 1}),
          this.field("Mindest-PV-Leistung (W)", cycle, "min_pv_w", "number", {min: 1}),
          this.field("Schwellen verknüpfen", cycle, "combination", [["all", "Beide (UND)"], ["any", "Mindestens eine (ODER)"]], {default: "all"}),
          this.field("PV-Freigabe stabil für (s)", cycle, "stability_seconds", "number", {default: 30, min: 0, max: 3600}),
        ), el("p", "Die Wattwerte sind Startschwellen. Ordne unter Messungen die PV-Leistung und für den Überschuss zusätzlich die Netz- und Batterieleistung zu.")]
          : [el("p", "Der Wechselrichter lädt in der Ladephase, sobald PV-Energie verfügbar ist. Als Messwert für den Zyklus genügt der Ladezustand.")]),
      ),
      this.config.battery_rules_supported === true ? this.box("Entladeprofile",
        el("p", "Lege maximale Entladeleistungen fest. Wann ein Profil gilt, legst du unter Regeln fest."),
        ...(cycle.discharge_profiles || []).map(profile => this.box(profile.name || "Neues Entladeprofil", this.fields(
          this.field("Profilname", profile, "name"),
          this.field("Maximale Entladeleistung (W)", profile, "watts", "number", {min: 1}),
        ), this.removeButton(cycle.discharge_profiles, profile, "Entladeprofil entfernen"))),
        this.button("Entladeprofil hinzufügen", () => this.add(cycle.discharge_profiles ||= [], {name: ""})),
      ) : this.box("Entladeprofile",
        el("p", batteryRulesUnavailable),
        this.field("Prioritätsgrenze für Eingangsfreigaben", cycle, "priority", "number", {default: 0, min: -10000, max: 10000, step: 1}),
      ),
    ];
  }

  efficiency() {
    const kinds = [
      ["inverter", "Wechselrichter AC/DC"], ["power_ratio", "Wirkungsgrad aus zwei Leistungswerten"], ["battery_power", "Batterie mit Leistung"], ["battery_counters", "Batterie mit Energiezählern"], ["heating", "Heizung"],
    ];
    const profiles = this.work.profiles.map(profile => {
      const fields = this.fields(this.field("Name der Berechnung", profile, "name"),
        this.field("Gruppe", profile, "group", this.optionsForGroups()),
        this.field("Berechnung", profile, "kind", kinds, {render: true, after: () => {
          for (const key of ["ac", "dc", "soc", "power", "charged", "discharged", "electric", "thermal", "room"]) delete profile[key];
        }}));
      const sources = {
        inverter: [["ac", "AC-Ausgangsleistung"], ["dc", "DC-Eingangsleistung"]],
        power_ratio: [["ac", "Nutzleistung"], ["dc", "Aufgenommene Leistung"]],
        battery_power: [["soc", "Ladezustand"], ["power", "Batterieleistung"]],
        battery_counters: [["soc", "Ladezustand"], ["charged", "Ladeenergiezähler"], ["discharged", "Entladeenergiezähler"]],
        heating: [["electric", "Elektrischer Energiezähler"], ["thermal", "Wärmeenergiezähler (für COP)"], ["room", "Raumtemperatur (für Temperaturänderung)"]],
      }[profile.kind];
      const extra = sources.map(([key, title]) => this.field(title, profile, key, "entity"));
      if (profile.kind === "battery_power") extra.push(this.field("Positive Leistung bedeutet", profile, "direction", [["positive_discharge", "Entladen"], ["positive_charge", "Laden"]], {default: "positive_discharge"}));
      if (profile.kind.startsWith("battery_")) extra.push(this.field("Plausibilitätsgrenze (W)", profile, "maximum_power", "number", {default: 20000, min: 100}));
      return this.box(profile.name || "Neue Berechnung", fields, this.fields(...extra), this.removeButton(this.work.profiles, profile));
    });
    return [el("p", "Batterien werden über dieselben zehn Prozentpunkte beim Laden und Entladen verglichen. Bei der Heizung erscheinen COP oder Temperaturänderung pro kWh, je nach Messung."),
      ...profiles, this.button("Berechnung hinzufügen", () => this.add(this.work.profiles, {kind: "inverter", name: ""}))];
  }

  tariffs() {
    const tariff = this.config.options.tariff;
    const mode = this.work.tariff_mode || (tariff.price_url ? "api" : tariff.price_source ? "sensor" : "off");
    const type = {mode: mode === "legacy" ? (tariff.price_url ? "api" : tariff.price_source ? "sensor" : "off") : mode};
    const fields = [this.field("Preisquelle", type, "mode", [["off", "Aus"], ["api", "HTTPS-API"], ["sensor", "Home-Assistant-Tarifsensor"], ["weekly", "Eigener Wochentarif"]], {
      render: true, after: mode => { this.work.tariff_mode = mode; },
    })];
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
        numeric: true, render: true, after: value => { this.previewDay = value; },
      }), ...this.work.weekly.filter(row => row.day === day.value).sort((a, b) => a.start.localeCompare(b.start))
        .map(row => el("p", row.start + " – " + row.end + " · " + row.price + " CHF/kWh"))));
    }
    return [...fields, this.box("Günstigstes Zeitfenster", this.fields(
      this.field("Dauer (min)", tariff, "duration_minutes", "number", {default: 120, min: 15, step: 15}),
      this.field("Höchstpreis (CHF/kWh)", tariff, "maximum_price", "number"),
    ), this.advanced("Bestehende Tarif-Schaltgruppe",
      this.field("Anlaufstrom aller Lasten je Phase (A)", tariff, "start_current_a", "number", {min: 0.5}),
      this.entityList(tariff, "switches"),
    ))];
  }
}

if (!customElements.get("open-hems-settings")) customElements.define("open-hems-settings", OpenHemsSettings);
