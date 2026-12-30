"""The forms of the charts: the years with a label, those with no bar in words, what is refused.

`tests/test_browser_chart_forms.py` proves the drawing of each form, at each width.
"""

from typing import Any

import pytest

from tests.form_support import signs, units
from web.chart_forms import Choice, Series, absent_stages, stage_bars, year_bars, year_lines
from web.chart_plot import Plot, labelled_years
from web.charts import chart
from web.model import Break, Option, Select

MANY = [(1990 + n, float(n)) for n in range(30)]
PROGRAMME = Select("programme", "Programme", (Option("150", "150"), Option("151", "151")), "150")


@pytest.mark.parametrize(
    ("first", "last", "least", "expected"),
    [
        (2013, 2025, 1, list(range(2013, 2026))),
        (2013, 2025, 5, [2013, 2019, 2025]),
        (2013, 2026, 5, [2013, 2018, 2026]),
        (2013, 2025, 13, [2013]),
        (2000, 2024, 3, [2000, 2003, 2006, 2009, 2012, 2015, 2018, 2021, 2024]),
        (2000, 2025, 3, [2000, 2010, 2020, 2025]),
        (1978, 2028, 8, [1978, 1990, 2000, 2010, 2020, 2028]),
        (1978, 2028, 14, [1978, 2000, 2028]),
        (2024, 2024, 1, [2024]),
    ],
    ids=[
        "every-year-fits",
        "a-step-that-falls-on-the-last-year",
        "no-such-step",
        "no-room-for-two-labels",
        "25-years-count-from-the-first",
        "26-years-stand-at-the-tens",
        "a-ten-too-close-to-an-end",
        "a-step-of-10-too-small",
        "one-year",
    ],
)
def test_the_labels_are_both_ends_and_years_of_one_step_that_leave_room(
    first: int, last: int, least: int, expected: list[int]
) -> None:
    assert labelled_years(first, last, least) == expected


@pytest.mark.parametrize(
    ("place", "up", "expected"),
    [
        pytest.param(0, False, [90, 80, 70, 60], id="the-start-of-the-axis-stops-it"),
        pytest.param(4, True, [50, 60, 60, 70], id="in-the-middle-of-its-place"),
        pytest.param(7, True, [20, 30, 40, 50], id="the-end-of-the-axis-stops-it"),
    ],
)
def test_a_value_stands_clear_of_the_marks_that_its_text_covers_and_of_no_other_one(
    place: int, up: bool, expected: list[float]
) -> None:
    falling = [[float(level)] for level in (90, 80, 70, 60, 50, 40, 30, 20)]
    plot = Plot(range(2018, 2026), 0, 100, "Md€")

    assert plot.over(falling, place, 60, up=up) == expected


def test_the_text_under_a_drawing_names_the_years_with_no_value_apart_from_those_at_zero() -> None:
    note = chart("soldes", "Soldes", signs()).note

    assert note == "Pas de valeur (n. c.) : 2022. Valeur de zéro, sans barre : 2015."


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([(2022, 1, 2), (2023, 1, 0.0)], []),
        ([(2021, None, 1), (2022, 1, 2), (2024, 1, None)], ["Voté", "Exécuté"]),
        ([(2021, 1, 2), (2023, None, None), (2024, 1, 2)], ["2022 et 2023"]),
    ],
    ids=["none", "each-stage-its-own-years", "both-the-same-years-also-with-no-row"],
)
def test_the_years_that_lack_a_stage_are_named_with_it(
    rows: list[tuple[int, Any, Any]], expected: list[str]
) -> None:
    sentences = {
        "Voté": "Voté, pas de valeur (n. c.) : 2021 et 2023.",
        "Exécuté": "Exécuté, pas de valeur (n. c.) : 2023 et 2024.",
        "2022 et 2023": "Pas de valeur (n. c.) : 2022 et 2023.",
    }

    assert absent_stages(rows, ("Voté", "Exécuté")) == [sentences[name] for name in expected]


def test_a_chart_whose_reader_chooses_says_nothing_of_the_years_of_one_choice() -> None:
    choices = [
        Choice({"programme": "150"}, [(2024, 1.0, None), (2025, 1.0, 2.0)]),
        Choice({"programme": "151"}, [(2024, 1.0, 1.0), (2025, 1.0, 2.0)]),
    ]
    drawing = stage_bars(
        choices, "spending", ("Voté", "Exécuté"), unit="Md€", controls=(PROGRAMME,)
    )

    assert drawing.notes == ()


@pytest.mark.parametrize(
    ("first", "second", "message"),
    [
        (Series(MANY, "debt"), Series(MANY, "comparison", "ODAC"), "1 to 14 letters, not ''"),
        (
            Series(MANY, "debt", "État"),
            Series(MANY, "comparison", "Administrations"),
            "not 'Administrations'",
        ),
        (
            Series(MANY, "debt", "État", forecast=[(2020, 31.0)]),
            Series(MANY, "comparison", "ODAC"),
            "line 'État': a chart of two series draws no forecast",
        ),
    ],
    ids=["no-name", "too-long-for-a-phone", "a-forecast"],
)
def test_two_lines_that_a_phone_could_not_show_are_refused(
    first: Series, second: Series, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        year_lines((first, second), unit="Md€")


def test_a_series_on_one_side_of_its_break_draws_no_break() -> None:
    def styles(first: int) -> set[str]:
        values = [(first, 1.0), (first + 1, 2.0)]
        spec = chart("m", "M", year_bars(values, "spending", unit="Md€", broken=Break(2023))).spec
        return {unit["mark"].get("style", "") for unit in units(spec)}

    assert "line.break" in styles(2022)
    assert "line.break" not in styles(2023)
