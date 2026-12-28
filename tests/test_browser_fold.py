"""A line that opens a text, in a browser: closed on the screen, open on a click and on paper."""

from pathlib import Path

from playwright.sync_api import Browser

from tests.browser_support import browsing
from web.model import Content, Fold, Page, Paragraph, Site
from web.writer import write_site


def test_a_fold_shows_its_line_alone_then_its_text_on_a_click_or_on_paper(
    browser: Browser, tmp_path: Path
) -> None:
    folds = tuple(Fold(f"Ligne {n}.", (Paragraph(f"Texte {n}."),)) for n in (1, 2))
    content = Content(blocks=folds)
    home = Page("index.html", "Accueil", lambda _: content)
    write_site(Site(home=home, menu=()), {home.path: content}, tmp_path)

    with browsing(browser, tmp_path, java_script_enabled=False) as seen:
        page = seen.open("index.html")
        first, second = page.get_by_text("Texte 1."), page.get_by_text("Texte 2.")
        assert page.get_by_text("Ligne 1.").is_visible()
        assert not first.is_visible()

        page.get_by_text("Ligne 1.").click()
        assert first.is_visible()
        assert not second.is_visible()

        page.emulate_media(media="print")
        assert second.is_visible()
