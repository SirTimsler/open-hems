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
      panel.fields(number(t("Grenze pro Phase (A)","Per-phase limit (A)"),"limit_a",null,0.1,1000),
        number(t("Grenze gesamt (W)","Total limit (W)"),"limit_w",null,1,1000000)),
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

export function autonomySettings(panel) {
  const t = translate(panel.hass.language);
  // Keep existing island settings and backups usable with detection off.
  const cfg = panel.work.island ||= {};
  const capacity = panel.work.battery_cycle.dispatch?.capacity_kwh;
  const number = (label, key, fallback, min, max) => panel.field(label, cfg, key, "number", {default:fallback, min, max});
  return panel.box(t("Akkurestlaufzeit", "Battery runtime"),
    node("p", t("Die Schätzung gilt im Netz- und Inselbetrieb. Sie verwendet Grundlast oder aktuelle Hausleistung und die PV-Prognose. Die Reserve dient nur der Berechnung.",
      "The estimate works on and off grid using baseload or current household demand and the solar forecast. The reserve only affects the estimate.")),
    panel.fields(
      number(t("Kapazität bei 100 % (kWh)", "Capacity at 100% (kWh)"), "capacity_kwh", null, 0.1, 10000),
      number(t("Reserve für die Schätzung (%)", "Reserve for the estimate (%)"), "reserve_soc", 10, 0, 99.9),
      number(t("Wirkungsgrad je Richtung (%)", "Efficiency each way (%)"), "efficiency", 90, 1, 100),
      number(t("Max. PV-Nachladung (W)", "Maximum PV recharge (W)"), "charge_w", 0, 0, 1000000)),
    node("small", t("Ohne Ladeleistung wird keine Nachladung angenommen. Die Grundlast ist auch ohne Kapazitätsangabe als Regelquelle verfügbar.",
      "No recharging is assumed without a charge limit. Baseload is available in rules even without a capacity.")),
    ...(capacity ? [node("small", t(
      `Bei leerer Kapazität verwendet Open HEMS ${capacity} kWh aus der PV-Verteilung.`,
      `A blank capacity uses ${capacity} kWh from PV allocation.`))] : []));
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
  const minutes = Math.floor(hours * 60);
  return Math.floor(minutes / 60) + " h " + String(minutes % 60).padStart(2, "0") + " min";
}

export function runtimeCard(panel, entry, supply, housePower) {
  const t = translate(panel.language);
  const runtime = node("div",null,"duration-grid");
  const base = panel.power(supply.base_load) + (supply.provisional ? t(" · vorläufig", " · provisional") : "");
  runtime.append(
    panel.metric(entry, "runtimeBase", duration(supply.runtime_base), base),
    panel.metric(entry, "runtimeNow", duration(supply.runtime_now), panel.power(housePower)),
  );
  const method = {
    hourly:t("Stundenprognose","Hourly forecast"), daylight:t("Tageswerte nach Sonnenstand geschätzt","Daylight estimate from daily totals"),
    mixed:t("Stunden- und Tageswerte","Hourly and daily estimates"),live:t("Nur aktuelle PV für 5 min","Only current solar for 5 min"),
    none:t("Keine PV-Daten angerechnet","No solar data applied"),
  };
  const horizon = ["hourly","daylight","mixed"].includes(supply.pv_method)
    ? t(" · Nach Prognoseende zählt kein weiterer PV-Ertrag.", " · No further solar generation is assumed beyond the forecast.")
    : "";
  const reserve = supply.runtime_reserve;
  const title = reserve == null ? t("Akkurestlaufzeit bis zur Reserve", "Battery runtime to reserve")
    : t(`Akkurestlaufzeit bis ${reserve} %`, `Battery runtime to ${reserve}%`);
  const island = supply.active && supply.mode === "island";
  const card = island ? node("div") : panel.groupDisclosure(JSON.stringify([entry,"runtime"]), title,
    t("Grundlast", "Baseload") + " · " + duration(supply.runtime_base));
  if (island) card.append(node("h3", title));
  else card.append(node("p", t("Geschätzt bei Versorgung durch Batterie und PV ohne Netzbezug.",
    "Estimated assuming battery and solar supply without grid imports.")));
  card.append(runtime, node("small", (method[supply.pv_method] || method.none) + horizon));
  if (island && supply.house_entity) card.append(node("small",(supply.estimated?t("AC-Schätzung","AC estimate"):t("Hausmessung","House meter"))+" · "+supply.house_entity));
  if (supply.runtime_base==null) card.append(node("p",t("Für die Schätzung Kapazität, Ladezustand und Hausleistung prüfen.","Check capacity, charge and house power for the estimate.")));
  return card;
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
  if (supply.active && supply.mode==="island") card.append(runtimeCard(panel, entry, supply, housePower));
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
