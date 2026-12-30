import ast
import json
import re
import runpy
from pathlib import Path
from typing import Any

import altair as alt
import pytest

from tests.site_support import (
    EXPECTED_PATHS,
    PageReader,
    completed,
    link_problems,
    read,
)
from tests.test_import_boundaries import ROOT
from web.build import build_site
from web.catalog import SITE
from web.charts import chart, chosen
from web.model import (
    BeforeComparing,
    Caveat,
    Chart,
    Content,
    Option,
    Page,
    Paragraph,
    Project,
    Section,
    Select,
    Site,
)
from web.page_weight import PageFileError, page_files
from web.pages import election_2027, securite
from web.theme import THEME_KEY
from web.typography import (
    MINUS_SIGN,
    NARROW_NO_BREAK_SPACE,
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
def test_page_has_language_viewport_and_title(site: Path, path: str) -> None:
    page = read(site, path)
    assert [attrs.get("lang") for attrs in page.attrs_of("html")] == ["fr"]
    assert {"name": "viewport", "content": "width=device-width, initial-scale=1"} in page.attrs_of(
        "meta"
    )
    assert {"charset": "utf-8"} in page.attrs_of("meta")
    assert page.title.strip()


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
    problems += [
        f"{sheet.name} holds //"
        for sheet in folder.glob("**/*.css")
        if "//" in sheet.read_text(encoding="utf-8")
    ]
    try:
        page_files(folder, path)
    except PageFileError as error:
        problems.append(str(error))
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
        pytest.param("index.html#missing", id="id-not-on-the-other-page"),
    ],
)
def test_link_guard_fails_on_a_link_that_breaks_the_rules(tmp_path: Path, href: str) -> None:
    (tmp_path / "index.html").write_text("")
    body = f'<h1 id="here">t</h1><a href="{href}">x</a>'
    (tmp_path / "p.html").write_text(MINIMAL_PAGE.format(head="", body=body))
    assert link_problems(tmp_path, "p.html")


def test_link_guard_accepts_https_a_built_file_and_an_anchor_of_a_built_page(
    tmp_path: Path,
) -> None:
    other = MINIMAL_PAGE.format(head="", body='<h1 id="there">t</h1>')
    (tmp_path / "index.html").write_text(other)
    body = '<h1 id="here">t</h1><a href="https://x.org/">a</a><a href="#here">b</a>'
    body += '<a href="index.html">c</a><a href="index.html#there">d</a>'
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
        pytest.param(SHEET, '<img src="missing.svg">', "", id="file-not-built"),
        pytest.param("<script>a()</script><script>b()</script>" + SHEET, "", "", id="two-scripts"),
        pytest.param(SHEET + "<script>a()</script>", "", "", id="script-after-style-sheet"),
        pytest.param(SHEET, "<script>a()</script>", "", id="script-in-body"),
        pytest.param(SHEET, "", "/* https://x.org */", id="css-double-slash"),
    ],
)
def test_load_guard_fails_on_a_page_that_breaks_the_rules(
    tmp_path: Path, head: str, body: str, css: str
) -> None:
    (tmp_path / "style.css").write_text(css)
    (tmp_path / "p.html").write_text(MINIMAL_PAGE.format(head=head, body=body))
    assert load_problems(tmp_path, "p.html")


def test_load_guard_accepts_one_early_inline_script_and_a_json_data_block(tmp_path: Path) -> None:
    (tmp_path / "style.css").write_text("")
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


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_the_line_of_a_fold_has_no_final_period(site: Path, path: str) -> None:
    lines = re.findall(r"<summary>(.*?)</summary>", (site / path).read_text(encoding="utf-8"))

    assert [line for line in lines if line.endswith(".")] == []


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


def test_home_shows_each_page_of_the_project_then_the_rest_and_loads_no_chart_library(
    site: Path,
) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")

    folders = re.findall(
        r'<p class="folder-tab [^"]*">(.*?)</p>.*?<h3><a href="([^"]*)">', html, re.DOTALL
    )
    assert [(href, name) for name, href in folders] == TABS
    assert '<div class="project-name" id="finances-publiques">' in html
    rest = html.split("<h2>Le reste du site</h2>")[1].split("</section>")[0]
    assert re.findall(r'<p(?: id="([^"]*)")?><a href="([^"]*)">', rest) == [
        ("securite", "securite.html"),
        ("election-2027", "election-2027.html"),
        ("", "a-propos-des-donnees.html"),
    ]
    assert '<a href="a-propos-des-donnees.html#les-donnees-brutes">' in rest
    scripts = [attrs.get("src") for attrs in read(site, "index.html").attrs_of("script")]
    assert scripts == [None, "theme.js", "page.js"]


@pytest.mark.parametrize("page", [securite.PAGE, election_2027.PAGE], ids=lambda page: page.path)
def test_home_says_that_a_page_is_in_construction_until_it_reads_a_mart(
    site: Path, page: Page
) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    (said,) = re.findall(rf'<p id="[^"]*"><a href="{page.path}">[^<]*</a>(.*?)</p>', html)
    assert ("En construction" in said) == (not page.marts)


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
    page = Page(
        path="x.html",
        title="<script>title</script>",
        content=lambda _: content,
        heading="<script>question</script>",
        folder="overview",
    )
    group = Project(name="<script>group</script>", pages=(page,))
    html = render_page(Site(home=SITE.home, menu=(group,)), page, content)
    reader = PageReader()
    reader.feed(html)
    assert [attrs.get("src") for attrs in reader.attrs_of("script")] == [
        None,
        "theme.js",
        "page.js",
    ]
    for label in ["group", "title", "question", "intro", "h", "alert(1)", "end"]:
        assert f"&lt;script&gt;{label}&lt;/script&gt;" in html
        assert f"<script>{label}</script>" not in html


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_page_shell_has_skip_link_wordmark_theme_switch_and_footer(site: Path, path: str) -> None:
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
    radios = {
        a["value"]: "checked" in a for a in page.attrs_of("input") if a.get("name") == "theme"
    }
    assert radios == {"system": True, "light": False, "dark": False}
    assert any("hidden" in attrs for attrs in page.attrs_of("fieldset"))
    assert "Code source sur GitHub" in " ".join(page.text)
    assert "Site indépendant et non officiel" in " ".join(page.text)


@pytest.mark.parametrize(
    ("path", "title"),
    [
        ("index.html", "Argent public"),
        ("finances-publiques.html", "Vue d’ensemble – Finances publiques – Argent public"),
        ("ecarts-marquants.html", "Écarts marquants – Finances publiques – Argent public"),
        ("securite.html", "Sécurité – Argent public"),
        ("a-propos-des-donnees.html", "À propos des données – Argent public"),
    ],
)
def test_page_title_is_the_name_of_the_page_then_its_project_then_the_site(
    site: Path, path: str, title: str
) -> None:
    assert read(site, path).title == title


def test_a_new_site_name_reaches_the_home_page_and_the_title_wordmark_and_footer_of_each_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("web.model.SITE_NAME", "Nouveau nom")
    renamed_home = runpy.run_path(str(PAGE_MODULES_DIR / "home.py"))["PAGE"]

    build_site(Site(home=renamed_home, menu=SITE.menu), tmp_path)

    assert read(tmp_path, "index.html").title == "Nouveau nom"
    page = read(tmp_path, "securite.html")
    assert page.title == "Sécurité – Nouveau nom"
    assert page.text.count("Nouveau nom") == 2, "the wordmark and the footer"
    shown = [path for path in EXPECTED_PATHS if "Argent public" in (tmp_path / path).read_text()]
    assert shown == []


def links_of(html: str, nav_class: str) -> list[tuple[str, str | None, str]]:
    """Return the link, the `aria-current` and the text of each link of a `nav`, or `[]` if none."""
    nav = re.search(rf'<nav class="{nav_class}".*?</nav>', html, re.DOTALL)
    found = (
        re.findall(r'<a href="([^"]*)"(?: aria-current="(\w+)")?>(.*?)</a>', nav[0]) if nav else []
    )
    return [
        (href, current or None, " ".join(re.sub(r"<[^>]+>", " ", text).split()))
        for href, current, text in found
    ]


HEADER_LINKS = [
    ("finances-publiques.html", "Finances publiques"),
    ("securite.html", "Sécurité"),
    ("election-2027.html", "Élection 2027"),
    ("a-propos-des-donnees.html", "À propos des données"),
]


@pytest.mark.parametrize(
    ("path", "current"),
    [
        pytest.param("index.html", None, id="home"),
        pytest.param("budget-vote.html", ("finances-publiques.html", "true"), id="project-page"),
        pytest.param("election-2027.html", ("election-2027.html", "page"), id="plain-page"),
    ],
)
def test_the_header_links_the_project_and_the_pages_and_marks_the_one_that_holds_the_page(
    site: Path, path: str, current: tuple[str, str] | None
) -> None:
    links = links_of((site / path).read_text(encoding="utf-8"), "projects")
    assert [(href, text) for href, _, text in links] == HEADER_LINKS
    assert [(href, mark) for href, mark, _ in links if mark] == ([current] if current else [])


TABS = [
    ("finances-publiques.html", "1 Vue d’ensemble"),
    ("recettes-et-solde.html", "2 Recettes et solde budgétaire"),
    ("depenses.html", "3 Dépenses"),
    ("ce-que-l-etat-possede-et-doit.html", "4 Patrimoine et dettes de l’État"),
    ("administrations-publiques.html", "5 Toutes les administrations publiques"),
    ("budget-vote.html", "6 Cohérence du budget voté"),
    ("budget-execute.html", "7 Cohérence de l’exécution"),
    ("ecarts-marquants.html", "8 Écarts marquants"),
]


@pytest.mark.parametrize("path", [href for href, _ in TABS])
def test_each_page_of_the_project_shows_the_eight_tabs_in_order_with_its_own_tab_current(
    site: Path, path: str
) -> None:
    html = (site / path).read_text(encoding="utf-8")
    links = links_of(html, "tabs")
    assert [(href, text) for href, _, text in links] == TABS
    assert [(href, mark) for href, mark, _ in links if mark] == [(path, "page")]
    assert 'role="tablist"' not in html


@pytest.mark.parametrize("path", ["index.html", "securite.html"])
def test_a_page_outside_the_project_shows_no_tabs(site: Path, path: str) -> None:
    assert links_of((site / path).read_text(encoding="utf-8"), "tabs") == []


@pytest.mark.parametrize("path", EXPECTED_PATHS)
def test_each_page_has_one_h1_which_is_the_question_of_a_page_of_a_project(
    site: Path, path: str
) -> None:
    page = next(page for page in SITE.pages if page.path == path)
    shown = re.findall(r"<h1>(.*?)</h1>", (site / path).read_text(encoding="utf-8"))
    plain = [re.sub(r"<[^>]+>", "", text).replace("\u202f", " ") for text in shown]
    assert plain == [page.heading or page.title]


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
    write_site(Site(home=page, menu=()), {page.path: completed(content)}, folder)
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
        "page.js",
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
    assert [block["spec"]["params"][0] for block in data_blocks(page)] == [parameter] * 2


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


def test_each_question_text_is_typed_once_in_the_page_modules() -> None:
    """Counts the string constants equal to each question, so a copy typed as one literal or split
    by implicit concatenation fails. A copy joined with `+` or built with an f-string escapes it.
    """
    texts = [
        *(page.heading or "" for project in SITE.projects for page in project.pages),
        securite.QUESTION.text,
        election_2027.QUESTION.text,
    ]
    typed = [
        node.value
        for path in PAGE_MODULES_DIR.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert [text for text in texts if typed.count(text) != 1] == []


def caveats(count: int) -> tuple[Caveat, ...]:
    return tuple(Caveat(f"Question {i} ?", (Paragraph(f"Réponse {i}."),)) for i in range(count))


@pytest.mark.parametrize("count", [0, 4])
def test_the_block_before_comparing_refuses_no_question_and_more_than_three(count: int) -> None:
    with pytest.raises(ValueError, match="holds 1 to 3 questions"):
        BeforeComparing(caveats(count))


def test_the_block_before_comparing_gives_each_question_a_heading_over_its_answer(
    tmp_path: Path,
) -> None:
    page = write_page(tmp_path, Content(blocks=(BeforeComparing(caveats(3)),)))
    assert [attrs["id"] for attrs in page.attrs_of("h2")] == ["avant-de-comparer"]
    assert len(page.attrs_of("h3")) == 3
    text = " ".join(page.text)
    assert "Avant de comparer" in text
    assert "Question 2" in text
    assert "Réponse 2." in text
