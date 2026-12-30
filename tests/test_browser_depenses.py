"""The page « Dépenses » in a browser: its three choices drive the table, the
chart and the file, and the page reads well without JavaScript and for a screen reader."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import (
    axe_violations,
    browsing,
    drawing,
    open_folds,
    said,
    wait_for_charts,
)
from tests.test_browser_chart_text import DRAWN_TEXTS
from tests.test_browser_download import rows_of, taken
from tests.voted_executed_support import depenses_site

BUTTON = "Télécharger : Budget voté et budget dépensé, par programme (CSV)"

OPENING_SAID = [
    "168,0\u202fM€ en 2025, budget général, budget dépensé",
    "Budget général, budget dépensé\u00a0: de 110,0\u202fM€ en 2010 à 168,0\u202fM€ en 2025. "
    "Valeur la plus haute\u00a0: 240,0\u202fM€ en 2023. "
    "Pas de valeur (n. c.)\u00a0: 2011 à 2022.",
]


@pytest.fixture(scope="module")
def depenses_built(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    yield from depenses_site(tmp_path_factory.mktemp("browser-depenses"))


def table_names(page: Page) -> list[str]:
    """The names of the rows that the reader sees in the table of the chart."""
    table = page.locator("table", has_text="Budget voté, budget dépensé et écart, par mission")
    return table.locator("tbody tr:visible th").all_inner_texts()


def state(page: Page) -> tuple[list[str], list[list[str]], list[str], list[list[str]], list[str]]:
    """What the outputs show now: the rows of the table, the bars and texts of the chart, the file,
    then the figures and the sentences of the chart and of the chart of the gaps. Vega redraws
    marks in another order after a change, so they are sorted."""
    chart = drawing(page)[1]
    _, text = taken(page, BUTTON)
    return (
        table_names(page),
        sorted(mark for mark in chart["marks"] if mark[0] == "path"),
        sorted(chart["texts"]),
        rows_of(text),
        said(page)[1:5],
    )


def test_the_table_the_chart_and_the_file_follow_year_mission_and_programme_and_undo(
    browser: Browser, depenses_built: Path
) -> None:
    with browsing(browser, depenses_built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        at_opening = state(page)
        gap_chart = drawing(page)[0]

        page.select_option("#filtre-annee", "0")
        every_year = state(page)
        page.select_option("#filtre-annee", "2024")
        page.select_option("#filtre-mission", "Défense")
        programmes = page.locator("#filtre-programme option").all_inner_texts()
        _, family_bars, _, _, family_said = state(page)
        page.select_option("#filtre-programme", "154")
        names, programme_bars, programme_texts, file_rows, programme_said = state(page)
        file_name, _ = taken(page, BUTTON)
        page.select_option("#filtre-programme", "tous")
        page.select_option("#filtre-mission", "tous")
        page.select_option("#filtre-annee", "2025")
        undone = state(page)

    assert at_opening[0] == [
        "Total du budget général (2025)",
        "Total Enseignement scolaire (2025)",
        "Soutien de l’enseignement (150, 2025)",
        "Vie de l’élève (151, 2025)",
    ]
    assert programmes == [
        "Tous les programmes",
        "152 Réserve",
        "153 Nouvelle action",
        "154 Crédit sans vote",
        "155 Étude extraite",
        "160 Chemin cassé",
        "161 Ouverture sans vote",
        "162 Étapes en trop",
    ]
    assert names == ["Crédit sans vote (154, 2024)"]
    assert file_rows[0][:4] == ["annee", "partie", "mission", "programme"]
    assert [(row[0], row[2], row[3]) for row in file_rows[1:]] == [("2024", "Défense", "154")]
    assert [(row[5], row[6]) for row in file_rows[1:]] == [("0", "7000000")]
    assert file_name == "programmes-2024-defense-154.csv"
    # Two bars for the year of the programme and the triangle of the chosen year; the mission
    # draws other amounts; with « toutes les années » four years of two bars and no triangle.
    assert len(programme_bars) == 3
    assert programme_bars != family_bars
    assert len(every_year[1]) == 8
    assert len(at_opening[1]) == 9
    assert undone == at_opening
    # The year only marks its place, so the figure and the sentence are those of the other choices.
    assert every_year[4] == at_opening[4]
    assert at_opening[4][:2] == OPENING_SAID
    assert family_said[0] == "21,0\u202fM€ en 2024, mission «\u00a0Défense\u00a0», budget dépensé"
    assert programme_said[:2] == [
        "7,0\u202fM€ en 2024, programme 154 «\u00a0Crédit sans vote\u00a0», budget dépensé",
        "Programme 154 «\u00a0Crédit sans vote\u00a0», budget dépensé\u00a0: une seule valeur, "
        "7,0\u202fM€ en 2024. Pas de valeur (n. c.)\u00a0: 2010 à 2023 et 2025.",
    ]
    assert (family_said[2], programme_said[2]) == (
        "3,0\u202fM€ en 2024, mission «\u00a0Défense\u00a0», écart, "
        "un budget dépensé plus grand que le budget voté",
        "7,0\u202fM€ en 2024, programme 154 «\u00a0Crédit sans vote\u00a0», écart, "
        "un budget dépensé plus grand que le budget voté",
    )
    # A year with no row of the choice keeps its place on the axis, and a year with no gap keeps
    # its place in the gap chart: a bar is never drawn under another year.
    assert {"2010", "2025"} <= set(programme_texts)
    assert "2010" in gap_chart["texts"]
    assert any(mark[0] == "line" for mark in gap_chart["marks"])


def test_the_chart_makes_room_for_the_wider_numbers_of_a_small_programme(
    browser: Browser, depenses_built: Path
) -> None:
    with browsing(browser, depenses_built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        page.select_option("#filtre-mission", "Défense")
        page.select_option("#filtre-programme", "154")
        wait_for_charts(page)
        drawn = page.evaluate(DRAWN_TEXTS)

    assert {chart["title"]: chart["faults"] for chart in drawn if chart["faults"]} == {}


def test_the_axis_of_a_choice_with_no_amount_other_than_zero_says_0(
    browser: Browser, depenses_built: Path
) -> None:
    with browsing(browser, depenses_built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        page.select_option("#filtre-mission", "Défense")
        page.select_option("#filtre-programme", "161")
        axes = [
            chart.locator(".role-axis-label").nth(1).locator("text").all_text_contents()
            for chart in page.locator(".chart").all()[1:3]
        ]

    assert axes == [["0"], ["0"]]


@pytest.mark.parametrize("key", ["click", "Enter", "Space"])
def test_the_name_of_a_mission_shows_its_programmes_and_tout_effacer_brings_all_back(
    browser: Browser, depenses_built: Path, key: str
) -> None:
    with browsing(browser, depenses_built) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)
        at_opening = state(page)
        mission = page.get_by_role("button", name="Total Enseignement scolaire (2025)")

        mission.focus()
        if key == "click":
            mission.click()
        else:
            page.keyboard.press(key)
        focused = page.evaluate("document.activeElement.textContent.trim()")
        of_mission = state(page)
        buttons = mission.count()
        page.get_by_role("button", name="Tout effacer").click()
        undone = state(page)

        assert seen.problems == []

    assert of_mission[0] == [
        "Total Enseignement scolaire (2025)",
        "Soutien de l’enseignement (150, 2025)",
        "Vie de l’élève (151, 2025)",
    ]
    assert "Budget voté, budget dépensé et écart, par mission et par programme" in focused
    assert buttons == 0
    assert undone == at_opening


def test_without_javascript_the_page_shows_the_default_choices_and_the_data_file_is_linked(
    browser: Browser, depenses_built: Path
) -> None:
    with browsing(browser, depenses_built, java_script_enabled=False) as seen:
        page = seen.open("depenses.html")
        links = page.get_by_role("link", name="Budget voté et budget dépensé, par programme")

        assert table_names(page) == [
            "Total du budget général (2025)",
            "Total Enseignement scolaire (2025)",
            "Soutien de l’enseignement (150, 2025)",
            "Vie de l’élève (151, 2025)",
        ]
        assert links.first.get_attribute("href") == "depenses.programmes.data.json"
        assert said(page)[1:3] == OPENING_SAID


@pytest.mark.parametrize(
    ("width", "scheme"), [(390, "light"), (390, "dark"), (1280, "light"), (1280, "dark")]
)
def test_the_page_has_no_axe_violation_at_the_widths_and_themes_of_a_reader(
    browser: Browser, depenses_built: Path, width: int, scheme: str
) -> None:
    with browsing(
        browser, depenses_built, color_scheme=scheme, viewport={"width": width, "height": 844}
    ) as seen:
        page = seen.open("depenses.html")
        open_folds(page)
        wait_for_charts(page)

        assert axe_violations(page) == []
