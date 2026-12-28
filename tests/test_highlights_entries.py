"""Tests of the rules that select an entry of the highlights (project 2)."""

from decimal import Decimal

import pandas as pd
import pytest

from projects.public_finance import highlights_entries as he
from tests.highlights_support import (
    EXECUTED_FILES,
    execution_figures,
    revenue,
    spending,
    spending_total,
)

BILLION = "1000000000.00"


def years_of(entries: list[he.Entry]) -> list[tuple[str, int, int]]:
    """Return the programme and the years of each entry."""
    return [(e["programme_code"], e["first_year"], e["last_year"]) for e in entries]


@pytest.mark.parametrize(
    ("voted", "executed", "expected"),
    [
        pytest.param(
            BILLION,
            ["1100001000.00", "899999000.00", "1100001000.00"],
            [("203", 2020, 2022)],
            id="above-both-with-either-sign",
        ),
        pytest.param("2000000000.00", ["2200000000.00"] * 3, [], id="percent-at-the-threshold"),
        pytest.param("500000000.00", ["600000000.00"] * 3, [], id="euros-at-the-threshold"),
        pytest.param(BILLION, ["1500000000.00"] * 2, [], id="two-years-only"),
    ],
)
def test_rule_1_needs_three_years_above_both_thresholds(
    voted: str, executed: list[str], expected: list[tuple[str, int, int]]
) -> None:
    rows = [spending("203", 2020 + i, voted, amount) for i, amount in enumerate(executed)]

    assert years_of(he.programmes_far_from_vote(pd.DataFrame(rows))) == expected


def test_a_year_near_the_vote_splits_a_programme_into_two_entries_with_their_last_figures() -> None:
    executed = {year: "1500000000.00" for year in range(2011, 2018)}
    executed |= {2013: "1600000000.00", 2014: BILLION, 2017: "1700000000.00"}
    rows = [spending("177", year, BILLION, amount) for year, amount in executed.items()]

    entries = he.programmes_far_from_vote(pd.DataFrame(rows))

    assert years_of(entries) == [("177", 2011, 2013), ("177", 2015, 2017)]
    assert [e["gap_eur"] for e in entries] == [Decimal("600000000.00"), Decimal("700000000.00")]
    assert [e["programme_label"] for e in entries] == [
        "Programme 177, libellé de 2013",
        "Programme 177, libellé de 2017",
    ]


def test_a_reserve_of_the_law_is_never_an_entry_of_rule_1() -> None:
    rows = [
        spending(code, year, BILLION, "0.00")
        for code in ("551", "552")
        for year in (2020, 2021, 2022)
    ]

    assert he.programmes_far_from_vote(pd.DataFrame(rows)) == []


def test_the_gap_without_the_fonds_de_concours_is_shown_and_never_selects() -> None:
    kept = [
        spending("203", y, BILLION, "1500000000.00", funds="490000000.00")
        for y in range(2023, 2026)
    ]
    # Far from the vote only without this money: 1,050 - 1,000 - 300 = -250 million euros.
    out = [
        spending("204", y, BILLION, "1050000000.00", funds="300000000.00")
        for y in range(2023, 2026)
    ]

    (entry,) = he.programmes_far_from_vote(pd.DataFrame(kept + out))

    assert entry["programme_code"] == "203"
    assert entry["gap_eur"] == Decimal("500000000.00")
    assert entry["funds_attached_eur"] == Decimal("490000000.00")
    assert entry["gap_without_funds_eur"] == Decimal("10000000.00")
    assert entry["gap_without_funds_pct"] == 1.0


def test_two_rows_of_one_programme_and_year_stop_the_build() -> None:
    rows = [spending("203", 2020, BILLION, "1500000000.00")] * 2

    with pytest.raises(ValueError, match="two rows for programme 203 in 2020"):
        he.programmes_far_from_vote(pd.DataFrame(rows))


@pytest.mark.parametrize(
    ("label", "year", "voted", "executed", "selected"),
    [
        # The GDP of 2020 is 1,000 billion euros, so 0.5 point is 5 billion.
        pytest.param(
            he.NET_REVENUE_TOTAL, 2020, "300000000000.00", "294999999999.00", True, id="total-above"
        ),
        pytest.param(
            he.NET_REVENUE_TOTAL, 2020, "300000000000.00", "295000000000.00", False, id="total-at"
        ),
        pytest.param(
            he.NET_REVENUE_TOTAL, 2021, "300000000000.00", "200000000000.00", False, id="no-gdp"
        ),
        pytest.param(
            "Impôt sur les sociétés", 2020, BILLION, "899999000.00", True, id="line-above"
        ),
        pytest.param("Impôt sur les sociétés", 2020, BILLION, "900000000.00", False, id="line-at"),
        pytest.param("Total recettes fiscales", 2020, BILLION, "1.00", False, id="another-line"),
    ],
)
def test_rule_2_reads_the_total_in_points_of_gdp_and_a_line_in_percent(
    label: str, year: int, voted: str, executed: str, selected: bool
) -> None:
    rows = pd.DataFrame([revenue(label, year, voted, executed)])

    entries = he.revenue_far_from_forecast(rows, pd.Series({2020: 1_000_000_000_000.0}))

    assert [e["line_label"] for e in entries] == [label] * selected


@pytest.mark.parametrize(
    ("figures", "years"),
    [
        pytest.param((0.51, 0.0, -0.51), [2022], id="one-above-and-one-below"),
        pytest.param((0.5, 0.0, -3.0), [], id="the-highest-at-the-threshold"),
        pytest.param((3.0, 0.0, -0.5), [], id="the-lowest-at-the-threshold"),
        pytest.param((3.0, -3.0, None), [], id="a-missing-figure"),
    ],
)
def test_rule_3_needs_one_figure_above_and_one_below_the_threshold(
    figures: tuple[float, float, float | None], years: list[int]
) -> None:
    entries = he.years_where_rules_disagree(*execution_figures(2022, *figures))

    assert [e["first_year"] for e in entries] == years


def test_rule_4_gives_one_entry_for_a_total_that_the_check_marks() -> None:
    checked = pd.concat(
        [spending_total(2020, "71.00", "10.00"), spending_total(2021, "71.01", "10.00")]
    )

    (entry,) = he.totals_unlike_lines(checked)

    assert (entry["first_year"], entry["line_label"], entry["legislative_text"]) == (
        2021,
        "Total dépenses nettes du budget général",
        "Exécution",
    )
    assert entry["gap_eur"] == Decimal("1.01")
    assert (entry["total_eur"], entry["lines_sum_eur"]) == (Decimal("71.01"), Decimal("70.00"))


@pytest.mark.parametrize(
    ("programme", "voted", "executed", "selected"),
    [
        pytest.param(("BG", "356", 2020), None, "100000000.01", True, id="no-row-above"),
        pytest.param(("BG", "356", 2020), None, "100000000.00", False, id="at-the-threshold"),
        pytest.param(("BG", "356", 2020), None, "-100000000.01", False, id="negative"),
        pytest.param(("BG", "356", 2020), "0.00", "100000000.01", True, id="voted-zero"),
        pytest.param(("BG", "356", 2020), "1.00", "100000000.01", False, id="voted"),
        pytest.param(("CAS", "731", 2015), None, BILLION, False, id="part-with-no-vote-in-2015"),
        pytest.param(("BG", "171", 2010), None, BILLION, False, id="code-with-no-vote-in-2010"),
        pytest.param(("BG", "171", 2015), None, BILLION, True, id="exclusions-hold-for-their-year"),
    ],
)
def test_rule_5_lists_a_programme_that_spent_with_no_credits_voted(
    programme: tuple[str, str, int], voted: str | None, executed: str, selected: bool
) -> None:
    part, code, year = programme
    rows = pd.DataFrame([spending(code, year, voted, executed, part=part)])

    entries = he.programmes_without_vote(rows)

    assert [(e["programme_code"], e["gap_eur"]) for e in entries] == [
        (code, Decimal(executed))
    ] * selected


@pytest.mark.parametrize(
    ("executed", "shown"),
    [
        pytest.param([3, 2, 1], 2020, id="first-year"),
        pytest.param([2, 4, 3], 2021, id="year-between"),
        pytest.param([1, 2, 3], 2022, id="last-year"),
        pytest.param([2, 3, 3], 2022, id="two-equal-largest-years-give-the-most-recent"),
        pytest.param([3, 1, 3], 2022, id="equal-largest-years-apart"),
    ],
)
def test_rule_5_shows_the_year_of_the_largest_executed_amount_and_names_the_run(
    executed: list[int], shown: int
) -> None:
    rows = [
        spending("360", 2020 + i, None, f"{amount}000000000.00")
        for i, amount in enumerate(executed)
    ]

    for ordered in (rows, rows[::-1]):
        (entry,) = he.programmes_without_vote(pd.DataFrame(ordered))

        assert (entry["first_year"], entry["last_year"], entry["figures_year"]) == (
            2020,
            2022,
            shown,
        )
        assert entry["programme_label"] == f"Programme 360, libellé de {shown}"
        assert entry["source_ids"] == EXECUTED_FILES.get(shown, f"execution-{shown}")
        assert entry["executed_eur"] == entry["gap_eur"] == max(executed) * Decimal(10**9)


def test_rule_1_keeps_the_figures_of_the_last_year_though_an_earlier_one_has_a_larger_gap() -> None:
    rows = [
        spending("203", 2020 + i, BILLION, amount)
        for i, amount in enumerate(["3000000000.00", "2500000000.00", "2000000000.00"])
    ]

    (entry,) = he.programmes_far_from_vote(pd.DataFrame(rows))

    assert (entry["figures_year"], entry["gap_eur"]) == (2022, Decimal("1000000000.00"))
    assert entry["programme_label"] == "Programme 203, libellé de 2022"
