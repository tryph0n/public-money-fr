/*
 * The download of the rows that a page shows, as a CSV file. web/download.py writes, for a page that
 * declares one, a data file next to the page (`<page>.data.json`: the columns and the rows) and the
 * settings read here: the address of the data file, the start of the file name, the credit lines and
 * the filters, each with the id of the control that holds its choice (the same `<select>` that the
 * charts read).
 *
 * The data file is read when the reader asks for the file, or when a script of the page asks for the
 * rows shown (`window.shownRows`), not when the page opens: a page of many rows would send them to
 * each reader.
 *
 * The file follows RFC 4180: commas, CRLF, a field with a comma, a quote or a line break between
 * quotes, a quote doubled. The credit lines come first, each with the prefix `#`, then the header.
 * A byte order mark opens it: Excel on Windows reads a file as UTF-8 only with it. A number is
 * written as JavaScript writes it (a point, no space, the full value), a missing value is an empty
 * field, and a text is the value of the mart, with no French typography.
 */
(() => {
  const block = document.querySelector(".download");
  if (!block) return;
  const settings = JSON.parse(document.getElementById("download-settings").textContent);
  const button = block.querySelector("button");
  const failure = block.querySelector(".download-error");
  const BOM = "\ufeff";
  let table = null;

  /* Read the data file once, relative to the page: the site is online under a folder. */
  async function load() {
    if (table) return table;
    const response = await fetch(new URL(settings.data, document.baseURI));
    if (!response.ok) throw new Error(`${response.url}: status ${response.status}`);
    const data = await response.json();
    if (!Array.isArray(data.columns) || !Array.isArray(data.rows)) {
      throw new Error(`${response.url}: not a table of columns and rows`);
    }
    for (const filter of settings.filters) {
      if (!data.columns.includes(filter.column)) {
        throw new Error(`${response.url}: no column ${filter.column}`);
      }
    }
    table = data;
    return table;
  }

  /* Return each filter with the value that its control holds now, and whether it keeps every row. */
  function choices() {
    return settings.filters.map((filter) => {
      const value = document.getElementById(filter.element).value;
      const number = Number(value);
      const all = filter.unfiltered !== null &&
        (filter.numeric ? number === filter.unfiltered : value === filter.unfiltered);
      return { ...filter, value, number, all };
    });
  }

  /* Return the rows that the choices keep, with the columns. */
  async function shownRows() {
    const { columns, rows } = await load();
    const active = choices().filter((choice) => !choice.all);
    const places = active.map((choice) => columns.indexOf(choice.column));
    const kept = rows.filter((row) =>
      active.every((choice, at) => row[places[at]] === (choice.numeric ? choice.number : choice.value)));
    return { columns, rows: kept };
  }
  window.shownRows = shownRows;

  /* Return a text in lower-case ASCII letters and digits, with single hyphens: « Défense » gives
     `defense`. */
  function slug(text) {
    return text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase()
      .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  }

  function fileName() {
    const parts = choices().filter((choice) => !choice.all)
      .map((choice) => slug(choice.numeric ? String(choice.number) : choice.value))
      .filter(Boolean);
    return `${[settings.name, ...parts].join("-")}.csv`;
  }

  function field(value) {
    const text = value === null ? "" : String(value);
    return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  }

  function csv({ columns, rows }) {
    const lines = [...settings.credit, columns.map(field).join(","), ...rows.map((row) => row.map(field).join(","))];
    return BOM + lines.map((line) => `${line}\r\n`).join("");
  }

  async function download() {
    const name = fileName();
    const blob = new Blob([csv(await shownRows())], { type: "text/csv;charset=utf-8" });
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

  button.addEventListener("click", async () => {
    try {
      await download();
      failure.hidden = true;
    } catch (error) {
      console.error(error);
      failure.hidden = false;
    }
  });
  block.hidden = false;
})();
