// Read-only snapshots. Keep the underlying measurements accessible below each plot.
function el(tag, text, css) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (css) node.className = css;
  return node;
}

function table(t, headings, rows) {
  const details = el("details", null, "chart-values");
  const grid = el("table");
  grid.createTHead().insertRow().append(...headings.map(h => el("th", h)));
  const body = grid.createTBody();
  for (const [label, ...values] of rows) {
    const heading = el("th", label);
    heading.scope = "row";
    body.insertRow().append(heading, ...values.map(v => el("td", v)));
  }
  details.append(el("summary", t("Messwerte", "Measurements")), grid);
  return details;
}

function plot(title, labels, series, {bars = false, current, percent = false} = {}) {
  const svg = (tag, attrs, text) => {
    const item = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) item.setAttribute(key, value);
    if (text != null) item.textContent = text;
    return item;
  };
  const chart = svg("svg", {viewBox:"0 0 384 170", role:"img", "aria-label":title, class:"runtime-chart"});
  const values = series.flat().filter(Number.isFinite);
  const max = percent ? 100 : Math.max(1, Math.ceil(Math.max(...values)));
  const min = bars || !values.length ? 0 : Math.max(0, Math.floor(Math.min(...values) * 0.95));
  const step = 330 / labels.length;
  const x = i => 46 + (i + 0.5) * step;
  const y = v => 140 - 124 * (v - min) / (max - min);
  const grid = {stroke:"var(--hems-line)"};
  const ink = {fill:"var(--hems-muted)"};
  for (const tick of [min, (max + min) / 2, max]) {
    chart.append(svg("line", {...grid, x1:46, x2:376, y1:y(tick), y2:y(tick)}),
      svg("text", {...ink, x:40, y:y(tick)+4, "text-anchor":"end"}, tick));
  }
  labels.forEach((label, i) => {
    if (current === i) chart.append(svg("rect", {x:x(i)-step/2, y:9, width:step, height:160,
      fill:"var(--hems-primary)", opacity:0.13, rx:4}));
    if (label != null) chart.append(svg("text", {...ink, x:x(i), y:161, "text-anchor":"middle"}, label));
    if (series.every(row => row[i] == null)) chart.append(svg("text",
      {...ink, x:x(i), y:136, "text-anchor":"middle"}, "–"));
  });
  series.forEach((row, index) => {
    const color = index ? "var(--hems-error)" : "var(--hems-primary)";
    row.forEach((v, i) => {
      if (v == null) return;
      const cx = x(i), cy = y(v);
      if (bars && v > 0) {
        chart.append(svg("rect", {x:cx-step*0.32, y:cy, width:step*0.64, height:140-cy, rx:3, fill:color}));
        return;
      }
      if (!bars && row[i-1] != null) chart.append(svg("line", {x1:x(i-1), y1:y(row[i-1]), x2:cx, y2:cy,
        stroke:color, "stroke-width":2.5, "stroke-dasharray":index ? "5 3" : "none"}));
      chart.append(index ? svg("rect", {x:cx-4, y:cy-4, width:8, height:8, fill:"none", stroke:color, "stroke-width":2})
        : svg("circle", {cx, cy, r:3.5, fill:color}));
    });
  });
  return chart;
}

export function profileChart(panel, t, profile) {
  const {blocks, current} = profile;
  const hour = i => String(2*i).padStart(2, "0");
  const labels = blocks.map((_, i) => hour(i));
  const values = blocks.map(block => block.watts);
  const learned = values.filter(Number.isFinite).length;
  const title = t("Mittlere Leistung in W · Blockbeginn", "Average power in W · start hour");
  const group = el("div");
  group.append(el("h3", learned + t("/12 Blöcke gelernt", "/12 blocks learned")),
    el("small", title), plot(title, labels, [values], {bars:true, current}),
    el("p", t("Der aktuelle Block ist hinterlegt. Ein Punkt steht für 0 W, ein Strich für fehlende Werte.",
      "The current block is highlighted. A dot means 0 W and a dash means missing data.")),
    table(t, [t("Uhr","Hours"), "Ø", t("Tage","Days"), "min"], blocks.map((b, i) =>
      [hour(i) + "–" + hour(i+1), panel.power(b.watts), b.days + "/7", b.minutes])));
  return group;
}

export function inverterChart(panel, t, curve) {
  const group = el("div");
  if (!curve?.configured) {
    group.append(el("p", t("Ordne unter Messungen → Energiefluss die AC-Abgabe und die DC-Gesamtleistung desselben Wechselrichters zu.",
      "Assign AC output and total DC power of the same inverter under Measurements → Energy flow.")));
    return group;
  }
  const {lower_w, grid, island} = curve;
  const labels = lower_w.map(w => (w/1000).toLocaleString(panel.language));
  const title = t("Wirkungsgrad in % · AC-Klasse ab kW", "Efficiency in % · AC band from kW");
  const legend = el("div", null, "chart-legend");
  const names = [t("Netz", "Grid"), t("Insel", "Island")];
  const series = [grid, island].map((items, i) => {
    const n = items.reduce((total, item) => total + item.count, 0);
    legend.append(el("span", (i ? "□ " : "● ") + names[i] + " (" + n + ")"));
    return items.map(item => item.percent);
  });
  const cell = item => item.count ? panel.percent(item.percent) + " (" + item.count + ")" : "–";
  group.append(legend, el("small", title), plot(title, labels, series, {percent:true}),
    el("p", t("Summe AC geteilt durch Summe DC pro Klasse. In Klammern steht die Anzahl Messpaare. Ab 100 W DC und höchstens 5 s Versatz zählt jedes gültige Paar einmal. Bei deaktivierter Inselerkennung gilt Netzbetrieb.",
      "Total AC divided by total DC per band. Counts in brackets show unique valid pairs with at least 100 W DC and at most 5 s skew. Disabled island detection assumes grid operation.")),
    table(t, ["kW", ...names], lower_w.map((_, i) =>
      [labels[i] + (labels[i+1] ? "–<" + labels[i+1] : "+"), cell(grid[i]), cell(island[i])])));
  return group;
}

export function capacityChart(panel, t, series, energy) {
  const group = el("div");
  if (!series?.length) {
    group.append(el("p", t("Lege unter Wirkungsgrad eine Messung mit SOC-Differenz und getrennten Lade- und Entladezählern an.",
      "Under Efficiency, set up an SOC change measurement with separate charging and discharging counters.")));
    return group;
  }
  group.append(el("p", t("Entladene kWh am Messpunkt, hochgerechnet auf 100 SOC-Prozentpunkte. Kleine Messfenster und Verluste können den Wert verzerren. Die eingestellte Kapazität bleibt unverändert.",
    "Discharged kWh at the meter extrapolated to 100 SOC percentage points. Small windows and losses can distort the estimate. Configured capacity stays unchanged.")));
  const number = n => n.toLocaleString(panel.language, {maximumFractionDigits:2});
  for (const {name, points, charge, discharge, target} of series) {
    group.append(el("h3", name),
      el("p", t("Laden ", "Charge ") + number(charge) + " / " + number(target) + " · " +
        t("Entladen ", "Discharge ") + number(discharge) + " / " + number(target) + t(" SOC-Punkte", " SOC points")));
    if (!points.length) {
      group.append(el("small", t("Noch keine vollständige Messung.", "No completed measurement yet.")));
      continue;
    }
    const title = t("Kapazität in kWh · Messung Nr.", "Capacity in kWh · sample no.");
    const labels = points.map((_, i) => i % Math.ceil(points.length/8) === 0 ? i + 1 : null);
    const rows = points.map(([end, value], i) => [i + 1, panel.time(end * 1000, true), energy(value)]);
    group.append(el("strong", rows.at(-1).slice(1).join(" · ")), el("br"), el("small", title),
      plot(title, labels, [points.map(p => p[1])]),
      table(t, ["#", t("Abschluss", "Completed"), t("Kapazität", "Capacity")], rows));
  }
  return group;
}
