// Amounts, forecast deviations and evidence come from the same interval in the ledger.
const de = {
  title: "Ursachenanalyse", day: "Tag auswählen", negative: "mit Mehrkosten",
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
  title: "Cost analysis", day: "Select day", negative: "with extra costs",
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
  const picker = el("select");
  picker.setAttribute("aria-label", t.day);
  for (const item of days) {
    const option = el("option", date.format(new Date(item.day)) + " · " + money(item.saving) + " · " + item.negative + " " + t.negative);
    option.value = item.day;
    picker.append(option);
  }
  const order = el("button", t.timeline, "savings-retry");
  order.type = "button";
  const list = el("div");
  let rows, chronological = false, request = 0;
  panel.append(el("small", t.scope), picker, order, list);
  function interval(row) {
    const detail = el("details", null, "cost-window");
    const summary = el("summary");
    const offset = row.start.slice(-6);
    const stamp = row.start.slice(11, 16) + "–" + row.end.slice(11, 16);
    const total = el("strong", money(row.saving));
    total.style.color = row.saving < 0 ? "var(--hems-error)" : row.saving > 0 ? "var(--hems-success)" : "inherit";
    summary.append(el("span", stamp), total);
    if (row.driver) summary.append(el("small", t.driver[row.driver]));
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
    order.hidden = !rows?.length;
    order.textContent = chronological ? t.order : t.timeline;
    if (!rows?.length) return list.replaceChildren(el("p", t.empty));
    const sorted = chronological ? [...rows].sort((a,b) => Date.parse(a.start) - Date.parse(b.start)) : rows;
    list.replaceChildren(...sorted.map(interval));
  }
  async function load() {
    const id = ++request;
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
  order.addEventListener("click", () => { chronological = !chronological; render(); });
  return panel;
}
