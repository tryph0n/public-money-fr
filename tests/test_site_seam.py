"""The seam of the site: what its modules import, and a build that reads no network.

Two rules on the imports of the package `web`, read by name from the source, so nothing is run:

- No module of the package reads the network, the Hub or a Parquet file: `core.publish.reader`
  is the one way to a published table.
- No page module (`web/pages/`) imports that loader, the writer or the template engine, itself or
  through a module of the package that it imports. So a page that imports `web.build` fails.

The scan does not follow the modules of `core` and of the libraries: Altair and pandas load
`socket`, `core.publish.card` loads the HTTP client of `core`, and a page may use all three.
What a page then does with them is the matter of the second half: the tests build the site with
the network blocked (`no_network` in `tests/conftest.py`).

The scan sees an import statement anywhere in a file, also in a function or under `TYPE_CHECKING`,
and a dynamic import of a full name written as a string. Limits: it does not see a name computed
at run time (`getattr` included), a relative dynamic import (`import_module(".writer", "web")`),
or a module read as an attribute of its package (`import pyarrow`, then `pyarrow.parquet`).
"""

import ast
import contextlib
import re
import shutil
import socket
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from core.fetch.http import HttpClient
from tests.test_import_boundaries import ROOT, imported_modules, is_in
from web.build import build_site
from web.model import Content, Marts, Page, Site
from web.pages import home

TAKE_ROWS = (
    "name the mart in `Page.marts`; `web.build` reads it with the loader `core.publish.reader` "
    "and gives its rows to the page"
)
RETURN_DATA = "return the content as data (`web.model`); `web.writer` turns it into HTML"
# Each one opens a connection or a Parquet file; `fsspec` opens `hf://` paths.
IN_NO_MODULE = (
    "huggingface_hub",
    "fsspec",
    "pyarrow.parquet",
    "pyarrow.dataset",
    "requests",
    "httpx",
    "httpx2",
    "urllib3",
    "socket",
    "http.client",
    "urllib.request",
)
PARQUET_READERS = ("read_parquet", "scan_parquet")
IN_NO_PAGE = {
    "core.publish.reader": TAKE_ROWS,
    "web.writer": RETURN_DATA,
    "jinja2": RETURN_DATA,
}


def parquet_reads(path: Path, root: Path) -> list[tuple[int, str]]:
    """Return (line, name) for each function that reads a Parquet file, called or passed on."""
    imported = [(line, dotted.split(".")[-1]) for line, dotted in imported_modules(path, root)]
    attributes = [
        (node.lineno, node.attr)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Attribute)
    ]
    return [(line, name) for line, name in [*imported, *attributes] if name in PARQUET_READERS]


def reads_outside_the_loader(root: Path) -> list[str]:
    """Return each import or call of the site package that reads the network or a published file."""
    found = []
    for path in sorted((root / "web").rglob("*.py")):
        where = path.relative_to(root)
        found += [
            f"{where}:{line} imports {name}: {TAKE_ROWS}"
            for line, dotted in imported_modules(path, root)
            for name in IN_NO_MODULE
            if is_in(dotted, name)
        ]
        found += [
            f"{where}:{line} uses {name}: {TAKE_ROWS}" for line, name in parquet_reads(path, root)
        ]
    return list(dict.fromkeys(found))


def site_files(dotted: str, root: Path) -> list[Path]:
    """Return the files of the site package that an import of the name runs, packages included."""
    parts = dotted.split(".") if is_in(dotted, "web") else []
    bases = [root.joinpath(*parts[: end + 1]) for end in range(len(parts))]
    files = [file for base in bases for file in (base / "__init__.py", base.with_suffix(".py"))]
    return [file for file in files if file.is_file()]


def forbidden_in_a_page(path: Path, root: Path, seen: set[Path], before: str = "") -> Iterator[str]:
    """Yield each import that a page may not reach, with the imports of the site that lead to it.

    Args:
        path: The page, then each module of the site that it reaches.
        root: The folder that holds the package `web`.
        seen: The files that are not read again; the call adds the files that it reads.
        before: The imports that lead from the page to `path`.
    """
    for line, dotted in imported_modules(path, root):
        where = f"{before}{path.relative_to(root)}:{line}"
        names = [name for name in IN_NO_PAGE if is_in(dotted, name)]
        yield from (f"{where} imports {name}: {IN_NO_PAGE[name]}" for name in names)
        for file in [] if names else site_files(dotted, root):
            if file not in seen:
                seen.add(file)
                yield from forbidden_in_a_page(file, root, seen, f"{where} -> ")


def seam_violations(root: Path) -> list[str]:
    pages = sorted((root / "web" / "pages").rglob("*.py"))
    # A page does not repeat what another page that it imports gets wrong.
    in_pages = [found for page in pages for found in forbidden_in_a_page(page, root, set(pages))]
    return list(dict.fromkeys([*reads_outside_the_loader(root), *in_pages]))


def test_the_site_keeps_its_seam() -> None:
    assert seam_violations(ROOT) == []


@pytest.fixture
def site_copy(tmp_path: Path) -> Path:
    """A copy of the modules of the site, where a test can add one."""
    shutil.copytree(
        ROOT / "web",
        tmp_path / "web",
        ignore=shutil.ignore_patterns("__pycache__", "static", "templates"),
    )
    return tmp_path


@pytest.mark.parametrize(
    ("module", "source", "found", "instead"),
    [
        pytest.param(
            "web/scratch.py",
            "import huggingface_hub",
            "1 imports huggingface_hub",
            "`Page.marts`",
            id="hub",
        ),
        pytest.param(
            "web/scratch.py",
            "from pyarrow import parquet",
            "1 imports pyarrow.parquet",
            "`Page.marts`",
            id="parquet-module",
        ),
        pytest.param(
            "web/scratch.py",
            "import pandas as pd\nrows = pd.read_parquet('hf://x')",
            "2 uses read_parquet",
            "`Page.marts`",
            id="parquet-read-of-a-library",
        ),
        pytest.param(
            "web/scratch.py",
            "from polars import scan_parquet as scan",
            "1 uses scan_parquet",
            "`Page.marts`",
            id="parquet-read-imported-by-name",
        ),
        pytest.param(
            "web/pages/scratch.py",
            "def content(marts):\n    import http.client",
            "2 imports http.client",
            "`Page.marts`",
            id="network-inside-a-function-of-a-page",
        ),
        pytest.param(
            "web/pages/scratch.py",
            "from core.publish import reader",
            "1 imports core.publish.reader",
            "`Page.marts`",
            id="loader-in-a-page",
        ),
        pytest.param(
            "web/pages/scratch.py",
            "from .. import writer",
            "1 imports web.writer",
            "`web.model`",
            id="writer-in-a-page",
        ),
        pytest.param(
            "web/pages/scratch.py",
            'engine = importlib.import_module("jinja2")',
            "1 imports jinja2",
            "`web.model`",
            id="template-engine-in-a-page",
        ),
    ],
)
def test_an_import_that_breaks_the_seam_is_reported_with_what_to_do_instead(
    site_copy: Path, module: str, source: str, found: str, instead: str
) -> None:
    (site_copy / module).write_text(source + "\n")

    (violation,) = seam_violations(site_copy)

    assert violation.startswith(f"{module}:{found}: ")
    assert instead in violation


def test_a_page_that_reaches_the_build_is_detected_with_the_way_to_the_loader_and_the_writer(
    site_copy: Path,
) -> None:
    (site_copy / "web/tables.py").write_text("from web.build import read_marts\n")
    (site_copy / "web/pages/scratch.py").write_text("from web import tables\n")

    ways = [re.sub(r":\d+", "", way.split(": ")[0]) for way in seam_violations(site_copy)]

    assert ways == [
        "web/pages/scratch.py -> web/tables.py -> web/build.py imports core.publish.reader",
        "web/pages/scratch.py -> web/tables.py -> web/build.py imports web.writer",
    ]


def test_a_page_may_import_altair_the_layout_of_a_chart_a_card_and_the_type_of_a_mart(
    site_copy: Path,
) -> None:
    (site_copy / "web/pages/scratch.py").write_text(
        "import altair\n"
        "from core.publish.card import licence_label\n"
        "from core.publish.mart import Mart\n"
        "from web.charts import chart\n"
        "from web.marts import mart_blocks\n"
        "from web.model import Page\n"
    )

    assert seam_violations(site_copy) == []


# Reserved by RFC 2606 and RFC 5737: no machine answers there, also when the block is gone.
NAME = "data.example.invalid"
ADDRESS = "192.0.2.1"


def look_up_a_name() -> None:
    HttpClient(max_attempts=1).get(f"https://{NAME}/")


def connect_to_an_address() -> None:
    with socket.socket() as connection:
        connection.settimeout(1)
        connection.connect((ADDRESS, 443))


def connect_with_an_error_code() -> None:
    with socket.socket() as connection:
        connection.settimeout(1)
        connection.connect_ex((ADDRESS, 443))


def refusal_of(reach: Callable[[], None]) -> str:
    try:
        reach()
    except pytest.fail.Exception as refusal:
        return str(refusal)
    return "no refusal"


# At the import of this module, which is when pytest imports the pages too: before any fixture.
REFUSED_AT_IMPORT = refusal_of(connect_with_an_error_code)


def test_the_network_is_blocked_when_the_pages_are_imported() -> None:
    assert ADDRESS in REFUSED_AT_IMPORT


@pytest.mark.parametrize(
    ("reach", "host"),
    [
        pytest.param(look_up_a_name, NAME, id="name-lookup-by-the-client-of-core"),
        pytest.param(connect_to_an_address, ADDRESS, id="connect"),
        pytest.param(connect_with_an_error_code, ADDRESS, id="connect-ex"),
    ],
)
def test_a_page_that_opens_a_connection_fails_the_build_even_when_it_catches_the_error(
    tmp_path: Path, reach: Callable[[], None], host: str
) -> None:
    def content(marts: Marts) -> Content:
        with contextlib.suppress(Exception):
            reach()
        return Content()

    page = Page("essai.html", "Essai", content=content)

    with pytest.raises(pytest.fail.Exception, match=re.escape(host)):
        build_site(Site(home.PAGE, (page,)), tmp_path)
