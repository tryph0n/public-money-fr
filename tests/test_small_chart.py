"""The small drawings of the folders: what each shape stands for, and the words under it."""

import re

import pytest

from web.chart_forms import Series
from web.model import Break, SmallChart
from web.small_chart import small_bars, small_lines

BUDGET = {"unit": "Md€", "system": "comptabilité budgétaire de l’État"}


def paths(chart: SmallChart, look: str) -> list[str]:
    return [mark.path for mark in chart.marks if mark.look == look]


def bar(path: str) -> tuple[float, float, float]:
    """Return the left side, the place of zero and the place of the value of a bar."""
    found = re.fullmatch(r"M([\d.]+) ([\d.]+)V([\d.]+)H[\d.]+V\2Z", path)
    assert found, path
    left, base, end = map(float, found.groups())
    return left, base, end


def test_a_bar_goes_from_zero_to_its_value_and_a_value_shown_as_zero_or_missing_has_none() -> None:
    gaps = small_bars(
        [(2019, 10), (2020, -5), (2021, 0.04), (2022, None), (2023, 5)],
        "balance",
        "Écart",
        **BUDGET,
    )

    up, down, last = (bar(path) for path in paths(gaps, "bar balance outturn"))
    zero = up[1]
    assert down[1] == last[1] == zero
    assert zero - up[2] == pytest.approx(2 * (zero - last[2]), abs=0.02)
    assert down[2] - zero == pytest.approx(zero - last[2], abs=0.02)
    assert [round((each[0] - up[0]) / 60) for each in (up, down, last)] == [0, 1, 4]
    assert gaps.notes == (
        "Md€, de 2019 à 2023. Comptabilité budgétaire de l’État.",
        "Pas de valeur : 2022. Valeur de zéro, sans barre : 2021.",
    )


def test_a_gap_names_the_years_that_it_cannot_compute_from_its_first_value_on() -> None:
    gaps = small_bars(
        [(2019, None), (2020, 1), (2021, None), (2022, 2)],
        "balance",
        "Écart",
        computed=True,
        **BUDGET,
    )

    assert gaps.notes == (
        "Md€, de 2020 à 2022. Comptabilité budgétaire de l’État.",
        "Non calculable : 2021.",
    )


def test_the_forecast_the_break_and_the_sum_of_the_lines_have_a_shape_and_words() -> None:
    chart = small_bars(
        [(2021, 10), (2022, 10), (2023, 10)],
        "spending",
        "Dépensé",
        forecast=[(2024, 12)],
        broken=Break(2023),
        sums=[(2022, 11)],
        **BUDGET,
    )

    assert len(paths(chart, "bar spending outturn")) == 3
    assert len(paths(chart, "bar spending forecast")) == 1
    assert paths(chart, "break") == ["M150.00 0V84"]
    assert [path.split(" ")[0] for path in paths(chart, "tick")] == ["M75.00"]
    assert chart.notes[1:] == (
        "Trait vertical : rupture de 2023.",
        "Trait court (2022) : somme des lignes, qui diffère du total publié.",
        "Contour : prévision (2024).",
    )


def test_a_series_on_one_side_of_the_break_shows_no_break() -> None:
    chart = small_bars([(2023, 1), (2024, 2)], "spending", "Dépensé", broken=Break(2023), **BUDGET)

    assert not paths(chart, "break")
    assert not chart.notes[1:]


def test_drawings_with_the_same_ends_have_one_scale() -> None:
    low, high = (
        small_bars([(2024, value)], "spending", "Montant", ends=(0, 100), **BUDGET)
        for value in (50, 100)
    )

    (_, zero, half), (_, _, full) = (
        bar(paths(chart, "bar spending outturn")[0]) for chart in (low, high)
    )
    assert zero - full == pytest.approx(2 * (zero - half), abs=0.02)


def test_two_lines_share_a_scale_cut_at_a_missing_year_and_go_on_in_dashes() -> None:
    chart = small_lines(
        (
            Series([(2020, 4), (2021, 5), (2023, 8)], "debt", "ce que l’État doit", [(2024, 9)]),
            Series([(2020, 4), (2021, 4), (2022, 4), (2023, 4)], "revenue", "ce qu’il possède"),
        ),
        "Doit et possède",
        **BUDGET,
    )

    (owes,), (owns,) = paths(chart, "line first debt"), paths(chart, "line second revenue")
    (foreseen,) = paths(chart, "line first debt forecast")
    assert (owes.count("M"), owes.count("L")) == (2, 1)
    assert (owns.count("M"), owns.count("L")) == (1, 3)
    assert owes.split("h0")[0] == owns.split("h0")[0]
    assert foreseen.split("h0")[0] in owes
    assert chart.notes[1:] == (
        "Trait épais : ce que l’État doit. Trait fin : ce qu’il possède.",
        "Tirets : prévision (2024).",
        "Ligne coupée : pas de valeur (2022).",
    )


def test_a_drawing_with_no_value_and_two_lines_with_no_name_are_refused() -> None:
    with pytest.raises(ValueError, match="'Dépensé' has no value"):
        small_bars([(2024, None)], "spending", "Dépensé", **BUDGET)
    line = Series([(2024, 1)], "debt")
    with pytest.raises(ValueError, match="give a name to each"):
        small_lines((line, line), "Dette", **BUDGET)
