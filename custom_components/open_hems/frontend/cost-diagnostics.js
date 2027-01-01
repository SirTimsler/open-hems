// Amounts, forecast deviations and evidence come from the same interval in the ledger.
const de = {
  title: "Ursachenanalyse", day: "Tag auswählen", negative: "mit Mehrkosten ab 1 Rp.",
  smallGain: "Plus unter 1 Rp.", smallLoss: "Minus unter 1 Rp.",
  minor: "Saldo der Abweichungen unter 1 Rp.", showAll: "Alle Viertelstunden anzeigen",
  hideMinor: "Kleine Abweichungen zusammenfassen",
  minorInfo: "Pro Viertelstunde können kleine Differenzen entstehen, bis der Wechselrichter auf Lastwechsel reagiert. Der Tageswert enthält diesen Saldo.",
  scope: "Die letzten 14 Tage, soweit erfasst. Ein Minus kann sich später ausgleichen. Die Beträge gehören zum Open-HEMS-Anteil und werden nicht zusätzlich verrechnet.",
  empty: "Für diesen Monat sind keine Detaildaten der letzten 14 Tage verfügbar.",
  order: "Grösste Mehrkosten zuerst", timeline: "Zeitlicher Verlauf",
  driver: {import_delta: "Höhere Bezugskosten", credit_delta: "Weniger Einspeisevergütung",
    stock: "Geringerer Energievorrat im Vergleich", outside_shift: "Teurerer Laststart"},
  parts: {import_delta: "Bezugskosten", credit_delta: "Einspeisevergütung", stock: "Änderung des Energievorrats", outside_shift: "Laststart ausserhalb der Simulation"},
  comparison: "Beitrag zur Ersparnis gegenüber der Vergleichsanlage", result: "Davon durch Open HEMS",
  reference: "Netzkosten im Vergleich", factors: "Wirkungsgrad Batterie / Wechselrichter",
  actual: "Netzkosten tatsächlich", real: "SOC tatsächlich", virtual: "SOC Vergleichsanlage",
  start: "Zu Beginn", buy: "Bezug", sell: "Einspeisung", stored: "Speicherwert", changed: "Werte wechselten im Zeitraum.",
  house: "Hausverbrauch", solar: "PV-Erzeugung", predicted: "PV-Prognose", measured: "Gemessene PV", difference: "Abweichung",
  matched: "Überlappende Messzeit", noForecast: "Keine vergleichbare PV-Prognose.",
  weather: "Eine Prognoseabweichung allein belegt keinen Steuerungsfehler.",
  shift: "Laststart tatsächlich / üblich", load: "Änderung der Last im Vergleich",
  evidence: "Beobachtungen", rule: "Batterieregel", priority: "Priorität",
  selected: "Auswahl und Messwerte zeigen den damaligen Zustand. Der Einfluss einer einzelnen Regel ist damit nicht nachgewiesen.",
  mode: "Betriebsart angefordert / gemeldet", morning: "Morgenreserve", floor: "Entladegrenze erreicht.",
  override: "Eine Regel mit höherer Priorität hatte Vorrang.", invalid: "Regelwerte fehlten oder waren ungültig.",
  changedRule: "Die Steuerung änderte sich im Zeitraum. Einzelheiten stehen im Betriebsprotokoll.",
  partial: "Batterievergleich", command: "Befehl zeitweise unbestätigt.", state: "Steuerungsstatus",
  nextDay: "Prognose für", incomplete: "Noch kein vollständig erfasster Vergleichstag.", custom_limits: "Leistungsgrenzen",
};
const en = {
  title: "Cost analysis", day: "Select day", negative: "with extra costs of CHF 0.01 or more",
  smallGain: "Gain below CHF 0.01", smallLoss: "Loss below CHF 0.01",
  minor: "Balance of differences below CHF 0.01", showAll: "Show all intervals",
  hideMinor: "Group small differences",
  minorInfo: "Small differences per quarter hour can reflect inverter response time after load changes. The daily amount includes this balance.",
  scope: "Available intervals in the last 14 days. A loss can be offset later. The amounts are already included in savings from Open HEMS.",
  empty: "No interval data from the last 14 days is available for this month.",
  order: "Largest extra costs first", timeline: "Chronological order",
  driver: {import_delta: "Higher import costs", credit_delta: "Lower feed-in credits",
    stock: "Lower relative energy stock", outside_shift: "More expensive load start"},
  parts: {import_delta: "Import costs", credit_delta: "Feed-in credits", stock: "Change in stored energy", outside_shift: "Load outside simulation"},
  comparison: "Contribution to savings compared with the reference system", result: "Savings from Open HEMS",
  reference: "Reference grid costs", factors: "Battery / inverter efficiency",
  actual: "Actual grid costs", real: "Actual SOC", virtual: "Reference SOC",
  start: "At the start", buy: "Import", sell: "Feed-in", stored: "Stored energy", changed: "Values changed during the interval.",
  house: "Household demand", solar: "PV generation", predicted: "PV forecast", measured: "Measured PV", difference: "Difference",
  matched: "Matching duration", noForecast: "No comparable PV forecast.",
  weather: "A forecast deviation alone does not establish a control error.",
  shift: "Actual / usual load start", load: "Change in reference load",
  evidence: "Observations", rule: "Battery rule", priority: "Priority",
  selected: "The readings and decisions describe conditions at the time. They do not establish the effect of any single rule.",
  mode: "Mode requested / reported", morning: "Morning reserve", floor: "Discharge floor reached.",
  override: "A higher-priority rule took precedence.", invalid: "Rule inputs were missing or invalid.",
  changedRule: "Control changed during this interval. See the decision log for individual changes.",
  partial: "Battery comparison", command: "Command temporarily unconfirmed.", state: "Control status",
  nextDay: "Forecast for", incomplete: "No complete comparison day available yet.", custom_limits: "Power limits",
};

export function diagnostics(days, hass, entry, language, el, labels, common) {
  const t = language.startsWith("de") ? de : en;
  const panel = el("details", null, "cost-analysis");
  panel.append(el("summary", t.title));
  if (!days?.length) {
    panel.append(el("small", t.empty));
    return panel;
  }
  const fmt = new Intl.NumberFormat(language, {maximumFractionDigits: 3});
  const number = n => Number.isFinite(n) ? fmt.format(n) : "–";
  const money = n => n !== 0 && Math.abs(n) < 0.0005
    ? (n < 0 ? "> −" : "< ") + number(0.001) + " CHF" : number(n) + " CHF";
  const energy = n => number(n) + " kWh";
  const rate = n => number(n) + " CHF/kWh";
  const range = (a, b) => number(a) + " → " + number(b) + " %";
  const mode = v => labels["battery_mode_" + v] || t[v] || "–";
  const date = new Intl.DateTimeFormat(language, {day:"numeric", month:"short", timeZone:"UTC"});
  const rounded = new Intl.NumberFormat(language, {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const balance = value => Math.abs(value) < 1e-10 ? rounded.format(0) + " CHF"
    : Math.abs(value) < 0.01 - 1e-10 ? (value < 0 ? t.smallLoss : t.smallGain)
    : rounded.format(value) + " CHF";
  const picker = el("select");
  picker.setAttribute("aria-label", t.day);
  for (const item of days) {
    const option = el("option", date.format(new Date(item.day)) + " · " + balance(item.saving) +
      (item.negative ? " · " + item.negative + " " + t.negative : ""));
    option.value = item.day;
    picker.append(option);
  }
  const order = el("button", t.timeline, "savings-retry");
  order.type = "button";
  const list = el("div");
  const group = el("div", null, "cost-minor");
  const subtotal = el("strong");
  const toggle = el("button", t.showAll, "savings-retry");
  toggle.type = "button";
  group.append(subtotal, el("small", t.minorInfo), toggle);
  group.hidden = true;
  let rows, chronological = false, showAll = false, request = 0;
  panel.append(el("small", t.scope), picker, replayPanel(picker, hass, entry, language, el, labels, common, mode, number, money), group, order, list);
  function interval(row) {
    const detail = el("details", null, "cost-window");
    const summary = el("summary");
    const offset = row.start.slice(-6);
    const stamp = row.start.slice(11, 16) + "–" + row.end.slice(11, 16);
    const total = el("strong", row.minor ? money(row.saving) : balance(row.saving));
    if (!row.minor) total.style.color = row.saving < 0 ? "var(--hems-error)" : row.saving > 0 ? "var(--hems-success)" : "inherit";
    summary.append(el("span", stamp), total);
    if (!row.minor && row.driver) summary.append(el("small", t.driver[row.driver]));
    detail.append(summary);
    function line(key, value) {
      const part = el("div", null, "cost-fact");
      part.append(el("span", key), el("b", value));
      detail.append(part);
    }
    const note = text => detail.append(el("small", text));
    note(t.comparison + " · UTC" + offset + (row.end.slice(-6) !== offset ? " → UTC" + row.end.slice(-6) : ""));
    for (const [key, label] of Object.entries(t.parts)) {
      if (row[key] != null) line(label, money(row[key]));
    }
    line(t.result, money(row.saving));
    if (row.seconds) {
      note(t.evidence);
      line(t.partial, number(row.seconds / 60) + " min");
      line(t.actual, money(row.actual));
      line(t.reference, money(row.virtual_cost));
      if (row.battery_factor_seconds != null) {
        line(t.factors, number(100 * row.battery_factor_seconds / row.seconds) + " % / " +
          number(100 * row.inverter_factor_seconds / row.seconds) + " %");
      }
      line(t.house, energy(row.house));
      line(t.solar, energy(row.pv));
      line(t.real, range(row.soc_start, row.soc_end));
      line(t.virtual, range(row.virtual_start, row.virtual_end));
      note(t.start);
      line(t.buy, rate(row.buy));
      line(t.sell, rate(row.sell));
      line(t.stored, rate(row.price));
      if (row.rates_changed) note(t.changed);
      const state = row.decision || {};
      if (state.requested || state.reported) line(t.mode, mode(state.requested) + " / " + mode(state.reported));
      if (labels[state.command]) note(labels[state.command]);
      if (labels[state.block || state.reason]) line(t.state, labels[state.block || state.reason]);
      for (const rule of state.rules || []) {
        const limit = rule.lower_soc ?? rule.upper_soc;
        const kind = labels["rule_kind_battery_" + rule.action] || t.rule;
        line("#" + rule.position + " · " + kind, t.priority + " " + rule.priority + (limit != null ? " · " + number(limit) + " %" : ""));
      }
      if (state.morning_soc != null) line(t.morning, number(state.morning_soc) + " %");
      if (state.reserve) note(t.floor);
      if (state.overridden) note(t.override);
      if (row.invalid) note(t.invalid);
      if (row.unconfirmed && !labels[state.command]) note(t.command);
      if (row.decision_changed) note(t.changedRule);
      if (row.forecast_seconds) {
        note(t.matched + " · " + number(row.forecast_seconds / 60) + " min");
        line(t.predicted, energy(row.forecast));
        line(t.measured, energy(row.matched_pv));
        line(t.difference, energy(row.pv_delta));
        note(t.weather);
      } else note(t.noForecast);
      if (row.tomorrow != null) {
        line(t.nextDay + " " + date.format(new Date(row.target_day)), energy(row.tomorrow));
        if (row.target_pv != null) {
          line(t.measured, energy(row.target_pv));
          line(t.difference, energy(row.target_delta));
          if (!row.forecast_seconds) note(t.weather);
        } else note(t.incomplete);
      }
    }
    for (const [actual, usual] of row.starts || []) line(t.shift, actual.slice(11,16) + " / " + usual.slice(11,16));
    if (row.load_priorities?.length) line(labels.rule_kind_load, t.priority + " " + row.load_priorities.join(", "));
    if (row.load_delta != null) line(t.load, energy(row.load_delta));
    note(t.selected);
    return detail;
  }
  function render() {
    if (!rows?.length) return list.replaceChildren(el("p", t.empty));
    const minor = rows.filter(row => row.minor);
    group.hidden = !minor.length;
    if (minor.length) {
      subtotal.textContent = t.minor + " · " + balance(minor.reduce((sum, row) => sum + row.saving, 0));
      toggle.textContent = showAll ? t.hideMinor : t.showAll;
      toggle.setAttribute("aria-expanded", String(showAll));
    }
    const visible = rows.filter(row => showAll || !row.minor);
    order.hidden = !visible.length;
    order.textContent = chronological ? t.order : t.timeline;
    if (chronological) visible.sort((a,b) => Date.parse(a.start) - Date.parse(b.start));
    list.replaceChildren(...visible.map(interval));
  }
  async function load() {
    const id = ++request;
    group.hidden = true;
    showAll = false;
    order.hidden = true;
    list.replaceChildren(el("p", common.loading));
    try {
      const data = await hass.callWS({type:"open_hems/savings", entry, day:picker.value});
      if (request !== id) return;
      rows = data;
      render();
    } catch {
      if (request !== id) return;
      const retry = el("button", common.retry, "savings-retry");
      retry.addEventListener("click", load);
      list.replaceChildren(el("p", common.error), retry);
    }
  }
  panel.addEventListener("toggle", () => { if (panel.open && !request) load(); });
  picker.addEventListener("change", load);
  toggle.addEventListener("click", () => { showAll = !showAll; render(); });
  order.addEventListener("click", () => { chronological = !chronological; render(); });
  return panel;
}

const replayDe = {
  title: "Regelsimulation", from: "Von", to: "Bis einschliesslich", rule: "Regel auswählen",
  intro: "Was hätte sich ohne diese Regel geändert? Beide Modellläufe verwenden dieselben Messdaten. Geräte und Einstellungen bleiben unverändert.",
  run: "Ohne Regel simulieren", missing: "Keine geeigneten Regeldaten in diesem Zeitraum. Die Aufzeichnung beginnt mit dem Update. Verfügbar sind bis zu 14 Tage.",
  invalid_period: "Prüfe die Daten. Wähle höchstens die letzten 14 Tage.", no_history: "Keine passenden Messdaten mehr verfügbar.",
  incomplete: "Der Vergleich ist unvollständig. Beziehe den tatsächlichen und den üblichen Laststart vollständig ein.",
  error: "Simulation nicht verfügbar. Öffne die Auswertung erneut.", old: "Frühere Regel",
  withRule: "Netzkosten mit Regel", withoutRule: "Netzkosten ohne Regel", actual: "Gemessene Netzkosten",
  benefit: "Geschätzte Ersparnis", loss: "Geschätzte Mehrkosten", zero: "Kein messbarer Unterschied im Modell",
  stock: "Korrektur für den Energievorrat", end: "End-SOC mit / ohne Regel", time: "Erfasste Zeit",
  different: "Abweichende Vorgaben oder Lastzeiten", first: "Erste Abweichung", versus: "mit / ohne Regel",
  floor: "Energiereserve", charge: "Ladegrenze", discharge: "Entladegrenze", power: "Betriebsart",
  detail: "Wie der Betrag entsteht", imports: "Bezugskosten", credits: "Einspeisevergütung",
  cause: "Grösster Beitrag", hours: "h", limits: "Modellgrenzen",
  scope: "Geschätzt aus Zeitabschnitten bis fünf Minuten. Die Einzelbeträge verschiedener Regeln können sich überschneiden. Sie werden nicht zur Ersparnis addiert.",
  warnings: {
    conditions: "Die damals erfüllten Bedingungen bleiben fest. Die Simulation berechnet Prioritäten und Batterieverlauf neu.",
    fixed_loads: "Die gemessene Nutzung der übrigen Verbraucher bleibt gleich.",
    morning: "Für die Morgenreserve fehlen Vergleichswerte. Die Entladung bleibt in dieser Situation gesperrt.",
    protected: "Schutzsperren oder unklare Tarifzustände begrenzen den Vergleich.",
    feedback: "Regelwerte oder Gerätebestätigungen fehlten zeitweise.",
    partial: "Der gewählte Zeitraum ist nur teilweise erfasst. Die Beträge gelten ausschliesslich für die erfasste Zeit.",
    gaps: "Nach Datenlücken oder einem Kapazitätswechsel starten beide Läufe erneut mit dem gemessenen SOC.",
    usual: "Ohne Startregel gilt die übliche Startzeit des gemessenen Vorgangs. Ein anderer Start durch eine Ersatzregel lässt sich nicht nachweisen.",
    grid_only: "Ohne Batteriesimulation werden für Laststarts nur die betroffenen Netzflüsse verglichen.",
    model: "Die modellierten Netzkosten mit Regel weichen vom Messwert ab. Prüfe die Vergleichsgrenzen und Wirkungsgrade.",
  },
};
const replayEn = {
  title: "Rule simulation", from: "From", to: "Through", rule: "Select rule",
  intro: "What would change without this rule? Both runs use the same measurements. Devices and settings remain unchanged.",
  run: "Simulate without rule", missing: "No suitable rule data in this period. Recording starts after the update and covers up to 14 days.",
  invalid_period: "Check the dates and choose up to the last 14 days.", no_history: "No matching measurements remain.",
  incomplete: "Incomplete comparison. Include both actual and usual load periods in full.",
  error: "Simulation unavailable. Reopen the analysis.", old: "Historical rule",
  withRule: "Grid costs with rule", withoutRule: "Grid costs without rule", actual: "Measured grid costs",
  benefit: "Estimated savings", loss: "Estimated extra costs", zero: "No measurable difference in the model",
  stock: "Stored energy adjustment", end: "Final SOC with / without rule", time: "Recorded time",
  different: "Different settings or load timing", first: "First difference", versus: "with / without rule",
  floor: "Stored reserve", charge: "Charge limit", discharge: "Discharge limit", power: "Operating mode",
  detail: "Calculation", imports: "Import costs", credits: "Feed-in credits",
  cause: "Largest contribution", hours: "h", limits: "Model limitations",
  scope: "Estimated using intervals up to five minutes. Effects of different rules can overlap. They are not added to savings.",
  warnings: {
    conditions: "Historical condition results are held fixed. Priorities and battery operation are recalculated.",
    fixed_loads: "Measured use of other loads stays fixed.",
    morning: "Missing morning reserve data. Discharge remains blocked in this situation.",
    protected: "Safety blocks or unknown tariff periods constrain this comparison.",
    feedback: "Some rule inputs or device confirmations were unavailable.",
    partial: "Coverage of the selected period is incomplete. Amounts only cover the recorded time.",
    gaps: "After gaps or a capacity change both runs restart from the measured SOC.",
    usual: "Without the start rule the load moves to its usual time. A different start by another rule cannot be verified.",
    grid_only: "Load starts outside battery simulation use only the affected grid flows.",
    model: "Modelled grid costs with the rule differ from the meter. Check the comparison limits and efficiencies.",
  },
};

function replayPanel(day, hass, entry, language, el, labels, common, mode, number, money) {
  const t = language.startsWith("de") ? replayDe : replayEn;
  const box = el("details", null, "rule-replay");
  box.append(el("summary", t.title), el("small", t.intro));
  const dates = el("div", null, "replay-dates");
  function field(parent, name, tag) {
    const label = el("label", name);
    const input = el(tag);
    label.append(input);
    parent.append(label);
    return input;
  }
  box.append(dates);
  const from = field(dates, t.from, "input");
  const to = field(dates, t.to, "input");
  from.type = to.type = "date";
  from.value = to.value = day.value;
  const select = field(box, t.rule, "select");
  const run = el("button", t.run, "savings-retry");
  run.type = "button";
  const output = el("div", null, "replay-output");
  output.setAttribute("aria-live", "polite");
  box.append(run, output);

  function show(data) {
    function line(name, value) {
      const part = el("div", null, "cost-fact");
      part.append(el("span", name), el("b", value));
      output.append(part);
    }
    const timestamp = iso => iso.slice(0, 10) + " " + iso.slice(11, 16);
    const hours = s => number(s / 3600) + " " + t.hours;
    const note = text => output.append(el("small", text));
    const heading = el("strong", data.saving === 0 ? t.zero :
      (data.saving > 0 ? t.benefit : t.loss) + " · " + money(Math.abs(data.saving)));
    heading.style.color = data.saving < 0 ? "var(--hems-error)" : data.saving > 0 ? "var(--hems-success)" : "inherit";
    output.replaceChildren(heading);
    note(timestamp(data.start) + " – " + timestamp(data.end));
    line(t.withRule, money(data.with_rule));
    line(t.withoutRule, money(data.without_rule));
    line(t.actual, money(data.actual));
    if (data.soc) line(t.end, data.soc.map(v => number(v) + " %").join(" / "));
    note(t.detail);
    for (const [key, value] of Object.entries(data.parts)) line(t[key], money(value));
    if (data.driver) line(t.cause, t[data.driver]);
    line(t.time, hours(data.seconds));
    line(t.different, hours(data.changed));
    const change = data.first_change;
    if (change) {
      note(t.first + " · " + timestamp(change.at) + " · " + t.versus);
      const a = change.with_rule, b = change.without_rule;
      const power = watts => watts == null ? "–" : number(watts) + " W";
      if (a[0] !== b[0]) line(t.power, mode(a[0]) + " / " + mode(b[0]));
      if (a[1] !== b[1]) line(t.floor, number(a[1]) + " / " + number(b[1]) + " kWh");
      if (a[2] !== b[2]) line(t.charge, power(a[2]) + " / " + power(b[2]));
      if (a[3] !== b[3]) line(t.discharge, power(a[3]) + " / " + power(b[3]));
    }
    note(t.limits);
    note(t.scope);
    for (const warning of data.warnings) if (t.warnings[warning]) note(t.warnings[warning]);
  }

  let revision = 0;
  async function fetchReplay(calculate = false) {
    const id = ++revision;
    run.disabled = true;
    if (!calculate) select.replaceChildren();
    select.disabled = true;
    output.replaceChildren(el("small", common.loading));
    try {
      const result = await hass.callWS({type:"open_hems/rule_replay", entry, start:from.value,
        end:to.value, ...(calculate ? {rule:select.value} : {})});
      if (revision !== id) return;
      if (calculate) return show(result);
      for (const r of result) {
        const kind = r.action === "load" ? labels.rule_kind_load : labels["rule_kind_battery_" + r.action];
        const option = el("option", (r.name || t.old) + " · #" + r.position + " " + (kind || r.action));
        option.value = r.id;
        select.append(option);
      }
      output.replaceChildren();
      if (!result.length) output.append(el("small", t.missing));
    } catch (error) {
      if (revision === id) output.replaceChildren(el("small", t[error?.code] || t.error));
    } finally {
      if (revision === id) select.disabled = run.disabled = !select.value;
    }
  }
  box.addEventListener("toggle", () => { if (box.open) fetchReplay(); });
  day.addEventListener("change", () => {
    from.value = to.value = day.value;
    if (box.open) fetchReplay();
  });
  for (const input of [from, to]) input.addEventListener("change", () => fetchReplay());
  select.addEventListener("change", () => output.replaceChildren());
  run.addEventListener("click", () => fetchReplay(true));
  return box;
}
