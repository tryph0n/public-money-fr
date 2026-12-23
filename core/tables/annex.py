"""Annex budget (BA) parsing shared by the voted and the bill sources.

The five annex budget programmes (612, 613, 614, 623, 624) come in two shapes: a records dataset
(`annex_rows`, one record for each programme with `ae_titre_2`, `ae_autres_titres`,
`cp_titre_2`, `cp_autres_titres` and their totals) and a CSV file with a preamble
(`parse_annex_file`, the same columns by their file names). Both give `T2` from the title 2
columns and `other` from the other titles, check each row against its totals, and take the stage
as a parameter: `voted` for a finance law, `bill` for a bill. The modules of the vote and of the
bills import these functions from here and not from one another.
"""

from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BudgetRowError,
    check_programmes,
    map_annex_rows,
)
from core.parse.numbers import parse_amount
from core.parse.pivot import PivotError, read_pivot
from core.parse.records import read_records
from core.parse.workbook import is_empty
from core.sources.manifest import Source

PART = "BA"
ANNEX_FIELDS = ("ae_titre_2", "ae_autres_titres", "cp_titre_2", "cp_autres_titres")
ANNEX_TOTALS = {
    "total_ae": ("ae_titre_2", "ae_autres_titres"),
    "total_cp": ("cp_titre_2", "cp_autres_titres"),
}
#: For each total column of a file, the two columns that it adds up, in lower case.
TOTALS = {
    "total ae": ("ae titre 2", "ae autres titres"),
    "total cp": ("cp titre 2", "cp autres titres"),
}


def read_annex_records(path: Path, source_id: str) -> pd.DataFrame:
    """Read the records of an annex budget dataset (amounts exact, programme code as text).

    Only the fields that the annex budget code reads are checked as amounts: the four credit
    fields and the two totals.

    Args:
        path: The `records.json` file written by the fetcher.
        source_id: The manifest id of the dataset.

    Returns:
        The records as a frame.

    Raises:
        RecordsError: If a number has an exponent or an amount is not exact (the message names
            the record and the field).
    """
    return read_records(
        path,
        source_id,
        amount_fields=(*ANNEX_FIELDS, *ANNEX_TOTALS),
        code_fields=("programme",),
    )


def records_off_annex_total(table: pd.DataFrame) -> list[int]:
    """List the annex records whose `total_ae` or `total_cp` is not the sum of its columns.

    Args:
        table: The records of an annex dataset read by `read_annex_records`.

    Returns:
        The record numbers (the index of `table`) that have a total and differ.
    """
    off = []
    for number, row in zip(table.index.tolist(), table.to_dict("records"), strict=True):
        for total, columns in ANNEX_TOTALS.items():
            if is_empty(row[total]):
                continue
            if (
                sum((row[name] for name in columns if not is_empty(row[name])), Decimal(0))
                != row[total]
            ):
                off.append(number)
                break
    return off


def annex_rows(
    table: pd.DataFrame, *, source_id: str, year: int, stage: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Turn the records of an annex budget dataset into rows of one stage (part `BA`).

    Each record gives `T2` from `ae_titre_2` and `cp_titre_2`, and `other` from
    `ae_autres_titres` and `cp_autres_titres`. An empty cell gives no row.

    Args:
        table: The records read by `read_annex_records`.
        source_id: Manifest id of the dataset.
        year: The year of the dataset.
        stage: The stage that the amounts give (`voted` for a finance law, `bill` for a bill).

    Returns:
        The rows of `state_budget_lines` and the label frame (mission label from `mission`,
        no programme label).

    Raises:
        BudgetRowError: If a programme code is null, missing or not three digits (the message
            names the record), a programme is not of an annex budget, or a record is not its total.
    """
    return map_annex_step(
        table.assign(year=year, budget_part="BA"),
        source_id=source_id,
        year=year,
        stage=stage,
        row_name="record",
        off_total=records_off_annex_total,
        year_column="year",
        programme_column="programme",
        part_column="budget_part",
        t2_column="ae_titre_2",
        t2_cp_column="cp_titre_2",
        other_ae_column="ae_autres_titres",
        other_cp_column="cp_autres_titres",
        mission_label_column="mission",
    )


def map_annex_step(
    table: pd.DataFrame,
    *,
    source_id: str,
    year: int,
    stage: str,
    row_name: str,
    off_total: Callable[[pd.DataFrame], list[int]],
    year_column: str,
    programme_column: str,
    part_column: str,
    t2_column: str,
    other_ae_column: str,
    other_cp_column: str,
    t2_cp_column: str | None = None,
    mission_label_column: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Check the annex rows of a file and map them to `state_budget_lines` rows.

    The steps are, in this order: the programme codes (three digits, of an annex budget), each
    row against its totals, then `map_annex_rows`. Every annex file goes through them: the
    records dataset, the 2019 bill file and the files with a preamble (`parse_annex_file`)
    differ only by their column names and by the noun of a row, so a file with two faults
    gives the programme error first. The message of a bad total starts with the source id and
    names the number and the places of the rows.

    Args:
        table: The annex rows, with the year and the part columns.
        source_id: Manifest id of the file.
        year: The year of the manifest entry.
        stage: The stage that the amounts give.
        row_name: The word that names the index of `table` in an error (`record`, `line`).
        off_total: Gives the index labels of the rows whose total is not the sum of its columns.
        year_column: The column that holds the year of each row.
        programme_column: The column of the programme code.
        part_column: The column of the budget part.
        t2_column: The column of title 2 (in AE and CP, or in AE only).
        other_ae_column: The column of the other titles in AE.
        other_cp_column: The column of the other titles in CP.
        t2_cp_column: The column of title 2 in CP, if it is not `t2_column`.
        mission_label_column: The column of the mission label, if any.

    Returns:
        The budget rows and the label frame (no programme label).

    Raises:
        BudgetRowError: If a programme code is null or not three digits, a programme is not of
            an annex budget, or a row is not its total; the message names the source id and the rows
            (the build adds the file name).
        AmountError: If a text amount is not an exact amount, or has more than 2 decimals.
    """
    check_programmes(table, PART, source_id, programme_column, row_name=row_name)
    off = off_total(table)
    if off:
        raise BudgetRowError(
            f"{source_id}: total differs from the sum of its columns in {len(off)} {row_name}s, "
            f"first {row_name}s {off[:5]}"
        )
    return map_annex_rows(
        table,
        year=year,
        stage=stage,
        source_id=source_id,
        year_column=year_column,
        programme_column=programme_column,
        part_column=part_column,
        t2_column=t2_column,
        t2_cp_column=t2_cp_column,
        other_ae_column=other_ae_column,
        other_cp_column=other_cp_column,
        programme_label_column=None,
        mission_code_column=None,
        mission_label_column=mission_label_column,
        row_name=row_name,
    )


def _cell(value: object, where: str) -> Decimal | None:
    return parse_amount(value, where) if isinstance(value, str) else None


def lines_off_total(rows: pd.DataFrame, totals: Mapping[str, tuple[str, str]]) -> list[int]:
    """List the lines of a file whose total column is not the sum of its two columns.

    A total with an empty cell is not compared; an empty cell of a summand counts as 0. Amounts
    are compared exactly.

    Args:
        rows: The rows of the file, as text, indexed by their line in the file; the columns of
            `totals` must be in it.
        totals: For each total column, the two columns that it adds up.

    Returns:
        The line numbers of the rows that differ; empty if all add up.

    Raises:
        AmountError: If a cell is not an exact amount (the message names the line and the column).
    """
    off = []
    for line, (_, row) in zip(rows.index.to_list(), rows.iterrows(), strict=True):
        for total, pair in totals.items():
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


def rows_off_annex_total(rows: pd.DataFrame) -> list[int]:
    """List the lines whose `Total AE` or `Total CP` is not the sum of its two columns.

    A total with an empty cell is not compared; an empty cell of a summand counts as 0. Amounts
    are compared exactly.

    Args:
        rows: The rows of an annex budget file, as `read_pivot` gives them.

    Returns:
        The line numbers of the file, from 1, of the rows that differ; empty if all add up.

    Raises:
        PivotError: If a column of `TOTALS` is missing.
        AmountError: If a cell is not an exact amount (the message names the line and the column).
    """
    names = [name for total, pair in TOTALS.items() for name in (total, *pair)]
    missing = [name for name in names if name not in rows.columns]
    if missing:
        raise PivotError(f"no column {missing} in the header")
    return lines_off_total(rows, TOTALS)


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
            budget, or a row's `Total AE` or `Total CP` is not the sum of its columns. The
            steps after the preamble are those of `map_annex_step`: the message of a bad
            programme or total names the source id and the lines; the build adds the file
            name.
        AmountError: If a cell is not an exact amount.
    """
    pivot = read_pivot(path, year)
    if pivot.budget_part != PART:
        raise BudgetRowError(f"{path.name}: budget part {pivot.budget_part!r}, expected {PART!r}")
    return map_annex_step(
        pivot.rows.assign(year=pivot.year, budget_part=PART),
        source_id=source.id,
        year=pivot.year,
        stage=stage,
        row_name="line",
        off_total=rows_off_annex_total,
        year_column="year",
        programme_column="programme",
        part_column="budget_part",
        t2_column="ae titre 2",
        t2_cp_column="cp titre 2",
        other_ae_column="ae autres titres",
        other_cp_column="cp autres titres",
        mission_label_column="mission",
    )
