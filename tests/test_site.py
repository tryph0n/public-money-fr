import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.test_import_boundaries import ROOT
from web.build import main
from web.catalog import PAGES
from web.model import Page, Paragraph, Section
from web.writer import render_page, write_site

LFI = re.compile(r"\bLFI\b", re.IGNORECASE)
NAMES_FORBIDDEN_ON_ELECTION_PAGE = [
    "Macron",
    "Le Pen",
    "Mélenchon",
    "Retailleau",
    "Bardella",
    "Renaissance",
    "Rassemblement national",
    "Insoumise",
    "Républicains",
    "Parti socialiste",
]
EXPECTED_PATHS = [
    "index.html",
    "finances-publiques.html",
    "securite.html",
    "election-2027.html",
    "a-propos-des-donnees.html",
]
FORBIDDEN_LOADED_BY_A_PAGE = [
    "web.writer",
    "jinja2",
    "huggingface_hub",
    "requests",
    "httpx",
    "socket",
    "http.client",
    "urllib.request",
]
PAGE_MODULES_DIR = ROOT / "web" / "pages"


class PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text: list[str] = []
        self.title = ""
        self.headings: list[str] = []
        self._stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        self._stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._stack:
            while self._stack.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        if "title" in self._stack:
            self.title += data
        elif "head" not in self._stack:
            self.text.append(data)
            if "h2" in self._stack:
                self.headings.append(data)

    def attrs_of(self, tag: str) -> list[dict[str, str | None]]:
        return [attrs for name, attrs in self.tags if name == tag]


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("site")
    assert main([str(folder)]) == 0
    return folder


def read(site: Path, path: str) -> PageReader:
    reader = PageReader()
    reader.feed((site / path).read_text(encoding="utf-8"))
    return reader


def test_build_writes_each_page_at_its_path(site: Path) -> None:
    assert [page.path for page in PAGES] == EXPECTED_PATHS
    assert all((site / path).is_file() for path in EXPECTED_PATHS)
    assert (site / "style.css").is_file()


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_has_language_viewport_title_and_menu_with_its_own_entry_marked(
    site: Path, path: str
) -> None:
    page = read(site, path)
    assert [attrs.get("lang") for attrs in page.attrs_of("html")] == ["fr"]
    assert {"name": "viewport", "content": "width=device-width, initial-scale=1"} in page.attrs_of(
        "meta"
    )
    assert {"charset": "utf-8"} in page.attrs_of("meta")
    assert page.title.strip()
    menu = [attrs for attrs in page.attrs_of("a") if attrs["href"] in EXPECTED_PATHS]
    assert [attrs["href"] for attrs in menu][: len(EXPECTED_PATHS)] == EXPECTED_PATHS
    assert [attrs["href"] for attrs in menu if attrs.get("aria-current") == "page"] == [path]


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_links_to_pages_are_relative_and_lead_to_a_built_page(site: Path, path: str) -> None:
    for attrs in read(site, path).attrs_of("a"):
        href = attrs["href"] or ""
        if not re.match(r"https://", href):
            assert re.fullmatch(r"[a-z0-9-]+\.html", href)
            assert (site / href).is_file()


LOADING_TAGS = {"script", "img", "iframe", "source", "link", "video", "audio", "object"}


def is_built_relative_path(folder: Path, value: str) -> bool:
    """Whether `value` is a relative path (no scheme, no leading slash, no `..`) to a built file."""
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", value) or value.startswith("/") or ".." in value:
        return False
    return (folder / value).is_file()


def load_problems(folder: Path, path: str) -> list[str]:
    """Return what the page at `path` loads against the rules of the site (empty when clean)."""
    page = read(folder, path)
    problems = []
    names = [tag for tag, _ in page.tags]
    body_start = names.index("body") if "body" in names else len(names)
    first_sheet = next(
        (
            i
            for i, (tag, attrs) in enumerate(page.tags)
            if tag == "link" and attrs.get("rel") == "stylesheet"
        ),
        len(names),
    )
    inline = [
        i
        for i, (tag, attrs) in enumerate(page.tags)
        if tag == "script" and "src" not in attrs and attrs.get("type") != "application/json"
    ]
    if len(inline) > 1:
        problems.append("more than one inline script")
    problems += [
        "inline script outside the head or after a style sheet"
        for i in inline
        if not (i < first_sheet and i < body_start)
    ]
    for tag, attrs in page.tags:
        if tag not in LOADING_TAGS:
            continue
        for value in (attrs.get("src"), attrs.get("href")):
            if value and not is_built_relative_path(folder, value):
                problems.append(f"{tag} loads {value}")
    for sheet in folder.glob("**/*.css"):
        css = sheet.read_text(encoding="utf-8")
        if "//" in css:
            problems.append(f"{sheet.name} holds //")
        for url in re.findall(r"url\(\s*['\"]?([^'\")]*)", css):
            if not is_built_relative_path(sheet.parent, url):
                problems.append(f"{sheet.name} loads {url}")
    return problems


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_loads_nothing_from_another_host(site: Path, path: str) -> None:
    assert load_problems(site, path) == []


MINIMAL_PAGE = """<!DOCTYPE html><html><head>{head}</head><body>{body}</body></html>"""
SHEET = '<link rel="stylesheet" href="style.css">'


@pytest.mark.parametrize(
    ("head", "body", "css"),
    [
        pytest.param(SHEET + '<script src="https://x.org/a.js"></script>', "", "", id="https"),
        pytest.param(
            SHEET + '<script src="//x.org/a.js"></script>', "", "", id="protocol-relative"
        ),
        pytest.param(SHEET, '<img src="/style.css">', "", id="leading-slash"),
        pytest.param(SHEET, '<img src="../style.css">', "", id="parent-folder"),
        pytest.param(SHEET, '<img src="missing.svg">', "", id="file-not-built"),
        pytest.param("<script>a()</script><script>b()</script>" + SHEET, "", "", id="two-scripts"),
        pytest.param(
            SHEET + '<link rel="stylesheet" src="style.css" href="https://x.org/a.css">',
            "",
            "",
            id="src-and-href",
        ),
        pytest.param(SHEET + "<script>a()</script>", "", "", id="script-after-style-sheet"),
        pytest.param(SHEET, "<script>a()</script>", "", id="script-in-body"),
        pytest.param(SHEET, "", "a { background: url(https://x.org/a.png); }", id="css-url-host"),
        pytest.param(SHEET, "", "a { background: url('/style.css'); }", id="css-url-slash"),
        pytest.param(SHEET, "", "/* https://x.org */", id="css-double-slash"),
    ],
)
def test_load_guard_fails_on_a_page_that_loads_from_elsewhere(
    tmp_path: Path, head: str, body: str, css: str
) -> None:
    (tmp_path / "style.css").write_text(css)
    (tmp_path / "p.html").write_text(MINIMAL_PAGE.format(head=head, body=body))
    assert load_problems(tmp_path, "p.html")


def test_load_guard_accepts_one_early_inline_script_and_a_json_data_block(tmp_path: Path) -> None:
    (tmp_path / "style.css").write_text("a { background: url(a.svg); }")
    (tmp_path / "a.svg").write_text("<svg/>")
    head = "<script>a()</script>" + SHEET
    body = '<script type="application/json">{"a": "https://x.org"}</script>'
    (tmp_path / "p.html").write_text(MINIMAL_PAGE.format(head=head, body=body))
    assert load_problems(tmp_path, "p.html") == []


def test_build_copies_the_sub_folders_of_the_static_folder_and_lists_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    static = tmp_path / "static"
    (static / "fonts" / "deep").mkdir(parents=True)
    (static / "style.css").write_text("a {}")
    (static / "fonts" / "deep" / "f.bin").write_bytes(b"\x00\x01")
    monkeypatch.setattr("web.writer.STATIC_DIR", static)
    out = tmp_path / "out"
    written = write_site(PAGES, out)
    assert (out / "fonts" / "deep" / "f.bin").read_bytes() == b"\x00\x01"
    assert out / "fonts" / "deep" / "f.bin" in written
    assert {out / "tokens.css", out / "favicon.svg", out / "style.css"} <= set(written)


FUNCTIONAL_COLOUR = r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color-mix|light-dark)\("
COLOUR_IN_FILE = re.compile(
    rf"#(?:[0-9a-fA-F]{{3,4}}|[0-9a-fA-F]{{6}}|[0-9a-fA-F]{{8}})\b|{FUNCTIONAL_COLOUR}"
)
COLOUR_IN_PYTHON = re.compile(rf"#(?:[0-9a-fA-F]{{6}}|[0-9a-fA-F]{{8}})\b|{FUNCTIONAL_COLOUR}")


def test_no_colour_value_in_the_site_files_outside_theme() -> None:
    web = ROOT / "web"
    found = []
    for path in sorted(web.rglob("*")):
        pattern = {".py": COLOUR_IN_PYTHON}.get(path.suffix)
        if path.suffix in {".css", ".html", ".js", ".svg"}:
            pattern = COLOUR_IN_FILE
        if pattern and path != web / "theme.py" and pattern.search(path.read_text("utf-8")):
            found.append(str(path))
    assert found == []


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_has_no_lfi_in_its_visible_text(site: Path, path: str) -> None:
    page = read(site, path)
    assert not LFI.search(" ".join([page.title, *page.text]))


def test_home_has_three_sections_and_no_wake_up_notice(site: Path) -> None:
    home = read(site, "index.html")
    assert home.headings == ["Finances publiques", "Sécurité", "Élection 2027"]
    text = " ".join(home.text)
    assert "Le site est en construction" in text
    assert "minute" not in text
    assert "veille" not in text


def test_election_page_names_no_candidate(site: Path) -> None:
    page = read(site, "election-2027.html")
    text = " ".join([page.title, *page.text])
    assert not [name for name in NAMES_FORBIDDEN_ON_ELECTION_PAGE if name in text]


def test_text_with_a_script_tag_comes_out_escaped() -> None:
    page = Page(
        path="x.html",
        menu_label="<script>menu</script>",
        title="<script>title</script>",
        sections=(Section("<script>h</script>", (Paragraph("<script>alert(1)</script>"),)),),
    )
    html = render_page(page, (page,))
    assert "<script>" not in html
    assert html.count("&lt;script&gt;") == 5


def forbidden_loaded_by(module: str, extra_path: Path) -> list[str]:
    """Import `module` in a fresh interpreter; return the forbidden modules it loaded."""
    code = (
        "import importlib, json, sys\n"
        f"sys.path[:0] = [{str(ROOT)!r}, {str(extra_path)!r}]\n"
        f"importlib.import_module({module!r})\n"
        f"print(json.dumps([m for m in {FORBIDDEN_LOADED_BY_A_PAGE!r} if m in sys.modules]))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True
    )
    loaded: list[str] = json.loads(result.stdout)
    return loaded


PAGE_MODULES = [
    f"web.pages.{path.stem}"
    for path in sorted(PAGE_MODULES_DIR.glob("*.py"))
    if path.stem != "__init__"
]


@pytest.mark.parametrize("module", PAGE_MODULES)
def test_page_module_loads_neither_the_writer_nor_a_network_module(
    module: str, tmp_path: Path
) -> None:
    assert forbidden_loaded_by(module, tmp_path) == []


@pytest.mark.parametrize(
    ("statement", "loaded"),
    [
        ("from web.writer import render_page", "web.writer"),
        ("from web.build import main", "web.writer"),
        ("from core.fetch.http import HttpClient", "urllib.request"),
        ("import jinja2", "jinja2"),
        ("import huggingface_hub", "huggingface_hub"),
    ],
    ids=["writer", "writer-through-build", "network-through-core", "template-engine", "hub"],
)
def test_a_page_module_that_loads_the_writer_or_the_network_is_detected(
    tmp_path: Path, statement: str, loaded: str
) -> None:
    (tmp_path / "scratch_page.py").write_text(statement + "\n")
    assert loaded in forbidden_loaded_by("scratch_page", tmp_path)


def test_a_page_module_that_loads_only_the_model_is_not_flagged(tmp_path: Path) -> None:
    (tmp_path / "scratch_page.py").write_text("from web.model import Page\n")
    assert forbidden_loaded_by("scratch_page", tmp_path) == []
