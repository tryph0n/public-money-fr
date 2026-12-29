"""The tables of a built page opened in a browser: fit on a phone, rules, axe, and the place."""

from pathlib import Path

import altair as alt
import pytest
from playwright.sync_api import Browser

from tests.browser_support import axe_violations, browsing
from tests.site_support import completed, project_site
from web.charts import NUMBER_LOCALE, chart
from web.model import NOT_COMPUTABLE, Column, Content, Paragraph, Row, Section, Site, Table
from web.model import Page as SitePage
from web.typography import number
from web.writer import LONG_TABLE, write_site

PHONE = {"width": 390, "height": 800}
YEARS = tuple(Column(str(year), 1) for year in range(2021, 2025))


def years_table(caption: str | None, names: tuple[str, ...]) -> Table:
    rows = tuple(Row(name, (1234.5, 987.6, -45.2, 1000.0)) for name in names)
    total = Row("Total", (1234.5, 987.6, -45.2, 1000.0), total=True)
    return Table("Mission", YEARS, (*rows, total), caption)


def bars(table: Table) -> alt.Chart:
    return alt.Chart(alt.Data(values=[{"a": 1}])).mark_bar().encode(x="a:Q")


LONG_NAMES = tuple(f"Remboursements et dégrèvements d’impôts locaux {i}" for i in range(3))
LONG_CAPTION = "Les crédits de paiement de chaque mission du budget général, de 2013 à 2024, en M€"
WIDE = Table(
    "Mission",
    tuple(Column(str(year), 1) for year in range(2013, 2025)),
    (
        Row("Enseignement scolaire", (1234567.8,) * 12),
        Row("Défense", (1.0,) * 10 + (None, NOT_COMPUTABLE)),
        Row("Total", (1234567.8,) * 12, total=True),
    ),
    LONG_CAPTION,
)
# The longest table that is not boxed (`LONG_TABLE`): the page stays tall, the chart above is far.
TALL = Table(
    "Année", (Column("Montant", 1),), tuple(Row(str(i), (float(i),)) for i in range(LONG_TABLE))
)
BOXED = Table(
    "Année",
    (Column("Montant", 1),),
    tuple(Row(str(i), (float(i),)) for i in range(LONG_TABLE + 10)),
    "Un tableau long",
)


@pytest.fixture(scope="module")
def table_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("browser-tables")
    pages = {
        "index.html": Content(
            sections=(
                Section(
                    "Une section",
                    (
                        Paragraph("Un texte."),
                        years_table("Les crédits", ("Enseignement", "Défense", "Culture")),
                        chart(
                            "un", "Le graphique", bars(TALL), table=years_table(None, ("A", "B"))
                        ),
                    ),
                ),
            )
        ),
        "long.html": Content(
            blocks=(
                years_table("Les noms longs", LONG_NAMES),
                Table("A", (Column("B", 0),), (Row(LONG_NAMES[0] * 2, (1.0,)),), "Deux colonnes"),
            )
        ),
        "wide.html": Content(blocks=(WIDE,)),
        "boxed.html": Content(blocks=(BOXED,)),
        "tall.html": Content(
            blocks=(
                chart("haut", "Le graphique du haut", bars(TALL), table=TALL),
                chart("bas", "Le graphique du bas", bars(TALL), table=years_table(None, ("A",))),
            )
        ),
    }
    home, *others = [SitePage(path, title=path, content=lambda _: Content()) for path in pages]
    write_site(Site(home, tuple(others)), {k: completed(v) for k, v in pages.items()}, folder)
    return folder


@pytest.mark.parametrize(
    ("width", "figure"),
    [(390, 9999.9), (479, 1234567.8)],
)
def test_a_table_of_four_years_shows_its_last_column_with_no_scroll_on_a_phone(
    browser: Browser, tmp_path: Path, width: int, figure: float
) -> None:
    """With the words « pas de valeur » and « non calculable » in the last column.

    390 px is a phone, 479 px the widest width of the phone rule (29.99rem): the rule holds from one
    to the other.
    """
    rows = (
        Row("Enseignement scolaire", (figure,) * 4),
        Row("Défense", (figure, figure, None, NOT_COMPUTABLE)),
        Row("Total", (figure,) * 4, total=True),
    )
    page = SitePage("index.html", title="Page", content=lambda _: Content())
    content = Content(blocks=(Table("Mission", YEARS, rows, "Les crédits"),))
    write_site(project_site(page), {"index.html": content}, tmp_path)
    with browsing(browser, tmp_path, viewport={"width": width, "height": 800}) as seen:
        page_ = seen.open("index.html")
        scroll_width, client_width = page_.locator(".table-scroll").evaluate(
            "(box) => [box.scrollWidth, box.clientWidth]"
        )
        assert scroll_width <= client_width
        last = page_.locator("thead th").nth(len(YEARS)).bounding_box()
        assert last is not None
        assert last["x"] + last["width"] <= width


def test_a_wide_table_scrolls_in_its_box_and_not_in_the_page_and_keeps_its_caption_and_names(
    browser: Browser, table_site: Path
) -> None:
    with browsing(browser, table_site, viewport=PHONE) as seen:
        page = seen.open("wide.html")
        box = page.locator(".table-scroll")
        box_width, scroll_width = box.evaluate("(box) => [box.clientWidth, box.scrollWidth]")
        assert page.evaluate("document.documentElement.scrollWidth") == PHONE["width"]
        assert scroll_width > 2 * box_width
        assert axe_violations(page) == []
        box.evaluate("(box) => { box.scrollLeft = box.scrollWidth; }")
        edges = page.evaluate(
            "() => [...document.querySelectorAll('.table-scroll, caption, tbody th')]"
            ".map((e) => e.getBoundingClientRect()).map((r) => [r.left, r.right])"
        )
        (box_left, box_right), (cap_left, cap_right), (name_left, _) = edges[:3]
        assert cap_left >= box_left
        assert cap_right <= box_right
        assert name_left == box_left
        # The edges of a cut figure: without them « 123 457 » cut after its first digit reads « 1 ».
        assert (
            page.locator("tbody th").first.evaluate("(th) => getComputedStyle(th).borderRightWidth")
            != "0px"
        )
        assert box.evaluate("(box) => getComputedStyle(box).borderRightWidth") == "1px"
        assert page.locator("td.missing").all_inner_texts() == ["pas de valeur", "non calculable"]
        last = page.locator("thead th").last.bounding_box()
        assert last is not None
        assert last["x"] + last["width"] <= PHONE["width"]
        # On paper a box scrolled on the screen keeps its offset: the names must not stay sticky.
        page.emulate_media(media="print")
        assert page.locator("tbody th").first.evaluate("(th) => getComputedStyle(th).position") == (
            "static"
        )


def test_under_30rem_the_row_header_is_at_most_about_8rem_so_the_numbers_keep_their_width(
    browser: Browser, table_site: Path
) -> None:
    with browsing(browser, table_site, viewport=PHONE) as seen:
        page = seen.open("long.html")
        widths = (
            page.locator("table")
            .nth(1)
            .locator("tbody th")
            .evaluate("(th) => [th.getBoundingClientRect().width]")
        )
        rem = page.evaluate("parseFloat(getComputedStyle(document.documentElement).fontSize)")
        assert widths[0] <= 8 * rem + 2 * 8
    with browsing(browser, table_site, viewport={"width": 700, "height": 800}) as seen:
        page = seen.open("long.html")
        wide = (
            page.locator("table")
            .nth(1)
            .locator("tbody th")
            .evaluate("(th) => th.getBoundingClientRect().width")
        )
        assert wide > widths[0]


@pytest.mark.parametrize("path", ["index.html", "wide.html"])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_a_page_with_a_chart_and_tables_with_missing_cells_has_no_axe_violation(
    browser: Browser, table_site: Path, path: str, scheme: str, width: int
) -> None:
    viewport = {"width": width, "height": 800}
    with browsing(browser, table_site, color_scheme=scheme, viewport=viewport) as seen:
        page = seen.open(path)
        # Scrolled to its end, so that the cells under the names are checked too.
        page.locator(".table-scroll").evaluate_all(
            "(boxes) => boxes.forEach((box) => { box.scrollLeft = box.scrollWidth; })"
        )
        assert axe_violations(page) == []


@pytest.mark.parametrize("media", [{"forced_colors": "active"}, {"media": "print"}])
def test_the_double_rule_of_the_total_row_survives_forced_colours_and_print(
    browser: Browser, table_site: Path, media: dict[str, str]
) -> None:
    with browsing(browser, table_site) as seen:
        page = seen.open("index.html")
        page.emulate_media(**media)  # type: ignore[arg-type]
        rule = page.locator("tr.total > th").first.evaluate(
            "(th) => { const s = getComputedStyle(th);"
            " return [s.borderTopStyle, parseFloat(s.borderTopWidth), s.borderTopColor,"
            " s.backgroundColor]; }"
        )
        above, collapse = page.locator("tr.total").first.evaluate(
            "(tr) => [parseFloat(getComputedStyle(tr.previousElementSibling.firstElementChild)"
            ".borderBottomWidth), getComputedStyle(tr.closest('table')).borderCollapse]"
        )
    assert rule[0] == "double"
    assert rule[1] >= 3
    assert rule[2] != rule[3]
    assert above == 0
    # Collapsed borders lose rules under the sticky names, on paper on every sheet. The loss comes
    # and goes on screen and shows only in pixels, so the cause is what a test can hold.
    assert collapse == "separate"


def test_a_chart_is_drawn_when_its_drawing_is_near_and_not_when_only_its_table_is(
    browser: Browser, table_site: Path
) -> None:
    """The reader stands at the end of a tall table: the chart above is far."""
    short = {"width": PHONE["width"], "height": 500}
    with browsing(browser, table_site, viewport=short) as seen:
        seen.context.add_init_script(
            "document.addEventListener('DOMContentLoaded', () => scrollTo(0, 1e7));"
        )
        page = seen.open("tall.html")
        page.wait_for_function(
            "[...document.querySelectorAll('.chart-wait')].map((wait) => wait.hidden)"
            ".join() === 'false,true'"
        )
        assert page.evaluate("scrollY") > 3 * short["height"]


def test_the_numbers_of_a_table_are_those_that_the_charts_write_with_their_locale(
    browser: Browser, table_site: Path
) -> None:
    cases = [(1234.5, 1), (-2.5, 0), (0.5, 0), (-0.0004, 0), (0.125, 2), (1234567.891, 2), (0.0, 1)]
    with browsing(browser, table_site) as seen:
        page = seen.open("index.html")
        page.add_script_tag(path=str(table_site / "vendor/vega.min.js"))
        wrote = page.evaluate(
            "([locale, cases]) => { const f = vega.formatLocale(locale);"
            " return cases.map(([v, d]) => f.format(',.' + d + 'f')(v)); }",
            [NUMBER_LOCALE, cases],
        )
    assert wrote == [number(value, decimals) for value, decimals in cases]


@pytest.mark.parametrize("java_script", [True, False], ids=["script-on", "script-off"])
@pytest.mark.parametrize("width", [390, 1280])
def test_a_table_that_scrolls_says_so_above_its_box_and_a_table_that_does_not_says_nothing(
    browser: Browser, table_site: Path, width: int, java_script: bool
) -> None:
    sign = "50 lignes : faites défiler le tableau pour voir la suite."
    with browsing(
        browser,
        table_site,
        viewport={"width": width, "height": 800},
        java_script_enabled=java_script,
    ) as seen:
        page = seen.open("boxed.html")
        box = page.locator(".table-scroll").bounding_box()
        line = page.locator(".table-more")
        line_box = line.bounding_box()
        assert line.inner_text() == sign
        assert box and line_box
        assert line_box["y"] + line_box["height"] <= box["y"]
        assert line_box["y"] + line_box["height"] <= 800
        page.emulate_media(media="print")
        assert line.is_hidden()

        assert seen.open("index.html").locator(".table-more").count() == 0


def test_a_table_over_the_limit_scrolls_in_a_box_on_the_screen_and_prints_in_full(
    browser: Browser, table_site: Path
) -> None:
    with browsing(browser, table_site, viewport=PHONE) as seen:
        page = seen.open("boxed.html")
        box = page.locator(".table-scroll")
        sizes = "(box) => [box.clientHeight, box.scrollHeight]"
        client, scroll = box.evaluate(sizes)
        assert client < scroll
        assert client <= 0.75 * PHONE["height"]
        header = "(th) => getComputedStyle(th).position"
        assert page.locator("thead th").first.evaluate(header) == "sticky"
        page.emulate_media(media="print")
        client, scroll = box.evaluate(sizes)
        assert client == scroll
        assert page.locator("thead th").first.evaluate(header) == "static"
        assert page.locator("tbody tr").last.is_visible()
