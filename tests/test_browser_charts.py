"""A built page with charts, opened in a browser: what it draws, asks for and shows on failure."""

import dataclasses
import re
from pathlib import Path
from typing import Any

import altair as alt
import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import (
    browsing,
    drawing,
    open_folds,
    undrawn_charts,
    wait_for_charts,
    wait_for_drawing,
)
from tests.site_support import completed
from web.catalog import SITE
from web.charts import chart, chosen
from web.model import Chart, Content, KeyItem, Option, PageLink, Paragraph, Select, Site
from web.model import Page as SitePage
from web.typography import STRAIGHT_APOSTROPHE
from web.writer import write_site

LONG, SHORT, OTHER = "Dégrèvements d'impôts d'État", "d'impôts", "l'État"
ROWS = [
    {"annee": 2023, "impot": SHORT, "montant": 50_000_000.0},
    {"annee": 2023, "impot": LONG, "montant": 120_000_000.0},
    {"annee": 2023, "impot": OTHER, "montant": 80_000_000.0},
    {"annee": 2024, "impot": LONG, "montant": 200_000_000.0},
    {"annee": 2024, "impot": OTHER, "montant": 30_000_000.0},
]
YEARS = Select("annee", "Année", (Option(2023, "2023"), Option(2024, "2024")), chosen=2024)
FRENCH_LABELS = {"Dégrèvements d’impôts d’État", "l’État"}


def bars(name: str, rows: list[dict[str, Any]], *, x: str = "montant", **kwargs: Any) -> Chart:
    base = alt.Chart(alt.Data(values=rows)).mark_bar().encode(x=f"{x}:Q", y="impot:N", **kwargs)
    return chart(name, f"Le graphique {name}", base)


def read_by_year(name: str, mark: str) -> Chart:
    base = alt.Chart(alt.Data(values=ROWS)).transform_filter(alt.datum.annee == chosen(YEARS))
    if mark == "bar":
        base = base.mark_bar().encode(x="montant:Q", y="impot:N", color="impot:N")
    else:
        base = base.mark_text().encode(y="impot:N", text="impot:N")
    return chart(name, f"Le graphique {name}", base, (YEARS,))


def write(folder: Path, pages: dict[str, Content]) -> None:
    home, *others = [SitePage(path, title=path, content=lambda _: Content()) for path in pages]
    write_site(Site(home, tuple(others)), {k: completed(v) for k, v in pages.items()}, folder)


@pytest.fixture(scope="module")
def chart_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two charts that read one control, a page to leave for and come back from, and failures."""
    folder = tmp_path_factory.mktemp("browser-charts")
    link = Paragraph(PageLink("Autre page", "other.html"))
    noted = dataclasses.replace(
        read_by_year("textes", "text"),
        note="Une remarque sur le dessin.",
        key=(KeyItem("Budget dépensé", "spending", "outturn"),),
    )
    faulty = [
        bars("bon", [ROWS[0]]),
        chart(
            "expression",
            "Le graphique expression",
            alt.Chart(alt.Data(values=[ROWS[0]]))
            .mark_bar()
            .encode(x="montant:Q", y="impot:N")
            .transform_calculate(boom="nosuchfunction(datum.montant)"),
        ),
        bars("sans ligne", []),
        bars("sans champ", [{"montant": 1.0, "impot": "x"}], x="inconnu"),
        chart(
            "carte sans géométrie",
            "Le graphique carte sans géométrie",
            alt.Chart(alt.Data(values=[{"nom": "x"}])).mark_geoshape(),
        ),
    ]
    write(
        folder,
        {
            "chart.html": Content(blocks=(read_by_year("barres", "bar"), noted, link)),
            "other.html": Content(blocks=(Paragraph("Une autre page."),)),
            "faulty.html": Content(blocks=tuple(faulty)),
        },
    )
    return folder


ERROR_SENTENCE = "Ce graphique n’a pas pu s’afficher."
WAITING_SENTENCE = "Ce graphique n’est pas encore affiché."
TEXTS_OF_A_CHART = (
    "figcaption, .chart-filters, svg text, .vega-actions a, .chart-error, .chart-wait"
)


def shown_texts(page: Page) -> list[str]:
    """Return each text that a reader sees or opens on the chart page: caption, filter, drawing."""
    return list(
        page.evaluate(
            "(selector) => [...document.querySelectorAll(selector)].map((e) => e.textContent)",
            TEXTS_OF_A_CHART,
        )
    )


def test_a_chart_page_asks_for_no_other_host_and_draws_its_texts_in_french(
    browser: Browser, chart_site: Path
) -> None:
    with browsing(browser, chart_site) as seen:
        page = seen.open("chart.html")
        wait_for_charts(page)

        assert seen.foreign == []
        assert seen.problems == []
        assert undrawn_charts(page) == []
        texts = shown_texts(page)
    assert FRENCH_LABELS <= set(texts)
    assert [text for text in texts if STRAIGHT_APOSTROPHE.search(text)] == []


def choose(page: Page, year: str, before: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Choose a year and return the drawing that follows it."""
    page.select_option("#filtre-annee", year)
    wait_for_drawing(page, before, same=False)
    return drawing(page)


def test_a_filter_changes_both_charts_and_choosing_the_first_year_again_draws_the_first_drawing(
    browser: Browser, chart_site: Path
) -> None:
    with browsing(browser, chart_site) as seen:
        page = seen.open("chart.html")
        wait_for_charts(page)
        first = drawing(page)
        second = choose(page, "2023", first)
        assert [len(c["marks"]) for c in first] == [2, 2]
        assert [len(c["marks"]) for c in second] == [3, 3]
        assert "d’impôts" in second[0]["texts"]
        assert [t for c in second for t in c["texts"] if STRAIGHT_APOSTROPHE.search(t)] == []

        page.select_option("#filtre-annee", "2024")
        wait_for_drawing(page, first)
        assert drawing(page) == first


def test_the_back_button_leaves_the_list_and_the_charts_on_the_same_year(
    browser: Browser, chart_site: Path
) -> None:
    with browsing(browser, chart_site) as seen:
        page = seen.open("chart.html")
        wait_for_charts(page)
        first = drawing(page)
        second = choose(page, "2023", first)

        page.get_by_role("link", name="Autre page").click()
        page.wait_for_url(re.compile(r"/other\.html$"))
        page.go_back()
        wait_for_charts(page)
        year = page.input_value("#filtre-annee")
        wait_for_drawing(page, {"2024": first, "2023": second}[year])


@pytest.mark.parametrize(
    ("blocked", "sentence", "notes"),
    [
        ("vendor/vega-embed.min.js", ERROR_SENTENCE, 0),
        ("chart-themes.js", ERROR_SENTENCE, 0),
        ("charts.js", WAITING_SENTENCE, 1),
    ],
    ids=[
        "a chart script is blocked",
        "the themes are blocked",
        "the script of the page is blocked",
    ],
)
def test_a_page_whose_script_is_blocked_shows_a_sentence_in_place_of_each_chart(
    browser: Browser,
    chart_site: Path,
    blocked: str,
    sentence: str,
    notes: int,
) -> None:
    """The note of a chart goes with its drawing, unless `charts.js` itself is blocked: no script
    can then change the page, and the note stays with the waiting sentence."""
    with browsing(browser, chart_site) as seen:
        seen.context.route(f"**/{blocked}", lambda route: route.abort())
        page = seen.open("chart.html")
        page.wait_for_function(
            "[...document.querySelectorAll('.chart')].every("
            "(chart) => [...chart.querySelectorAll('p')].some((p) => !p.hidden))"
        )
        visible = page.locator(".chart-place p:visible").all_inner_texts()
        assert page.locator(".chart-view:visible").count() == 0
        assert page.locator(".chart-note:visible").count() == notes
    assert visible == [sentence, sentence]


def test_without_javascript_a_chart_leaves_its_title_its_sentence_and_its_table(
    browser: Browser, chart_site: Path
) -> None:
    with browsing(browser, chart_site, java_script_enabled=False) as seen:
        page = seen.open("chart.html")
        assert page.locator(".chart h3").all_inner_texts() == [
            "Le graphique barres",
            "Le graphique textes",
        ]
        sentence = "De 120,5\u202fM€ en 2023 à 200,0\u202fM€ en 2024."
        assert page.locator(".chart-reading:visible").all_inner_texts() == [sentence] * 2
        of_the_drawing = (
            ".chart-place > :visible, .chart-filters:visible, .chart-note:visible, "
            ".chart-key:visible"
        )
        assert page.locator(of_the_drawing).count() == 0
        assert page.locator(".chart td:visible").all_inner_texts() == ["120,5", "200,0"] * 2


def test_a_chart_that_fails_shows_the_sentence_and_the_others_still_draw(
    browser: Browser, chart_site: Path
) -> None:
    with browsing(browser, chart_site) as seen:
        page = seen.open("faulty.html")
        wait_for_charts(page)
        sentences = page.locator(".chart-error:visible")
        assert sentences.all_inner_texts() == [ERROR_SENTENCE]
        assert sentences.first.get_attribute("role") == "alert"
        assert page.locator(".chart:has(.chart-error:visible) h3").all_inner_texts() == [
            "Le graphique expression"
        ]
        before, problems = drawing(page), list(seen.problems)
        assert len(before[0]["marks"]) == 1

        page.emulate_media(color_scheme="dark")
        wait_for_drawing(page, before, same=False)
        assert sentences.all_inner_texts() == [ERROR_SENTENCE]
        assert seen.problems == problems


def test_a_chart_with_no_row_no_field_or_no_geometry_is_found_undrawn_though_it_shows_no_sentence(
    browser: Browser, chart_site: Path
) -> None:
    with browsing(browser, chart_site) as seen:
        page = seen.open("faulty.html")
        assert undrawn_charts(page) == [
            "Le graphique expression",
            "Le graphique sans ligne",
            "Le graphique sans champ",
            "Le graphique carte sans géométrie",
        ]
        assert page.locator(".chart-error:visible").count() == 1


def test_each_chart_of_a_built_page_draws_a_mark_with_its_first_choices(
    browser: Browser, site: Path
) -> None:
    """Open each built page that has a chart, and its folds: a closed fold draws no chart."""
    pages = [p.path for p in SITE.pages if 'class="chart ' in (site / p.path).read_text("utf-8")]
    assert pages
    undrawn = {}
    with browsing(browser, site) as seen:
        for path in pages:
            page = seen.open(path)
            open_folds(page)
            if charts := undrawn_charts(page):
                undrawn[path] = charts
    assert undrawn == {}
    assert seen.foreign == []
