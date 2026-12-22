"""Parser of the voted 2016 and 2017 annex budget files (generation G2).

Each finance law has one file of the annex budgets, `LFI<year>-T2_HT2-BA-Programme.csv`, with a
preamble that gives the year and the part `Budgets annexes`, and one row for each programme
with the credits of title 2 and of the other titles, in AE and in CP, and their totals. The
column `Ministère` is not loaded. `core.parse.pivot` reads the file and
`core.parse.budget_rows.map_annex_rows` maps the rows.
"""

from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError, map_annex_rows
from core.parse.numbers import parse_amount
from core.parse.pivot import PivotError, PivotFile, expected_year, read_pivot
from core.sources.manifest import Source
from core.tables.voted_2010_2014 import check_programmes

PART = "BA"
#: For each total column, the two columns that it adds up, in lower case.
TOTALS = {
    "total ae": ("ae titre 2", "ae autres titres"),
    "total cp": ("cp titre 2", "cp autres titres"),
}

CHANGES = (
    "The files give one row for each programme with the credits of title 2 and of the other "
    "titles, in AE and in CP. Each row gives T2 from AE Titre 2 and CP Titre 2, and other from "
    "AE Autres titres and CP Autres titres; all are voted. Total AE and Total CP are not loaded: "
    "each row is checked against the sum of its two columns, and a difference fails. A 0 gives a "
    "row of 0 and an empty cell gives no row. The column Ministère is not loaded. Amounts are "
    "as published."
)


def _cell(value: object, where: str) -> Decimal | None:
    return parse_amount(value, where) if isinstance(value, str) else None


def rows_off_annex_total(pivot: PivotFile) -> list[int]:
    """List the lines whose `Total AE` or `Total CP` is not the sum of its two columns.

    A total with an empty cell is not compared; an empty cell of a summand counts as 0. Amounts
    are compared exactly.

    Args:
        pivot: The annex budget file as read by `read_pivot`.

    Returns:
        The line numbers of the file, from 1, of the rows that differ; empty if all add up.

    Raises:
        PivotError: If a column of `TOTALS` is missing.
        AmountError: If a cell is not an exact amount (the message names the line and the column).
    """
    names = [name for total, pair in TOTALS.items() for name in (total, *pair)]
    missing = [name for name in names if name not in pivot.rows.columns]
    if missing:
        raise PivotError(f"no column {missing} in the header")
    off = []
    for position, (_, row) in enumerate(pivot.rows.iterrows()):
        line = pivot.header_line + 1 + position
        for total, pair in TOTALS.items():
            expected = _cell(row[total], f"line {line}, column {total!r}")
            if expected is None:
                continue
            added = sum(
                (_cell(row[name], f"line {line}, column {name!r}") or Decimal(0) for name in pair),
                Decimal(0),
            )
            if added != expected:
                off.append(line)
                break
    return off


def parse_annex_file(
    path: Path, source: Source, *, year: int, stage: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse an annex budget file by programme, title 2 and other titles, of one stage.

    Args:
        path: The file.
        source: The manifest entry of the file.
        year: The year that the preamble must give.
        stage: The stage of the amounts (`voted` for a finance law, `bill` for a bill).

    Returns:
        The rows of `state_budget_lines` (part `BA`) and the label frame.

    Raises:
        PivotError: As `read_pivot` (wrong year, unknown part, amount in scientific notation),
            or a column is missing.
        BudgetRowError: If the preamble part is not `BA`, a programme is not of an annex
            budget, or a row's `Total AE` or `Total CP` is not the sum of its columns (the
            message names the file and the lines).
        AmountError: If a cell is not an exact amount.
    """
    pivot = read_pivot(path, year)
    if pivot.budget_part != PART:
        raise BudgetRowError(f"{path.name}: budget part {pivot.budget_part!r}, expected {PART!r}")
    off = rows_off_annex_total(pivot)
    if off:
        raise BudgetRowError(
            f"{path.name}: total differs from the sum of its columns on {len(off)} lines, "
            f"first lines {off[:5]}"
        )
    check_programmes(pivot.rows, PART, source.id)
    return map_annex_rows(
        pivot.rows.assign(year=pivot.year, budget_part=PART),
        year=pivot.year,
        stage=stage,
        source_id=source.id,
        year_column="year",
        programme_column="programme",
        part_column="budget_part",
        t2_column="ae titre 2",
        t2_cp_column="cp titre 2",
        other_ae_column="ae autres titres",
        other_cp_column="cp autres titres",
        programme_label_column=None,
        mission_code_column=None,
        mission_label_column="mission",
    )


def parse_voted_annex_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse the annex budget file of the voted 2016 or 2017.

    Args:
        path: The file.
        source: The manifest entry of the file (`voted-2016` or `voted-2017`); its last year
            is the finance-law year that the preamble must give (the entry of 2016 also
            covers 2015, which this file does not hold).

    Returns:
        The rows of `state_budget_lines` (stage `voted`, part `BA`) and the label frame.

    Raises:
        PivotError: As `parse_annex_file`.
        BudgetRowError: As `parse_annex_file`.
        AmountError: If a cell is not an exact amount.
    """
    return parse_annex_file(
        path, source, year=expected_year(source, source.last_year), stage="voted"
    )
