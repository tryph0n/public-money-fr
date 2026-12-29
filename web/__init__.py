"""The static site: pages as data, one writer that turns them into HTML files.

The seam: the module of a page names the marts that it reads and gives a function that returns its
content as data (`web.model`: sections, text, links, charts, tables); it writes no HTML and reads
no file and no network. The build (`web.build`) is the one place that reads the marts, with the
loader `core.publish.reader`, and it gives them to the function of the page. One writer
(`web.writer`) turns the content into HTML. So:

- No module of this package imports `huggingface_hub`, `pyarrow.parquet` or a network module
  (`socket`, `http.client`, `urllib.request`, `requests`, `httpx`), or calls `read_parquet`.
- No page module imports the loader, the writer or the template engine, itself or through a module
  of this package such as `web.build`.
- A page may import `web.model` (blocks, tables and citations), `web.marts`, `web.chart_forms` (the
  drawing of a chart), `web.charts` (its layout), `web.typography.number` (a number inside a
  sentence), Altair, and what it needs of `core` except the loader: `core.publish.mart` for the type
  `Mart` of its rows, `core.publish.hub`, `core.publish.card`.

`tests/test_site_seam.py` reads these imports by name, and the tests build the site with the
network blocked, so a page that opens a connection through `core` or a library fails too.
`docs/import_boundary.md` says what the two checks do not see.

Reason: the marts stay on Hugging Face, so a server application can come back if a later feature
needs compute at the time of a visit. It then replaces the writer and keeps the pages and the
loader.

The site depends on the data (`core`, `projects`) and not the reverse: `core` and `projects`
never import this package. The name is `web` and not `site`, because a top-level package `site`
would hide the module `site` of the standard library, which Python imports at start.

Build: `uv run python -m web.build [folder]` writes the pages into a folder that git ignores
(`data/site` by default).
"""
