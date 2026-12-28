"""A line that opens a text, in a browser: closed on the screen, open on paper."""

from pathlib import Path

from playwright.sync_api import Browser

from tests.browser_support import browsing
from web.model import Content, Fold, Page, Paragraph, Site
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
