/*
 * The lists of findings (`ol.entries`): a search, the choice of one list, and a button for the rest.
 *
 * The HTML holds every entry of every list, so a page without JavaScript and a printed page show
 * them all. This script adds, from the page itself:
 *
 *  - a form (search and choice of a list), which a page without the script does not show;
 *  - on each list with `data-first`, the class `behind` on the entries after the first ones
 *    (five, three on a phone) and a button « Afficher les n autres ». The screen hides `behind`
 *    and paper does not;
 *  - on an entry that the search leaves out, the `hidden` attribute, which paper keeps out too.
 *
 * The state is a function of the search, the choice and the buttons: the same search shows the same
 * entries whatever the reader did before. A new search or a new choice closes the buttons, and a
 * search shows every match, also the ones that the button would hide. A list with `data-apart`
 * (the anomalies of the files) is outside the count of the lists and is shown with all of them.
 *
 * The search reads what an entry is about: its heading, each year of its period (`data-years`) and
 * its figures. It leaves out the note and the links, because a file name holds words and years that
 * are not those of the entry.
 */
(() => {
  const FR = "fr-FR";
  const ALL = "all";
  const PHONE = window.matchMedia("(max-width: 34.9375em)");
  const PHONE_FIRST = 3;

  const lists = [...document.querySelectorAll("main section")]
    .map((section) => ({
      section,
      ol: section.querySelector("ol.entries"),
      name: section.querySelector("h2").textContent,
      expanded: false,
      line: null,
    }))
    .filter((list) => list.ol);
  if (!lists.length) return;

  /* A text without accents or capitals, so that « ecart » finds « Écart », and with the apostrophe
     of the keyboard, so that « l'agriculture » finds « l’agriculture ». */
  const fold = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").replace(/’/g, "'").toLowerCase();
  const wordsOf = (item) => {
    const read = [...item.querySelectorAll("h3, .entry-figures")].map((part) => part.textContent);
    return fold([item.dataset.years ?? "", ...read].join(" "));
  };
  const words = new WeakMap();
  for (const list of lists) {
    list.items = [...list.ol.children];
    for (const item of list.items) words.set(item, wordsOf(item));
  }
  const budget = lists.filter((list) => !("apart" in list.ol.dataset));
  const state = { query: "", choice: ALL };

  const matches = (list) => {
    const terms = fold(state.query).split(/\s+/).filter(Boolean);
    return list.items.filter((item) => terms.every((term) => words.get(item).includes(term)));
  };
  const chosen = (list) => state.choice === ALL || state.choice === list.name;
  const entries = (n) => `${n.toLocaleString(FR)} ${n > 1 ? "écarts" : "écart"}`;

  /* Nothing is said before a search or a choice: the page then shows its own lists. */
  function statusText() {
    if (!state.query && state.choice === ALL) return "";
    const here = budget.filter(chosen);
    const found = here.reduce((sum, list) => sum + matches(list).length, 0);
    const total = here.reduce((sum, list) => sum + list.items.length, 0);
    const scope = state.choice === ALL ? `dans les ${budget.length} listes` : `dans la liste «\u00a0${state.choice}\u00a0»`;
    const others = budget
      .filter((list) => !chosen(list))
      .reduce((sum, list) => sum + matches(list).length, 0);
    const apart = state.choice === ALL
      ? lists.filter((list) => !budget.includes(list)).reduce((sum, list) => sum + matches(list).length, 0)
      : 0;
    const anomalies = apart ? ` et ${apart.toLocaleString(FR)} ${apart > 1 ? "anomalies" : "anomalie"} des fichiers` : "";
    if (found === 0) {
      const elsewhere = others ? `\u00a0: ${others.toLocaleString(FR)} dans les autres listes` : "";
      return `Aucun écart sur ${total.toLocaleString(FR)} ${scope}${elsewhere}${anomalies}`;
    }
    const of = found === total ? "" : ` sur ${total.toLocaleString(FR)}`;
    return `${entries(found)}${of} ${scope}${anomalies}`;
  }

  /* The button of a list, made when the list first needs it. */
  function lineOf(list) {
    if (list.line) return list.line;
    const line = document.createElement("p");
    line.className = "table-more";
    const button = document.createElement("button");
    button.type = "button";
    button.addEventListener("click", () => {
      list.expanded = true;
      render();
      const next = matches(list)[firstOf(list)];
      next.tabIndex = -1;
      next.focus();
    });
    const label = document.createElement("span");
    const hidden = document.createElement("span");
    hidden.className = "visually-hidden";
    const heading = list.section.querySelector("h2");
    hidden.textContent = heading ? `\u00a0: ${heading.textContent}` : "";
    button.append(label, hidden);
    line.append(button);
    list.ol.parentElement.after(line);
    list.line = line;
    return line;
  }

  const firstOf = (list) => (PHONE.matches ? PHONE_FIRST : Number(list.ol.dataset.first));

  function render() {
    for (const list of lists) {
      const kept = matches(list);
      list.section.hidden = !chosen(list);
      for (const item of list.items) item.hidden = !kept.includes(item);
      const first = list.ol.dataset.first ? firstOf(list) : 0;
      const folded = first > 0 && !state.query && !list.expanded && kept.length > first;
      kept.forEach((item, place) => item.classList.toggle("behind", folded && place >= first));
      if (first > 0) {
        const line = lineOf(list);
        const others = Math.max(kept.length - first, 0);
        line.hidden = !folded;
        line.firstChild.firstChild.textContent = others === 1
          ? "Afficher l’autre entrée"
          : `Afficher les ${others.toLocaleString(FR)} autres entrées`;
      }
    }
    status.textContent = statusText();
  }

  function reset(change) {
    for (const list of lists) list.expanded = false;
    Object.assign(state, change);
    render();
  }

  const status = document.createElement("p");
  status.setAttribute("role", "status");
  status.className = "entry-status";

  function field(label, control, id) {
    const wrap = document.createElement("div");
    const text = document.createElement("label");
    text.htmlFor = id;
    text.textContent = label;
    control.id = id;
    wrap.append(text, control);
    return wrap;
  }

  function build() {
    const form = document.createElement("form");
    form.className = "entry-filter";
    form.setAttribute("role", "search");
    form.addEventListener("submit", (event) => event.preventDefault());

    const search = document.createElement("input");
    search.type = "search";
    search.autocomplete = "off";
    search.addEventListener("input", () => reset({ query: search.value }));
    const searchField = field("Chercher", search, "entry-search");
    searchField.className = "entry-search";

    const names = [[ALL, "Toutes les listes"], ...budget.map((list) => [list.name, list.name])];
    const select = document.createElement("select");
    for (const [value, text] of names) select.add(new Option(text, value));
    const selectField = field("Liste", select, "entry-list");
    selectField.className = "choice-select";

    const group = document.createElement("fieldset");
    group.className = "choices";
    const legend = document.createElement("legend");
    legend.textContent = "Liste";
    group.append(legend);
    const radios = names.map(([value, text], place) => {
      const label = document.createElement("label");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "entry-list-choice";
      radio.checked = place === 0;
      radio.addEventListener("change", () => choose(value));
      const name = document.createElement("span");
      name.textContent = text;
      label.append(radio, name);
      group.append(label);
      return radio;
    });

    function choose(value) {
      select.value = value;
      radios.forEach((radio, place) => { radio.checked = names[place][0] === value; });
      reset({ choice: value });
    }
    select.addEventListener("change", () => choose(select.value));

    form.append(searchField, selectField, group, status);
    lists[0].section.before(form);
  }

  build();
  PHONE.addEventListener("change", render);
  render();
})();
