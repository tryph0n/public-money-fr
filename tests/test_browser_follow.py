"""A control that follows another, in a browser: the options narrow, and the table, the chart and
the file follow."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from core.publish.reader import MARTS_DIR_ENV
from tests.browser_support import MARKS, browsing, wait_for_charts
from tests.download_support import build
from tests.follow_support import follow_page
from tests.sources_support import AMECO, MART, OPEN, write_mart


@pytest.fixture(scope="module")
def follow_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    folder = tmp_path_factory.mktemp("browser-follow")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder / "marts"))
        write_mart(folder / "marts", MART, [AMECO, OPEN])
        yield build(folder / "site", follow_page())


def programmes(page: Page) -> list[str]:
    """The options of the programme list, as the reader sees them."""
    return page.locator("#filtre-programme option").all_inner_texts()


def drawn(page: Page) -> list[str]:
    return sorted(
        page.evaluate(
            f"() => [...document.querySelectorAll('.chart {MARKS}')].map((m) => m.textContent)"
        )
    )


def test_the_programmes_follow_the_family_and_the_table_and_chart_follow_the_programme(
    browser: Browser, follow_site: Path
) -> None:
    with browsing(browser, follow_site) as seen:
        page = seen.open("depenses.html")
        wait_for_charts(page)
        at_opening = programmes(page)

        page.select_option("#filtre-programme", "Équipement")
        page.select_option("#filtre-famille", "Défense")
        defense = programmes(page)
        kept_choice = page.input_value("#filtre-programme")

        page.select_option("#filtre-famille", "Éducation, culture")
        page.wait_for_function(f"document.querySelectorAll('.chart {MARKS}').length === 1")
        education = programmes(page)
        reset_choice = page.input_value("#filtre-programme")
        table = page.locator("tbody tr:visible th").all_inner_texts()
        marks = drawn(page)

        page.select_option("#filtre-famille", "tous")
        page.wait_for_function(f"document.querySelectorAll('.chart {MARKS}').length === 3")
        undone = programmes(page)

    assert at_opening == ["Tous", "Soutien", "École", "Équipement"]
    assert defense == ["Tous", "Soutien", "Équipement"]
    assert kept_choice == "Équipement"
    assert education == ["Tous", "École"]
    assert reset_choice == "tous"
    assert table == ["École"]
    assert marks == ["École"]
    assert undone == at_opening
