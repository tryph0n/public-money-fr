# Import boundary

A project under `projects/` imports `core` and never another project, and `core` imports no
project. A project can then move to its own repository later, by moving its folder and its
dataset.

The test `tests/test_import_boundaries.py` enforces the rule in CI. It reads every `.py` and
`.pyi` file under `core/` and under each folder of `projects/`, so a new project is covered with
no change to the test. It is a static scan: an import built at run time (from a computed string
or through `getattr`) is out of its reach, as the docstring of the test says.

A second rule keeps `core.tables` and `core.publish` out of an import cycle. No module of
`core/tables/` or `core/publish/` imports a module of `core/fetch/` that itself imports
`core.tables` or `core.publish` (today `core.fetch.pins`, `core.fetch.unavailable` and
`core.fetch.upstream`). Such an import would close a cycle between modules, and a cycle fails
at import when a module reads a name of a module that has not finished loading. The same test
finds these modules of `core/fetch/` itself, so a new one is covered with no change to the test.
It reads direct imports only: a module that reaches one of the three through another module is
not caught, and no module of `core` does so today. Moving the three modules out of `core/fetch/`
is not done, because the pin check must read the builders of the tables and the steps `upstream`
and `unavailable` read the report of the blocked datasets through `core.tables.blocked`.

A third rule keeps the static site on one side. No module of `core/` or `projects/` imports the
package `web`, because the site depends on the data and not the reverse.

## The seam of the site

In the other direction, the site reads the published tables in one way, through the loader
`core.publish.reader`, and only its writer makes HTML. A second way to read Hugging Face would
bypass the local folder of marts (`PUBLIC_MONEY_MARTS_DIR`) and the difference that the loader
makes between a mart that is not published yet and an error.

- No module of `web/` imports `huggingface_hub`, a module that reads Parquet files
  (`pyarrow.parquet`, `pyarrow.dataset`) or a module that reads the network (`socket`,
  `http.client`, `urllib.request`, `requests`, `httpx`, `httpx2`, `urllib3`, `fsspec`), and none
  calls `read_parquet` or `scan_parquet`. The build (`web/build.py`) imports the loader.
- No page module (`web/pages/`) imports the loader, the writer (`web.writer`) or the template engine
  (`jinja2`), itself or through a module of `web/`: a page that imports `web.build` reaches both.
- A page module may import `web.model`, `web.marts`, `web.chart_forms` and `web.chart_plot` (the
  drawing of a chart by year or by month), `web.charts` (the layout of a chart), `web.flow_chart` and `web.flow_layout` (a chart of flows), `web.small_chart` (the drawings of a summary), `web.amounts` (amounts in euros),
  `web.typography` (a number, a list or a span of years in a sentence), `web.readings` (the figure
  and the sentence of a chart), `web.source_names` (the French names of the producers and of their
  files), `web.state_budget` (the words and the table that the pages on the budget accounting of the
  State share), another page module (the home page reads the question of each project from its page
  module, so each question is typed once), Altair, and what it needs of `core` except the loader. It
  names the marts that it reads, and the build gives it their rows; it takes the type of a mart from
  `core.publish.mart` (`Mart`) for its annotations.

`tests/test_site_seam.py` checks the rule in two ways:

- It reads the imports of each module of `web/` by name, and follows those of a page inside `web/`.
  Its message gives the module, the import and what to do instead. It does not follow the modules of
  `core` and of the libraries: Altair and pandas load `socket`, and `core.publish.card` loads the
  HTTP client of `core` (through `core.fetch.adapters`).
- The tests import the pages and build the site with the network blocked, so a page that opens a
  connection through one of these modules fails, also at its import, in a thread, or when it catches
  the error with `except Exception`. The block (`no_network` in `tests/conftest.py`) covers every
  test. It refuses a connection to another machine and the lookup of its name by
  `socket.getaddrinfo`, which the Python clients use, and leaves the loopback addresses open,
  because tests start a server on 127.0.0.1.

What the two checks do not see:

- a name computed at run time, a relative dynamic import (`import_module(".writer", "web")`), or a
  module read as an attribute of its package (`import pyarrow`, then `pyarrow.parquet`);
- a module of `core`, other than the loader, that reads the network or a file for a page: the import
  passes, and only a connection to another machine fails;
- a connection that a module opens at its own import, when `tests/conftest.py` imports that module
  (`core.publish.card`, `core.publish.hub` and `core.publish.mart` are among them): pytest reads
  that file before the block starts. So that file must not import `web`;
- a connection opened by another process, by a library outside Python (Arrow, `hf_xet`), or through
  a proxy on the same machine;
- a name lookup by `socket.gethostbyname`, or a datagram (`sendto`);
- a connection whose failure the page hides with a bare `except` or `except BaseException`, or
  leaves in a thread pool or an `asyncio` task by not reading the result;
- a connection in a thread that the page does not wait for, when it ends after the last test.
  Earlier in the run, the failure can fall on a later test.
