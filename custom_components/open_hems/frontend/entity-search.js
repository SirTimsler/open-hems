let nativePicker;

export function loadEntityPicker() {
  if (customElements.get("ha-entity-picker") || !window.loadCardHelpers) return;
  // On versions that lazy-load selectors, opening the Glance editor module
  // registers HA's picker without opening a dashboard or an editor.
  return nativePicker ??= Promise.resolve()
    .then(() => window.loadCardHelpers())
    .then(helpers => {
      const card = helpers.createCardElement({type: "glance", entities: []});
      return card.constructor.getConfigElement?.();
    })
    .catch(() => {});
}

function node(tag, text) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  return element;
}

export function entityField(getHass, label, value, domains, onChange) {
  if (customElements.get("ha-entity-picker")) {
    const picker = node("ha-entity-picker");
    if ("hass" in picker) picker.hass = getHass();
    picker.label = label;
    picker.value = value;
    if (domains.length) picker.includeDomains = domains;
    picker.addEventListener("value-changed", event => onChange(event.detail.value ?? ""));
    return picker;
  }
  return searchField(getHass, label, value, domains, onChange);
}

let nextList = 0;

function searchField(getHass, label, selected, domains, onChange) {
  const field = node("label");
  field.className = "entity-search";
  const input = node("input");
  input.type = "search";
  input.placeholder = "Entität auswählen";
  input.autocomplete = "off";
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-label", label);
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  const popup = node("div");
  popup.className = "entity-results";
  popup.hidden = true;
  const list = node("div");
  list.id = "open-hems-entities-" + ++nextList;
  list.setAttribute("role", "listbox");
  input.setAttribute("aria-controls", list.id);
  const status = node("small");
  status.setAttribute("role", "status");
  popup.append(list, status);
  field.append(node("span", label), input, popup);

  let options = [];
  let active = -1;
  const name = id => getHass().states?.[id]?.attributes?.friendly_name || id;
  input.value = name(selected);
  const normalize = text => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase();

  function close() {
    popup.hidden = true;
    input.value = name(selected);
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function choose(id) {
    const previous = selected;
    selected = id;
    close();
    if (id !== previous) onChange(id);
  }

  function show(query) {
    active = -1;
    input.removeAttribute("aria-activedescendant");
    const words = normalize(query.trim()).split(/\s+/);
    options = Object.keys(getHass().states || {})
      .filter(id => (!domains.length || domains.includes(id.split(".")[0])) &&
        words.every(word => normalize(name(id) + " " + id).includes(word)))
      .sort((a, b) => name(a).localeCompare(name(b)))
      .slice(0, 30);
    const rows = options.map((id, index) => {
      const row = node("div");
      row.id = list.id + "-" + index;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", "false");
      row.append(node("span", name(id)), node("small", id));
      row.addEventListener("pointerdown", event => event.preventDefault());
      row.addEventListener("click", event => {
        event.preventDefault();
        choose(id);
      });
      return row;
    });
    list.replaceChildren(...rows);
    status.textContent = options.length ? "" : "Keine passende Entität gefunden";
    const bounds = input.getBoundingClientRect();
    const below = window.innerHeight - bounds.bottom;
    popup.classList.toggle("above", below < 220 && bounds.top > below);
    popup.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  input.addEventListener("focus", () => {
    input.select();
    show("");
  });
  input.addEventListener("click", () => {
    if (popup.hidden) {
      input.select();
      show("");
    }
  });
  input.addEventListener("input", () => {
    if (input.value === "" && popup.hidden) choose("");
    else show(input.value);
  });
  input.addEventListener("blur", () => {
    if (input.value === "") choose("");
    else if (options.includes(input.value)) choose(input.value);
    else close();
  });
  input.addEventListener("keydown", event => {
    if (event.key === "Escape" && !popup.hidden) {
      event.preventDefault();
      close();
      return;
    }
    if (event.key === "Enter" && !popup.hidden) {
      event.preventDefault();
      if (options[active]) choose(options[active]);
      else if (options.includes(input.value)) choose(input.value);
      else if (options.length === 1 && input.value) choose(options[0]);
      else if (!input.value) choose("");
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    if (popup.hidden) show("");
    if (!options.length) return;
    list.children[active]?.setAttribute("aria-selected", "false");
    if (event.key === "ArrowDown") active = (active + 1) % options.length;
    else active = active <= 0 ? options.length - 1 : active - 1;
    const row = list.children[active];
    row.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", row.id);
    row.scrollIntoView({block: "nearest"});
  });
  return field;
}
