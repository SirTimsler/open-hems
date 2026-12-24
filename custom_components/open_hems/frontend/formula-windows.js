// The coordinator owns measurement state. The editor only changes the draft.
const methods = [
  ["delta", "Differenz (Ende − Start)", "Difference (end − start)"],
  ["counter", "Zählerzuwachs (kWh)", "Energy counter increase (kWh)"],
  ["energy", "Energie aus Leistung (kWh)", "Energy from power (kWh)"],
  ["positive", "Positive Leistung → kWh", "Positive power → kWh"],
  ["negative", "Negative Leistung → kWh (Betrag)", "Negative power → kWh (absolute)"],
  ["average", "Zeitlicher Mittelwert", "Time-weighted mean"],
  ["start", "Startwert", "Initial value"],
  ["end", "Endwert", "Final value"],
];

export function methodOptions(german) {
  return methods.map(([id, de, en]) => [id, german ? de : en]);
}

export function measuredName(editor, token, name) {
  const data = editor.config.data;
  if (token.entity && token.entity === data.battery_power_entity &&
      ["positive", "negative"].includes(token.measurement)) {
    const discharging = (token.measurement === "positive") === (data.battery_positive_is_discharge ?? true);
    if (discharging) return editor.german ? "Entladeenergie" : "Discharge energy";
    return editor.german ? "Ladeenergie" : "Charge energy";
  }
  const method = methods.find(([id]) => id === token.measurement);
  return method ? method[editor.german ? 1 : 2] + " (" + name + ")" : name;
}

export function defaultMethod(hass, entity) {
  const unit = hass.states?.[entity]?.attributes?.unit_of_measurement;
  if (["Wh", "kWh", "MWh"].includes(unit)) return "counter";
  if (["W", "kW", "MW"].includes(unit)) return "energy";
  return "delta";
}

function socWindow(data, mode, source = data.battery_soc_entity) {
  const range = mode === "soc_delta" ? {delta:10} : {start:40, end:80, round_trip:false};
  return {mode, ...range, ...(source ? {battery_soc_entity:source} : {})};
}

export function batteryFormula(data, german) {
  const dischargePositive = data.battery_positive_is_discharge ?? true;
  const power = discharge => ({
    kind:"entity", entity:data.battery_power_entity,
    measurement:discharge === dischargePositive ? "positive" : "negative",
  });
  return {
    name:german ? "Batteriezyklus" : "Battery cycle", unit:"%",
    window:socWindow(data, "soc_delta"),
    tokens:[power(true), {kind:"operator", value:"/"}, power(false),
      {kind:"operator", value:"*"}, {kind:"number", value:100}],
  };
}

export function windowFields(editor, formula, update) {
  if (!editor.config.formula_readouts) return {fields:[], hints:[]};
  const t = (de, en) => editor.german ? de : en;
  const win = formula.window;
  const mode = editor.field(t("Messart", "Measurement"), {mode:win?.mode || "live"}, "mode", [
    ["live", t("Live-Werte", "Live readings")],
    ["duration", t("Feste Dauer", "Fixed duration")],
    ["soc_delta", t("SOC-Differenz", "SOC difference")],
    ["soc", t("Fester SOC-Bereich", "Fixed SOC range")],
  ], {render:true, after: selected => {
    if (selected === "live") delete formula.window;
    else if (selected === "duration") formula.window = {mode:"duration", minutes:60};
    else formula.window = socWindow(editor.config.data, selected, win?.battery_soc_entity);
    for (const token of formula.tokens) {
      if (token.kind !== "entity") continue;
      if (formula.window) {
        delete token.reference;
        token.measurement ??= defaultMethod(editor.hass, token.entity);
      } else delete token.measurement;
    }
  }});
  if (!win) return {fields:[mode], hints:[]};
  const help = document.createElement("small");
  help.className = "formula-help";
  if (win.mode === "duration") {
    help.textContent = t(
      "Alle Entitäten werden ab dem ersten gültigen Messwert gemeinsam gemessen. Nach Ablauf beginnt die nächste Messung.",
      "All inputs share one interval starting at the first valid reading. The next interval starts automatically.");
    const duration = editor.field(t("Dauer (Minuten)", "Duration (minutes)"), win, "minutes",
      "number", {min:1, max:525600, step:1, required:true, after:update});
    return {fields:[mode, duration], hints:[help]};
  }
  const source = editor.field(t("SOC-Entität", "SOC entity"), win, "battery_soc_entity", "entity", {after:update});
  if (win.mode === "soc_delta") {
    const delta = editor.field(t("SOC-Differenz (Prozentpunkte)", "SOC difference (percentage points)"),
      win, "delta", "number", {min:0.1, max:100, step:0.1, required:true, after:update});
    help.textContent = t(
      "Der Messbereich folgt dem höchsten erreichten SOC. Bei 10 Prozentpunkten und einem Höchststand von 73 % misst Open HEMS von 63 auf 73 % und zurück auf 63 %.",
      "The range follows the highest SOC reached. With a 10-point difference and a peak of 73%, Open HEMS measures from 63% to 73% and back to 63%.");
    return {fields:[mode, source, delta], hints:[help]};
  }
  const limits = {min:0, max:100, required:true, after:update};
  help.textContent = t(
    "Ein höheres Ziel misst beim Laden, ein tieferes beim Entladen. Nur Werte innerhalb der Grenzen zählen. Die Batterie wird dabei nicht gesteuert.",
    "A higher target measures charging and a lower target measures discharging. Only readings within the limits count. This does not control the battery.");
  const cycle = editor.field(t("Vollständiger Zyklus bis zurück zum Start-SOC", "Full cycle back to the starting SOC"),
    win, "round_trip", "checkbox", {after:update});
  return {
    fields:[mode, source,
      editor.field(t("Start-SOC (%)", "Start SOC (%)"), win, "start", "number", limits),
      editor.field(t("Ziel-SOC (%)", "Target SOC (%)"), win, "end", "number", limits)],
    hints:[cycle, help],
  };
}

export function measurementResult(editor, formula, status) {
  const t = (de, en) => editor.german ? de : en;
  const win = formula.window;
  const saved = editor.savedConfig?.options.workspace?.formulas?.find(row => row.id === formula.id);
  const sameInputs = saved && !editor.imported &&
    JSON.stringify([saved.window, saved.tokens]) === JSON.stringify([win, formula.tokens]);
  const data = sameInputs ? editor.config.formula_readouts?.[formula.id] : null;
  const date = stamp => new Date(stamp * 1000).toLocaleString(editor.hass.language || "de-CH",
    {dateStyle:"short", timeStyle:"medium", timeZone:editor.hass.config?.time_zone});
  const percent = value => value.toLocaleString(editor.hass.language || "de-CH", {maximumFractionDigits:4}) + " %";
  const cycle = (low, high) => [low, high, low].map(percent).join(" → ");
  const message = [];
  const issues = {
    missing: t("Wert fehlt oder ist veraltet", "Missing or stale reading"),
    counter_unit: t("Zähler in Wh, kWh oder MWh wählen", "Choose a counter in Wh, kWh or MWh"),
    power_unit: t("Leistung in W, kW oder MW wählen", "Choose power in W, kW or MW"),
    gap: t("Messlücke · neuer Start", "Measurement gap · restarting"),
    reset: t("Zähler zurückgesetzt · neuer Start", "Counter reset · restarting"),
    unit_change: t("Einheit geändert · neuer Start", "Unit changed · restarting"),
    overflow: t("Zahlenbereich überschritten", "Numeric overflow"),
    formula_division_by_zero: t("Division durch null", "Division by zero"),
    formula_invalid_result: t("Ergebnis ausserhalb des Zahlenbereichs", "Result outside numeric range"),
  };
  if (!data) message.push(t("Die Messung beginnt nach dem Speichern.", "Measurement starts after saving."));
  else if (data.issue) message.push([issues[data.issue], data.entity].filter(Boolean).join(" · "));
  else if (win.mode === "soc_delta") {
    if (data.peak == null) message.push(t("Wartet auf Ladung", "Waiting for charging"));
    else if (data.lower_soc == null) message.push(t("Ladung läuft · bisher erreicht ", "Charging · reached ") + percent(data.peak));
    else if (data.returning) message.push(t("Entladung bis ", "Discharging to ") + percent(data.lower_soc));
    else message.push(t("Aktueller Messbereich", "Current range") + " · " + cycle(data.lower_soc, data.peak));
  } else if (data.started != null) {
    const target = win.mode === "soc" ? (data.returning ? win.start : win.end) + " %"
      : date(data.started + win.minutes * 60);
    message.push(t("Misst seit ", "Measuring since ") + date(data.started) + " → " + target);
  } else if (win.mode === "soc") {
    const path = win.round_trip ? [win.start, win.end, win.start] : [win.start, win.end];
    message.push(t("Wartet auf Start bei ", "Waiting for start at ") + path.map(soc => soc + " %").join(" → "));
  }
  if (data?.last) {
    const last = data.last;
    const range = last.lower_soc == null ? "" : " · " + cycle(last.lower_soc, last.upper_soc);
    message.push(t("Letzte Messung", "Last measurement") + range, date(last.start) + " – " + date(last.end));
  }
  const text = message.join("\n");
  if (status.textContent !== text) status.textContent = text;
  status.classList.toggle("error", Boolean(data?.issue));
  return {last:data?.last, value:data?.value, error:issues[data?.error]};
}
