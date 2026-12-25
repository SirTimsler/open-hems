// PV devices own their ratings. The rule only links device IDs and optional preferences.
const translate = language => (de, en) => (language || "de").startsWith("de") ? de : en;
const note = text => {
  const p = document.createElement("p");
  p.textContent = text;
  return p;
};

export function pvButton(panel) {
  const t = translate(panel.hass.language);
  return panel.button(t("PV-Verbraucher hinzufügen", "Add PV load"), () => panel.add(panel.work.loads,
    {name: "", mode: "pv", control: "profile", enabled: false, phases: []}));
}

export function pvLoadCard(panel, load) {
  const t = translate(panel.hass.language);
  const field = (label, key, type, options) => panel.field(label, load, key, type, options);
  const profile = load.control === "profile";
  const fixed = load.control === "switch";
  const options = [
    ["profile", t("Nur planen, ohne Ausgang", "Planning only, no output")],
    ["switch", t("Feste Leistung mit Schalter", "Fixed power with switch")],
    ["watts", t("Leistungsvorgabe in W", "Power setpoint in W")],
    ["amps", t("Ladestrom in A, symmetrisch", "Symmetric charging current in A")],
    ["feed_in", t("Netzmesswert in W, z. B. ASKOHEAT+", "Grid reading in W, e.g. ASKOHEAT+")],
  ];
  const body = [
    panel.fields(
      field(t("Name der Last", "Load name"), "name"),
      field(t("Gruppe", "Group"), "group", panel.optionsForGroups()),
      field(t("Ansteuerung", "Control"), "control", options, {render:true, after: value => {
        load.enabled = false;
        delete load.output;
        if (value === "profile") {
          delete load.switch;
          delete load.power;
          load.phases = [];
        }
        if (value === "switch") {
          delete load.max_power_w;
          delete load.step_w;
        }
      }}),
    ),
    panel.fields(
      field(fixed ? t("Feste Leistung (W)", "Fixed power (W)") : t("Mindestleistung (W)", "Minimum power (W)"), "min_power_w", "number", {min:1}),
      ...fixed ? [] : [
        field(t("Maximalleistung (W)", "Maximum power (W)"), "max_power_w", "number", {min:1}),
        field(t("Schrittweite (W)", "Step (W)"), "step_w", "number", {min:1}),
      ],
    ),
    field(t("Anforderung, z. B. Auto verbunden (optional)", "Demand, e.g. car plugged in (optional)"), "request", "entity",
      {domains:["sensor","binary_sensor","input_boolean"]}),
  ];
  if (profile) {
    body.push(note(t("Dieses Profil gibt nur eine Empfehlung ab. Ohne Maximalleistung gilt eine feste Stufe.",
      "This profile only suggests a load. Leave maximum power empty for a single step.")));
  } else {
    body.push(panel.fields(
      field(t("Gemessene Geräteleistung (W oder kW)", "Measured device power (W or kW)"), "power", "entity"),
      ...fixed ? [] : [field(t("Zahlenwert am Gerät", "Device number"), "output", "entity", {domains:["number"]})],
      field(fixed ? t("Freigabeschalter", "Enable switch") : t("Freigabeschalter (optional)", "Enable switch (optional)"),
        "switch", "entity", {domains:["switch"]}),
    ));
    if (load.control === "feed_in") {
      body.push(note(t("Der Zahlenwert muss Einspeisung negativ und Bezug positiv in Watt verarbeiten. Nur eine Quelle darf ihn schreiben. Geräteeigene Abschaltung bei Kommunikationsausfall prüfen.",
        "The number must accept negative export and positive import in watts. Use one writer only. Check local shutdown on communication loss.")));
    } else if (!fixed) {
      body.push(note(t("Ohne Schalter muss der Zahlenwert 0 als Stopp unterstützen.",
        "Without a switch the number must support 0 as a stop command.")));
    }
    if (load.control === "amps") {
      body.push(note(t("Bei 230 V pro Phase entsprechen 3 × 6 A einer Mindestleistung von 4140 W und 1 A einer Stufe von 690 W.",
        "At 230 V per phase, 3 × 6 A requires 4140 W. Each 1 A step uses 690 W.")));
    }
    body.push(note(t("Genutzte Aussenleiter wählen. Ohne gemessenen Gerätestrom bleibt je Phase der volle Maximalstrom reserviert.",
      "Select all connected phases. Without measured device current, the full rated current is reserved on each phase.")));
    for (const phase of ["l1","l2","l3"]) {
      const row = load.phases.find(item => item.phase === phase);
      const name = phase.toUpperCase();
      body.push(panel.fields(
        panel.field(name, {used:!!row}, "used", "checkbox", {render:true, after: used => {
          if (used) load.phases.push({phase});
          else load.phases.splice(load.phases.indexOf(row), 1);
        }}),
        ...row ? [
          panel.field(t("Maximalstrom ", "Maximum current ") + name + " (A)", row, "maximum", "number", {min:0.01}),
          panel.field(t("Gerätestrom ", "Device current ") + name + t(" (optional)", " (optional)"), row, "current", "entity"),
        ] : [],
      ));
    }
    body.push(panel.fields(
      field(t("Mindestlaufzeit bei ausreichender PV (min)", "Minimum runtime with enough PV (min)"), "min_on", "number", {min:0, default:0}),
      field(t("Mindestpause (min)", "Minimum off time (min)"), "min_off", "number", {min:0, default:0}),
    ), field(t("Steuerung durch PV-Regel erlauben", "Allow PV rule control"), "enabled", "checkbox"));
  }
  body.push(note(t("In der Regel für die PV-Überschussverteilung auswählen.", "Select this load in a solar surplus allocation rule.")));
  body.push(panel.button(t("PV-Verbraucher entfernen", "Remove PV load"), () => {
    for (const plan of panel.work.battery_rules.filter(rule => rule.action === "dispatch")) {
      plan.loads = plan.loads.filter(ref => ref.load !== load.id);
      if (!plan.loads.length) plan.enabled = false;
    }
    panel.work.loads.splice(panel.work.loads.indexOf(load), 1);
    panel.changed();
    panel.render();
  }));
  return panel.box(load.name || t("Neuer PV-Verbraucher", "New PV load"), ...body);
}

export function pvRule(panel, plan) {
  const t = translate(panel.hass.language);
  const input = (label,key,type,options) => panel.field(label,plan,key,type,options);
  const fields = [];
  if (plan.action === "pv_priority") {
    const sunset = plan.deadline === "sunset";
    fields.push(
      note(t("Das Ziel stammt aus der aktiven Ladegrenze. Ohne Ladeziel behält die Batterie dauerhaft Vorrang.",
        "The active charge target sets the goal. With no target the battery retains priority.")),
      panel.fields(
        input(t("Ladestrategie", "Charging strategy"), "strategy", [
          ["fast", t("Batterie schnellstmöglich laden", "Charge battery as early as possible")],
          ["optimized", t("Eigenverbrauch optimieren", "Optimize self-consumption")],
        ], {render:true}),
      ),
      note(plan.strategy === "optimized"
        ? t("Eine ganze Stufe darf früher starten, wenn schwächere PV-Leistung später zum Nachladen reicht. Ohne Prognose hat die Batterie Vorrang.",
          "A full step may start early if weaker PV later can cover the charge. Without a forecast the battery comes first.")
        : t("Bis zum Ziel bleibt nur die tatsächliche Einspeisung für andere Lasten. Die Prognose zeigt die früheste Zielzeit.",
          "Until the target is reached, only actual grid export goes to other loads. The forecast estimates the earliest target time.")),
      panel.fields(
        input(t("Ladewirkungsgrad (%)", "Charging efficiency (%)"), "efficiency", "number", {min:1,max:100,default:95}),
        input(t("Prognosereserve (%)", "Forecast reserve (%)"), "reserve_pct", "number", {min:0,max:100,default:15}),
        panel.field(t("Bis Sonnenuntergang", "By sunset"), {sunset}, "sunset", "checkbox",
          {render:true, after: on => { plan.deadline = on ? "sunset" : "16:00"; }}),
        ...sunset ? [] : [input(t("Zielzeit", "Target time"), "deadline", "time")],
      ),
    );
    return panel.box(t("PV-Ladepriorität", "Solar charging priority"), ...fields);
  } else {
    fields.push(
      input(t("Leistungsreserve (W)", "Power margin (W)"), "margin_w", "number", {min:0,default:50}),
      note(t("Wähle mindestens eine Last. Eine höhere Zahl gibt Vorrang. Bei gleicher Priorität gewinnt die Last mit der grössten nutzbaren Leistung.",
        "Select at least one load. A larger number takes precedence. Equal priorities favour the highest usable power.")),
    );
    const loads = panel.work.loads.filter(load => load.mode === "pv");
    if (!loads.length) fields.push(note(t("Erfasse zuerst unter Lasten einen PV-Verbraucher.", "Add a PV device under Loads first.")));
    for (const load of loads) {
      const ref = plan.loads.find(item => item.load === load.id);
      const status = load.control === "profile" ? t(" · nur Planung", " · plan only") : !load.enabled ? t(" · deaktiviert", " · disabled") : "";
      fields.push(panel.fields(
        panel.field(load.name + " · " + (load.min_power_w ?? "–") + " W" + status, {selected:!!ref}, "selected", "checkbox",
          {render:true, after: on => {
            if (on) plan.loads.push({load:load.id});
            else plan.loads.splice(plan.loads.indexOf(ref),1);
          }}),
        ...ref ? [panel.field(t("Priorität (optional)", "Priority (optional)"), ref, "priority", "number", {min:0,max:10000,step:1,default:0})] : [],
      ));
    }
  }
  return panel.box(t("PV-Verteilung", "PV allocation"), ...fields);
}

export function pvSummary(row, language, fallback = {}) {
  const t = translate(language);
  const labels = {
    pv_selected:t("Last ausgewählt","Load selected"),
    pv_early:t("Stufe vorgezogen","Step brought forward"),
    pv_charging:t("Batterie hat Vorrang","Battery takes priority"),
    pv_profile:t("Empfehlung ohne Ansteuerung","Suggestion only"),
    pv_waiting_mode:t("Warte auf bestätigte Batteriebetriebsart","Waiting for battery mode confirmation"),
    pv_mode_blocked:t("Batteriebetriebsart sperrt die PV-Verteilung","Battery mode blocks PV allocation"),
    pv_no_draw:t("Keine Leistungsaufnahme, erneute Prüfung in fünf Minuten","No power draw, retry in five minutes"),
    pv_handover:t("Warte auf Abschaltung der anderen Last","Waiting for previous load to stop"),
    pv_import:t("Netzbezug oder Batterieentladung","Grid import or battery discharge"),
    pv_insufficient:t("Keine Stufe passt","No step fits"),
    override:t("Manuell gesperrt","Manually blocked"),
  };
  const parts = [labels[row.reason] || fallback[row.reason] || row.reason];
  if (row.budget_w != null) parts.push(t("Überschuss vor Verteilung ", "Surplus before allocation ") + Math.round(row.budget_w) + " W");
  if (row.name) parts.push(row.name + " · " + Math.round(row.watts) + " W");
  if (row.signal != null) parts.push(t("Sollwert ", "Target ") + Math.round(row.signal) + " " + row.unit);
  if (row.needed_kwh > 0) {
    parts.push(t("Ladebedarf ", "Charge required ") + row.needed_kwh + " kWh");
    if (row.available_kwh != null) {
      parts.push(t("Ladbar ", "Available ") + row.available_kwh + " kWh");
      parts.push(row.earliest ? t("Ziel frühestens um ", "Earliest target ") + row.earliest : t("Zielzeit gefährdet", "Target at risk"));
    } else parts.push(t("Keine Restprognose", "No remaining forecast"));
  }
  return parts.join(" · ");
}

// Use the local timestamps from Home Assistant even if the phone is abroad.
export function morningSummary(row, german, short = false) {
  const t = (de, en) => german ? de : en;
  const caption = t("Morgenreserve", "Morning reserve");
  const blocked = t("Entladung gesperrt", "Discharge blocked");
  if (row.reason) {
    const cause = {
      morning_no_floor: t("Keine aktive Entladegrenze", "No active discharge floor"),
      morning_no_base: t("Aktuelle Grundlast fehlt", "Current baseload unavailable"),
      morning_no_capacity: t("Batteriekapazität fehlt", "Battery capacity missing"),
      morning_no_forecast: t("Aktuelle PV-Stundenprognose fehlt", "Hourly solar forecast unavailable"),
      morning_no_coverage: t("PV deckt die Grundlast voraussichtlich nicht", "No hour covers baseload"),
      battery_missing_measurement: t("Ladezustand fehlt", "Missing state of charge"),
    }[row.reason];
    return [caption, cause, blocked].filter(Boolean).join(" · ");
  }
  const fmt = new Intl.NumberFormat(german ? "de-CH" : "en-GB", {maximumFractionDigits:2});
  const amount = value => fmt.format(value) + " kWh";
  const remaining = row.available_kwh > 0
    ? (t("Für die Nacht frei ", "Available tonight ") + amount(row.available_kwh)) : blocked;
  const limit = t("Nachtgrenze ", "Night floor ") + fmt.format(row.limit_soc) + " %";
  if (short) return [limit, remaining].join(" · ");
  const interval = row.start.slice(11, 16) + "–" + row.coverage.slice(11, 16);
  return [caption + " " + amount(row.energy_kwh), fmt.format(row.base_w) + " W " + interval,
    t("Mindest-SOC ", "Minimum SOC ") + fmt.format(row.minimum_soc) + " %", limit, remaining].join(" · ");
}
