"""The rules of the highlights: each function selects the entries of one rule from the marts.

`docs/highlights_rules.md` specifies the rules, and `highlights_rules` holds their thresholds. A
rule only selects: each figure comes from the mart that computes it, so that the list and the page
that shows the figure cannot disagree. A figure that is missing in its mart gives no entry.

An entry holds the values of one row of the table `highlights` (`highlights.SCHEMA`). An entry of
rules 1 and 5 is a series: a run of years with no break of one programme code. It names the first
and the last year of the run and shows the figures of one year, `figures_year`: the last year for
rule 1, the year of the largest executed amount for rule 5.
"""

from collections.abc import Callable
from itertools import groupby, pairwise
from typing import Any

import pandas as pd

from projects.public_finance import commitment_deviations, debt_arithmetic, growth_forecasts
from projects.public_finance.gaps import joined_sources, percent_of_voted
from projects.public_finance.highlights_rules import (
    DISAGREEMENT_POINTS,
    FAR_FROM_VOTE,
    GAP_EUR,
    GAP_PERCENT,
    GUARANTEES,
    GUARANTEES_PROGRAMME,
    LOANS_AND_ADVANCES,
    LOANS_PART,
    NO_VOTED_CREDITS,
    PAGES,
    PARTS_WITH_NO_VOTE_IN_SOURCE,
    PROGRAMMES_WITH_NO_VOTE_IN_SOURCE,
    RESERVE_PROGRAMMES,
    REVENUE_FAR_FROM_FORECAST,
    REVENUE_LINES,
    REVENUE_TOTAL_POINTS,
    RULES_DISAGREE,
    SERIES_YEARS,
    TOTAL_UNLIKE_LINES,
)
from projects.public_finance.revenue_balance import NET_REVENUE_TOTAL

#: The sources of the figure B, which names none in its mart.
ARITHMETIC_SOURCES = tuple(source_id for *_, source_id in debt_arithmetic.SERIES.values())
#: The figures A, B and C of rule 3.
FIGURES = ("commitment_deviation_points", "stable_balance_gap_points", "growth_error_points")

Entry = dict[str, Any]


def _records(frame: pd.DataFrame) -> list[Entry]:
    return [{str(name): value for name, value in row.items()} for row in frame.to_dict("records")]


def _entry(
    rule: int,
    first_year: int,
    last_year: int,
    sources: list[Any],
    figures_year: int | None = None,
    **values: Any,
) -> Entry:
    """Return the values of one row; a column that is not given is missing.

    `figures_year` is the year of the figures; it is `last_year` when not given.
    """
    return {
        "rule": rule,
        "first_year": first_year,
        "last_year": last_year,
        "figures_year": last_year if figures_year is None else figures_year,
        "page": PAGES[rule],
        "source_ids": joined_sources(str(cell) for cell in sources if pd.notna(cell)),
        **values,
    }


def _series(spending: pd.DataFrame, passes: Callable[[Entry], bool]) -> list[list[Entry]]:
    """Return each series of years in which a programme passes a rule.

    Args:
        spending: Rows of `spending_voted_executed_programme`.
        passes: The rule, on the row of one programme and year.

    Returns:
        For each run of years with no break of one programme code, its rows in the order of the
        years.

    Raises:
        ValueError: If a programme code has two rows that pass for one year, because the code alone
            then does not say which programme the series follows.
    """
    kept = [row for row in _records(spending) if passes(row)]
    kept.sort(key=lambda row: (row["programme_code"], row["year"]))
    series: list[list[Entry]] = []
    for _, group in groupby(kept, key=lambda row: row["programme_code"]):
        rows = list(group)
        series.append(rows[:1])
        for previous, row in pairwise(rows):
            if row["year"] == previous["year"]:
                raise ValueError(f"two rows for programme {row['programme_code']} in {row['year']}")
            if row["year"] == previous["year"] + 1:
                series[-1].append(row)
            else:
                series.append([row])
    return series


def _programme_entry(rule: int, series: list[Entry], shown: Entry, **figures: Any) -> Entry:
    """Return the entry of a series of one programme.

    Args:
        rule: The rule.
        series: The rows of the run of years.
        shown: The row of the series whose figures, name and files the entry gives.
        **figures: The other figures of the entry, of the year of `shown`.
    """
    kind = GUARANTEES if shown["programme_code"] == GUARANTEES_PROGRAMME else None
    return _entry(
        rule,
        series[0]["year"],
        series[-1]["year"],
        [shown["voted_source_id"], shown["executed_source_id"]],
        figures_year=shown["year"],
        budget_part=shown["budget_part"],
        programme_code=shown["programme_code"],
        programme_label=shown["programme_label"],
        programme_kind=LOANS_AND_ADVANCES if shown["budget_part"] == LOANS_PART else kind,
        voted_eur=shown["voted"],
        executed_eur=shown["executed"],
        **figures,
    )


def programmes_far_from_vote(spending: pd.DataFrame) -> list[Entry]:
    """Apply rule 1: a programme far from its vote, three years running.

    Args:
        spending: Rows of `spending_voted_executed_programme`.

    Returns:
        One entry for each series long enough, with the figures of its last year. The gap without
        the fonds de concours is given beside the gap and never selects; the file of `executed`
        gives them too.
    """

    def passes(row: Entry) -> bool:
        return (
            row["programme_code"] not in RESERVE_PROGRAMMES
            and pd.notna(row["gap_pct"])
            and abs(row["gap_pct"]) > GAP_PERCENT
            and abs(row["gap_eur"]) > GAP_EUR
        )

    entries: list[Entry] = []
    for series in _series(spending, passes):
        if len(series) < SERIES_YEARS:
            continue
        last = series[-1]
        funds = last["funds_attached"]
        without: Entry = {}
        if pd.notna(funds):
            gap = last["gap_eur"] - funds
            without = {
                "funds_attached_eur": funds,
                "gap_without_funds_eur": gap,
                "gap_without_funds_pct": percent_of_voted(gap, last["voted"]),
            }
        entries.append(
            _programme_entry(
                FAR_FROM_VOTE,
                series,
                last,
                gap_eur=last["gap_eur"],
                gap_pct=last["gap_pct"],
                **without,
            )
        )
    return entries


def revenue_far_from_forecast(revenue: pd.DataFrame, gdp: pd.Series) -> list[Entry]:
    """Apply rule 2: the net revenue of a year, or one of its lines, far from its forecast.

    Args:
        revenue: Rows of `revenue_vote_execution`.
        gdp: GDP at current prices, in euros, by year.

    Returns:
        One entry for each total and line above its threshold. The total of a year with no GDP
        gives none.
    """
    entries: list[Entry] = []
    for row in _records(revenue):
        if pd.isna(row["gap_pct"]):
            continue
        points = None
        sources = [row["source_id"]]
        if row["line_label"] == NET_REVENUE_TOTAL and row["year"] in gdp.index:
            points = float(row["gap_eur"]) / float(gdp[row["year"]]) * 100
            sources.append(debt_arithmetic.AMECO_GDP)
            selected = abs(points) > REVENUE_TOTAL_POINTS
        else:
            selected = row["line_label"] in REVENUE_LINES and abs(row["gap_pct"]) > GAP_PERCENT
        if selected:
            entries.append(
                _entry(
                    REVENUE_FAR_FROM_FORECAST,
                    row["year"],
                    row["year"],
                    sources,
                    line_label=row["line_label"],
                    voted_eur=row["voted_eur"],
                    executed_eur=row["executed_eur"],
                    gap_eur=row["gap_eur"],
                    gap_pct=row["gap_pct"],
                    gap_gdp_points=points,
                )
            )
    return entries


def years_where_rules_disagree(
    commitments: pd.DataFrame, arithmetic: pd.DataFrame, growth: pd.DataFrame
) -> list[Entry]:
    """Apply rule 3: one of the figures A, B and C clearly above zero, another clearly below.

    Args:
        commitments: Rows of `commitment_deviations`; test 3 gives A, for the balance.
        arithmetic: Rows of `debt_arithmetic`, for B.
        growth: Rows of `budget_growth_forecasts`, for C.

    Returns:
        One entry for each such year. A year that lacks a figure gives none.
    """
    balance = commitments[
        (commitments["test"] == commitment_deviations.EXECUTION)
        & (commitments["indicator"] == commitment_deviations.BALANCE)
    ]
    years = (
        balance.rename(columns={"target_year": "year", "deviation": FIGURES[0]})
        .merge(arithmetic.rename(columns={"gap": FIGURES[1]}), on="year", validate="1:1")
        .merge(growth.rename(columns={"growth_error": FIGURES[2]}), on="year", validate="1:1")
        .dropna(subset=list(FIGURES))
    )
    return [
        _entry(
            RULES_DISAGREE,
            row["year"],
            row["year"],
            [
                row["planned_source_id"],
                row["compared_source_id"],
                *ARITHMETIC_SOURCES,
                row["source_id"],
                growth_forecasts.REALISED_GROWTH_SOURCE,
            ],
            **{name: row[name] for name in FIGURES},
        )
        for row in _records(years)
        if max(row[name] for name in FIGURES) > DISAGREEMENT_POINTS
        and min(row[name] for name in FIGURES) < -DISAGREEMENT_POINTS
    ]


def totals_unlike_lines(totals: pd.DataFrame) -> list[Entry]:
    """Apply rule 4: each total that `legislative_totals_check` marks."""
    return [
        _entry(
            TOTAL_UNLIKE_LINES,
            row["year"],
            row["year"],
            [row["source_id"]],
            line_label=row["total_label"],
            legislative_text=row["legislative_text"],
            gap_eur=row["gap_eur"],
            total_eur=row["total_eur"],
            lines_sum_eur=row["lines_sum_eur"],
        )
        for row in _records(totals[totals["is_marked"]])
    ]


def programmes_without_vote(spending: pd.DataFrame) -> list[Entry]:
    """Apply rule 5: a programme that spent money with no credits in the voted budget.

    Args:
        spending: Rows of `spending_voted_executed_programme`.

    Returns:
        One entry for each series, of one year or more, with the figures of the year of the
        largest executed amount (the most recent of two equal ones). Its gap is the executed
        amount, because the vote gave nothing; the mart leaves it missing where the voted amount
        has no row.
    """

    def passes(row: Entry) -> bool:
        year = row["year"]
        return (
            (pd.isna(row["voted"]) or row["voted"] == 0)
            and pd.notna(row["executed"])
            and row["executed"] > GAP_EUR
            and row["budget_part"] not in PARTS_WITH_NO_VOTE_IN_SOURCE.get(year, ())
            and row["programme_code"] not in PROGRAMMES_WITH_NO_VOTE_IN_SOURCE.get(year, ())
        )

    entries = []
    for series in _series(spending, passes):
        largest = max(series, key=lambda row: (row["executed"], row["year"]))
        entries.append(
            _programme_entry(NO_VOTED_CREDITS, series, largest, gap_eur=largest["executed"])
        )
    return entries
