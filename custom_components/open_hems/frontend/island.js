// Render only backend decisions. Each request ID is valid for one demand.
function node(tag, text, css) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (css) el.className = css;
  return el;
}

const translate = language => (de, en) => (language || "de").startsWith("de") ? de : en;

export function islandSettings(panel, invalidate) {
  const t = translate(panel.hass.language);
  const cfg = panel.work.island ||= {};
  cfg.currents ||= {};
  cfg.voltage ||= {};
  const number = (label, key, fallback, min, max) => panel.field(label, cfg, key, "number", {default:fallback, min, max});
  const sensor = (label, key) => panel.field(label, cfg, key, "entity");
  const check = (label, key) => panel.field(label, cfg, key, "checkbox");
  const title = t("Backup / Inselbetrieb", "Backup / island mode");
  const description = t("Die Frequenz muss auch bei Netzausfall auf der versorgten Hausseite gemessen werden. Im Beobachtungsmodus läuft die bisherige Steuerung unverändert weiter.",
    "Select the frequency on the backed-up house side. Observation keeps the existing control logic running.");
  const mode = panel.field(t("Erkennung", "Detection"), cfg, "mode", [
    ["off",t("Aus","Off")], ["observe",t("Beobachten","Observe")], ["active",t("Aktiv","Active")],
  ], {default:"off", render:true});
  const box = panel.box(title, mode, node("p", description));
  if (cfg.mode && cfg.mode !== "off") {
    box.append(panel.fields(
      sensor(t("Hausfrequenz (Hz)", "House frequency (Hz)"), "frequency"),
      number(t("Inselfrequenz (Hz)", "Island frequency (Hz)"), "hz", 51, 50.6, 55),
      number(t("Insel bestätigen nach (s)", "Confirm island after (s)"), "enter_seconds", 10, 5, 300),
      number(t("Netz bestätigen nach (s)", "Confirm grid after (s)"), "return_seconds", 60, 10, 600),
      number(t("Maximales Meldealter (s)", "Maximum report age (s)"), "max_age", 15, 5, 120),
      panel.field(t("Optionales Stellungssignal · Ein = Insel","Optional position · On = island"),cfg,"contact","entity",{domains:["binary_sensor","input_boolean"]}),
    ));
    if (cfg.mode === "active") box.append(node("p",t(
      "Bei unklarer Versorgung und im Inselbetrieb werden gesteuerte Lasten ausgeschaltet. Tarifregeln und neue Batterievorgaben pausieren. Aktive Vorgaben am Wechselrichter prüfen.",
      "Uncertain supply and island operation turn controlled loads off. Tariff rules and new battery commands pause. Check prior inverter settings.")));
    box.append(panel.box(t("Ersatzmessungen","Backup measurements"),
      node("p",t("Wähle die Hausleistung aller versorgten Verbraucher. Bei alleiniger Versorgung ist die AC-Abgabe des Wechselrichters eine Schätzung. Netzseitige Zähler eignen sich dafür nicht.",
        "Use total backed-up demand or the estimated AC output of the sole inverter. Grid-side meters cannot measure island demand.")),
      sensor(t("Hausleistung im Inselbetrieb","House power in island mode"),"house_power"),
      check(t("Als Schätzung aus AC-Abgabe kennzeichnen","Mark as an estimate from AC output"),"ac_estimate"),
      check(t("Vorzeichen der Hausleistung umkehren","Invert house power sign"),"invert"),
      panel.advanced(t("Alternative PV- und Batteriewerte","Alternative solar and battery readings"),
        node("p",t("Leere Felder verwenden die bisherigen Quellen und Vorzeichen.","Empty fields keep existing sources and signs.")),
        panel.fields(sensor(t("Ladezustand (%)","State of charge (%)"),"battery_soc_entity"),
          sensor(t("Batterieleistung","Battery power"),"battery_power_entity")),
        panel.entityList(cfg,"pv_power_entity",{domain:"sensor", label:t("PV-Leistung","Solar power"),add:t("PV-Quelle hinzufügen","Add PV source"),remove:t("Entfernen","Remove")}))));
    box.append(panel.advanced(t("Lastfreigabe und Inselgrenzen","Load approval and island limits"),
      node("p",t("Nur für ausdrücklich angeforderte Lasten. Für eine Freigabe braucht es separate Inselgrenzen mit Reserve, eine aktuelle Hausleistung, Ströme aller verwendeten Phasen sowie Spannungen der Lastphasen. Ohne diese Angaben bleiben die Lasten aus.",
        "Explicit requests only. Set separate limits including headroom, house power, all phase currents and voltages for the load phases. Missing inputs keep loads off.")),
      node("p",t("Verwende die Dauerleistung im Notstrombetrieb mit Reserve. Kurzzeitige Spitzen bleiben für Anlaufströme frei. Ordne die Ströme und die Spannungen gegen Neutralleiter am Wechselrichterausgang zu.",
        "Use the continuous backup rating with headroom. Leave peak capacity for inrush. Assign inverter output currents and line-to-neutral voltages.")),
      panel.fields(number(t("Grenze pro Phase (A)","Per-phase limit (A)"),"limit_a",null,0.1,1000),
        number(t("Grenze gesamt (W)","Total limit (W)"),"limit_w",null,1,1000000)),
      panel.advanced(t("Verfügbare Leistung aus PV und Batterie", "Available solar and battery power"),
        node("p",t("Optional. Wähle die verfügbare Gesamtleistung oder einzelne Beiträge in W oder kW, etwa PV1, PV2 und die aktuell erlaubte maximale Batterieentladung. Der momentane Batteriefluss ist dafür ungeeignet. Fehlt eine gewählte Quelle, sperrt Open HEMS die Lasten.",
          "Optional. Select total available power or separate contributions in W or kW, such as PV1, PV2 and the current maximum permitted battery discharge. Actual battery flow is unsuitable. Missing selected inputs block loads.")),
        node("p",t("Alle Beiträge auf derselben Seite messen. Bei AC-Werten sind 100 % möglich. Bei DC-Werten Umwandlungsverluste und Reserve abziehen. Ohne Quellen gilt die feste Gesamtgrenze.",
          "Use the same side for all inputs. For AC values you can use 100%. For DC inputs allow for conversion losses and headroom. With no sources the fixed total limit applies.")),
        number(t("Nutzbarer Anteil der Summe (%)","Usable share of total (%)"), "source_percent", null, 1, 100),
        panel.entityList(cfg, "available_power", {domain:"sensor", label:t("Verfügbare Leistung","Available power"),add:t("Leistungsquelle hinzufügen","Add power source"),remove:t("Entfernen","Remove")})),
      ...["l1","l2","l3"].map(p => panel.fields(
        panel.field(t("Inselstrom ","Island current ")+p.toUpperCase(),cfg.currents,p,"entity",{after:invalidate}),
        panel.field(t("Inselspannung ","Island voltage ")+p.toUpperCase(),cfg.voltage,p,"entity",{after:invalidate})))));
  }
  return [box, panel.advanced(t("Grundlast des Hauses","House baseload"),
    node("p",t("Der Mittelwert über 15 Minuten verbindet die Messpunkte vor und nach Spitzen. Länger anhaltende Änderungen zählen wieder zur Grundlast.",
      "The 15-minute mean interpolates across peaks. Sustained changes count toward baseload.")),
    panel.fields(number(t("Anstieg ab (W)","Rise threshold (W)"),"peak_w",450,10,100000),
      number(t("Maximale Spitzendauer (min)","Maximum peak duration (min)"),"peak_minutes",60,1,240)))];
}

function efficiencyFields(panel, cfg) {
  const t = translate(panel.hass.language);
  const battery = cfg.battery_efficiency_mode || "static";
  const inverter = cfg.inverter_efficiency_mode || "static";
  const formulas = (panel.work.formulas || []).filter(row =>
    row.unit === "%" && row.tokens.some(token => token.kind === "entity" && !token.reference));
  const choices = [["", t("Messformel wählen", "Select measurement")], ...formulas.map(row => [row.id, row.name])];
  const mode = (title, part, options) => panel.field(title, cfg, part + "_efficiency_mode",
    [["static", t("Statisch", "Static")], ...options], {default:"static", render:true, after:value => {
      if (value === "static" || value === "ac_dc") delete cfg[part + "_efficiency_formula"];
    }});
  const percent = (label, key, fallback) => panel.field(label, cfg, key, "number",
    {default:fallback, min:1, max:100, step:"any"});
  const sides = [["dc","DC"], ["ac","AC"]];
  const fields = [
    mode(t("Batteriewirkungsgrad", "Battery efficiency"), "battery", [
      ["cycle", t("Dynamisch · Batteriezyklus", "Dynamic · battery cycle")],
      ["direction", t("Dynamisch · je Richtung", "Dynamic · per direction")],
    ]),
    percent(battery === "static" ? t("Wirkungsgrad je Richtung (%)", "Efficiency each way (%)")
      : t("Ersatzwert je Richtung (%)", "Fallback per direction (%)"), "efficiency", 90),
  ];
  if (battery !== "static") fields.push(panel.field(t("Messformel Batterie (%)", "Battery measurement (%)"),
    cfg, "battery_efficiency_formula", choices));
  const wr = [
    mode(t("Wechselrichterwirkungsgrad", "Inverter efficiency"), "inverter", [
      ["ac_dc", t("Dynamisch · AC / DC gesamt", "Dynamic · AC / total DC")],
      ["formula", t("Dynamisch · Messformel", "Dynamic · measurement")],
    ]),
    percent(inverter === "static" ? "DC → AC (%)" : t("Ersatzwert DC → AC (%)", "DC → AC fallback (%)"), "inverter_efficiency", 100),
  ];
  if (inverter === "formula") wr.push(panel.field(t("Messformel Wechselrichter (%)", "Inverter measurement (%)"),
    cfg, "inverter_efficiency_formula", choices));
  const nodes = [panel.fields(...fields)];
  if (battery === "cycle") nodes.push(node("small", t(
    "Die Batterie wird DC-seitig gemessen. Für Laden und Entladen gilt je die Quadratwurzel des Zykluswirkungsgrads. Aus 81 % werden 90 % je Richtung.",
    "Use the DC battery measurement. Charging and discharging each use the square root of the cycle efficiency. A cycle of 81% gives 90% each way.")));
  nodes.push(panel.fields(...wr));
  if ((inverter !== "static" || (cfg.inverter_efficiency ?? 100) < 100) &&
      (panel.work.energy_flow?.method ?? "dc") === "dc") nodes.push(node("small", t(
    "Bei der gewählten Hausbilanz gilt der Wechselrichterwert nur im Inselbetrieb. Für den Netzbetrieb unter Messungen eine AC-Bilanz oder direkte Hausmessung wählen.",
    "The selected home balance uses inverter efficiency only in island mode. For grid operation choose AC or direct metering under Measurements.")));
  if (inverter === "ac_dc") nodes.push(node("small", t(
    "Ordne unter Messungen → Energiefluss die AC-Abgabe und die DC-Gesamtleistung desselben Wechselrichters zu. Die Berechnung benötigt mindestens 100 W DC und höchstens 5 Sekunden Zeitversatz.",
    "Assign AC output and total DC input of the same inverter under Measurements → Energy flow. At least 100 W DC is required, with readings at most 5 seconds apart.")));
  if (battery !== "static" || inverter === "formula") nodes.push(node("small", t(
    "Wähle unter Wirkungsgrad gespeicherte Formeln mit Einheit %. Live-Werte gelten bis 2 Minuten, abgeschlossene Messungen bis 30 Tage. Bei fehlenden oder ungültigen Werten gilt der jeweilige Ersatzwert.",
    "Select formulas saved under Efficiency with unit %. Live readings expire after 2 minutes, completed measurements after 30 days. Missing or invalid values use the corresponding fallback.")));
  const details = panel.advanced(t("Messseiten und Umwandlungsverluste", "Measurement sides and conversion losses"), node("small", t(
    "100 % beim Wechselrichter bedeutet keine zusätzlichen Verluste. Bei PV + Batterie + Netz enthält der Hausverbrauch bereits die Wandlungsverluste. Eine separate Korrektur gilt bei AC-Bilanz, direkter Hausmessung und im Inselbetrieb.",
    "100% inverter efficiency adds no losses. PV + battery + grid already includes conversion losses. Separate correction applies with AC or direct metering and in island mode.")), panel.fields(
    panel.field(t("Messseite der PV-Leistung", "Live PV basis"), cfg, "live_pv_side", sides, {default:"dc"}),
    panel.field(t("Bezugsseite der PV-Prognose", "PV forecast basis"), cfg, "forecast_pv_side", sides, {default:"ac"}),
  ));
  details.open = inverter !== "static" || (cfg.inverter_efficiency ?? 100) < 100;
  nodes.push(details);
  return nodes;
}

export function autonomySettings(panel) {
  const t = translate(panel.hass.language);
  // Keep existing island settings and backups usable with detection off.
  const cfg = panel.work.island ||= {};
  const capacity = panel.work.battery_cycle.capacity_kwh;
  const number = (label, key, fallback, min, max) => panel.field(label, cfg, key, "number", {default:fallback, min, max});
  return panel.box(t("Akkurestlaufzeit", "Battery runtime"),
    node("p", t("Die Schätzungen berücksichtigen die PV-Prognose und die Grundlast oder aktuelle Hausleistung. Im Netzbetrieb kommt das 7-Tage-Profil hinzu. Die Reserve dient nur der Berechnung.",
      "Estimates use the solar forecast with baseload or current household demand. On grid, a third estimate uses the 7-day profile. The reserve only affects the estimates.")),
    panel.fields(
      number(t("Kapazität bei 100 % (kWh)", "Capacity at 100% (kWh)"), "capacity_kwh", null, 0.1, 10000),
      number(t("Reserve für die Schätzung (%)", "Reserve for the estimate (%)"), "reserve_soc", 10, 0, 99.9),
      number(t("Max. PV-Nachladung (W)", "Maximum PV recharge (W)"), "charge_w", 0, 0, 1000000)),
    ...efficiencyFields(panel, cfg),
    node("small", t("Ohne Ladeleistung wird keine Nachladung angenommen. Die Grundlast ist auch ohne Kapazitätsangabe als Regelquelle verfügbar.",
      "No recharging is assumed without a charge limit. Baseload is available in rules even without a capacity.")),
    ...(capacity ? [node("small", t(
      `Bei leerer Kapazität verwendet Open HEMS ${capacity} kWh aus den Batteriedaten.`,
      `A blank capacity uses ${capacity} kWh from the battery ratings.`))] : []));
}

function status(t, key) {
  return ({
    island:t("Inselbetrieb","Island mode"),grid:t("Netzbetrieb","Grid mode"),
    uncertain:t("Versorgung unklar","Supply uncertain"),confirming:t("Inselprüfung","Checking island"),
    returning:t("Netzprüfung","Checking grid"),pending:t("Freigabe ausstehend","Awaiting decision"),
    declined:t("Abgelehnt","Declined"),approved:t("Freigegeben","Approved"),expired:t("Abgelaufen","Expired"),
    ended:t("Bedarf beendet","Request ended"),failed:t("Versand fehlgeschlagen","Delivery failed"),
    warning:t("Warnung","Warning"),info:t("Information","Information"),
    island_approved:t("Freigabe aktiv","Approval active"),island_paused:t("Gesperrt","Blocked"),
    measurement_skew:t("Messwerte liegen mehr als 5 Sekunden auseinander", "Readings are more than 5 seconds apart"),
    island_measurement:t("Inselgrenze oder Messwert fehlt","Missing limits or readings"),
  })[key];
}

export function notificationSettings(panel) {
  const t = translate(panel.hass.language);
  const cfg = panel.work.notifications ||= {};
  cfg.rules ||= [];
  cfg.recipients ||= [];
  const targets = [...new Set([...(panel.config.notify_services || []), ...cfg.recipients])];
  const recipients = panel.box(t("Empfänger","Recipients"),
    node("p",t("Meldungen erscheinen immer in Home Assistant. Für Freigaben auf dem Handy die Benachrichtigungsaktion der Companion App auswählen. Die erste Antwort gilt nur für den aktuellen Bedarf.",
      "Notifications always appear in Home Assistant. Select Companion App notification actions to respond on a phone. The first reply applies only to this demand.")),
    panel.fields(...targets.map(target => panel.field(target,{enabled:cfg.recipients.includes(target)},"enabled","checkbox",{
      after:on => { cfg.recipients = on ? [...new Set([...cfg.recipients,target])] : cfg.recipients.filter(s => s !== target); },
    }))),
    panel.field(t("Antwortfrist für Lastfreigaben (s)","Approval timeout (s)"),cfg,"timeout","number",{default:300,min:15,max:3600}));
  const choices = [["",t("Auslöser auswählen","Select trigger")],...["island","grid","uncertain"].map(k=>["supply:"+k,status(t,k)])];
  const kinds = {rules:t("Last","Load"),device_rules:t("Gerät","Device"),battery_rules:t("Batterie","Battery"),permissions:t("Eingang sperrt","Input blocked")};
  for (const [bucket,label] of Object.entries(kinds)) {
    for (const rule of panel.work[bucket] || []) choices.push([bucket+":"+rule.id,label+" · "+rule.name+(rule.enabled===false?t(" (aus)"," (off)"):"")]);
  }
  const cards = cfg.rules.map(rule=>panel.box(rule.name || t("Neue Meldung","New notification"),
    panel.fields(panel.field(t("Titel","Title"),rule,"name"),panel.field(t("Auslöser","Trigger"),rule,"trigger",choices),
      panel.field(t("Art","Level"),rule,"level",[["info",status(t,"info")],["warning",status(t,"warning")]]),
      panel.field(t("Wiederholung (min, 0 = einmalig)","Repeat (min, 0 = once)"),rule,"repeat_minutes","number",{min:0,max:1440,default:0})),
    panel.field(t("Nachricht","Message"),rule,"message"),
    panel.field(t("Aktiv","Enabled"),rule,"enabled","checkbox"),
    panel.removeButton(cfg.rules,rule,t("Entfernen","Remove"))));
  const history = panel.entries.find(e=>e.entry===panel.entry)?.notifications?.history || [];
  return [recipients,node("p",t("Meldung beim Eintreten der Bedingung einer aktivierten Regel. Die Ausführung eines Schaltbefehls wird damit nicht bestätigt.",
    "Notify when an enabled rule starts matching. This does not confirm a command.")),
    ...cards,panel.button(t("Benachrichtigung hinzufügen","Add notification"),()=>panel.add(cfg.rules,{name:"",enabled:false,trigger:"",level:"info"})),
    panel.advanced(t("Verlauf seit dem Laden der Integration","History since integration start"),
      ...history.map(item=>node("p",new Date(item.at).toLocaleString(panel.hass.language)+" · "+item.name+" · "+status(t,item.state))))];
}

function duration(hours) {
  if (hours == null) return "–";
  // Fractional segments can add up to 7.999999999999999 hours.
  const minutes = Math.floor(hours * 60 + 1e-9);
  return Math.floor(minutes / 60) + " h " + String(minutes % 60).padStart(2, "0") + " min";
}

function efficiencySummary(language, values) {
  const t = translate(language);
  const labels = {
    static:t("statisch", "static"), cycle:t("aus Zyklus", "from cycle"),
    direction:t("je Richtung gemessen", "measured each way"), formula:t("Messformel", "measurement"),
    ac_dc:"AC/DC", included:t("in Hausbilanz enthalten", "included in home balance"),
    missing:t("Messwert fehlt", "missing reading"), stale:t("veraltet", "stale"),
    skew:t("Zeitversatz", "time skew"), low_power:t("zu wenig Abgabe", "low output"),
    invalid:t("ungültig", "invalid"),
  };
  const number = new Intl.NumberFormat(language, {maximumFractionDigits:2});
  const line = (title, {percent, source}) => {
    const fallback = ["missing", "stale", "skew", "low_power", "invalid"].includes(source);
    const result = source === "included" ? labels.included :
      number.format(percent) + " % · " + (fallback ? t("Ersatzwert · ", "fallback · ") : "") + labels[source];
    return node("small", title + " · " + result, fallback ? "warning" : null);
  };
  return [line(t("Batterie je Richtung", "Battery each way"), values.battery),
    line(t("Wechselrichter", "Inverter"), values.inverter)];
}

function facts(rows) {
  const group = node("dl", null, "runtime-facts");
  for (const [label, value] of rows) group.append(node("dt", label), node("dd", value));
  return group;
}

function runtimeInfo(panel, supply, key, model, method, energy) {
  const t = translate(panel.language);
  const data = supply.runtime_details;
  const estimate = data[model];
  const body = node("div");
  if (estimate) {
    const beyond = t("≥ 7 Tage", "≥ 7 days");
    const dry = estimate.without_pv_status === "beyond" ? beyond : duration(estimate.without_pv);
    const fallback = estimate.without_pv_baseload ? t(" · teils Grundlast", " · partly baseload") : "";
    body.append(facts([
      [t("Restlaufzeit", "Runtime"), model === "profile" && supply.profile_runtime_status === "beyond"
        ? beyond : duration(estimate.hours)],
      [t("Ohne PV", "Without solar"), dry + fallback],
      [t("Reserve voraussichtlich", "Estimated reserve time"), panel.time(estimate.until, true)],
      [t("PV bis Reserve (DC)", "PV to reserve (DC)"), energy(supply.pv_method === "none" ? null : estimate.pv_kwh)],
    ]));
    if (estimate.without_pv_status === "learning") body.append(node("p", t(
      "Ohne PV greift vor der Reserve noch kein gelernter Block. Siehe Grundlast.",
      "No learned block applies before reserve without solar. See baseload.")));
  }
  if (model === "island" && supply.island_remaining) body.append(node("p", t(
    `Messfortschritt · ${300 - supply.island_remaining} von 300 Sekunden`,
    `Measurement progress · ${300 - supply.island_remaining} of 300 seconds`)));
  if (model === "profile") body.append(panel.charts.profileChart(panel, t, supply.profile));
  body.append(node("p", panel.strings.help[key]));
  body.append(node("h3", t("Berechnung", "Calculation") + " · " + panel.time(data.at, true)),
    facts([
      [t("Ladezustand / Reserve", "Charge / reserve"), panel.percent(data.soc) + " / " + panel.percent(supply.runtime_reserve)],
      [t("Kapazität bei 100 %", "Capacity at 100%"), energy(data.capacity_kwh)],
      [t("Über Reserve", "Above reserve"), energy(data.energy_kwh)],
      [t("Max. Nachladung", "Max. recharge"), panel.power(data.charge_w)],
    ]));
  if (supply.runtime_efficiency?.battery) body.append(...efficiencySummary(panel.language, supply.runtime_efficiency));
  if (estimate) body.append(node("p", method), node("p", t(
    "Die Energie über der Reserve ergibt sich aus der Kapazität mal der SOC-Differenz geteilt durch 100, vor Verlusten. Die PV-Erzeugung bis zur Reserve enthält auch ungenutzte Überschüsse. Nach Prognoseende zählt keine weitere PV. Ohne PV entfällt auch die aktuelle Erzeugung.",
    "Energy above reserve equals capacity times the SOC difference divided by 100 before losses. Solar generation to reserve includes unused surplus. No solar is assumed after the forecast. Without solar also excludes live generation.")));
  return body;
}

export function runtimeCard(panel, entry, supply, housePower) {
  const t = translate(panel.language);
  const method = ({
    hourly:t("Stundenprognose","Hourly forecast"), daylight:t("Tageswerte nach Sonnenstand geschätzt","Daylight estimate from daily totals"),
    mixed:t("Stunden- und Tageswerte","Hourly and daily estimates"),live:t("Nur aktuelle PV für 5 min","Only current solar for 5 min"),
    none:t("Keine PV-Daten angerechnet","No solar data applied"),
  })[supply.pv_method] || t("Prognose offen", "Forecast pending");
  const format = new Intl.NumberFormat(panel.language, {maximumFractionDigits:2});
  const energy = value => value == null ? "–" : format.format(value === 0 ? 0 : value) + " kWh";
  const info = (key, model) => () => runtimeInfo(panel, supply, key, model, method, energy);
  const data = supply.runtime_details;
  const runtime = node("div",null,"duration-grid");
  let summary = t("Grundlast", "Baseload") + " · " + duration(supply.runtime_base);
  const island = supply.active && supply.mode === "island";
  if (island) {
    const remaining = supply.island_remaining;
    const clock = Math.floor(remaining / 60) + ":" + String(remaining % 60).padStart(2, "0");
    const period = supply.island_rolling ? t("Letzte 60 min", "Last 60 min") : t("Seit Inselbeginn", "Since backup began");
    const detail = remaining ? t("Messzeit übrig", "Measurement time left")
      : period + " · Ø " + panel.power(supply.island_average);
    runtime.append(panel.metric(entry, "runtimeIsland", remaining ? clock : duration(supply.runtime_island), detail, info("runtimeIsland", "island")),
      panel.metric(entry, "islandCurrent", panel.power(supply.island_current),
        data.current?.hours != null ? duration(data.current.hours) : null, info("islandCurrent", "current")));
    if (supply.island_budget != null) {
      const until = panel.time(supply.island_budget_until, true);
      const cap = supply.island_budget_status === "limited" ? t(" · Inselgrenze", " · Island limit") : "";
      const margin = supply.island_margin;
      const difference = margin < 0 ? t("Über Budget", "Over budget")
        : margin > 0 ? t("Unter Budget", "Below budget") : t("Budget erreicht", "At budget");
      const comparison = panel.metric(entry, "islandMargin", panel.power(margin), difference);
      if (margin < 0) comparison.querySelector("strong").classList.add("warning");
      runtime.append(panel.metric(entry, "islandBudget", "Ø " + panel.power(supply.island_budget),
        t("Bis ", "Until ") + until + cap), comparison);
    }
  } else {
    const status = supply.profile_runtime_status;
    const value = status === "beyond" ? t("≥ 7 Tage", "≥ 7 days") : duration(supply.runtime_profile);
    let detail = supply.profile.blocks.filter(b => b.watts != null).length + t("/12 Blöcke", "/12 blocks");
    if (status === "unavailable") detail = t("Messwerte prüfen", "Check readings");
    else if (status === "learning") detail += t(" · Lernt noch", " · Learning");
    else {
      if (supply.profile_used_baseload) detail += t(" · teils Grundlast", " · partly baseload");
      summary = panel.strings.runtimeProfile + " · " + value;
    }
    runtime.append(panel.metric(entry, "runtimeProfile", value, detail, info("runtimeProfile", "profile")));
    const base = panel.power(supply.base_load) + (supply.provisional ? t(" · vorläufig", " · provisional") : "");
    runtime.append(
      panel.metric(entry, "runtimeBase", duration(supply.runtime_base), base, info("runtimeBase", "base")),
      panel.metric(entry, "runtimeNow", duration(supply.runtime_now), panel.power(housePower), info("runtimeNow", "now")),
    );
  }
  const reserve = supply.runtime_reserve;
  const title = reserve == null ? t("Akkurestlaufzeit bis zur Reserve", "Battery runtime to reserve")
    : t(`Akkurestlaufzeit bis ${reserve} %`, `Battery runtime to ${reserve}%`);
  const card = island ? node("div") : panel.groupDisclosure(JSON.stringify([entry,"runtime"]), title, summary);
  if (island) card.append(node("h3", title));
  else card.append(node("p", t("Geschätzt bei Versorgung durch Batterie und PV ohne Netzbezug.",
    "Estimated assuming battery and solar supply without grid imports.")));
  if (island && supply.island_remaining) card.append(node("p", t("Akkurestlaufzeit wird ermittelt", "Measuring battery runtime")));
  card.append(runtime);
  const profile = ["profile", "beyond"].includes(supply.profile_runtime_status);
  const model = island ? "island" : profile ? "profile" : "base";
  const primary = data[model];
  const basis = island ? t("Ø Inselverbrauch", "Mean backup demand")
    : profile ? panel.strings.runtimeProfile : panel.strings.runtimeBase;
  const overview = node("div", null, "runtime-overview");
  const rows = [[t("Batterie über Reserve", "Battery above reserve"), energy(data.energy_kwh)]];
  if (primary?.until) rows.push([t("Reserve voraussichtlich", "Estimated reserve time"), panel.time(primary.until, true)],
    [t("PV bis Reserve (DC)", "PV to reserve (DC)"), energy(supply.pv_method === "none" ? null : primary.pv_kwh)]);
  overview.append(facts(rows));
  if (primary) overview.append(node("small", basis + " · " + method));
  card.append(overview);
  if (island) {
    const reason = {
      no_forecast: t("Verbrauchsbudget offen. Eine aktuelle PV-Stundenprognose fehlt.",
        "Budget unavailable. A recent hourly solar forecast is required."),
      insufficient: t("Verbrauchsbudget offen. Keine Prognosestunde deckt den mittleren Verbrauch.",
        "Budget unavailable. No forecast hour covers average demand."),
      current_hour: t("Laut Prognose deckt die PV den mittleren Verbrauch bereits in dieser Stunde.",
        "Forecast solar power already covers average demand this hour."),
    }[supply.island_budget_status];
    if (reason) card.append(node("p", reason));
  }
  if (island && supply.island_current == null) {
    card.append(node("p", t("Messung pausiert. Hausleistung oder AC-Abgabe prüfen.", "Measurement paused. Check home power or AC output."), "warning"));
  } else if (island && supply.island_average === 0) {
    card.append(node("p", t("Bei 0 W im Mittel ist keine Entladezeit bestimmbar.", "No discharge time can be estimated at 0 W average.")));
  }
  if (supply.runtime_efficiency?.battery) {
    const sources = node("div", null, "runtime-sources");
    const [battery, inverter] = efficiencySummary(panel.language, supply.runtime_efficiency);
    for (const [line, key, label, render] of [
      [battery, "capacity", t("Batteriekapazität", "Battery capacity"),
        () => panel.charts.capacityChart(panel, t, supply.capacity_series, energy)],
      [inverter, "curve", t("Wirkungsgradkurve", "Efficiency curve"),
        () => panel.charts.inverterChart(panel, t, supply.inverter_curve)],
    ]) {
      const row = node("div");
      const button = panel.infoButton(label, render);
      button.dataset.focusKey = JSON.stringify([entry, "info", key]);
      row.append(line, button);
      sources.append(row);
    }
    card.append(sources);
  }
  if (island && supply.house_entity) card.append(node("small",(supply.estimated?t("AC-Schätzung","AC estimate"):t("Hausmessung","House meter"))+" · "+supply.house_entity));
  if (island && supply.island_average > 0 && supply.runtime_island == null) card.append(node("p",t("Kapazität und Ladezustand prüfen.", "Check capacity and state of charge.")));
  if (!island && supply.runtime_base==null) card.append(node("p",t("Für die Schätzung Kapazität, Ladezustand und Hausleistung prüfen.","Check capacity, charge and house power for the estimate.")));
  return card;
}

function inverterCard(panel, entry, reserve) {
  const t = translate(panel.language);
  const card = node("div", null, "metric inverter-reserve");
  const amps = new Intl.NumberFormat(panel.language, {maximumFractionDigits:2});
  const current = value => value == null ? "–" : amps.format(value) + " A";
  card.append(node("small", panel.strings.inverterReserve));
  if (reserve.remaining_w != null) {
    const total = node("div", null, "reserve-label");
    total.append(node("strong", panel.power(reserve.remaining_w) + t(" Reserve", " headroom"), reserve.remaining_w < 0 ? "warning" : null),
      node("small", t("Gesamtgrenze ", "Total limit ") + panel.power(reserve.limit_w)));
    card.append(total);
  }
  if (Object.keys(reserve.phase_a).length) {
    const phases = node("div", null, "phase-reserves");
    for (const [phase, margin] of Object.entries(reserve.phase_a)) {
      const item = node("div");
      item.append(node("small", phase.toUpperCase()), node("strong", current(margin), margin < 0 ? "warning" : null));
      phases.append(item);
    }
    card.append(phases, node("p", t("Symmetrisch je Phase · ", "Balanced per phase · ") + current(reserve.symmetric_a)));
  }
  if (reserve.reason) card.append(node("p", status(t, reserve.reason) || panel.strings[reserve.reason], "warning"));
  return panel.withInfo(card, entry, "inverterReserve");
}

export function supplyCard(panel, entry, supply, notifications, housePower) {
  const t = translate(panel.language);
  const card = node("section", null, "supply-card metric");
  const state = status(t,supply.mode);
  const heading = node("div",null,"supply-head");
  heading.append(node("h2",supply.active?state:state+t(" · Beobachtung"," · Observation")),
    node("strong",panel.value(supply.frequency,"Hz")));
  card.append(heading);
  const source = [supply.frequency_entity,
    supply.grid_ready ? t("Netzmessung verfügbar","Grid data available") : t("Netzmessung fehlt","Grid data missing")];
  if (supply.conflict) source.push(t("Stellungssignal prüfen","Check position signal"));
  if (["returning","confirming"].includes(supply.mode)) source.push(t("Noch ","Remaining ")+supply.remaining+" s");
  card.append(node("small",source.join(" · ")));
  if (supply.paused) {
    const savings = {
      active: t("Die Ersparnis wird zum Bezugstarif weiterberechnet.", "Savings continue at the applicable import price."),
      waiting: t("Für die Ersparnis werden noch Messwerte benötigt.", "Waiting for current readings to calculate savings."),
      missing_house: t("Für die Ersparnis fehlt der Hausverbrauch.", "Savings need a household consumption reading."),
      missing_price: t("Für die Ersparnis fehlt der Bezugspreis.", "Savings need an import price."),
    };
    card.append(node("p", [t("Tarifregeln pausiert.", "Tariff rules paused."), savings[supply.savings_status]].filter(Boolean).join(" ")));
    if (supply.battery_control) card.append(node("p",t("Batteriesteuerung pausiert. Vorherige Vorgaben am Wechselrichter prüfen.",
      "Battery control paused. Check earlier inverter settings.")));
  }
  if (supply.active && supply.mode==="island") {
    if (supply.inverter_reserve) card.append(inverterCard(panel, entry, supply.inverter_reserve));
    card.append(runtimeCard(panel, entry, supply, housePower));
  }
  for (const id of supply.pending_off || []) card.append(node("p",t("Ausschalten unbestätigt · ","Switch-off unconfirmed · ")+id,"warning"));
  for (const item of notifications?.requests || []) {
    const row=node("div",null,"decision");
    const label=node("strong",item.name+" · "+status(t,item.state));
    row.append(label);
    if (item.state==="pending") {
      label.append(node("small",t("Antwort bis ","Reply by ")+new Date(item.expires).toLocaleTimeString(panel.language)));
      for (const approve of [true,false]) {
        const button = node("button",approve?t("Freigeben","Allow"):t("Ablehnen","Deny"));
        button.type="button";
        button.addEventListener("click",async()=>{
          for (const b of row.querySelectorAll("button")) b.disabled=true;
          try {
            const reply=await panel._hass.callWS({type:"open_hems/island/respond",entry,request:item.id,approve});
            label.textContent=reply.accepted ? status(t,approve?"approved":"declined") : status(t,"expired");
            await panel.refresh();
          } catch {
            label.textContent=t("Antwort fehlgeschlagen. Erneut versuchen.","Reply failed. Try again.");
            for (const b of row.querySelectorAll("button")) b.disabled=false;
          }
        });
        row.append(button);
      }
    }
    card.append(row);
  }
  for (const load of supply.loads || []) {
    if (load.reason) card.append(node("div",load.name+" · "+(status(t,load.reason)||panel.strings[load.reason]||load.reason)));
  }
  return card;
}
