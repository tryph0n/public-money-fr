"""The staff section of the page « Dépenses » in a browser: the year of the
missions drives its table and its chart, and the section reads well without JavaScript."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import browsing, drawing, open_folds, said, wait_for_charts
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


def bars(page: Page) -> list[list[str]]:
    """Return the bars of the chart of the missions: its marks, but the line of zero."""
    return sorted(mark for mark in drawing(page)[4]["marks"] if mark[0] != "line")


def test_the_year_of_the_missions_drives_their_table_and_chart_and_undoes(
    browser: Browser, built: Path
) -> None:
    with browsing(browser, built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        at_opening = (seen_missions(page), bars(page), said(page)[-2:])
        drawn_names = drawing(page)[4]["texts"]
        page.select_option("#filtre-annee_effectifs", "2022")
        in_2022 = (seen_missions(page), bars(page), said(page)[-2:])
        page.select_option("#filtre-annee_effectifs", "2023")
        undone = (seen_missions(page), bars(page), said(page)[-2:])

    assert at_opening[0] == [LONG_NAME, "Défense", "Enseignement scolaire"]
    assert in_2022[0] == ["Enseignement scolaire"]
    assert len(at_opening[1]) == 3 and len(in_2022[1]) == 1
    assert "en 2023" in at_opening[2][0] and "En 2023" in at_opening[2][1]
    assert "en 2022" in in_2022[2][0] and "En 2022" in in_2022[2][1]
    assert undone == at_opening
    # The two lines of one name: the text of the drawing joins them with no space.
    assert "Contrôle et exploitationaériens" in drawn_names
    assert not [text for text in drawn_names if text.endswith("…")]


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


GAP_LABELS = """() => {
  const axis = [...document.querySelectorAll('.chart')[4].querySelectorAll('g.role-axis')]
    .find((a) => a.querySelector('g.role-axis-title text')?.textContent === 'Écart, en ETPT');
  return [...axis.querySelectorAll('g.role-axis-label text')]
    .filter((t) => getComputedStyle(t).opacity !== '0' && t.getBoundingClientRect().width > 0)
    .map((t) => [t.textContent, t.getBoundingClientRect().left, t.getBoundingClientRect().right])
    .sort((a, b) => a[1] - b[1]);
}"""


@pytest.mark.parametrize(("width", "at_least"), [(320, 2), (390, 2), (1280, 3)])
def test_the_axis_of_the_gap_shows_zero_and_does_not_overlap_its_labels_at_each_width_and_year(
    browser: Browser, built: Path, width: int, at_least: int
) -> None:
    with browsing(browser, built, viewport={"width": width, "height": 900}) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        years = page.eval_on_selector_all(
            "#filtre-annee_effectifs option", "o => o.map(x => x.value)"
        )
        shown = {}
        for year in years:
            page.select_option("#filtre-annee_effectifs", year)
            page.wait_for_function(f"({GAP_LABELS})().length >= {at_least}")
            shown[year] = page.evaluate(GAP_LABELS)

    for labels in shown.values():
        assert "0" in [text for text, _, _ in labels]
        assert len(labels) >= at_least
        assert all(a[2] <= b[1] for a, b in zip(labels, labels[1:], strict=False))


def test_without_javascript_the_section_shows_its_tables_and_the_file_is_linked(
    browser: Browser, built: Path
) -> None:
    with browsing(browser, built, java_script_enabled=False) as seen:
        page = seen.open("depenses.html")
        assert page.get_by_text("Un ETPT n’est pas une personne").is_visible()
        assert seen_missions(page) == [LONG_NAME, "Défense", "Enseignement scolaire"]
        link = page.get_by_role("link", name="Emplois votés et ETPT exécutés, par programme")
        assert link.get_attribute("href") == "depenses.effectifs.data.json"
