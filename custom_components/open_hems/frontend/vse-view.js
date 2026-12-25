const zone = "Europe/Zurich";
const chartHours = 72;
const priceFormat = new Intl.NumberFormat("de-CH", {maximumFractionDigits: 4});
const formatRp = value => priceFormat.format(value * 100);
const price = value => Number.isFinite(value) ? formatRp(value) + " Rp./kWh" : "—";
const percent = new Intl.NumberFormat("de-CH", {
  style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2,
});

function priceChange(current, next) {
  if (!Number.isFinite(current) || !Number.isFinite(next) || current <= 0) return "";
  return percent.format((next - current) / current);
}

function duration(start, end) {
  const minutes = Math.max(0, Math.ceil((Date.parse(end) - Date.parse(start)) / 60_000));
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

function svgEl(tag, attributes = {}, content) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (content) node.textContent = content;
  return node;
}

function chart(slots, startTime, el, clock, timestamp, tr) {
  if (!slots.length) return el("p", tr("Keine Preise für die nächsten 72 Stunden verfügbar.", "No prices available for the next 72 hours."));
  const start = Date.parse(startTime);
  const horizon = chartHours * 3600 * 1000;
  const values = slots.map(slot => slot.price * 100);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = Math.max((high - low) / 8, 0.5);
  const bottom = low - pad;
  const top = high + pad;
  const x = stamp => 68 + (stamp - start) * 610 / horizon;
  const y = amount => 169 - (amount - bottom) * 137 / (top - bottom);
  const svg = svgEl("svg", {viewBox: "0 0 690 207", role: "img",
    "aria-label": tr("Bezugspreis der nächsten 72 Stunden in Rp./kWh", "Import price over the next 72 hours in Rp./kWh")});
  svg.classList.add("vse-chart");
  const ticks = high === low ? [low] : [low, (high + low) / 2, high];
  for (const amount of ticks) {
    svg.append(svgEl("line", {x1: 68, x2: 678, y1: y(amount), y2: y(amount), class: "vse-grid"}));
    svg.append(svgEl("text", {x: 60, y: y(amount) + 4, "text-anchor": "end"}, priceFormat.format(amount)));
  }
  for (const hour of [0, 24, 48, chartHours]) {
    const time = start + hour * 3600 * 1000;
    svg.append(svgEl("text", {x: x(time), y: 194, "text-anchor": hour === chartHours ? "end" : "middle"}, clock.format(time)));
  }
  let end = null;
  let previousY = null;
  for (const slot of slots) {
    const left = Date.parse(slot.start);
    const right = Date.parse(slot.end);
    const height = y(slot.price * 100);
    const line = svgEl("path", {
      d: `M ${x(left)} ${left === end ? previousY : height} V ${height} H ${x(right)}`,
      class: "vse-line",
    });
    const area = svgEl("rect", {x: x(left), y: 32, width: x(right) - x(left), height: 137,
      fill: "transparent"});
    const title = `${timestamp(slot.start)} – ${timestamp(slot.end)} · ${price(slot.price)}`;
    area.append(svgEl("title", {}, title));
    svg.append(line, area);
    end = right;
    previousY = height;
  }
  return svg;
}

function costs(rows, el, usage) {
  const list = el("dl", null, "vse-components");
  for (const row of rows) {
    list.append(el("dt", row.name), el("dd", usage
      ? price(row.price) : `${priceFormat.format(row.price)} ${row.unit}`));
  }
  return list;
}

export function displayVseStatus(parent, data, el, german = true) {
  parent.replaceChildren();
  const tr = (de, en) => german ? de : en;
  if (!data) {
    parent.append(el("p", tr("Die Tarifübersicht erscheint nach dem Speichern der Quelle.", "Save the source to see tariffs.")));
    return;
  }
  const locale = tr("de-CH", "en-GB");
  const format = options => new Intl.DateTimeFormat(locale, {
    timeZone: zone, weekday: "short", hour: "2-digit", minute: "2-digit", ...options,
  });
  const clock = format({});
  const dateTime = format({day: "2-digit", month: "2-digit", year: "2-digit"});
  const timestamp = value => value ? dateTime.format(new Date(value)) : "—";
  const statuses = {
    waiting: tr("Warte auf den ersten Import", "Waiting for first import"),
    connected: tr("Verbunden", "Connected"),
    cached: tr("Gespeicherte Preise aktiv", "Using saved prices"),
    fallback: tr("Manueller Ersatzwert aktiv", "Manual fallback active"),
    missing: tr("Kein gültiger Bezugspreis", "No valid import price"),
    partial: tr("Preiskomponenten unvollständig", "Missing price components"),
  };
  const level = key => ({high: tr("Hochtarif", "Peak"), low: tr("Niedertarif", "Off-peak")})[key];
  const status = el("div", null, "vse-source-status");
  status.append(el("strong", statuses[data.state] || tr("Status unbekannt", "Unknown status")),
    el("span", tr("Letzter erfolgreicher Import ", "Last successful import ") + timestamp(data.last_success)),
    el("span", data.from && data.until ? tr(`Gültig ${data.from} bis ${data.until}`, `Valid from ${data.from} to ${data.until}`)
      : tr("Aktuell keine durchgehende Gültigkeit", "No continuous validity")));
  parent.append(status);
  if (data.error) parent.append(el("p", data.error, "warning"));
  if (data.future_missing) parent.append(el("p", tr("Zukünftige Tarifdaten fehlen oder laufen bald ab.", "Future tariffs are missing or expire soon."), "warning"));
  const cards = el("div", null, "vse-summary");
  const [first, last] = data.cheapest || [];
  const active = Date.parse(first) <= Date.parse(data.start) && Date.parse(data.start) < Date.parse(last);
  const extremes = data.min === null ? "—" : formatRp(data.min) + " / " + formatRp(data.max);
  const period = data.current_from ? `${timestamp(data.current_from)} – ${timestamp(data.current_until)}` : "";
  const join = (...parts) => parts.filter(Boolean).join(" · ");
  const expiry = data.next && !Number.isFinite(data.next_price);
  for (const [title, value, details] of [
    [data.partial ? tr("Teilpreis", "Partial price") : tr("Aktueller Bezugspreis", "Current import price"),
      price(data.price), join(level(data.tariff_level), period, ...data.labels)],
    [expiry ? tr("Tarifdaten gültig bis", "Prices valid until") : tr("Nächster Tarifwechsel", "Next tariff change"),
      timestamp(data.next), join(data.next && "in " + duration(data.start, data.next), level(data.next_level),
        !expiry && data.next && price(data.next_price), priceChange(data.price, data.next_price))],
    [tr("Tiefst- und Höchstpreis · 24 h", "Lowest and highest price · 24 h"), extremes,
      data.covered ? "Rp./kWh" : "Rp./kWh · " + tr("Teilabdeckung", "partial coverage")],
    [tr("Günstigste Periode", "Cheapest period"),
      active ? tr("Bereits aktiv", "Active now") : timestamp(first),
      join(active && tr("Noch ", "Remaining ") + duration(data.start, last), last && tr("Bis ", "Until ") + timestamp(last))],
  ]) {
    const card = el("section", null, "card vse-card");
    card.append(el("h3", title), el("strong", value), el("small", details));
    cards.append(card);
  }
  parent.append(cards);
  if (data.state === "fallback") parent.append(el("p", tr("Aktiver Ersatzwert ", "Active fallback ") + price(data.fallback)));
  const details = el("div", null, "vse-prices");
  const graphical = el("section", null, "card");
  graphical.append(el("h3", tr("Preisverlauf · 72 Stunden", "Import price · Next 72 hours")), el("small", "Rp./kWh"),
    chart(data.slots, data.start, el, clock, timestamp, tr));
  const components = el("section", null, "card");
  components.append(el("h3", tr("Preisbestandteile aktuell", "Current price components")),
    data.parts.length ? costs(data.parts, el, true) : el("p", tr("Keine verfügbaren Bestandteile.", "No components available.")));
  if (data.fixed.length) components.append(el("h3", tr("Grund-, Mess- und Leistungspreise", "Base, metering and demand charges")), costs(data.fixed, el, false));
  if (data.feed_price !== null) components.append(el("p", tr("Rückliefertarif ", "Feed-in price ") + price(data.feed_price)));
  details.append(graphical, components);
  parent.append(details);
}
