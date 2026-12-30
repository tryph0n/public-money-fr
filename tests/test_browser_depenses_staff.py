"""The staff section of the page « Dépenses » in a browser: the year of the missions drives their
table and the mark on the chart, and the section reads well without JavaScript."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect

from tests.browser_support import (
    browsing,
    open_folds,
    said,
    wait_for_charts,
)
from tests.test_browser_download import rows_of, taken
from tests.voted_executed_support import depenses_site

LONG_NAME = "Contrôle et exploitation aériens"
STAFF_BUTTON = "Télécharger : Emplois votés et ETPT exécutés, par programme (CSV)"
MISSIONS_TABLE = "table:has(thead th:text-is('Mission'))"


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    yield from depenses_site(tmp_path_factory.mktemp("browser-effectifs"))


def seen_missions(page: Page) -> list[str]:
    """The rows of the table of the missions that the reader sees, with their year-free names."""
    return page.locator(f"{MISSIONS_TABLE} tbody tr:visible th").all_inner_texts()


def test_the_year_drives_the_table_of_the_missions_and_the_mark_on_the_chart_and_undoes(
    browser: Browser, built: Path
) -> None:
    with browsing(browser, built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        # The one symbol of the chart: the triangle under the chosen year.
        mark = page.locator("svg g.mark-symbol path").last
        in_place = mark.get_attribute("transform") or ""
        at_opening = (seen_missions(page), said(page))
        page.select_option("#filtre-annee_effectifs", "2022")
        expect(mark).not_to_have_attribute("transform", in_place)
        in_2022 = (seen_missions(page), said(page))
        page.select_option("#filtre-annee_effectifs", "2023")
        expect(mark).to_have_attribute("transform", in_place)
        undone = (seen_missions(page), said(page))

    assert at_opening[0] == [LONG_NAME, "Défense", "Enseignement scolaire"]
    assert in_2022[0] == ["Enseignement scolaire"]
    assert "en 2023" in at_opening[1][-2] and "en 2022" in in_2022[1][-2]
    assert undone == at_opening


def test_the_file_of_the_staff_holds_the_year_of_the_missions_that_the_table_shows_and_undoes(
    browser: Browser, built: Path
) -> None:
    def file_of(page: Page) -> tuple[str, list[str], set[str], set[str]]:
        name, text = taken(page, STAFF_BUTTON)
        header, *rows = rows_of(text)
        years = {row[header.index("annee")] for row in rows}
        return name, header, years, {row[header.index("mission")] for row in rows}

    with browsing(browser, built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        at_opening = (file_of(page), seen_missions(page))
        page.select_option("#filtre-annee_effectifs", "2022")
        in_2022 = (file_of(page), seen_missions(page))
        page.select_option("#filtre-annee_effectifs", "2023")
        undone = (file_of(page), seen_missions(page))

    assert at_opening[0][1][:3] == ["annee", "partie", "mission"]
    assert at_opening[0][2:] == ({"2023"}, set(at_opening[1]))
    assert in_2022[0][2:] == ({"2022"}, set(in_2022[1]))
    assert in_2022 != at_opening
    assert undone == at_opening


def test_without_javascript_the_section_shows_its_tables_and_the_file_is_linked(
    browser: Browser, built: Path
) -> None:
    with browsing(browser, built, java_script_enabled=False) as seen:
        page = seen.open("depenses.html")
        assert page.get_by_text("Un ETPT n’est pas une personne").is_visible()
        assert seen_missions(page) == [LONG_NAME, "Défense", "Enseignement scolaire"]
        links = page.get_by_role("link", name="Emplois votés et ETPT exécutés, par programme")
        assert links.first.get_attribute("href") == "depenses.effectifs.data.json"
