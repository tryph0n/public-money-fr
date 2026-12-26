import ast
import json
import re
import runpy
from pathlib import Path
from typing import Any

import altair as alt
import pytest

from tests.site_support import EXPECTED_PATHS, PageReader, read
from tests.test_import_boundaries import ROOT
from web.build import build_site
from web.catalog import SITE
from web.charts import chart, chosen
from web.model import Chart, Content, MenuGroup, Option, Page, Paragraph, Section, Select, Site
from web.pages.home import PROJECTS
from web.theme import THEME_KEY
from web.typography import (
    MINUS_SIGN,
    NARROW_NO_BREAK_SPACE,
    NO_BREAK_SPACE,
    STRAIGHT_APOSTROPHE,
)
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
PAGE_MODULES_DIR = ROOT / "web" / "pages"


def test_build_writes_each_page_at_its_path(site: Path) -> None:
    assert [page.path for page in SITE.pages] == EXPECTED_PATHS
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


def link_problems(folder: Path, path: str) -> list[str]:
    """Return the `a` links of the page at `path` that break the rules of the site."""
    page = read(folder, path)
    ids = {attrs["id"] for _, attrs in page.tags if "id" in attrs}
    problems = []
    for attrs in page.attrs_of("a"):
        href = attrs.get("href") or ""
        if href.startswith("https://"):
            continue
        if href.startswith("#"):
            if href[1:] not in ids:
                problems.append(f"no id for {href}")
        elif not is_built_relative_path(folder, href):
            problems.append(f"link to {href}")
    return problems


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_links_are_https_page_anchors_or_built_relative_paths(site: Path, path: str) -> None:
    assert link_problems(site, path) == []


@pytest.mark.parametrize(
    "href",
    [
        pytest.param("http://x.org/", id="http"),
        pytest.param("//x.org/", id="protocol-relative"),
        pytest.param("/index.html", id="leading-slash"),
        pytest.param("../index.html", id="parent-folder"),
        pytest.param("missing.html", id="file-not-built"),
        pytest.param("#missing", id="id-not-on-the-page"),
    ],
)
def test_link_guard_fails_on_a_link_that_breaks_the_rules(tmp_path: Path, href: str) -> None:
    (tmp_path / "index.html").write_text("")
    body = f'<h1 id="here">t</h1><a href="{href}">x</a>'
    (tmp_path / "p.html").write_text(MINIMAL_PAGE.format(head="", body=body))
    assert link_problems(tmp_path, "p.html")


def test_link_guard_accepts_https_an_anchor_on_the_page_and_a_built_file(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("")
    body = '<h1 id="here">t</h1><a href="https://x.org/">a</a><a href="#here">b</a>'
    body += '<a href="index.html">c</a>'
    (tmp_path / "p.html").write_text(MINIMAL_PAGE.format(head="", body=body))
    assert link_problems(tmp_path, "p.html") == []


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
    written = build_site(SITE, out)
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
    vendor = web / "static" / "vendor"
    found = []
    # The scripts of `vendor` are copies of npm releases that `tests/test_chart_scripts.py` checks
    # against their record, not code of the site, and they hold colour values of their own.
    for path in sorted(web.rglob("*")):
        if vendor in path.parents:
            continue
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


def straight_apostrophes(page: PageReader) -> list[str]:
    """Return each visible text of a page that has a straight apostrophe between two letters.

    The visible texts are the title, the text outside `<code>` and the attributes that a reader
    sees or hears. A template literal of a script does not pass through `finalize`, so the check
    reads the page that the browser gets, not the source of its texts.
    """
    attributes = ("aria-label", "alt", "title", "placeholder")
    shown = [page.title, *page.prose]
    shown += [value for _, attrs in page.tags for key in attributes if (value := attrs.get(key))]
    return [text for text in shown if STRAIGHT_APOSTROPHE.search(text)]


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_has_no_straight_apostrophe_in_its_visible_text(site: Path, path: str) -> None:
    assert straight_apostrophes(read(site, path)) == [], f"page {path}"


def test_the_apostrophe_check_names_each_text_and_leaves_out_code_and_other_marks(
    tmp_path: Path,
) -> None:
    (tmp_path / "page.html").write_text(
        "<html><head><title>L'État</title></head><body>"
        "<p>d\u2019accord, mais l'impôt</p><p>5'</p><p>'quoted'</p>"
        '<p><code>core.get("l\'etat")</code></p><button aria-label="l\'État">x</button>'
        "</body></html>",
        encoding="utf-8",
    )
    assert straight_apostrophes(read(tmp_path, "page.html")) == [
        "L'État",
        "d\u2019accord, mais l'impôt",
        "l'État",
    ]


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
    content = Content(
        blocks=(Paragraph("<script>intro</script>"),),
        closing=(Paragraph("<script>end</script>"),),
        sections=(Section("<script>h</script>", (Paragraph("<script>alert(1)</script>"),)),),
    )
    page = Page(path="x.html", title="<script>title</script>", content=lambda _: content)
    group = MenuGroup(heading="<script>group</script>", pages=(page,))
    html = render_page(Site(home=SITE.home, menu=(group,)), page, content)
    reader = PageReader()
    reader.feed(html)
    assert [attrs.get("src") for attrs in reader.attrs_of("script")] == [None, "theme.js"]
    for label in ["group", "title", "intro", "h", "alert(1)", "end"]:
        assert f"&lt;script&gt;{label}&lt;/script&gt;" in html
        assert f"<script>{label}</script>" not in html


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_shell_has_skip_link_wordmark_menu_switch_and_footer(site: Path, path: str) -> None:
    page = read(site, path)
    home = path == "index.html"
    focusable = [
        attrs for tag, attrs in page.tags if tag in {"a", "input"} and not attrs.get("hidden")
    ]
    assert focusable[0] == {"class": "skip-link", "href": "#contenu"}
    assert any(attrs.get("id") == "contenu" for _, attrs in page.tags)
    brand = next(attrs for attrs in page.attrs_of("a") if attrs.get("class") == "brand")
    assert brand == {"class": "brand", "href": "index.html"} | (
        {"aria-current": "page"} if home else {}
    )
    radios = {a["value"]: "checked" in a for a in page.attrs_of("input") if a["type"] == "radio"}
    assert radios == {"system": True, "light": False, "dark": False}
    assert any("hidden" in attrs for attrs in page.attrs_of("fieldset"))
    assert "Code source sur GitHub" in " ".join(page.text)


def menu_labels(html: str) -> list[tuple[str, str]]:
    """Return the path and the text of each menu entry in a part of a page."""
    return re.findall(r'<li><a href="([^"]*)"[^>]*>(.*?)</a></li>', html)


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_title_ends_with_the_site_name_except_on_the_home_page(site: Path, path: str) -> None:
    title = read(site, path).title
    names = dict(menu_labels((site / path).read_text(encoding="utf-8")))
    assert title == ("Argent public" if path == "index.html" else f"{names[path]} – Argent public")


def test_a_new_site_name_reaches_the_home_page_and_the_title_wordmark_and_footer_of_each_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("web.model.SITE_NAME", "Nouveau nom")
    monkeypatch.setattr("web.writer.SITE_NAME", "Nouveau nom")
    renamed_home = runpy.run_path(str(PAGE_MODULES_DIR / "home.py"))["PAGE"]

    build_site(Site(home=renamed_home, menu=SITE.menu), tmp_path)

    assert read(tmp_path, "index.html").title == "Nouveau nom"
    page = read(tmp_path, "securite.html")
    assert page.title == "Sécurité – Nouveau nom"
    assert page.text.count("Nouveau nom") == 2, "the wordmark and the footer"
    shown = [path for path in EXPECTED_PATHS if "Argent public" in (tmp_path / path).read_text()]
    assert shown == []


def test_the_menu_shows_the_pages_of_the_finance_project_under_one_heading(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    menu = re.search(r'<nav class="menu".*?</nav>', html, re.DOTALL)
    assert menu
    [(heading, grouped)] = re.findall(
        r"<summary[^>]*>(.*?)</summary>(.*?)</details>", menu[0], re.DOTALL
    )
    finance_pages = [
        ("finances-publiques.html", "Finances publiques"),
        ("depenses.html", f"Dépenses{NO_BREAK_SPACE}: voté et exécuté"),
        ("recettes-et-solde.html", "Recettes et solde"),
        ("budget-vote.html", f"Test 2{NO_BREAK_SPACE}: le budget voté"),
        ("budget-execute.html", f"Test 3{NO_BREAK_SPACE}: l’exécution"),
        ("ce-que-l-etat-possede-et-doit.html", "Ce que l’État possède et doit"),
        ("administrations-publiques.html", "Administrations publiques"),
        ("ecarts-marquants.html", "Écarts marquants"),
    ]
    assert heading == "Finances publiques"
    assert menu_labels(grouped) == finance_pages
    assert menu_labels(menu[0]) == [
        *finance_pages,
        ("securite.html", "Sécurité"),
        ("election-2027.html", "Élection 2027"),
        ("a-propos-des-donnees.html", "À propos des données"),
    ]


@pytest.mark.parametrize(
    ("path", "marks"),
    [
        pytest.param("depenses.html", ["true"], id="page-of-the-group"),
        pytest.param("securite.html", [None], id="page-outside-the-group"),
    ],
)
def test_the_heading_of_the_menu_is_marked_on_the_pages_of_its_group(
    site: Path, path: str, marks: list[str | None]
) -> None:
    summaries = read(site, path).attrs_of("summary")
    assert [attrs.get("aria-current") for attrs in summaries] == marks


def test_the_inline_script_and_theme_js_use_the_one_storage_key(site: Path) -> None:
    page = read(site, "index.html")
    theme_js = next(a for a in page.attrs_of("script") if a.get("src") == "theme.js")
    assert theme_js["data-key"] == THEME_KEY
    assert f'localStorage.getItem("{THEME_KEY}")' in page.scripts[0]
    assert THEME_KEY not in (site / "theme.js").read_text("utf-8")


URL_IN_SCRIPT = re.compile(r"://|[\"'`]//")


def test_the_scripts_of_the_site_hold_no_url(site: Path) -> None:
    texts = [(site / name).read_text("utf-8") for name in ("theme.js", "charts.js")]
    texts += read(site, "index.html").scripts
    assert len(texts) == 3
    assert [text for text in texts if URL_IN_SCRIPT.search(text)] == []


@pytest.mark.parametrize(
    "text",
    ["fetch('https://x.org')", 'var u = "//x.org/a.js"'],
    ids=["scheme", "protocol-relative"],
)
def test_script_url_check_detects_a_url(text: str) -> None:
    assert URL_IN_SCRIPT.search(text)


YEARS = Select(
    "annee", "Année de l'exercice", (Option(2023, "2023"), Option(2024, "2024")), chosen=2024
)
HOSTILE_LABEL = "l'État </script><!-- <script>"


def fixture_chart(name: str, *controls: Select) -> Chart:
    rows = alt.Data(values=[{"annee": 2024, "impot": HOSTILE_LABEL, "montant": -1234.5}])
    bars = alt.Chart(rows).mark_bar().encode(x="montant:Q", y="impot:N")
    for control in controls:
        bars = bars.transform_filter(alt.datum.annee == chosen(control))
    return chart(name, f"Le graphique {name}", bars, controls)


def write_page(folder: Path, content: Content) -> PageReader:
    page = Page("page.html", "Page", lambda _: content)
    write_site(Site(home=page, menu=()), {page.path: content}, folder)
    return read(folder, "page.html")


@pytest.fixture(scope="module")
def chart_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A site of one page: two charts that read one control, in the page and in a section."""
    folder = tmp_path_factory.mktemp("charts")
    first, second = fixture_chart("recettes", YEARS), fixture_chart("depenses", YEARS)
    write_page(folder, Content(blocks=(first,), sections=(Section("Section", (second,)),)))
    return folder


def data_blocks(page: PageReader) -> list[dict[str, Any]]:
    """Return the data block of each chart of a page, after its one inline script."""
    return [json.loads(text) for text in page.scripts[1:]]


def test_a_page_with_a_chart_loads_its_scripts_from_the_site(chart_site: Path) -> None:
    scripts = read(chart_site, "page.html").attrs_of("script")
    assert [attrs["src"] for attrs in scripts if "src" in attrs] == [
        "theme.js",
        "vendor/vega.min.js",
        "vendor/vega-lite.min.js",
        "vendor/vega-embed.min.js",
        "chart-themes.js",
        "charts.js",
    ]
    assert load_problems(chart_site, "page.html") == []


def test_a_page_with_a_chart_links_the_licences_of_its_scripts(chart_site: Path) -> None:
    links = {attrs["href"] for attrs in read(chart_site, "page.html").attrs_of("a")}
    assert {
        "vendor/LICENSES-vega.txt",
        "vendor/LICENSES-vega-lite.txt",
        "vendor/LICENSES-vega-embed.txt",
    } <= links
    assert link_problems(chart_site, "page.html") == []


def test_the_data_block_of_a_chart_holds_its_rows_and_french_texts_when_a_value_looks_like_html(
    chart_site: Path,
) -> None:
    blocks = data_blocks(read(chart_site, "page.html"))
    assert [block["spec"]["data"]["values"] for block in blocks] == [
        [{"annee": 2024, "impot": HOSTILE_LABEL, "montant": -1234.5}]
    ] * 2
    french_form = "l\u2019État </script><!-- <script>"
    assert [block["texts"] for block in blocks] == [{HOSTILE_LABEL: french_form}] * 2


def test_a_control_of_two_charts_is_in_the_page_once_and_both_charts_read_its_element(
    chart_site: Path,
) -> None:
    page = read(chart_site, "page.html")
    [select] = page.attrs_of("select")
    assert [attrs["for"] for attrs in page.attrs_of("label") if "for" in attrs] == [select["id"]]
    assert "Année de l\u2019exercice" in page.text
    assert [(a["value"], "selected" in a) for a in page.attrs_of("option")] == [
        ("2023", False),
        ("2024", True),
    ]
    parameter = {"name": "annee", "value": "2024", "bind": {"element": f"#{select['id']}"}}
    assert [block["spec"]["params"] for block in data_blocks(page)] == [[parameter]] * 2


def test_two_controls_with_one_name_stop_the_build(tmp_path: Path) -> None:
    other = Select("annee", "Année de la loi", (Option(2024, "2024"),), chosen=2024)
    content = Content(blocks=(fixture_chart("a", YEARS),), closing=(fixture_chart("b", other),))
    with pytest.raises(ValueError, match="two controls of the page have the name annee"):
        write_page(tmp_path, content)


def test_one_chart_at_two_places_of_a_page_stops_the_build(tmp_path: Path) -> None:
    same = fixture_chart("a", YEARS)
    content = Content(blocks=(same,), closing=(same,))
    with pytest.raises(ValueError, match="the page has the chart 'Le graphique a' twice"):
        write_page(tmp_path, content)


def test_a_chart_with_a_value_that_json_does_not_have_stops_the_build(tmp_path: Path) -> None:
    rows = alt.Data(values=[{"montant": float("nan")}])
    content = Content(blocks=(chart("a", "A", alt.Chart(rows).mark_bar()),))
    with pytest.raises(ValueError, match="not JSON compliant"):
        write_page(tmp_path, content)


def test_a_chart_carries_the_french_locales_as_dicts_and_the_french_labels_of_its_menu(
    chart_site: Path,
) -> None:
    options = data_blocks(read(chart_site, "page.html"))[0]["options"]
    assert options["formatLocale"] == {
        "decimal": ",",
        "thousands": NARROW_NO_BREAK_SPACE,
        "grouping": [3],
        "currency": ["", f"{NARROW_NO_BREAK_SPACE}€"],
        "percent": f"{NARROW_NO_BREAK_SPACE}%",
        "minus": MINUS_SIGN,
    }
    assert options["timeFormatLocale"]["months"][:2] == ["janvier", "février"]
    assert options["i18n"]["SVG_ACTION"] == "Enregistrer en SVG"
    assert options["i18n"]["EDITOR_ACTION"].startswith("Ouvrir dans l\u2019éditeur")


def test_each_label_of_the_menu_has_a_key_that_vega_embed_reads(chart_site: Path) -> None:
    script = (chart_site / "vendor/vega-embed.min.js").read_text("utf-8")
    labels = data_blocks(read(chart_site, "page.html"))[0]["options"]["i18n"]
    assert [key for key in labels if f"{key}:" not in script] == []


PROJECT_PATHS = ["finances-publiques.html", "securite.html", "election-2027.html"]


@pytest.mark.parametrize("path", ["securite.html", "election-2027.html"])
def test_project_page_shows_its_question_then_its_state_in_one_paragraph(
    site: Path, path: str
) -> None:
    html = (site / path).read_text(encoding="utf-8")
    question = re.search(r'<p class="question">(.*?)</p>\n<p><strong>(.*?)</strong>(.*?)</p>', html)
    assert question
    assert not question[1].startswith("Question")
    assert question[2] == "En construction."
    assert "Cette page n’affiche pas encore de données." in question[3]
    assert "dit d’où viennent les données." in question[3]
    assert '<a href="a-propos-des-donnees.html">À propos des données</a>' in question[3]
    assert 'class="note"' not in html


def test_a_page_of_the_menu_says_that_it_is_in_construction_until_it_reads_a_mart(
    site: Path,
) -> None:
    said = {path for path in EXPECTED_PATHS if "En construction." in read(site, path).text}
    without_mart = {page.path for page in SITE.pages if not page.marts}
    assert said == without_mart - {"index.html", "a-propos-des-donnees.html"}


def test_home_links_each_project_heading_to_its_page_with_its_question(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    sections = re.findall(
        r'<h2><a href="([^"]*)">(.*?)</a></h2>\n<p class="question">(.*?)</p>', html
    )
    assert [(href, heading) for href, heading, _ in sections] == [
        ("finances-publiques.html", "Finances publiques"),
        ("securite.html", "Sécurité"),
        ("election-2027.html", "Élection 2027"),
    ]
    for (_, _, home_question), path in zip(sections, PROJECT_PATHS, strict=True):
        assert f'<p class="question">{home_question}</p>' in (site / path).read_text("utf-8")


def test_each_question_text_is_typed_once_in_the_page_modules() -> None:
    """Counts the string constants equal to each question, so a copy typed as one literal or split
    by implicit concatenation fails. A copy joined with `+` or built with an f-string escapes it.
    """
    texts = [module.QUESTION.text for module in PROJECTS]
    typed = [
        node.value
        for path in PAGE_MODULES_DIR.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert [typed.count(text) for text in texts] == [1, 1, 1]
