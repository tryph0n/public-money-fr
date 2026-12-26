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
package `web`, because the site depends on the data and not the reverse. In the other direction,
a page module of `web/pages/` may import `web.model`, `web.marts`, another page module (the home
page reads the question of each project from its page module, so each question is typed once) and
modules of `core` that read no network. It does not import the loader of the marts
(`core.publish.reader`): it names the marts that it reads, and the build (`web/build.py`) reads them
and gives them to it. It must load no writer, template engine, `huggingface_hub`
or network module (`socket`, `http.client`, `urllib.request`, `requests`, `httpx`).
`tests/test_site.py` imports each page module in a fresh interpreter and reads `sys.modules`, so
a module that reaches the network through another module is caught.
