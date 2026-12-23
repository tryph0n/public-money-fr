"""Annex budget (BA) parsing shared by the voted and the bill sources.

The five annex budget programmes (612, 613, 614, 623, 624) come in two shapes: a records dataset
(`annex_rows`, one record for each programme with `ae_titre_2`, `ae_autres_titres`,
`cp_titre_2`, `cp_autres_titres` and their totals) and a CSV file with a preamble
(`parse_annex_file`, the same columns by their file names). Both give `T2` from the title 2
columns and `other` from the other titles, check each row against its totals, and take the stage
as a parameter: `voted` for a finance law, `bill` for a bill. The modules of the vote and of the
bills import these functions from here and not from one another.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    PROGRAMME_CODE,
    BudgetRowError,
    budget_part_of_programme,
    is_empty,
    map_annex_rows,
)
from core.parse.numbers import parse_amount
from core.parse.pivot import PivotError, PivotFile, read_pivot
from core.parse.records import read_records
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


def check_programmes(
    table: pd.DataFrame,
    part: str,
    source_id: str,
    column: str = "programme",
    row_name: str | None = None,
) -> None:
    """Fail on a programme of another budget part than `part` (rule 2 of the model).

    Args:
        table: The rows, with the programme codes in `column`.
        part: The budget part that the codes must belong to.
        source_id: The manifest id of the file, for the message.
        column: The column of the programme code.
        row_name: The word that names the index of `table` (`line`, `record`), to add the
            places of the rows in the message; None names no place.

    Raises:
        BudgetRowError: If a code is of another part; the message lists them, and with
            `row_name` the places of the rows that hold them.
    """
    off = table[column].map(lambda code: budget_part_of_programme(code) != part)
    other = sorted(set(table.loc[off, column]))
    if other:
        places = f" ({row_name} {', '.join(map(str, table.index[off]))})" if row_name else ""
        raise BudgetRowError(f"{source_id}: programmes {other} are not of the part {part}{places}")


def check_programme_codes(table: pd.DataFrame, source_id: str) -> None:
    """Fail on a record whose programme is null, missing or not a three-digit code.

    Args:
        table: The records, indexed by their number (from 1), with the codes in `programme`.
        source_id: The manifest id of the dataset, for the message.

    Raises:
        BudgetRowError: If a record has a null programme, a record has no programme field (the
            column is missing when no record has one), or a code is not three digits; the
            message names the record.
    """
    if "programme" not in table.columns:
        first = f"record {table.index[0]}: " if len(table) else ""
        raise BudgetRowError(f"{source_id}: {first}no programme field in any record")
    for number, code in table["programme"].items():
        if is_empty(code) or not PROGRAMME_CODE.fullmatch(str(code)):
            raise BudgetRowError(
                f"{source_id}: record {number}: programme {code!r} is not a three-digit code"
            )


def records_off_annex_total(table: pd.DataFrame) -> list[int]:
    """List the annex records whose `total_ae` or `total_cp` is not the sum of its columns.

    Args:
        table: The records of an annex dataset read by `read_annex_records`.

    Returns:
        The record numbers (from 1) that have a total and differ.
    """
    off = []
    for number, (_, row) in enumerate(table.iterrows(), start=1):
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
    check_programme_codes(table, source_id)
    check_programmes(table, "BA", source_id, row_name="record")
    off = records_off_annex_total(table)
    if off:
        raise BudgetRowError(
            f"{source_id}: total differs from the sum of its columns in {len(off)} records, "
            f"first records {off[:5]}"
        )
    return map_annex_rows(
        table.assign(year=year, budget_part="BA"),
        year=year,
        stage=stage,
        source_id=source_id,
        year_column="year",
        programme_column="programme",
        part_column="budget_part",
        t2_column="ae_titre_2",
        t2_cp_column="cp_titre_2",
        other_ae_column="ae_autres_titres",
        other_cp_column="cp_autres_titres",
        programme_label_column=None,
        mission_code_column=None,
        mission_label_column="mission",
        row_name="record",
    )


def _cell(value: object, where: str) -> Decimal | None:
    return parse_amount(value, where) if isinstance(value, str) else None


def lines_off_total(
    rows: pd.DataFrame, totals: Mapping[str, tuple[str, str]], lines: Iterable[int]
) -> list[int]:
    """List the lines of a file whose total column is not the sum of its two columns.

    A total with an empty cell is not compared; an empty cell of a summand counts as 0. Amounts
    are compared exactly.

    Args:
        rows: The rows of the file, as text; the columns of `totals` must be in it.
        totals: For each total column, the two columns that it adds up.
        lines: The line number in the file of each row of `rows`, in order.

    Returns:
        The line numbers of the rows that differ; empty if all add up.

    Raises:
        AmountError: If a cell is not an exact amount (the message names the line and the column).
    """
    off = []
    for line, (_, row) in zip(lines, rows.iterrows(), strict=True):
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
    first = pivot.header_line + 1
    return lines_off_total(pivot.rows, TOTALS, range(first, first + len(pivot.rows)))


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
