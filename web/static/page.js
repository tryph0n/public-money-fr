/*
 * What every page does with its tables, with no data and no chart.
 *
 * A long table. The HTML holds every row, so a page without JavaScript shows them all. A box with
 * `data-first` (a table of more rows than it shows first) gets here the class `behind` on each row
 * after the first ones and a button « Afficher les n autres lignes ». This is the one place that
 * decides which rows are hidden for the button:
 *
 *  - a row that a choice drops has the `hidden` attribute, which `download.js` sets (the filter);
 *  - a row behind the button has the class `behind`, which only the screen hides, so paper prints
 *    it (the `hidden` attribute would hide it on paper too, and a row that a filter left out must
 *    stay out there).
 *
 * `download.js` sends `rows-set` to the box after each time that it set the `hidden` attribute of
 * its rows, with the choices in words (`detail.label`). The script then counts the rows again from
 * the start, because the state of a box is a function of its filters and of its button alone: the
 * same filters give the same rows, whatever the reader did before. A new choice closes the button
 * again, so the result of a choice starts with its first rows. The first message is the opening of
 * the page and says nothing; each later one is the status text of the box, with the number of the
 * table, the choices and the number of rows that they keep. A table that does not follow the
 * control of a choice says nothing.
 *
 * A link to an element inside a closed fold. A browser that follows the link opens the fold by
 * itself (Chromium does); the others scroll to nothing. Here the folds around the target open on a
 * click of the link, on a change of the address and when the page opens at that address.
 */
(() => {
  const FR = "fr-FR";
  const states = new WeakMap();

  /* The rows of a box, in the order of the page. The line of a break of the series is not one. */
  function rowsOf(box) {
    return [...box.querySelectorAll(":scope > table > tbody > tr:not(.break)")];
  }

  /* Mark the rows that the borders of the table need: the last row, and the row above a total, at
     the rows that lie on the screen and on paper. */
  function markEdges(rows) {
    for (const row of rows) row.classList.remove("last-shown", "last-on-screen", "before-total");
    const kept = rows.filter((row) => !row.hidden);
    kept.at(-1)?.classList.add("last-shown");
    kept.filter((row) => !row.classList.contains("behind")).at(-1)?.classList.add("last-on-screen");
    /* The row above a shown total loses its rule also when hidden rows lie between them. */
    kept.forEach((row, place) => {
      if (row.classList.contains("total")) kept[place - 1]?.classList.add("before-total");
    });
  }

  /* The button of a box, made when the box first needs it. */
  function buttonOf(box) {
    const state = states.get(box);
    if (state.line) return state.line;
    const line = document.createElement("p");
    line.className = "table-more";
    line.hidden = true;
    const button = document.createElement("button");
    button.type = "button";
    const hidden = document.createElement("span");
    hidden.className = "visually-hidden";
    hidden.textContent = ` : ${box.querySelector("caption").textContent}`;
    button.append(document.createElement("span"), hidden);
    button.addEventListener("click", () => {
      const next = rowsOf(box).filter((row) => !row.hidden)[Number(box.dataset.first)];
      state.expanded = true;
      layout(box);
      next.tabIndex = -1;
      next.focus();
    });
    line.append(button);
    box.after(line);
    state.line = line;
    return line;
  }

  /* Put each row where the filters and the button leave it. */
  function layout(box) {
    const state = states.get(box);
    const rows = rowsOf(box);
    const kept = rows.filter((row) => !row.hidden);
    const first = Number(box.dataset.first);
    const folded = first > 0 && !state.expanded && kept.length > first;
    kept.forEach((row, place) => row.classList.toggle("behind", folded && place >= first));
    /* The line of a break stands before a row, and goes behind the button with it. */
    for (const line of box.querySelectorAll(":scope > table > tbody > tr.break")) {
      line.classList.toggle("behind", line.nextElementSibling.classList.contains("behind"));
    }
    markEdges(rows);
    if (first > 0) {
      const line = buttonOf(box);
      const others = Math.max(kept.length - first, 0);
      line.hidden = !folded;
      line.querySelector("button > span").textContent = others === 1
        ? "Afficher l’autre ligne"
        : `Afficher les ${others.toLocaleString(FR)} autres lignes`;
    }
  }

  /* The status text of a box after a choice: « Tableau 1, Agriculture, 2025 : 4 programmes ». The
     number tells apart two tables that follow one choice. A text that is the one of the last
     message is not written: the choice is not one of this table. */
  function say(box, label, state) {
    const status = box.parentElement.querySelector(":scope > .table-status");
    const count = rowsOf(box).filter((row) => !row.hidden).length;
    const name = box.dataset.rowName;
    const plural = /[sxz]$/.test(name) ? name : `${name}s`;
    const table = box.querySelector("caption .exhibit-number").textContent;
    const words = `${count.toLocaleString(FR)} ${count > 1 ? plural : name}`;
    const text = `${label ? `${table}, ${label}` : table} : ${words}`;
    if (state.said !== null && state.said !== text) status.textContent = text;
    state.said = text;
  }

  function init(box) {
    const state = { expanded: false, line: null, said: null };
    states.set(box, state);
    layout(box);
    box.addEventListener("rows-set", (event) => {
      state.expanded = false;
      layout(box);
      const empty = box.parentElement.querySelector(":scope > .table-empty");
      if (empty) empty.hidden = rowsOf(box).some((row) => !row.hidden);
      say(box, event.detail.label, state);
    });
  }

  for (const box of document.querySelectorAll(".table-scroll")) init(box);

  /* Open each closed fold around the element of the address; true when one was closed. */
  function reveal(id) {
    let opened = false;
    const target = id ? document.getElementById(decodeURIComponent(id)) : null;
    for (let fold = target?.closest("details"); fold; fold = fold.parentElement?.closest("details")) {
      if (!fold.open) {
        fold.open = true;
        opened = true;
      }
    }
    if (opened) target.scrollIntoView();
    return opened;
  }

  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href^='#']");
    if (link) reveal(link.hash.slice(1));
  });
  window.addEventListener("hashchange", () => reveal(location.hash.slice(1)));
  reveal(location.hash.slice(1));
})();
