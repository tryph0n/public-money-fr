"""The tables of a built page opened in a browser: fit on a phone, rules, axe, and the place."""

from pathlib import Path

import altair as alt
import pytest
from playwright.sync_api import Browser

from tests.browser_support import axe_violations, browsing
from web.charts import NUMBER_LOCALE, chart
from web.model import Column, Content, Paragraph, Row, Site, Table
from web.model import Page as SitePage
from web.typography import number
from web.writer import write_site

PHONE = {"width": 390, "height": 800}
YEARS = tuple(Column(str(year), 1) for year in range(2021, 2025))


def years_table(caption: str | None, names: tuple[str, ...]) -> Table:
    rows = tuple(Row(name, (1234.5, 987.6, -45.2, 1000.0)) for name in names)
    total = Row("Total", (1234.5, 987.6, -45.2, 1000.0), total=True)
    return Table("Mission", YEARS, (*rows, total), caption)


def bars(table: Table) -> alt.Chart:
    return alt.Chart(alt.Data(values=[{"a": 1}])).mark_bar().encode(x="a:Q")


LONG_NAMES = tuple(f"Remboursements et dégrèvements d’impôts locaux {i}" for i in range(3))
TALL = Table("Année", (Column("Montant", 1),), tuple(Row(str(i), (float(i),)) for i in range(300)))


@pytest.fixture(scope="module")
def table_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("browser-tables")
    pages = {
        "index.html": Content(
            blocks=(
                Paragraph("Un texte."),
                years_table("Les crédits", ("Enseignement", "Défense", "Culture")),
                chart("un", "Le graphique", bars(TALL), table=years_table(None, ("A", "B"))),
            )
        ),
        "long.html": Content(
            blocks=(
                years_table("Les noms longs", LONG_NAMES),
                Table("A", (Column("B", 0),), (Row(LONG_NAMES[0] * 2, (1.0,)),), "Deux colonnes"),
            )
        ),
        "tall.html": Content(
            blocks=(
                chart("haut", "Le graphique du haut", bars(TALL), table=TALL),
                chart("bas", "Le graphique du bas", bars(TALL), table=years_table(None, ("A",))),
            )
        ),
    }
    home, *others = [SitePage(path, title=path, content=lambda _: Content()) for path in pages]
    write_site(Site(home, tuple(others)), pages, folder)
    return folder


def test_the_last_year_of_a_table_is_in_the_page_at_390_px_with_no_scroll_of_the_table(
    browser: Browser, table_site: Path
) -> None:
    with browsing(browser, table_site, viewport=PHONE) as seen:
        page = seen.open("index.html")
        box = page.locator(".table-scroll").first
        measure = "(box) => [box.scrollWidth, box.clientWidth]"
        scroll_width, client_width = box.evaluate(measure)
        assert scroll_width <= client_width
        last = page.locator("thead th").nth(len(YEARS)).bounding_box()
        assert last is not None
        assert last["x"] + last["width"] <= PHONE["width"]
        assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]


def test_under_26rem_the_row_header_is_at_most_about_8rem_so_the_numbers_keep_their_width(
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


def test_a_table_has_no_axe_violation_light_or_dark_at_390_and_1280_px(
    browser: Browser, table_site: Path
) -> None:
    for scheme in ("light", "dark"):
        for width in (390, 1280):
            viewport = {"width": width, "height": 800}
            with browsing(browser, table_site, color_scheme=scheme, viewport=viewport) as seen:
                page = seen.open("long.html")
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
    assert rule[0] == "double"
    assert rule[1] >= 3
    assert rule[2] != rule[3]


def test_a_chart_is_drawn_when_its_drawing_is_near_and_not_when_only_its_table_is(
    browser: Browser, table_site: Path
) -> None:
    """The reader stands at the end of a table of 300 rows: the chart above is far."""
    with browsing(browser, table_site, viewport=PHONE) as seen:
        seen.context.add_init_script(
            "document.addEventListener('DOMContentLoaded', () => scrollTo(0, 1e7));"
        )
        page = seen.open("tall.html")
        page.wait_for_function(
            "[...document.querySelectorAll('.chart-wait')].map((wait) => wait.hidden)"
            ".join() === 'false,true'"
        )
        assert page.evaluate("scrollY") > 3 * PHONE["height"]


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
