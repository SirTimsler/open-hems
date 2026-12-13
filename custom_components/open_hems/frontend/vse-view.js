const zone = "Europe/Zurich";
const dateTime = new Intl.DateTimeFormat("de-CH", {
  dateStyle: "short", timeStyle: "short", timeZone: zone,
});
const clock = new Intl.DateTimeFormat("de-CH", {
  weekday: "short", hour: "2-digit", minute: "2-digit", timeZone: zone,
});
const priceFormat = new Intl.NumberFormat("de-CH", {maximumFractionDigits: 4});
const formatRp = value => priceFormat.format(value * 100);
const price = value => Number.isFinite(value) ? formatRp(value) + " Rp./kWh" : "—";
const timestamp = value => value ? dateTime.format(new Date(value)) : "—";

const statuses = {
  waiting: "Warte auf den ersten Import",
  connected: "Verbunden",
  cached: "Gespeicherte Preise aktiv",
  fallback: "Manueller Ersatzwert aktiv",
  missing: "Kein gültiger Bezugspreis",
  partial: "Preiskomponenten unvollständig",
};

function until(value) {
  if (!value) return "";
  const minutes = Math.max(0, Math.ceil((Date.parse(value) - Date.now()) / 60_000));
  const hours = Math.floor(minutes / 60);
  return hours ? `in ${hours} h ${minutes % 60} min` : `in ${minutes} min`;
}

function svgEl(tag, attributes = {}, content) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (content) node.textContent = content;
  return node;
}

function chart(slots, startTime, el) {
  if (!slots.length) return el("p", "Für die nächsten 48 Stunden sind keine Preisintervalle verfügbar.");
  const start = Date.parse(startTime);
  const horizon = 48 * 3600 * 1000;
  const values = slots.map(slot => slot.price * 100);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = Math.max((high - low) / 8, 0.5);
  const bottom = low - pad;
  const top = high + pad;
  const x = stamp => 68 + (stamp - start) * 610 / horizon;
  const y = amount => 169 - (amount - bottom) * 137 / (top - bottom);
  const svg = svgEl("svg", {viewBox: "0 0 690 207", role: "img",
    "aria-label": "Stufenverlauf des Bezugspreises für die nächsten 48 Stunden in Rappen pro Kilowattstunde"});
  svg.classList.add("vse-chart");
  const ticks = high === low ? [low] : [low, (high + low) / 2, high];
  for (const amount of ticks) {
    svg.append(svgEl("line", {x1: 68, x2: 678, y1: y(amount), y2: y(amount), class: "vse-grid"}));
    svg.append(svgEl("text", {x: 60, y: y(amount) + 4, "text-anchor": "end"}, priceFormat.format(amount)));
  }
  for (const hour of [0, 12, 24, 36, 48]) {
    const time = start + hour * 3600 * 1000;
    svg.append(svgEl("text", {x: x(time), y: 194, "text-anchor": hour === 48 ? "end" : "middle"}, clock.format(time)));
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

export function displayVseStatus(parent, data, el) {
  parent.replaceChildren();
  if (!data) {
    parent.append(el("p", "Die Tarifübersicht erscheint nach dem Speichern der Quelle."));
    return;
  }
  const status = el("div", null, "vse-source-status");
  status.append(el("strong", statuses[data.state] || "Status unbekannt"),
    el("span", "Letzter erfolgreicher Import " + timestamp(data.last_success)),
    el("span", data.from && data.until ? `Gültig ${data.from} bis ${data.until}` : "Aktuell keine durchgehende Gültigkeit"));
  parent.append(status);
  if (data.error) parent.append(el("p", data.error, "warning"));
  if (data.future_missing) parent.append(el("p", "Zukünftige Tarifdaten fehlen oder laufen bald ab.", "warning"));
  const cards = el("div", null, "vse-summary");
  const cheapest = data.cheapest?.length ? timestamp(data.cheapest[0]) : "—";
  const extremes = data.min === null ? "—" : formatRp(data.min) + " / " + formatRp(data.max);
  for (const [title, value, details] of [
    [data.partial ? "Teilpreis" : "Aktueller Bezugspreis", price(data.price),
      [({high: "Hochtarif", low: "Niedertarif"})[data.tariff_level], ...data.labels, data.current_from ? `${clock.format(new Date(data.current_from))} – ${clock.format(new Date(data.current_until))}` : ""].filter(Boolean).join(" · ")],
    ["Nächster Tarifwechsel", timestamp(data.next), [until(data.next), price(data.next_price)].filter(Boolean).join(" · ")],
    ["Tiefst- und Höchstpreis · 24 h", extremes, data.covered ? "Rp./kWh" : "Rp./kWh · Teilabdeckung"],
    ["Nächste günstigste Periode", cheapest, data.cheapest?.length ? "Bis " + timestamp(data.cheapest[1]) : ""],
  ]) {
    const card = el("section", null, "card vse-card");
    card.append(el("h3", title), el("strong", value), el("small", details));
    cards.append(card);
  }
  parent.append(cards);
  if (data.state === "fallback") parent.append(el("p", "Aktiver Ersatzwert " + price(data.fallback)));
  const details = el("div", null, "vse-prices");
  const graphical = el("section", null, "card");
  graphical.append(el("h3", "Preisverlauf · 48 Stunden"), el("small", "Rp./kWh"),
    chart(data.slots, data.start, el));
  const components = el("section", null, "card");
  components.append(el("h3", "Preisbestandteile aktuell"),
    data.parts.length ? costs(data.parts, el, true) : el("p", "Keine verfügbaren Bestandteile."));
  if (data.fixed.length) components.append(el("h3", "Grund-, Mess- und Leistungspreise"), costs(data.fixed, el, false));
  if (data.feed_price !== null) components.append(el("p", "Rückliefertarif " + price(data.feed_price)));
  details.append(graphical, components);
  parent.append(details);
}
