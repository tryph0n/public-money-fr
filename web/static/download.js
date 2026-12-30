/*
 * The download of the rows that a page shows, as CSV files, and the rows of its tables that follow
 * the choices of the reader. web/download.py writes, for a page that declares downloads, a data
 * file next to the page for each (`<page>.<name>.data.json`: the columns and the rows) and the
 * settings read here: the controls of the page (the `<select>` that the charts read, with the value
 * that keeps every row), and for each file its data file, its filters and its credit lines.
 *
 * A row of a table that has `data-keys` (`{"annee": 2024}`) is hidden when a choice drops it, at
 * opening and at each `input`; `page.js` lays out the rows that remain (see there). A file keeps
 * the rows that the same test keeps. Without JavaScript the HTML already hides the rows that the
 * choices at opening drop, no button shows, and a link gives the data file.
 *
 * The figure and the sentence of a chart that have `data-choice` show when each of its values is the
 * one chosen, also for the value that keeps every row: « Toutes » has a sentence of its own. The
 * build writes those of every choice, so this script computes no value and writes no text.
 *
 * A control that follows another (`follows` in the settings) keeps only the options that go with
 * the choice of the leader (`data-of` on the option: a JSON list of values of the leader); a
 * leader at the value that keeps every row shows all of them. An option is removed from the list,
 * not hidden, because Safari ignores `hidden` on an option. When the choice of the follower goes,
 * it takes the first option with no `data-of` (« Tous ») and sends `input`: removing the chosen
 * option fires no event, and a chart would keep the old choice.
 *
 * Where a control follows another, the name of a row of the leader (a mission) in a table that a
 * chart shares is a button that chooses it, and the lists have a button that brings back the
 * choices at opening. The script makes both, because they do nothing without it.
 *
 * A data file is read when the reader asks for its file, not when the page opens: a page of many
 * rows would send them to each reader.
 *
 * The file follows RFC 4180: commas, CRLF, a field with a comma, a quote or a line break between
 * quotes, a quote doubled. The credit lines come first, each with the prefix `#`, then the header.
 * A field with a `#` is between quotes too: a reader that takes `#` as a comment (pandas
 * `comment="#"`) would cut the row. A byte order mark opens the file: Excel on Windows reads a file
 * as UTF-8 only with it. A number is written as JavaScript writes it (a point, no space, the full
 * value), a missing value is an empty field, and a text is the value of the mart, with no French
 * typography.
 */
(() => {
  const found = document.getElementById("download-settings");
  if (!found) return;
  const settings = JSON.parse(found.textContent);
  const BOM = "\ufeff";
  const controls = new Map(settings.controls.map((control) => [control.name, control]));
  const tables = new Map();

  /* Return the choice of each control now: its value, as text and as number, and whether it keeps
     every row. */
  function choices() {
    const picked = new Map();
    for (const control of controls.values()) {
      const value = document.getElementById(control.element).value;
      const number = Number(value);
      const all = control.unfiltered !== null &&
        (control.numeric ? number === control.unfiltered : value === control.unfiltered);
      picked.set(control.name, { control, value, number, all });
    }
    return picked;
  }

  /* Whether a choice keeps a row whose value for the control is `key`. */
  function keeps(choice, key) {
    return choice.all || (choice.control.numeric ? choice.number === key : choice.value === key);
  }

  /* The whole list of options of each control that follows another, kept before any removal. */
  const lists = new Map();
  for (const control of controls.values()) {
    if (control.follows) lists.set(control.name, [...document.getElementById(control.element).options]);
  }

  /* Whether an option goes with the choice of the leader. */
  function goes(option, leader) {
    if (!option.dataset.of || leader.all) return true;
    return JSON.parse(option.dataset.of).includes(leader.control.numeric ? leader.number : leader.value);
  }

  /* Narrow the options of each follower to the choice of its leader (the settings list a leader
     before its follower). Return the lists whose choice changed. */
  function narrow() {
    const changed = [];
    for (const control of controls.values()) {
      if (!control.follows) continue;
      const leader = choices().get(control.follows);
      const select = document.getElementById(control.element);
      const before = select.value;
      const kept = lists.get(control.name).filter((option) => goes(option, leader));
      select.replaceChildren(...kept);
      select.value = kept.some((option) => option.value === before)
        ? before : (kept.find((option) => !option.dataset.of) ?? kept[0]).value;
      if (select.value !== before) changed.push(select);
    }
    return changed;
  }

  /* The choices that a table follows, in words: « Agriculture, 2025 ». A choice that keeps every
     row says nothing. */
  function said(names, picked) {
    return [...controls.values()]
      .filter((control) => names.has(control.name) && !picked.get(control.name).all)
      .map((control) => document.getElementById(control.element).selectedOptions[0].text)
      .join(", ");
  }

  /* Hide the rows that the choices drop. `page.js` then lays out the rows that remain (the button,
     the rules) and writes the status text, so the rows are decided in one place. */
  function showRows() {
    const picked = choices();
    for (const box of document.querySelectorAll(".table-scroll[data-row-name]")) {
      const names = new Set();
      for (const row of box.querySelectorAll(":scope > table > tbody > tr[data-keys]")) {
        const keys = JSON.parse(row.dataset.keys);
        Object.keys(keys).forEach((name) => names.add(name));
        row.hidden = !Object.entries(keys).every(([name, key]) => keeps(picked.get(name), key));
      }
      box.dispatchEvent(new CustomEvent("rows-set", { detail: { label: said(names, picked) } }));
    }
  }

  function showReadings() {
    const picked = choices();
    for (const part of document.querySelectorAll(".chart [data-choice]")) {
      part.hidden = !Object.entries(JSON.parse(part.dataset.choice)).every(([name, key]) => {
        const { control, value, number } = picked.get(name);
        return (control.numeric ? number : value) === key;
      });
    }
  }

  /* Read the data file of a download once, relative to the page: the site is online under a
     folder. */
  async function load(item) {
    if (tables.has(item.id)) return tables.get(item.id);
    const response = await fetch(new URL(item.data, document.baseURI));
    if (!response.ok) throw new Error(`${response.url}: status ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data.columns) || !Array.isArray(data.rows)) {
      throw new Error(`${response.url}: not a table of columns and rows`);
    }
    for (const { column } of item.filters) {
      if (!data.columns.includes(column)) throw new Error(`${response.url}: no column ${column}`);
    }
    tables.set(item.id, data);
    return data;
  }

  /* Return the rows of a file that the choices keep. */
  function keptRows(item, { columns, rows }, picked) {
    const active = item.filters
      .map(({ control, column }) => ({ choice: picked.get(control), at: columns.indexOf(column) }))
      .filter(({ choice }) => !choice.all);
    return rows.filter((row) => active.every(({ choice, at }) => keeps(choice, row[at])));
  }

  /* Return a text in lower-case ASCII letters and digits, with single hyphens: « Défense » gives
     `defense`. */
  function slug(text) {
    return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase()
      .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }

  function fileName(item, picked) {
    const parts = item.filters.map(({ control }) => picked.get(control)).filter((choice) => !choice.all)
      .map((choice) => slug(choice.control.numeric ? String(choice.number) : choice.value))
      .filter(Boolean);
    return `${[item.id, ...parts].join("-")}.csv`;
  }

  function field(value) {
    const text = value === null ? "" : String(value);
    return /[",\r\n#]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  }

  function csv(item, columns, rows) {
    const lines = [...item.credit, columns.map(field).join(","), ...rows.map((row) => row.map(field).join(","))];
    return BOM + lines.map((line) => `${line}\r\n`).join("");
  }

  /* The choices are read once, at the click: the name and the rows then come from the same ones,
     whatever the reader changes while the data file loads. */
  async function download(item) {
    const picked = choices();
    const name = fileName(item, picked);
    const data = await load(item);
    const blob = new Blob([csv(item, data.columns, keptRows(item, data, picked))], { type: "text/csv;charset=utf-8" });
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);
    link.href = url;
    link.download = name;
    document.body.append(link);
    link.click();
    link.remove();
    /* The browser reads the Blob after the click: free it a little later. */
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  function onInput() {
    for (const select of narrow()) select.dispatchEvent(new Event("input", { bubbles: true }));
    showRows();
    showReadings();
  }

  /* Set the value of several lists, then tell the page. The values come first, so that no output is
     drawn for a pair of choices that the reader did not ask. */
  function choose(values) {
    const changed = values.filter(([select, value]) => select.value !== value);
    for (const [select, value] of changed) select.value = value;
    for (const [select] of changed) select.dispatchEvent(new Event("input", { bubbles: true }));
  }

  /* Make a button of the name of each row that stands for one choice of the leader and every choice
     of its follower. The button and the plain name are both in the cell: the row of the choice
     already made shows the plain name. */
  function addRowButtons(leader, follower) {
    const links = document.querySelectorAll('.chart-links a[href^="#"]');
    for (const id of new Set([...links].map((link) => link.hash.slice(1)))) {
      const box = document.getElementById(id);
      const caption = box?.querySelector("caption");
      const rows = [...(box?.querySelectorAll("tr[data-keys]") ?? [])].filter((row) => {
        const keys = JSON.parse(row.dataset.keys);
        return (
          leader.name in keys &&
          keys[leader.name] !== leader.unfiltered &&
          keys[follower.name] === follower.unfiltered
        );
      });
      if (!caption || !rows.length) continue;
      caption.tabIndex = -1;
      for (const row of rows) {
        const value = String(JSON.parse(row.dataset.keys)[leader.name]);
        const name = document.createElement("span");
        name.append(...row.cells[0].childNodes);
        const button = document.createElement("button");
        button.type = "button";
        button.className = "row-choice";
        button.dataset.value = value;
        button.textContent = name.textContent;
        button.addEventListener("click", () => {
          choose([
            [document.getElementById(follower.element), String(follower.unfiltered)],
            [document.getElementById(leader.element), value],
          ]);
          caption.focus();
        });
        row.cells[0].append(button, name);
      }
    }
  }

  function showRowButtons(leader) {
    const chosen = document.getElementById(leader.element).value;
    for (const button of document.querySelectorAll(".row-choice")) {
      button.hidden = button.dataset.value === chosen;
      button.nextElementSibling.hidden = !button.hidden;
    }
  }

  function addReset(follower) {
    const group = document.getElementById(follower.element).closest(".chart-filters");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "reset-choices";
    button.textContent = "Tout effacer";
    button.addEventListener("click", () => {
      choose(
        [...group.querySelectorAll("select")].map((select) => [
          select,
          [...select.options].find((option) => option.defaultSelected).value,
        ]),
      );
    });
    const place = document.createElement("div");
    place.append(button);
    group.append(place);
  }

  narrow();
  showRows();
  showReadings();
  for (const follower of controls.values()) {
    if (!follower.follows) continue;
    const leader = controls.get(follower.follows);
    addRowButtons(leader, follower);
    addReset(follower);
    showRowButtons(leader);
    document.addEventListener("input", () => showRowButtons(leader));
  }
  document.addEventListener("input", onInput);
  /* A file has a button in the block of sources, and one under each chart that draws its rows. */
  for (const entry of document.querySelectorAll(".download")) {
    const item = settings.downloads.find(({ id }) => id === entry.dataset.download);
    const failure = entry.querySelector(".download-error");
    entry.querySelector("button").addEventListener("click", async () => {
      try {
        await download(item);
        failure.hidden = true;
      } catch (error) {
        console.error(error);
        failure.hidden = false;
      }
    });
    entry.hidden = false;
  }
  document.querySelector(".download-list").hidden = false;
})();
