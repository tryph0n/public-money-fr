"""A line that opens a text, in a browser: closed on the screen, open on paper and for a link."""

from pathlib import Path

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
