"""A page on paper and under the colours of the system, in a browser."""

from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import pytest
from playwright.sync_api import Browser

from tests.browser_support import browsing
from tests.site_support import DRAWING, page_of, project_site, site_of
from web.model import (
    Column,
    Content,
    Entries,
    Entry,
    Fact,
    Fold,
    Page,
    Paragraph,
    Row,
    Section,
    Summary,
    Table,
)
from web.writer import write_site

TABLE = Table("Année", (Column("Md€", 1),), (Row("2025", (1.0,)),), caption="Les montants")
ENTRIES = tuple(
    Entry("2020", f"Essai {n}", (Fact("Écart", "1 €"),), Paragraph("Voir le fichier."))
    for n in range(1, 4)
)


@pytest.fixture(scope="module")
def folded_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("print-colours")
    content = Content(
        blocks=(
            Fold("Ligne ouverte.", (Paragraph("Texte ouvert."),)),
            Fold("Ligne fermée.", (Paragraph("Texte fermé."),), open_on_paper=False),
            TABLE,
        ),
        sections=(Section("Liste", (Entries(ENTRIES, first=1),)),),
    )
    page = Page("index.html", "Page", lambda _: content)
    write_site(project_site(page), {page.path: content}, folder)
    return folder


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_on_paper_the_folds_and_the_entries_behind_a_line_show_but_a_fold_kept_shut_does_not(
    browser: Browser, folded_site: Path, scheme: str
) -> None:
    options: dict[str, Any] = {"color_scheme": scheme}
    with browsing(browser, folded_site, **options) as seen:
        page = seen.open("index.html")
        assert page.get_by_text("Ligne ouverte.").is_visible()
        assert not page.get_by_text("Texte ouvert.").is_visible()
        assert not page.get_by_text("Essai 3").is_visible()

        page.emulate_media(media="print")

        assert page.get_by_text("Texte ouvert.").is_visible()
        assert page.get_by_text("Essai 3").is_visible()
        assert not page.get_by_text("Texte fermé.").is_visible()
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") == (
            "rgb(255, 255, 255)"
        )


@pytest.mark.parametrize("engine", ["browser", "firefox"])
def test_under_forced_colours_a_tab_a_folder_and_a_sheet_have_an_edge_and_the_current_one_differs(
    request: pytest.FixtureRequest, folded_site: Path, engine: str
) -> None:
    """Chromium, and Firefox when it is installed."""
    browser: Browser = request.getfixturevalue(engine)
    edges = """(selector) => {
        const style = getComputedStyle(document.querySelector(selector));
        return [style.borderTopWidth, style.borderBottomWidth, style.borderTopStyle];
    }"""
    with browsing(browser, folded_site, forced_colors="active") as seen:
        page = seen.open("index.html")
        for selector in (".tabs a[aria-current]", ".folder", ".sheet"):
            assert page.evaluate(edges, selector)[2] == "solid"
        current = page.evaluate(edges, ".tabs a[aria-current]")
        assert float(current[0][:-2]) > float(page.evaluate(edges, ".folder")[0][:-2])
        page.locator(".theme-switch").evaluate("(el) => { el.hidden = false; }")
        checked = page.evaluate(edges, ".theme-switch input:checked + span")
        other = page.evaluate(edges, ".theme-switch input:not(:checked) + span")
        assert checked[1] != other[1]


@pytest.fixture(scope="module")
def stacked_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a home page with the folders of two pages, the first with its drawing."""
    folder = tmp_path_factory.mktemp("stacked")
    pages = (page_of("overview"), page_of("revenue"))
    first = Content(blocks=(TABLE,), summary=Summary("La réponse.", (DRAWING,), exhibits=(TABLE,)))
    contents = {"index.html": Content(), "overview.html": first, "revenue.html": Content()}
    write_site(site_of(*pages), contents, folder)
    return folder


@pytest.mark.parametrize("media", ["screen", "print"])
def test_the_base_lines_of_the_drawings_are_level_when_one_name_takes_more_lines(
    browser: Browser, tmp_path: Path, media: Literal["screen", "print"]
) -> None:
    long = replace(DRAWING, name="Ce que l’État avait, sans compter l’argent emprunté")
    noted = replace(DRAWING, name="Budget voté", notes=(*DRAWING.notes, "Une note à lui seul."))
    summary = Summary("La réponse.", (long, noted, DRAWING), exhibits=(TABLE,))
    first = Content(blocks=(TABLE,), summary=summary)
    contents = {"index.html": Content(), "overview.html": first}
    write_site(site_of(page_of("overview")), contents, tmp_path)

    with browsing(browser, tmp_path, viewport={"width": 860, "height": 900}) as seen:
        page = seen.open("index.html")
        page.emulate_media(media=media)
        boxes = "(all) => all.map((e) => e.getBoundingClientRect())"
        names = page.locator(".small-chart-name").evaluate_all(boxes)
        drawings = page.locator(".small-chart svg").evaluate_all(boxes)

    assert names[0]["height"] > 1.5 * names[2]["height"]
    assert len({drawing["left"] for drawing in drawings}) == 3
    assert max(d["bottom"] for d in drawings) - min(d["bottom"] for d in drawings) < 0.5


def test_on_paper_the_folders_and_the_tabs_are_at_the_side_of_the_text_and_the_next_one_is_left_out(
    browser: Browser, stacked_site: Path
) -> None:
    with browsing(browser, stacked_site) as seen:
        page = seen.open("index.html")
        page.emulate_media(media="print")
        looks = page.evaluate(
            """() => [...document.querySelectorAll(".folder-top, .folder-tab, .folder-body")]
                .map((e) => getComputedStyle(e).backgroundColor)"""
        )
        assert set(looks) == {"rgb(255, 255, 255)"}
        lefts = page.evaluate(
            """() => [...document.querySelectorAll("h1, .folder-tab, .folder-words")]
                .map((e) => e.getBoundingClientRect().left)"""
        )
        assert set(lefts) == {0}

        page = seen.open("overview.html")
        assert page.locator(".next-folder").is_visible()
        page.emulate_media(media="print")
        assert not page.locator(".next-folder").is_visible()
        first_tab = page.locator(".tabs a > span").first.bounding_box()
        assert first_tab is not None
        assert first_tab["x"] == 0


def test_under_forced_colours_the_folders_of_the_home_page_have_an_edge(
    browser: Browser, stacked_site: Path
) -> None:
    with browsing(browser, stacked_site, forced_colors="active") as seen:
        page = seen.open("index.html")
        for selector in (".folder-tab", ".folder-body"):
            style = "(e) => getComputedStyle(e).borderTopStyle"
            assert page.locator(selector).first.evaluate(style) == "solid"
