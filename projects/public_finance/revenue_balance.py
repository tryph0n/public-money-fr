"""Builders of the marts of the page "Recettes et solde budgétaire": revenue and budget balance.

All are in the budget accounting of the State and in euros of each year. They read the shared
tables `legislative_texts`, `state_revenue_lines` and `state_monthly` of the dataset `core`, and
keep the values as published. The marts that read `legislative_texts` select a line by its label
and its text, never by its level. An amount that a source leaves out is missing in the mart, never
zero; a 0 that the source prints stays 0, and its row has a reason instead of a gap.

- `legislative_totals_check`: each total of `legislative_texts` that `totals_check` covers, with
  the sum of its lines and the mark.
- `revenue_vote_execution`: the revenue lines of each year, `LFI` against `Exécution`.
- `revenue_sections_vote_execution`: the sections (level 3) and categories (level 4) of
  `state_revenue_lines`, voted against collected, for each year that has both stages.
- `budget_balance_years`: `Solde budgétaire` of each year, `LFI` against `Exécution`.
- `budget_balance_months`: `Solde budgétaire` of each month, as the total from January and as
  the flow of the month.
"""

from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.schemas import euros_amount
from projects.public_finance.mart_limits import five_more_years
from projects.public_finance.totals_check import (
    CHECK_COLUMNS,
    COVERED_TOTALS,
    PSR_LINES,
    PSR_TOTAL,
    TAX_LINES,
    TAX_TOTAL,
    check_totals,
)

DATASET = "finance"
TEXTS = TableRef("core", "legislative_texts")
REVENUE_LINES = TableRef("core", "state_revenue_lines")
#: The one of the three sources of `state_revenue_lines` that gives the sections of the revenue
#: and their execution.
SECTIONS_SOURCE = "plrg-2024-execution"
MONTHLY = TableRef("core", "state_monthly")

VOTED_TEXT = "LFI"
EXECUTED_TEXT = "Exécution"
BALANCE = "Solde budgétaire"
NET_REVENUE_TOTAL = "Total recettes nettes du budget général"
NON_TAX_TOTAL = "Total recettes non fiscales"
FONDS_LABEL = "Fonds de concours et attribution de produits"
#: Revenue lines of `legislative_texts`, by label: the totals, the five tax lines, the fonds de
#: concours and the levies on revenue.
REVENUE_LABELS = (
    NET_REVENUE_TOTAL,
    TAX_TOTAL,
    *TAX_LINES,
    NON_TAX_TOTAL,
    FONDS_LABEL,
    PSR_TOTAL,
    *PSR_LINES,
)
SECTION_LEVELS = (3, 4)
#: Category of the fonds de concours in `state_revenue_lines`: at level 3 their voted amount is on
#: a row labelled as the levies and their collected amounts are on sections 51 and 55, so only
#: their total (level 4) compares.
FONDS_CATEGORY = "Fonds de concours et attributions de produits"
#: Row of line 18 (*Autres remboursements et dégrèvements d'impôts d'État*): its file row is
#: labelled as a second total of section 17 and holds the collected amount, while the file gives
#: 0 as its voted amount (`docs/revenue_sources.md`, section "Check of the tax totals").
LINE_18_LABEL = (
    "17 - Enregistrement, timbre, autres contributions et taxes indirectes (total) (total)"
)
#: Rows of 2024 whose voted amount is not comparable with the collected one because of line 18:
#: the row of line 18 itself, with a voted amount of 0, and the tax total, whose voted amount is
#: 7.79 billion above the finance law (état A). Section 17 is not one of them: its voted amount
#: is the law's, and line 18 is a row of its own in both columns.
LINE_18_ROWS = frozenset({(3, LINE_18_LABEL), (4, "Recettes fiscales (total)")})
REASON_FONDS = "fonds_de_concours_total_only"
REASON_LINE_18 = "line_18_voted_not_in_file"
REASON_NO_FORECAST = "forecast_not_in_file"
REASON_LINES_DIFFER = "lines_differ_from_total"
SECTION_REASONS = (REASON_FONDS, REASON_LINE_18)

#: Column that `budget_flows` also has.
YEAR_COLUMN = pa.Column("int16", description="Year of the budget.")
_SOURCE = pa.Column(
    "string", description="Manifest id of the source file that the rows of the year come from."
)
_GAP_PCT = (
    "The gap as a percentage of the absolute voted amount (so it has the sign of the gap, also "
    "where the levies on revenue are negative, as in `revenue_sections_vote_execution`); missing "
    "when the gap is missing or the voted amount is 0."
)

CHECK_SCHEMA = pa.DataFrameSchema(
    {
        "year": YEAR_COLUMN,
        "legislative_text": pa.Column(
            "string",
            description="Text as in `legislative_texts`: LFI, Dernière LFR/LFG or Exécution.",
        ),
        "total_label": pa.Column("string", description="Label of the total that the check covers."),
        "total_eur": euros_amount("The total as published, in euros."),
        "lines_sum_eur": euros_amount(
            "Sum of the lines of the total, in euros; missing when the text does not give all "
            "its lines (a missing line is not zero), and then the total is not marked.",
            nullable=True,
        ),
        "gap_eur": euros_amount(
            "The published total minus the sum of its lines, in euros; missing when the sum is.",
            nullable=True,
        ),
        "is_marked": pa.Column(
            "bool", description="True when the gap is more than 1 euro in absolute value."
        ),
        "source_id": _SOURCE,
    },
    strict=True,
    name="legislative_totals_check",
)
CHECK_KEY = ("year", "legislative_text", "total_label")

_NET_REVENUE_SCOPE = (
    "`Total recettes nettes du budget général` is net of the refunds and tax relief of the "
    "State, and before 2023 also of those of local taxes (break 2022/2023, "
    "`docs/revenue_sources.md`); it holds the tax and the non-tax revenue, not the levies on "
    "revenue nor the fonds de concours."
)

REVENUE_SCHEMA = pa.DataFrameSchema(
    {
        "year": YEAR_COLUMN,
        "line_label": pa.Column("string", description="Label of the revenue line, as published."),
        "voted_eur": euros_amount(
            "Amount of the line in the initial finance law (`LFI`), in euros; missing if the law "
            "gives none, 0 for the fonds de concours before 2024 (the file gives 0, which is not "
            "read as a forecast). " + _NET_REVENUE_SCOPE,
            nullable=True,
        ),
        "executed_eur": euros_amount(
            "Amount of the line in the execution of the year, in euros; missing if none. "
            "The levies on revenue are positive here.",
            nullable=True,
        ),
        "gap_eur": euros_amount(
            "Executed minus voted, in euros; missing when an amount is missing or "
            "`no_gap_reason` is set.",
            nullable=True,
        ),
        "gap_pct": pa.Column("float64", nullable=True, description=_GAP_PCT),
        "no_gap_reason": pa.Column(
            "string",
            nullable=True,
            checks=pa.Check.isin([REASON_NO_FORECAST, REASON_LINES_DIFFER]),
            description="Why the line has no gap although it has a voted and an executed amount: "
            f"`{REASON_NO_FORECAST}` (only for the line `{FONDS_LABEL}`: its voted amount is 0 "
            "in the file, which is not read as a forecast, so the executed amount is not a gap "
            f"from a forecast) or `{REASON_LINES_DIFFER}` (the line is one of those of a total "
            "that the table `legislative_totals_check` marks for `LFI` or `Exécution`: the lines "
            "of the text do not add up to their published total, so at least one published "
            "value is wrong). The total keeps its own gap. Missing when the gap is computed.",
        ),
        "source_id": _SOURCE,
    },
    strict=True,
    name="revenue_vote_execution",
)
REVENUE_KEY = ("year", "line_label")

SECTIONS_SCHEMA = pa.DataFrameSchema(
    {
        "year": YEAR_COLUMN,
        "hierarchy_level": pa.Column(
            "int8", description="Level as published: 3 for a section, 4 for a category total."
        ),
        "category": pa.Column("string", description="Category as published."),
        "line_label": pa.Column("string", description="Label of the line, as published."),
        "line_code": pa.Column(
            "string",
            nullable=True,
            description="Code of the line, as published; missing for a category total and for "
            "the voted row of the fonds de concours. The row of line 18 has code 17.",
        ),
        "voted_eur": euros_amount(
            "Voted amount (stage `voted`), in euros; missing if the line has none. The levies on "
            "revenue are negative here, unlike in `revenue_vote_execution`.",
            nullable=True,
        ),
        "collected_eur": euros_amount(
            "Amount collected, net of the refunds and tax reliefs of the State (stage "
            "`collected`), in euros; missing if the line has none. Levies on revenue are "
            "negative, as published. The refunds of lines 12, 14 and 17 are on the row of line "
            "18.",
            nullable=True,
        ),
        "gap_eur": euros_amount(
            "Collected minus voted, in euros; missing when an amount is missing or "
            "`no_gap_reason` is set.",
            nullable=True,
        ),
        "gap_pct": pa.Column("float64", nullable=True, description=_GAP_PCT),
        "no_gap_reason": pa.Column(
            "string",
            nullable=True,
            checks=pa.Check.isin(list(SECTION_REASONS)),
            description="Why the line has no gap although it has a voted and a collected row: "
            f"`{REASON_FONDS}` (the fonds de concours compare on their total, level 4) or "
            f"`{REASON_LINE_18}` (the row is line 18 or the tax total: the file "
            "gives line 18 in its own row with a voted amount of 0, and the voted amount of the "
            "tax total is 7.79 billion above the finance law, so no gap is "
            "right; `revenue_vote_execution` gives the right gap of the tax total). Missing "
            "when the gap is computed.",
        ),
        "voted_source_id": pa.Column(
            "string", nullable=True, description="Source file of the voted row; missing if none."
        ),
        "collected_source_id": pa.Column(
            "string",
            nullable=True,
            description="Source file of the collected row; missing if none.",
        ),
    },
    strict=True,
    name="revenue_sections_vote_execution",
)
SECTIONS_KEY = ("year", "hierarchy_level", "category", "line_label")

BALANCE_YEARS_SCHEMA = pa.DataFrameSchema(
    {
        "year": YEAR_COLUMN,
        "voted_eur": euros_amount(
            "`Solde budgétaire` in the initial finance law (`LFI`), in euros, negative for a "
            "deficit; missing if the law gives none. As published by the DGFiP, not "
            "net revenue minus net spending.",
            nullable=True,
        ),
        "executed_eur": euros_amount(
            "`Solde budgétaire` of the execution of the year, in euros; missing if none.",
            nullable=True,
        ),
        "gap_eur": euros_amount(
            "Executed minus voted, in euros; missing when an amount is missing.", nullable=True
        ),
        "source_id": _SOURCE,
    },
    strict=True,
    name="budget_balance_years",
)
BALANCE_YEARS_KEY = ("year",)

BALANCE_MONTHS_SCHEMA = pa.DataFrameSchema(
    {
        "year": YEAR_COLUMN,
        "month": pa.Column("int8", description="Month, 1 to 12."),
        "balance_from_january_eur": euros_amount(
            "TOTAL FROM JANUARY: `Solde budgétaire` from 1 January to the end of the month, in "
            "euros, as published; December is the total of the year. Do not add the months."
        ),
        "balance_of_month_eur": euros_amount(
            "FLOW OF THE MONTH: `Solde budgétaire` of this month alone, in euros: the total "
            "from January minus that of the month before (January: its own total). The months of "
            "a year add up to the total of December."
        ),
        "source_id": _SOURCE,
    },
    strict=True,
    name="budget_balance_months",
)
BALANCE_MONTHS_KEY = ("year", "month")


def _gap(voted: Decimal | None, other: Decimal | None) -> Decimal | None:
    return None if voted is None or other is None else other - voted


def _gap_pct(gap: Decimal | None, voted: Decimal | None) -> float | None:
    if gap is None or voted is None or voted == 0:
        return None
    return float(gap / abs(voted) * 100)


def one_source(*ids: str | None) -> str:
    """Return the one source id among `ids`, ignoring None; raise ValueError if not exactly one."""
    found = {i for i in ids if i is not None}
    if len(found) != 1:
        raise ValueError(f"the rows of one line come from several files: {sorted(found)}")
    return found.pop()


def vote_against_execution(texts: pd.DataFrame, labels: tuple[str, ...]) -> list[dict[str, Any]]:
    """Give `LFI` and `Exécution` of each year and label of `labels`, with the gap.

    Args:
        texts: The frame of `legislative_texts`.
        labels: The lines to keep.

    Returns:
        One dict for each year and label that one of the two texts gives; a text that gives no
        value leaves it None.

    Raises:
        ValueError: If a text gives two rows for a label and a year, or the two texts of a
            year come from two files.
    """
    kept = texts[
        texts["line_label"].isin(labels)
        & texts["legislative_text"].isin([VOTED_TEXT, EXECUTED_TEXT])
    ]
    if kept.duplicated(["year", "legislative_text", "line_label"]).any():
        raise ValueError("legislative_texts gives several rows for one year, text and line")
    found = {
        (int(r["year"]), r["line_label"], r["legislative_text"]): (r["amount_eur"], r["source_id"])
        for r in kept.to_dict("records")
    }
    rows = []
    for year, label in sorted({(y, label) for y, label, _ in found}):
        voted = found.get((year, label, VOTED_TEXT), (None, None))
        executed = found.get((year, label, EXECUTED_TEXT), (None, None))
        gap = _gap(voted[0], executed[0])
        rows.append(
            {
                "year": year,
                "line_label": label,
                "voted_eur": voted[0],
                "executed_eur": executed[0],
                "gap_eur": gap,
                "gap_pct": _gap_pct(gap, voted[0]),
                "source_id": one_source(voted[1], executed[1]),
            }
        )
    return rows


def lines_of_marked_totals(texts: pd.DataFrame) -> set[tuple[int, str]]:
    """Return the (year, label) of the lines of a total that `check_totals` marks.

    Only the texts that the revenue mart reads (`LFI` and `Exécution`) count. The lines of such a
    total do not add up to it, so at least one published value is wrong, and the check does not
    say which.
    """
    checked = check_totals(texts)
    marked = checked[
        checked["is_marked"] & checked["legislative_text"].isin([VOTED_TEXT, EXECUTED_TEXT])
    ]
    lines = {covered.label: covered.lines for covered in COVERED_TOTALS}
    return {
        (int(row["year"]), line)
        for row in marked.to_dict("records")
        for line in lines[row["total_label"]]
    }


def revenue_rows(texts: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `revenue_vote_execution`."""
    rows = vote_against_execution(texts, REVENUE_LABELS)
    doubtful = lines_of_marked_totals(texts)
    for row in rows:
        row["no_gap_reason"] = None
        if (
            (row["year"], row["line_label"]) in doubtful
            and row["voted_eur"] is not None
            and row["executed_eur"] is not None
        ):
            row.update(no_gap_reason=REASON_LINES_DIFFER, gap_eur=None, gap_pct=None)
        if (
            row["line_label"] == FONDS_LABEL
            and row["voted_eur"] == 0
            and row["executed_eur"] is not None
        ):
            row.update(no_gap_reason=REASON_NO_FORECAST, gap_eur=None, gap_pct=None)
    return pd.DataFrame(rows, columns=list(REVENUE_SCHEMA.columns)).astype({"year": "int16"})


def balance_year_rows(texts: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `budget_balance_years`."""
    rows = vote_against_execution(texts, (BALANCE,))
    return pd.DataFrame(rows, columns=list(BALANCE_YEARS_SCHEMA.columns)).astype({"year": "int16"})


def section_rows(lines: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `revenue_sections_vote_execution`.

    Args:
        lines: The frame of `state_revenue_lines`.

    Returns:
        The rows of levels 3 and 4 of each year that has both the `voted` and the `collected`
        stage. A level below 3 is left out, because its collected amount is 0 where the file
        gives none, and a gap on it would read as -100 %.

    Raises:
        ValueError: If two rows give one line and stage of a year.
    """
    stages = ("voted", "collected")
    years = set.intersection(
        *({int(y) for y in lines.loc[lines["stage"] == s, "year"]} for s in stages)
    )
    kept = lines[
        lines["year"].isin(years)
        & lines["hierarchy_level"].isin(SECTION_LEVELS)
        & lines["stage"].isin(stages)
    ]
    keys = ["year", "hierarchy_level", "category", "line_label", "stage"]
    if kept.duplicated(keys).any():
        raise ValueError("state_revenue_lines gives several rows for one line and stage")
    found = {
        (int(r["year"]), int(r["hierarchy_level"]), r["category"], r["line_label"], r["stage"]): r
        for r in kept.to_dict("records")
    }
    rows = []
    for year, level, category, label in sorted({k[:4] for k in found}):
        voted = found.get((year, level, category, label, "voted"))
        collected = found.get((year, level, category, label, "collected"))
        reason = None
        if voted is not None and collected is not None:
            if level == 3 and category == FONDS_CATEGORY:
                reason = REASON_FONDS
            elif (level, label) in LINE_18_ROWS:
                reason = REASON_LINE_18
        voted_eur = voted["amount_eur"] if voted is not None else None
        collected_eur = collected["amount_eur"] if collected is not None else None
        gap = None if reason else _gap(voted_eur, collected_eur)
        first = voted or collected or {}
        rows.append(
            {
                "year": year,
                "hierarchy_level": level,
                "category": category,
                "line_label": label,
                "line_code": None if pd.isna(first["line_code"]) else first["line_code"],
                "voted_eur": voted_eur,
                "collected_eur": collected_eur,
                "gap_eur": gap,
                "gap_pct": _gap_pct(gap, voted_eur),
                "no_gap_reason": reason,
                "voted_source_id": voted["source_id"] if voted is not None else None,
                "collected_source_id": collected["source_id"] if collected is not None else None,
            }
        )
    return pd.DataFrame(rows, columns=list(SECTIONS_SCHEMA.columns)).astype(
        {"year": "int16", "hierarchy_level": "int8"}
    )


def balance_month_rows(monthly: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `budget_balance_months`.

    Args:
        monthly: The frame of `state_monthly`; its amounts are cumulative from January.

    Returns:
        One row for each month of `Solde budgétaire`, with the total from January and the flow
        of the month (the difference with the month before).

    Raises:
        ValueError: If two rows give one month, or a year does not run from January with no
            month missing, because a flow would then span several months.
    """
    kept = monthly[monthly["line_label"] == BALANCE].sort_values(["year", "month"])
    if kept.duplicated(["year", "month"]).any():
        raise ValueError("state_monthly gives several Solde budgétaire rows for one month")
    rows = []
    for year, group in kept.groupby("year"):
        months = group["month"].astype(int).tolist()
        if months != list(range(1, len(months) + 1)):
            raise ValueError(f"state_monthly: the months of {year} are {months}, not January on")
        previous = Decimal(0)
        for r in group.to_dict("records"):
            rows.append(
                {
                    "year": int(group["year"].iloc[0]),
                    "month": int(r["month"]),
                    "balance_from_january_eur": r["amount_eur"],
                    "balance_of_month_eur": r["amount_eur"] - previous,
                    "source_id": r["source_id"],
                }
            )
            previous = r["amount_eur"]
    return pd.DataFrame(rows, columns=list(BALANCE_MONTHS_SCHEMA.columns)).astype(
        {"year": "int16", "month": "int8"}
    )


def check_rows(texts: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `legislative_totals_check`."""
    return check_totals(texts)[list(CHECK_COLUMNS)].astype({"year": "int16"})


def _builder(
    table: str,
    reads: TableRef,
    make: Callable[[pd.DataFrame], pd.DataFrame],
    schema: pa.DataFrameSchema,
    key: tuple[str, ...],
    max_rows: int,
    uses: tuple[str, ...] | None = None,
) -> Builder:
    """Return the builder of a mart that reads one table.

    `uses` declares the sources of that table that the mart uses (`Builder.uses_sources`); the
    marts with no `uses` keep the full list, which holds one source for each of them, so a
    declaration would change nothing.
    """

    def assemble(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
    ) -> pd.DataFrame:
        return make(tables[reads])

    return Builder(
        table,
        DATASET,
        (),
        assemble,
        schema=schema,
        key=key,
        max_rows=max_rows,
        reads=(reads,),
        uses_sources={} if uses is None else {reads: uses},
    )


def builders() -> list[Builder]:
    """Return the builders of the five marts (entry point of the package)."""
    return [
        _builder(
            "legislative_totals_check",
            TEXTS,
            check_rows,
            CHECK_SCHEMA,
            CHECK_KEY,
            max_rows=five_more_years(117, per_year=9),
        ),
        _builder(
            "revenue_vote_execution",
            TEXTS,
            revenue_rows,
            REVENUE_SCHEMA,
            REVENUE_KEY,
            max_rows=five_more_years(156, per_year=12),
        ),
        _builder(
            "revenue_sections_vote_execution",
            REVENUE_LINES,
            section_rows,
            SECTIONS_SCHEMA,
            SECTIONS_KEY,
            # The code names the one year of this mart, and one year has 23 rows: two years. A third
            # year is a change of the mart, so its author sets the limit again.
            max_rows=2 * 23,
            uses=(SECTIONS_SOURCE,),
        ),
        _builder(
            "budget_balance_years",
            TEXTS,
            balance_year_rows,
            BALANCE_YEARS_SCHEMA,
            BALANCE_YEARS_KEY,
            max_rows=five_more_years(13, per_year=1),
        ),
        _builder(
            "budget_balance_months",
            MONTHLY,
            balance_month_rows,
            BALANCE_MONTHS_SCHEMA,
            BALANCE_MONTHS_KEY,
            max_rows=five_more_years(166, per_year=12),
        ),
    ]
