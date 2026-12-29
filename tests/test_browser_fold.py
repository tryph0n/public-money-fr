"""A line that opens a text, in a browser: closed on the screen, open on paper and for a link."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser

from tests.browser_support import browsing
from tests.download_support import bars
from tests.site_support import complete
from web.model import Column, Content, Fold, Page, Paragraph, Row, Site, Table
from web.writer import write_site


def test_a_fold_that_is_closed_on_the_screen_shows_its_text_on_paper(
    browser: Browser, tmp_path: Path
) -> None:
    content = Content(blocks=(Fold("Ligne.", (Paragraph("Texte."),)),))
    home = Page("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, tmp_path)

    with browsing(browser, tmp_path, java_script_enabled=False) as seen:
        page = seen.open("index.html")
        text = page.get_by_text("Texte.")
        assert page.get_by_text("Ligne.").is_visible()
        assert not text.is_visible()

        page.emulate_media(media="print")
        assert text.is_visible()


def test_the_link_of_a_chart_to_its_table_opens_the_fold_that_holds_the_table(
    browser: Browser, tmp_path: Path
) -> None:
    table = Table("Année", (Column("Md€", 1),), (Row("2025", (1.0,)),), caption="Les montants")
    content = Content(blocks=(complete(bars(table)), Fold("Le tableau.", (table,))))
    home = Page("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, tmp_path)

    with browsing(browser, tmp_path) as seen:
        page = seen.open("index.html")
        assert not page.locator("table").is_visible()

        page.get_by_role("link", name="Voir le tableau").click()

        page.locator("table").wait_for(state="visible")


@pytest.mark.parametrize("engine", ["browser", "firefox"])
def test_a_page_opened_at_the_address_of_a_table_in_a_closed_fold_opens_the_fold_and_shows_it(
    request: pytest.FixtureRequest, tmp_path: Path, engine: str
) -> None:
    """Firefox only when it is installed; a click on the link is proved in the test above."""
    browser: Browser = request.getfixturevalue(engine)
    table = Table("Année", (Column("Md€", 1),), (Row("2025", (1.0,)),), caption="Les montants")
    content = Content(blocks=(complete(bars(table)), Fold("Le tableau.", (table,))))
    home = Page("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, tmp_path)

    with browsing(browser, tmp_path) as seen:
        link = seen.open("index.html").get_by_role("link", name="Voir le tableau")
        address = link.get_attribute("href")
        assert address is not None
        page = seen.open(f"index.html{address}")

        page.locator("table").wait_for(state="visible")
        assert page.locator("details.fold").evaluate("(fold) => fold.open")
        box = page.locator(".table-scroll").bounding_box()
        assert box is not None
        assert 0 <= box["y"] < page.viewport_size["height"]  # type: ignore[index]


@pytest.mark.parametrize("engine", ["browser", "firefox"])
def test_a_page_opened_at_the_id_of_a_fold_opens_it_and_shows_its_line(
    request: pytest.FixtureRequest, tmp_path: Path, engine: str
) -> None:
    browser: Browser = request.getfixturevalue(engine)
    filler = tuple(Paragraph(f"Paragraphe {n}.") for n in range(60))
    fold = Fold("Ligne.", (Paragraph("Texte."),), id="ancienne-section")
    content = Content(blocks=(*filler, fold, *filler))
    home = Page("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, tmp_path)

    with browsing(browser, tmp_path) as seen:
        page = seen.open("index.html#ancienne-section")

        page.get_by_text("Texte.").wait_for(state="visible")
        line = page.get_by_text("Ligne.").bounding_box()
        assert line is not None
        assert 0 <= line["y"] < page.viewport_size["height"]  # type: ignore[index]


def test_a_table_in_a_fold_has_the_width_and_the_text_size_that_it_has_outside_one(
    browser: Browser, tmp_path: Path
) -> None:
    table = Table("Année", (Column("Md€", 1),), (Row("2025", (1.0,)),), caption="Les montants")
    inside = Table("Année", (Column("Md€", 1),), (Row("2025", (1.0,)),), caption="Dans la ligne")
    content = Content(blocks=(table, Fold("Ligne.", (inside, Paragraph("Texte.")))))
    home = Page("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, tmp_path)

    with browsing(browser, tmp_path, viewport={"width": 1440, "height": 900}) as seen:
        page = seen.open("index.html")
        page.locator("details.fold summary").click()
        widths = page.locator(".sheet").evaluate_all("(s) => s.map((e) => e.offsetWidth)")
        sizes = page.locator("td").evaluate_all("(c) => c.map((e) => getComputedStyle(e).fontSize)")
        assert widths[0] == widths[1]
        assert sizes[0] == sizes[1]
        assert page.get_by_text("Texte.").evaluate("(p) => p.offsetWidth") < widths[0]
