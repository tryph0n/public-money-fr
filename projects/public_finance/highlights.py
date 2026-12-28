"""Builder of `highlights`: the gaps of project 2 that the fixed rules select, one row each.

The rules are in `highlights_entries` and their thresholds in `highlights_rules`. This module reads
the marts of the same build for them, puts the entries in the order of the page and gives the
columns: one table holds the figures of the five rules, so a figure that a rule does not have is
missing in its rows, and the description of each column names its rules.

- Rule 1: a programme far from its vote, three years running (`spending_voted_executed_programme`).
- Rule 2: revenue far from its voted forecast (`revenue_vote_execution`, and the GDP of `macro_fr`).
- Rule 3: rules A, B and C of test 3 disagree (`commitment_deviations`, `debt_arithmetic` and
  `budget_growth_forecasts`).
- Rule 4: a total that differs from the sum of its lines (`legislative_totals_check`).
- Rule 5: a programme with no credits in the voted budget (`spending_voted_executed_programme`).
"""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.schemas import BUDGET_PARTS, PROGRAMME_CODE_PATTERN, euros_amount, text
from projects.public_finance import (
    commitment_deviations,
    debt_arithmetic,
    growth_forecasts,
    spending_voted_executed,
)
from projects.public_finance.highlights_entries import (
    FIGURES,
    Entry,
    programmes_far_from_vote,
    programmes_without_vote,
    revenue_far_from_forecast,
    totals_unlike_lines,
    years_where_rules_disagree,
)
from projects.public_finance.highlights_rules import (
    GUARANTEES,
    GUARANTEES_PROGRAMME,
    LOANS_AND_ADVANCES,
    LOANS_PART,
    PAGES,
    RULE_ORDER,
    RULES_DISAGREE,
)
from projects.public_finance.mart_limits import five_more_years
from projects.public_finance.revenue_balance import NET_REVENUE_TOTAL

TABLE = "highlights"
DATASET = "finance"
SPENDING = TableRef(DATASET, spending_voted_executed.PROGRAMME_TABLE)
REVENUE = TableRef(DATASET, "revenue_vote_execution")
TOTALS = TableRef(DATASET, "legislative_totals_check")
COMMITMENTS = TableRef(DATASET, commitment_deviations.TABLE)
ARITHMETIC = TableRef(DATASET, debt_arithmetic.TABLE)
GROWTH = TableRef(DATASET, growth_forecasts.TABLE)
MACRO = debt_arithmetic.MACRO


def _points(description: str) -> pa.Column:
    return pa.Column("float64", nullable=True, description=description)


SCHEMA = pa.DataFrameSchema(
    {
        "rule": pa.Column(
            "int8",
            pa.Check.isin(list(RULE_ORDER)),
            description="Number of the rule that selects the entry. 1: a programme far from its "
            "vote, three years running. 2: revenue far from its voted forecast. 3: rules A, B and "
            "C of test 3 disagree on a year. 4: a published total that differs from the sum of its "
            "lines (an error of a file, not a fact of the budget). 5: a programme that spent money "
            "with no credits in the voted budget.",
        ),
        "rank": pa.Column(
            "int16",
            pa.Check.ge(1),
            description="Order of the entry in its rule, 1 for the largest gap: the absolute "
            "`gap_eur`, or for rule 3 the distance between its largest and its smallest figure.",
        ),
        "first_year": pa.Column(
            "int16",
            description="First year of the series (rules 1 and 5), else the year of the entry.",
        ),
        "last_year": pa.Column(
            "int16",
            description="Last year of the series (rules 1 and 5), else the year of the entry.",
        ),
        "figures_year": pa.Column(
            "int16",
            description="Year of the figures of the row, of its programme label and of its "
            "files. Rule 1: the last year of the series. Rule 5: the year of the largest "
            "`executed_eur` of the series, the most recent of two equal ones. Rules 2, 3 and 4: "
            "the year of the entry.",
        ),
        "budget_part": text(
            "Rules 1 and 5: budget part of the programme, BG, BA, CAS or CCF.",
            nullable=True,
            allowed=tuple(BUDGET_PARTS),
        ),
        "programme_code": text(
            "Rules 1 and 5: programme code, three digits.",
            nullable=True,
            pattern=PROGRAMME_CODE_PATTERN,
        ),
        "programme_label": text(
            "Rules 1 and 5: programme label of `figures_year`, as published.", nullable=True
        ),
        "programme_kind": text(
            f"Rules 1 and 5: `{LOANS_AND_ADVANCES}` for a programme of the budget part "
            f"{LOANS_PART}, `{GUARANTEES}` for programme {GUARANTEES_PROGRAMME}: their credits do "
            "not measure a service that costs more or less than its vote. Missing for each other "
            "programme.",
            nullable=True,
            allowed=(LOANS_AND_ADVANCES, GUARANTEES),
        ),
        "line_label": text(
            "Rule 2: label of the total or of the line of revenue. Rule 4: label of the total. As "
            "published.",
            nullable=True,
        ),
        "legislative_text": text(
            "Rule 4: text that gives the total, LFI (initial finance law) or Exécution.",
            nullable=True,
        ),
        "voted_eur": euros_amount(
            "Rules 1, 2 and 5: amount of the initial finance law of `figures_year`, in euros "
            "(payment credits for a programme). Rule 5: 0 where the source gives 0, missing where "
            "it has no row; in both cases the law gives no credits.",
            nullable=True,
        ),
        "executed_eur": euros_amount(
            "Rules 1, 2 and 5: amount spent (payment credits) or collected in `figures_year`, in "
            "euros.",
            nullable=True,
        ),
        "gap_eur": euros_amount(
            "The gap of `figures_year`, in euros. Rules 1, 2 and 5: `executed_eur` minus "
            "`voted_eur`, so the whole `executed_eur` for rule 5. Rule 4: `total_eur` minus "
            "`lines_sum_eur`. Missing for rule 3, which has no amount in euros.",
            nullable=True,
        ),
        "gap_pct": _points(
            "Rules 1 and 2: `gap_eur` in per cent of the absolute `voted_eur`. Missing for rule 5, "
            "because no percent of zero exists."
        ),
        "gap_gdp_points": _points(
            f"Rule 2, `{NET_REVENUE_TOTAL}` only: `gap_eur` in points of the GDP of the year, the "
            "figure that the rule compares with its threshold; a line has its `gap_pct`."
        ),
        "funds_attached_eur": euros_amount(
            "Rule 1: fonds de concours of `figures_year` (money that others pay in for the "
            "programme, which the vote does not hold), in euros. Missing where the source gives "
            "none, as for each year before 2023.",
            nullable=True,
        ),
        "gap_without_funds_eur": euros_amount(
            "Rule 1: `gap_eur` minus `funds_attached_eur`; missing when that is. The rule never "
            "uses it to select.",
            nullable=True,
        ),
        "gap_without_funds_pct": _points(
            "Rule 1: `gap_without_funds_eur` in per cent of the absolute `voted_eur`."
        ),
        "commitment_deviation_points": _points(
            "Rule 3, figure A: balance of general government minus the balance that the State "
            "planned, in points of GDP (`deviation` of `commitment_deviations`)."
        ),
        "stable_balance_gap_points": _points(
            "Rule 3, figure B: primary balance minus the one that keeps the debt ratio stable, in "
            "points of GDP (`gap` of `debt_arithmetic`)."
        ),
        "growth_error_points": _points(
            "Rule 3, figure C: realised growth minus the growth that the budget bill relied on, in "
            "points of growth (`growth_error` of `budget_growth_forecasts`)."
        ),
        "total_eur": euros_amount("Rule 4: the total as published, in euros.", nullable=True),
        "lines_sum_eur": euros_amount("Rule 4: the sum of its lines, in euros.", nullable=True),
        "page": text(
            "Page of the site that shows the figures of the entry: its path without `.html`.",
            allowed=tuple(dict.fromkeys(PAGES.values())),
        ),
        "source_ids": text(
            "Manifest ids of the files that give the figures of the entry (of `figures_year`), "
            "joined by `; `. Rule 5: only the file of the spending when the voted budget has no "
            "row for the programme."
        ),
    },
    strict=True,
    name=TABLE,
)
#: What an entry is about; `rank` follows from the figures.
KEY = ("rule", "first_year", "programme_code", "line_label", "legislative_text")


def _size(entry: Entry) -> Decimal | float:
    """Return the size of the gap of an entry, which orders it in its rule."""
    if entry["rule"] == RULES_DISAGREE:
        figures = [entry[name] for name in FIGURES]
        return float(max(figures) - min(figures))
    return Decimal(abs(entry["gap_eur"]))


def ordered(entries: list[Entry]) -> pd.DataFrame:
    """Return the rows of `highlights`, in the order of the page.

    Args:
        entries: The entries of all the rules.

    Returns:
        The rows by rule (`RULE_ORDER`), then from the largest gap to the smallest, then by
        programme code and first year, with their `rank` in the rule.
    """
    rows = []
    for rule in RULE_ORDER:
        of_rule = [entry for entry in entries if entry["rule"] == rule]
        of_rule.sort(key=lambda e: (-_size(e), e.get("programme_code", ""), e["first_year"]))
        rows += [entry | {"rank": rank} for rank, entry in enumerate(of_rule, start=1)]
    frame = pd.DataFrame(rows, columns=list(SCHEMA.columns))
    for name, column in SCHEMA.columns.items():
        if name.endswith("_eur"):
            frame[name] = frame[name].astype(object).where(frame[name].notna(), None)
        else:
            frame[name] = frame[name].astype(str(column.dtype))
    return frame


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build the table from the marts of the same build and the GDP of `macro_fr`.

    Args:
        files: The raw files by source id; empty, the builder reads tables only.
        sources: The sources by id; empty.
        tables: The tables that the builder reads, by reference.

    Returns:
        The rows of `highlights`.
    """
    return ordered(
        [
            *programmes_far_from_vote(tables[SPENDING]),
            *revenue_far_from_forecast(tables[REVENUE], debt_arithmetic.pick(tables[MACRO], "gdp")),
            *years_where_rules_disagree(tables[COMMITMENTS], tables[ARITHMETIC], tables[GROWTH]),
            *totals_unlike_lines(tables[TOTALS]),
            *programmes_without_vote(tables[SPENDING]),
        ]
    )


def builders() -> list[Builder]:
    """Return the builder of `highlights` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            max_rows=five_more_years(111, per_year=15),
            reads=(SPENDING, REVENUE, TOTALS, COMMITMENTS, ARITHMETIC, GROWTH, MACRO),
            # The other marts keep their full list: a year with no entry was checked too.
            uses_sources={
                COMMITMENTS: commitment_deviations.EXECUTION_BALANCE_SOURCES,
                MACRO: (debt_arithmetic.AMECO_GDP,),
            },
        )
    ]
