// Only the presentation is computed here. All amounts use the cost ledger in Home Assistant.
const analysisAsset = new URL("cost-diagnostics.js", import.meta.url);
analysisAsset.search = new URL(import.meta.url).search;

const de = {
  title: "Geschätzte Ersparnis in CHF", close: "Schliessen", start: "Messbeginn", asOf: "Stand",
  unknownStart: "Messbeginn unbekannt", available: "Monatsdaten ab",
  savingsFrom: "Ersparnis ab", firstComparison: "Erster erfasster Vergleich",
  from: "ab", dayUnknown: "Genauer Starttag unbekannt",
  legacy: "Ältere Werte liegen nur als Gesamtsumme vor und lassen sich keinem Monat zuordnen.",
  year: "Jahr", total_saving: "Ersparnis gesamt", hems_saving: "Davon durch Open HEMS",
  chart: "Monatsverlauf in CHF", list: "Monatsauswertung in CHF", month: "Monat",
  help: "Tippe auf einen Balken oder Monat für den Rechenweg. Ein Strich steht für fehlende Vergleichsdaten.",
  gap: "Keine Messdaten", costs: "Netzbezug", feed: "Vergütung",
  loading: "Monatswerte werden geladen …", retry: "Erneut versuchen",
  error: "Die Monatswerte konnten nicht geladen werden.",
  empty: "Es liegen noch keine Messintervalle für die Monatsauswertung vor.",
  missing: "Für diesen Vergleich fehlen im gewählten Jahr die Daten.",
  noShift: "Keine auswertbaren Batterie- oder Lastvergleiche in diesem Jahr.",
  formula: "Rechenweg", reference: "Hausverbrauch zum jeweiligen Bezugspreis",
  net: "Netzkosten nach Abzug der Einspeisevergütung",
  correction: "Korrektur auf die übliche Startzeit", model: "Netzkosten der Vergleichsanlage",
  stock: "Änderung des gespeicherten Energiewerts", measured: "Tatsächliche Netzkosten im Vergleich",
  modeled: "Batterievergleich ab", modelCoverage: "Batterievergleich in der bepreisten Zeit",
  outside: "Lastvergleiche ausserhalb der Simulation",
  shiftInfo: "Die beiden Ersparnisse nicht addieren. Die Vergleichszeiträume können sich unterscheiden. Die Simulation verwendet die gemessene PV-Produktion und den üblichen Laststart. Für Zeiten ohne Simulation zählen nur belegte Lastverschiebungen.",
  basis: "Der Vergleich bewertet denselben Hausverbrauch bei reinem Netzbezug. Im Inselbetrieb betragen die tatsächlichen Netzkosten 0 CHF.",
  estimated: "Hausverbrauch aus Leistung geschätzt.",
  coverage: "Zeitraum mit Messung und Preis", comparison: "Davon mit Hausvergleich",
  partial: "Teilbetrag", gapTime: "Bepreiste Zeit ohne Hausvergleich",
  partialInfo: "Der Teilbetrag enthält nur Zeiten mit Hausverbrauch und gültigem Bezugspreis. Messlücken bleiben offen.",
  partialBars: "Schraffierte Balken zeigen Teilbeträge.",
  noReference: "Kein Hausvergleich mit gültigem Bezugspreis.",
  rounding: "Alle Beträge sind Schätzungen. Open HEMS rundet erst für die Anzeige und rechnet Messlücken nicht hoch.",
};

const en = {
  title: "Estimated savings in CHF", close: "Close", start: "Measurement start", asOf: "As of",
  unknownStart: "Measurement start unknown", available: "Monthly data from",
  savingsFrom: "Savings from", firstComparison: "First recorded comparison",
  from: "from", dayUnknown: "Exact start day unknown",
  legacy: "Older amounts are only available as a combined total and cannot be assigned to individual months.",
  year: "Year", total_saving: "Total savings", hems_saving: "Of which from Open HEMS",
  chart: "Monthly trend in CHF", list: "Monthly breakdown in CHF", month: "Month",
  help: "Select a bar or a month to see the calculation. A dash means the comparison is unavailable.",
  gap: "No measurements", costs: "Grid import", feed: "Feed-in credits",
  loading: "Loading monthly data …", retry: "Try again", error: "Could not load the monthly data.",
  empty: "No measurement intervals are available for the monthly breakdown yet.",
  missing: "There is no data for this comparison in the selected year.",
  noShift: "No comparable battery operation or load starts this year.",
  formula: "Calculation", reference: "Household use at applicable import rates",
  net: "Grid costs after feed-in credits",
  correction: "Adjustment to usual start times", model: "Simulated net costs",
  stock: "Change in stored energy value", measured: "Actual net costs for matching intervals",
  modeled: "Battery comparison from", modelCoverage: "Battery comparison during priced time",
  outside: "Load comparisons outside simulation",
  shiftInfo: "Do not add the two savings figures. Comparison periods may differ. The simulation uses measured solar production and usual load starts. Only verified load shifts count outside simulated periods.",
  basis: "The comparison assumes the same household use supplied entirely by the grid. Actual grid costs during island operation are CHF 0.",
  estimated: "Household consumption estimated from power.",
  coverage: "Time with measurements and prices", comparison: "Of which with household comparison",
  partial: "Partial", gapTime: "Priced time without household comparison",
  partialInfo: "The partial amount covers only intervals with household usage and a valid import rate. Gaps are excluded.",
  partialBars: "Striped bars show partial amounts.",
  noReference: "No household comparison with a valid import rate.",
  rounding: "Amounts are estimates. Open HEMS rounds only for display and does not extrapolate over gaps.",
};

const styles = `
  .savings-dialog {
    width: min(44rem, calc(100% - 24px));
    max-height: 90dvh;
    margin: auto;
    padding: 0;
    border: 1px solid var(--hems-line);
    border-radius: var(--hems-radius);
    color: var(--hems-ink);
    background: var(--hems-surface);
    box-shadow: 0 12px 46px rgb(0 0 0 / 24%);
    font-variant-numeric: tabular-nums;
    overflow-wrap: anywhere;
    overscroll-behavior: contain;
    --accent: light-dark(#006b68, #67d8c8);
    --tint: color-mix(in srgb, var(--accent) 9%, var(--hems-surface));
    --pad: clamp(12px, 3vw, 24px);
  }
  .savings-dialog::backdrop { background: rgb(0 0 0 / 46%); }
  .savings-dialog button, .savings-dialog select, .savings-dialog summary {
    font: inherit; color: inherit; cursor: pointer; border: 0; padding: 0; background: transparent;
  }
  .savings-dialog :focus-visible { outline: 2px solid var(--hems-focus); outline-offset: -2px; }
  .savings-head, .savings-tools, .savings-line {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
  }
  .savings-head {
    padding: 10px var(--pad); background: var(--hems-surface); position: sticky; top: 0; z-index: 2;
    border-bottom: 1px solid var(--hems-line);
  }
  .savings-head button { font-size: 24px; height: 40px; width: 40px; border-radius: 50%; }
  .savings-head button:hover, .savings-dialog summary:hover { background: var(--hems-surface-tinted); }
  .savings-body { padding: 14px var(--pad) 20px; }
  .savings-body small { display: block; font-size: 12px; }
  .savings-body p { margin-block: 3px 10px; }
  .savings-tools { flex-wrap: wrap; margin-top: 14px; font-size: 13px; }
  .savings-tools select, .savings-dialog .savings-retry {
    min-height: 38px; border-radius: 8px; padding: 2px 8px;
    background: var(--hems-surface-tinted); color: var(--hems-ink);
  }
  .savings-tabs { display: flex; padding: 3px; border-radius: 10px; background: var(--hems-surface-tinted); }
  .savings-tabs button { border-radius: 8px; min-height: 34px; padding: 2px 12px; }
  .savings-tabs [aria-pressed=true] { background: var(--accent); color: var(--hems-surface); }
  .savings-graph { display: flex; gap: 6px; font-size: 12px; margin: 20px 0; color: var(--hems-muted); }
  .savings-axis, .savings-bars { height: 122px; position: relative; }
  .savings-axis { text-align: end; }
  .savings-axis span { position: absolute; right: 0; transform: translateY(50%); }
  .savings-bars { display: flex; flex: 1; min-width: 0; margin-bottom: 24px; }
  .savings-grid { position: absolute; width: 100%; border-top: 1px dashed var(--hems-line); }
  .savings-zero { border-top: 1px solid var(--hems-muted); }
  .savings-bars button { flex: 1; position: relative; min-width: 0; border-radius: 5px; }
  .savings-bars button:hover:enabled { background: var(--tint); }
  .savings-bars button:disabled { cursor: default; }
  .savings-bars span { position: absolute; left: 50%; transform: translateX(-50%); }
  .savings-bar { width: min(62%, 44px); min-height: 2px; border-radius: 4px 4px 0 0; background: var(--hems-success); }
  .savings-bar.negative { background: var(--hems-error); border-radius: 0 0 4px 4px; }
  .savings-bar.partial { background-image: repeating-linear-gradient(135deg, transparent 0 4px, var(--hems-surface) 4px 6px); }
  .savings-bar.zero { width: 8px; height: 8px; border-radius: 50%; margin-bottom: -4px; }
  .savings-label { top: calc(100% + 5px); white-space: nowrap; }
  .savings-short { display: none; }
  .savings-body h3 { font-size: 16px; margin: 0 0 3px; }
  .savings-row {
    display: grid; grid-template-columns: 0.85fr 1fr 1.15fr; align-items: center;
    text-align: end; gap: 5px; min-height: 42px; list-style: none;
  }
  .savings-row::-webkit-details-marker { display: none; }
  .savings-row > :first-child { text-align: start; }
  .savings-row > :last-child { font-weight: 650; }
  .savings-row .savings-from { display: block; font-size: 11px; color: var(--accent); }
  .savings-dates { display: flex; flex-wrap: wrap; gap: 4px 20px; }
  .savings-dates strong { display: block; }
  .savings-body .savings-period { margin: 3px 0 10px; }
  .savings-body .savings-columns { font-size: 12px; color: var(--hems-muted); margin-top: 6px; }
  .savings-gap { color: var(--hems-muted); padding-block: 10px; font-size: 12px; }
  .savings-body details, .savings-gap { border-top: 1px solid var(--hems-line); scroll-margin-top: 68px; }
  .savings-body details[open] > summary { font-weight: 600; color: var(--accent); }
  .savings-dialog summary > :first-child::before { content: "›"; display: inline-block; font-size: 17px; margin-right: 8px; }
  .savings-dialog details[open] summary > :first-child::before { transform: rotate(90deg); }
  .savings-math { padding: 12px 14px; background: var(--tint); border-radius: 10px; margin-bottom: 10px; font-size: 13px; }
  .savings-line { margin: 4px 0; align-items: baseline; }
  .savings-line > :last-child { white-space: nowrap; }
  .savings-math .savings-net { text-align: end; margin-block: 0 6px; color: var(--hems-muted); }
  .savings-line.sum { font-weight: 650; padding-top: 4px; border-top: 1px solid var(--hems-line); }
  .savings-math small { margin-top: 7px; color: var(--hems-ink); }
  .cost-analysis { margin-top: 12px; }
  .cost-analysis summary { padding: 12px 0; cursor: pointer; }
  .cost-analysis select { width: 100%; max-width: 100%; margin: 10px 0 6px; }
  .cost-analysis .savings-retry { color: var(--accent); margin-bottom: 8px; }
  .rule-replay { padding: 0 10px 8px; margin-bottom: 10px; border-radius: 8px; background: var(--hems-surface); }
  .rule-replay > summary { font-weight: 650; color: var(--accent); }
  .rule-replay label { display: block; min-width: 0; font-size: 12px; margin-top: 10px; }
  .rule-replay input { display: block; width: 100%; min-width: 0; box-sizing: border-box; background: var(--hems-surface-tinted); border: 0; border-radius: 6px; color: inherit; padding: 7px 4px; font: inherit; min-height: 40px; }
  .rule-replay .savings-retry { width: 100%; color: var(--hems-surface); background: var(--accent); }
  .rule-replay button:disabled { opacity: .55; cursor: default; }
  .replay-dates { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(min(132px, 100%), 1fr)); }
  .replay-output > strong { display: block; margin-top: 6px; font-size: 15px; }
  .cost-minor { margin: 8px 0; padding: 10px 0 0; border-block: 1px solid var(--hems-line); }
  .cost-minor small { margin-block: 4px; }
  .cost-window { padding-bottom: 8px; }
  .cost-window summary { display: grid; grid-template-columns: 1fr auto; gap: 4px; }
  .cost-window summary small { grid-column: 1 / -1; margin: 0; }
  .cost-fact { display: flex; flex-wrap: wrap; gap: 2px 8px; margin: 6px 0; }
  .cost-fact b { margin-left: auto; text-align: right; font-weight: 550; }
  .savings-footnote { margin-top: 12px; }
  @media (max-width: 590px) {
    .savings-head h2 { font-size: 18px; }
    .savings-tools { font-size: 12px; }
    .savings-tabs button { padding: 2px 7px; }
    .savings-long { display: none; }
    .savings-short { display: inline; }
    .savings-graph, .savings-body .savings-columns { font-size: 11px; }
    .savings-row { font-size: 13px; }
    .savings-math { font-size: 12px; padding: 10px; }
  }
`;

const metrics = ["total_saving", "hems_saving"];

// Accounting dates use the installation's local calendar, even on a phone
// in another time zone. Older totals may have no clock time or no exact day.
function formatStart(value, language, compact = false) {
  const t = language.startsWith("de") ? de : en;
  if (value.length === 7) return t.dayUnknown;
  const options = {day: "2-digit", month: "2-digit", timeZone: "UTC"};
  if (!compact) options.year = "numeric";
  if (!compact && value.length > 10) {
    options.hour = "2-digit";
    options.minute = "2-digit";
    options.second = "2-digit";
  }
  const at = new Date(value.length > 10 ? value + "Z" : value);
  return new Intl.DateTimeFormat(language, options).format(at);
}

// A partial comparison is a separate ledger amount. Never fill a gap with zero.
export function savingsValue(row, metric, language) {
  if (metric === "total_saving" && row.total_saving == null && Number.isFinite(row.comparable_saving)) {
    return {amount: row.comparable_saving, note: (language.startsWith("de") ? de : en).partial};
  }
  return {amount: row[metric], note: ""};
}

export function savingsPeriod(starts, language, el, overall) {
  const t = language.startsWith("de") ? de : en;
  const line = el("div", null, "savings-period");
  const comparison = starts?.savings;
  if (comparison) {
    const text = comparison.length === 7 ? t.dayUnknown : t.savingsFrom + " " + formatStart(comparison, language);
    line.append(el("strong", text));
  }
  const earlier = overall?.savings && overall.savings !== comparison && overall.savings.length > 7;
  if (starts?.measurement?.length > 7 && starts.measurement !== comparison && !(comparison && earlier)) {
    line.append(el("span", t.start + " " + formatStart(starts.measurement, language)));
  }
  if (earlier) {
    line.append(el("span", t.firstComparison + " " + formatStart(overall.savings, language)));
  }
  return line;
}

export function savingsDialog(hass, entry, language, initialMetric, el, labels = {}) {
  const t = language.startsWith("de") ? de : en;
  const shortMonth = new Intl.DateTimeFormat(language, {month: "short", timeZone: "UTC"});
  const fullMonth = new Intl.DateTimeFormat(language, {month: "long", year: "numeric", timeZone: "UTC"});
  const amount = new Intl.NumberFormat(language, {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const axisNumber = new Intl.NumberFormat(language, {maximumFractionDigits: 2});
  const percentage = new Intl.NumberFormat(language, {style: "percent", maximumFractionDigits: 1});
  const money = value => Number.isFinite(value) ? amount.format(value) : "–";
  const percent = value => percentage.format(value / 100);
  let metric = initialMetric;
  let diagnostics;

  const dialog = el("dialog", null, "savings-dialog");
  dialog.setAttribute("aria-labelledby", "savings-title");
  const heading = el("div", null, "savings-head");
  const title = el("h2", t.title);
  title.id = "savings-title";
  const close = el("button", "×");
  close.type = "button";
  close.setAttribute("aria-label", t.close);
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", event => {
    if (event.target === dialog) dialog.close();
  });
  heading.append(title, close);
  const body = el("div", null, "savings-body");
  dialog.append(el("style", styles), heading, body);

  function calculation(row) {
    const box = el("div", null, "savings-math");
    function line(label, value, operator = "") {
      const line = el("div", null, operator === "=" ? "savings-line sum" : "savings-line");
      let formatted = money(value);
      if (operator === "=") label = "= " + label;
      else if (operator && value) {
        const subtract = (operator === "−") !== (value < 0);
        formatted = (subtract ? "− " : "+ ") + money(Math.abs(value));
      }
      line.append(el("span", label), el("span", formatted));
      box.append(line);
    }
    box.append(el("strong", t.formula + " · " + fullMonth.format(new Date(row.month + "-01"))));
    if (row.starts) box.append(savingsPeriod(row.starts, language, el));
    if (row.reference != null) {
      line(t.reference, row.reference);
      line(t.net, row.reference_net, "−");
      if (row.import_cost != null && row.feed_credit != null) {
        box.append(el("small", t.costs + " " + money(row.import_cost) + " − " +
          t.feed + " " + money(row.feed_credit), "savings-net"));
      }
      if (row.load_correction) line(t.correction, row.load_correction, "+");
    }
    if (row.total_saving != null) line(t.total_saving, row.total_saving, "=");
    else if (row.comparable_saving != null) {
      line(t.partial, row.comparable_saving, "=");
      box.append(el("small", t.partialInfo));
      const gap = row.missing_reference_seconds;
      if (gap > 0) {
        const duration = gap < 1 ? "< 1 s" : gap < 60 ? Math.floor(gap) + " s"
          : Math.floor(gap / 60) + " min " + Math.floor(gap % 60) + " s";
        box.append(el("small", t.gapTime + " · " + duration));
      }
    } else box.append(el("small", t.noReference));
    if (row.hems_saving != null) {
      if (row.virtual_cost != null) {
        if (row.starts?.comparison) box.append(el("small", t.modeled + " " + formatStart(row.starts.comparison, language)));
        line(t.model, row.virtual_cost);
        line(t.measured, row.model_net, "−");
        line(t.stock, row.stock, "+");
        if (row.outside_shift) line(t.outside, row.outside_shift, "+");
        box.append(el("small", t.modelCoverage + " " + percent(row.model_coverage)));
      }
      line(t.hems_saving, row.hems_saving, "=");
    }
    const coverage = [t.coverage + " " + percent(row.coverage)];
    if (row.reference_coverage != null) coverage.push(t.comparison + " " + percent(row.reference_coverage));
    box.append(el("small", coverage.join(" · ")));
    if (row.estimated_house) box.append(el("small", t.estimated));
    if (row.reference != null) box.append(el("small", t.basis));
    if (row.hems_saving != null) box.append(el("small", t.shiftInfo));
    box.append(diagnostics(row.recent, hass, entry, language, el, labels, t));
    return box;
  }

  function monthRow(row, expanded) {
    const details = el("details");
    details.name = "savings-month";
    details.open = expanded;
    const summary = el("summary", null, "savings-row");
    const at = new Date(row.month + "-01");
    const label = [fullMonth.format(at)];
    const month = el("span", shortMonth.format(at));
    const start = row.starts?.savings || row.starts?.measurement;
    if (start?.length >= 10 && start.slice(8, 10) !== "01") {
      month.append(el("span", t.from + " " + formatStart(start, language, true), "savings-from"));
      label.push(t.from + " " + formatStart(start, language));
    }
    summary.append(month);
    for (const key of metrics) {
      const {amount, note} = savingsValue(row, key, language);
      const cell = el("span", money(amount));
      if (Math.abs(amount) >= 0.005) cell.style.color = amount < 0 ? "var(--hems-error)" : "var(--hems-success)";
      if (note) cell.append(el("small", note));
      summary.append(cell);
      label.push([t[key], money(amount), note].filter(Boolean).join(" "));
    }
    summary.setAttribute("aria-label", label.join(" · "));
    details.append(summary, calculation(row));
    return details;
  }

  function chart(months, rows) {
    const points = months.map(row => savingsValue(row, metric, language));
    const values = points.map(point => point.amount).filter(Number.isFinite);
    if (!values.length) return el("p", metric === "hems_saving" ? t.noShift : t.missing, "savings-graph");
    const graph = el("div", null, "savings-graph");
    graph.setAttribute("role", "group");
    graph.setAttribute("aria-label", t.chart + " · " + t[metric]);
    const axis = el("div", null, "savings-axis");
    const bars = el("div", null, "savings-bars");
    graph.append(axis, bars);
    // Keep zero on the scale, even when every comparable month was negative.
    const max = Math.max(0, ...values);
    const min = Math.min(0, ...values);
    const target = Math.max(0.01, max / 3, -min / 3);
    const scale = 10 ** Math.floor(Math.log10(target));
    const step = Math.ceil(target / scale) * scale;
    const top = Math.ceil(max / step);
    const down = Math.ceil(-min / step);
    const intervals = top + down || 1;
    const position = value => 100 * (value / step + down) / intervals + "%";
    for (let i = -down; i <= top; i++) {
      const grid = el("div", null, i ? "savings-grid" : "savings-grid savings-zero");
      const tick = el("span", axisNumber.format(i * step || 0));
      grid.style.bottom = tick.style.bottom = position(i * step);
      bars.append(grid);
      axis.append(tick);
    }
    axis.style.width = Math.max(...[...axis.children].map(tick => tick.textContent.length)) + "ch";
    for (const [index, row] of months.entries()) {
      const {amount: value, note} = points[index];
      const at = new Date(row.month + "-01");
      const column = el("button");
      column.type = "button";
      column.title = fullMonth.format(at) + " · " + t[metric] + " · " + money(value) + " CHF" + (note ? " · " + note : "");
      column.setAttribute("aria-label", column.title);
      const bar = el("span");
      if (Number.isFinite(value)) {
        bar.className = "savings-bar" + (value < 0 ? " negative" : value === 0 ? " zero" : "");
        if (note) bar.classList.add("partial");
        if (value < 0) bar.style.top = "calc(100% - " + position(0) + ")";
        else bar.style.bottom = position(0);
        if (value) bar.style.height = 100 * Math.abs(value) / step / intervals + "%";
      } else {
        bar.textContent = "–";
        bar.style.bottom = position(0);
      }
      column.append(bar, el("span", shortMonth.format(at).slice(0, 3), "savings-label savings-long"),
        el("span", row.month.slice(-2), "savings-label savings-short"));
      const details = rows.get(row.month);
      column.disabled = !details;
      if (details) column.addEventListener("click", () => {
        details.open = true;
        details.querySelector("summary").focus({preventScroll: true});
        details.scrollIntoView({block: "nearest"});
      });
      bars.append(column);
    }
    return graph;
  }

  function render(data) {
    body.replaceChildren();
    const dates = el("div", null, "savings-dates");
    function addDate(name, value) {
      const item = el("div");
      item.append(el("small", name), el("strong", formatStart(value, language)));
      dates.append(item);
    }
    if (data.legacy_archive) body.append(el("p", t.unknownStart));
    const first = data.starts?.measurement || data.first_day;
    if (first) addDate(data.legacy_archive ? t.available : t.start, first);
    if (data.starts?.savings && data.starts.savings !== first) {
      addDate(data.legacy_archive ? t.firstComparison : t.savingsFrom, data.starts.savings);
    }
    if (data.starts?.comparison) addDate(t.modeled, data.starts.comparison);
    addDate(t.asOf, data.as_of);
    body.append(dates);
    if (data.legacy_archive) body.append(el("small", t.legacy));
    if (!data.months.length) {
      body.append(el("p", t.empty));
      return;
    }
    const tools = el("div", null, "savings-tools");
    const tabs = el("div", null, "savings-tabs");
    const year = el("select");
    year.setAttribute("aria-label", t.year);
    for (const value of new Set(data.months.map(row => row.month.slice(0, 4)))) {
      year.append(el("option", value));
    }
    const plot = el("div");
    const list = el("div");
    const columns = el("div", null, "savings-row savings-columns");
    for (const label of [t.month, ...metrics.map(key => t[key])]) columns.append(el("span", label));
    tools.append(tabs, year);
    body.append(tools, plot, el("h3", t.list), el("small", t.help), columns, list, el("small", t.rounding, "savings-footnote"));

    let months;
    const rows = new Map();
    function redraw() {
      for (const tab of tabs.children) tab.setAttribute("aria-pressed", String(tab.dataset.metric === metric));
      plot.replaceChildren(chart(months, rows));
      if (plot.querySelector(".savings-bar.partial")) plot.append(el("small", t.partialBars));
    }
    function showYear() {
      const entries = data.months.filter(row => row.month.startsWith(year.value + "-"));
      rows.clear();
      for (const row of entries) rows.set(row.month, monthRow(row, entries.length === 1));
      // Leave holes for missing months instead of joining unrelated measurements.
      months = [];
      const byMonth = new Map(entries.map(row => [row.month, row]));
      for (let i = 1; i <= 12; i++) {
        const month = year.value + "-" + String(i).padStart(2, "0");
        if (month >= data.first_day.slice(0, 7) && month <= data.as_of.slice(0, 7)) {
          months.push(byMonth.get(month) || {month});
        }
      }
      list.replaceChildren(...months.slice().reverse().map(row => rows.get(row.month) ||
        el("div", shortMonth.format(new Date(row.month + "-01")) + " · " + t.gap, "savings-gap")));
      redraw();
    }
    for (const key of metrics) {
      const tab = el("button", t[key]);
      tab.type = "button";
      tab.dataset.metric = key;
      tab.addEventListener("click", () => {
        metric = key;
        redraw();
      });
      tabs.append(tab);
    }
    year.addEventListener("change", showYear);
    showYear();
  }

  async function load() {
    body.replaceChildren(el("p", t.loading));
    try {
      const [data, analysis] = await Promise.all([
        hass.callWS({type: "open_hems/savings", entry}),
        import(analysisAsset.href),
      ]);
      diagnostics = analysis.diagnostics;
      if (dialog.open) render(data);
    } catch {
      const retry = el("button", t.retry, "savings-retry");
      retry.type = "button";
      retry.addEventListener("click", load);
      body.replaceChildren(el("p", t.error), retry);
    }
  }
  load();
  return dialog;
}
