"""Read the pivot exports of generation G2 (State budget files of 2013 to 2018).

Every G2 file starts with a preamble, then a header whose first cell is `Mission`. The layout
of each kind of file is in the page "State budget model" of the docs. The reader gives the
year, the budget part, the credit type, the header line and the rows of one file, and the
shared steps that the parsers need: the year to expect, the title group, the mapping of rows
to `state_budget_lines` rows and to the label frame (the five kinds of the budget files), and the
option to drop total rows (the staff parser of 2016 and 2017).
"""

import re
from collections.abc import Collection
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BUDGET_PART_VALUES,
    BudgetRowError,
    check_programme_codes,
    find_year_before_column,
    map_budget_rows,
    title_group_of,
)
from core.parse.decoding import normalise_line_ends, read_preamble, read_table_by_line, read_text
from core.parse.errors import ParserLayoutError
from core.parse.numbers import find_scientific_cells, parse_amount
from core.sources.manifest import Source
from core.tables.schemas import BUDGET_PARTS

CREDIT_TYPES = ("AE", "CP")
PARTS = ("BG", "CAS", "CCF")
#: The amount columns of a voted file of the finance-law year, with their `(stage, credit_type)`.
VOTED_COLUMNS = {
    "aeplf": ("bill", "AE"),
    "cpplf": ("bill", "CP"),
    "aeamt": ("amendments", "AE"),
    "cpamt": ("amendments", "CP"),
    "aelf": ("voted", "AE"),
    "cplf": ("voted", "CP"),
}
PREAMBLE_LINES = 10
#: The budget part of each label of the line `Type budget`; None for a file of several parts.
_PART_OF_LABEL = {label.casefold(): part for label, part in BUDGET_PART_VALUES.items()} | {
    "all": None,
    "comptes spéciaux et comptes de concours financiers": None,
}
_YEAR_COLUMN = "year"
_TITLE_COLUMN = re.compile(r"t\d+")
TOTAL_COLUMN = "total général"


class PivotError(ParserLayoutError):
    """A G2 file breaks a rule of the reader."""


@dataclass(frozen=True)
class PivotFile:
    """One G2 file as read."""

    #: The name of the file, for the messages of the parsers.
    name: str
    #: The year of the preamble line `Gestion`.
    year: int
    #: `BG`, `CAS`, `CCF` or `BA`; None where the line `Type budget` says `All` or names the
    #: special accounts and the loan accounts together.
    budget_part: str | None
    #: `AE` or `CP` where the line above the header starts with it, else None.
    credit_type: str | None
    #: The line of the header, counting from 1, for `find_scientific_cells`.
    header_line: int
    #: The data rows as text, with the column names stripped and in lower case and the
    #: programme code stripped. An empty cell is missing. The empty columns at the end of a
    #: line and the lines with no cell at the end of the file are dropped. The index is the
    #: line of each row in the file, from 1, so that an error names the line.
    rows: pd.DataFrame


def expected_year(source: Source, year: int | None = None) -> int:
    """Give the year that a file of a manifest entry must have.

    Args:
        source: The manifest entry of the file.
        year: The year that the parser passes. It is required when the entry covers more
            than one year (the voted 2016 entry covers 2015 and 2016).

    Returns:
        The year of the entry, or `year`.

    Raises:
        PivotError: If the entry covers several years and no year is passed, or the year is
            outside the years of the entry.
    """
    if year is None:
        if source.first_year != source.last_year:
            raise PivotError(
                f"{source.id}: the entry covers {source.first_year} to {source.last_year}, "
                "so the parser must pass the year"
            )
        return source.first_year
    if not source.first_year <= year <= source.last_year:
        raise PivotError(
            f"{source.id}: year {year} is outside {source.first_year} to {source.last_year}"
        )
    return year


def _header_line(lines: list[str], name: str) -> int:
    for number, line in enumerate(lines[:PREAMBLE_LINES], start=1):
        if line.split(";")[0].strip().casefold() == "mission":
            return number
    raise PivotError(f"{name}: no header line (first cell `Mission`) in the first lines")


def read_pivot(path: Path, year: int, *, drop_totals: bool = False) -> PivotFile:
    """Read a G2 file.

    Args:
        path: The file, in Windows-1252 and separated by `;`.
        year: The year that the file must have (see `expected_year`).
        drop_totals: Drop the total rows, which have no programme and a mission cell that
            starts with `Total` (the staff files have them). Default: a total row fails.

    Returns:
        The file as a `PivotFile`.

    Raises:
        PivotError: If the preamble year is not `year` (the message names both), the budget
            part label is unknown, an amount cell is in scientific notation (the message
            names the file, the line and the column), a column name comes twice in the header
            (the message names the file and the names), the header has no column `Programme`,
            or a data row has a programme code that is not three digits (a total row, unless
            `drop_totals`; the message names the file and the line).

    The raw header cells are compared, not the names that the reader gives: `pandas` renames
    the second of two equal names (`ETPLF 2015` becomes `ETPLF 2015.1`), so a repeated column
    would no longer match the pattern of its family and no later check would see it.
    """
    name = path.name
    preamble = read_preamble(path)
    if preamble.year != year:
        raise PivotError(f"{name}: the file says year {preamble.year}, expected {year}")
    label = preamble.budget_part.strip().casefold()
    if label not in _PART_OF_LABEL:
        raise PivotError(f"{name}: unknown budget part {preamble.budget_part!r}")
    lines = normalise_line_ends(read_text(path)).split("\n")
    header_line = _header_line(lines, name)
    for cell in find_scientific_cells(path, header_line=header_line):
        raise PivotError(
            f"{name}: line {cell.line}, column {cell.column!r}: amount in scientific notation "
            f"({cell.text}), the file changed and the amount lost digits"
        )
    cells = [cell.strip().casefold() for cell in lines[header_line - 1].split(";")]
    repeated = sorted({cell for cell in cells if cell and cells.count(cell) > 1})
    if repeated:
        raise PivotError(f"{name}: column names that come twice in the header: {repeated}")
    above = lines[header_line - 2].split(";")[0].strip().upper() if header_line > 1 else ""
    rows = read_table_by_line(path, header_line=header_line, na_values=("",))
    rows = rows.rename(columns=lambda column: column.strip().casefold())
    rows = rows.loc[:, ~rows.columns.str.startswith("unnamed:")]
    if "programme" not in rows.columns:
        raise PivotError(f"{name}: no column ['programme'] in the header")
    rows["programme"] = rows["programme"].str.strip()
    is_total = (
        rows["programme"].fillna("").eq("")
        & rows["mission"].fillna("").str.strip().str.casefold().str.startswith("total")
        if drop_totals
        else pd.Series(False, index=rows.index)
    )
    try:
        check_programme_codes(rows.loc[~is_total, ["programme"]].fillna(""), name, row_name="line")
    except BudgetRowError as error:
        raise PivotError(f"{error} (a total row?)") from error
    return PivotFile(
        name=name,
        year=preamble.year,
        budget_part=_PART_OF_LABEL[label],
        credit_type=above if above in CREDIT_TYPES else None,
        header_line=header_line,
        rows=rows[~is_total],
    )


def pivot_title_group(title_code: str) -> str:
    """Map a title code of a G2 file to a title group: `2` is `T2`, `1` and `3` to `7` are `other`.

    Args:
        title_code: The code, for example `2`.

    Returns:
        `T2` or `other`.

    Raises:
        BudgetRowError: If the code is empty or is not 1 to 7.
    """
    group = title_group_of(title_code)
    if group == "unsplit":
        raise BudgetRowError(f"Unknown title code: {title_code!r}")
    return group


def pivot_rows(
    pivot: PivotFile,
    *,
    source_id: str,
    amount_columns: dict[str, tuple[str, str]],
    title_column: str | None = None,
    category_column: str | None = None,
    programme_label_column: str | None = None,
    part: str | None = None,
    allowed_parts: Collection[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Map the rows of a G2 file to `state_budget_lines` rows and to the label frame.

    The amounts are summed to year, part, programme, title group, stage and credit type. The
    mission label is the `mission` column, with no mission code.

    Args:
        pivot: The file, from `read_pivot`.
        source_id: The manifest id.
        amount_columns: For each amount column (lower case), its `(stage, credit_type)`.
        title_column: The column of the title code, if the file has one.
        category_column: The column of the category code, for a file with no title column:
            the first digit of the category gives the title (rule 3).
        programme_label_column: The column of the programme label, if the file has one.
        part: The budget part, for a file whose preamble says `All`.
        allowed_parts: For a file whose preamble says `All` and with no `part`, the parts that
            the file holds: the part of each programme comes from its code (rule 2), and a
            code of another part fails.

    Returns:
        The budget rows and the label frame.

    Raises:
        BudgetRowError: As `map_budget_rows`, or if the preamble says `All` and neither `part`
            nor `allowed_parts` is given.
    """
    if title_column is not None:
        for line, code in pivot.rows[title_column].items():
            try:
                pivot_title_group(code)
            except BudgetRowError as error:
                raise BudgetRowError(f"{source_id}: line {line}: {error}") from error
    budget_part = pivot.budget_part or part
    if budget_part is None and allowed_parts is None:
        raise BudgetRowError(f"{source_id}: the preamble says All, the parser must pass the part")
    return map_budget_rows(
        pivot.rows.assign(**{_YEAR_COLUMN: pivot.year}),
        year=pivot.year,
        source_id=source_id,
        year_column=_YEAR_COLUMN,
        programme_column="programme",
        amount_columns=amount_columns,
        part=budget_part,
        allowed_parts=allowed_parts if allowed_parts is not None else BUDGET_PARTS,
        title_column=title_column,
        category_column=category_column,
        programme_label_column=programme_label_column,
        mission_label_column="mission",
        row_name="line",
    )


def _title_columns(pivot: PivotFile) -> list[str]:
    titles = [name for name in pivot.rows.columns if _TITLE_COLUMN.fullmatch(name)]
    if not titles:
        raise PivotError("no title column (T1 to T7) in the header")
    return titles


def _cell(value: object, where: str) -> Decimal:
    """Read an amount cell; an empty cell is 0. `where` starts the message of an error."""
    return (parse_amount(value, where) if isinstance(value, str) else None) or Decimal(0)


def _where(pivot: PivotFile, line: int, column: str) -> str:
    """Name the file, the line and the column of a cell of a data row."""
    return f"{pivot.name}: line {line}, column {column!r}"


def title_cells_to_long(pivot: PivotFile) -> PivotFile:
    """Reshape the title columns `T1` to `T7` of an execution file to one title column.

    Args:
        pivot: A file whose header has a column for each title (the columns of the 2013 to 2016
            execution files, which differ from file to file).

    Returns:
        The file with one row for each row and title column, in the columns `title` (`1` to
        `7`, the column name without its `t`) and `amount` (the cell as text, or missing),
        and the other columns unchanged. Use `title` as the `title_column` and `amount` as the
        amount column of `pivot_rows`; a title that is not 1 to 7 fails there and is named.

    Raises:
        PivotError: If the file has no column named `T` and a number.
    """
    titles = _title_columns(pivot)
    long = pivot.rows.melt(
        id_vars=[name for name in pivot.rows.columns if name not in titles],
        value_vars=titles,
        var_name="title",
        value_name="amount",
        ignore_index=False,
    )
    return replace(pivot, rows=long.assign(title=long["title"].str[1:]))


def rows_off_total(pivot: PivotFile) -> list[int]:
    """List the lines of an execution file whose `Total général` is not the sum of its titles.

    An empty total is 0. Amounts are compared exactly.

    Args:
        pivot: The file as read by `read_pivot`, before `title_cells_to_long`.

    Returns:
        The line numbers of the file, from 1, of the rows that differ; empty if all add up.

    Raises:
        PivotError: If the file has no title column.
        AmountError: If a cell is not an exact amount; the message names the file, the line and
            the column.
    """
    titles = _title_columns(pivot)
    off = []
    for line, (_, row) in zip(pivot.rows.index, pivot.rows.iterrows(), strict=True):
        cells = [_cell(row[name], _where(pivot, line, name)) for name in titles]
        if sum(cells, Decimal(0)) != _cell(row[TOTAL_COLUMN], _where(pivot, line, TOTAL_COLUMN)):
            off.append(line)
    return off


def year_before_column(pivot: PivotFile, field: str, year: int) -> str:
    """Find the column `<field> <year - 1>` of a G2 file (`AELF 2015`, `ETPLF 2015`).

    Args:
        pivot: A file as read by `read_pivot`.
        field: The name of the field, in lower case (`aelf`, `cplf`, `etplf`).
        year: The finance-law year of the file.

    Returns:
        The name of the column, in lower case.

    Raises:
        PivotError: If the file has no column `<field> <year>` or has more than one (the message
            names the file and the columns found), or its year is not `year - 1`, because a
            wrong file must not load under another year.
    """
    return find_year_before_column(
        pivot.rows.columns, field, year, separator=" ", source=pivot.name, error=PivotError
    )


def previous_year_columns(pivot: PivotFile, year: int) -> dict[str, tuple[str, str]]:
    """Find the vote columns of the year before in a voted file (`AELF 2015`, `CPLF 2015`).

    Args:
        pivot: A voted file as read by `read_pivot`.
        year: The finance-law year of the file.

    Returns:
        The AE and CP column, each with `("voted", credit type)`, for `pivot_rows`.

    Raises:
        PivotError: As `year_before_column` for `aelf` and `cplf`.
    """
    return {
        year_before_column(pivot, field, year): ("voted", credit)
        for field, credit in (("aelf", "AE"), ("cplf", "CP"))
    }


def rows_off_vote(pivot: PivotFile) -> list[int]:
    """List the lines of a voted file whose bill plus amendments is not the vote.

    The check is made in AE and in CP. A credit type with an empty cell is not compared.
    Amounts are compared exactly.

    Args:
        pivot: A voted file as read by `read_pivot`.

    Returns:
        The line numbers of the file, from 1, of the rows that differ; empty if all add up.

    Raises:
        PivotError: If a column of `VOTED_COLUMNS` is missing.
        AmountError: If a cell is not an exact amount; the message names the file, the line and
            the column.
    """
    missing = [name for name in VOTED_COLUMNS if name not in pivot.rows.columns]
    if missing:
        raise PivotError(f"no column {missing} in the header")
    off = []
    for line, (_, row) in zip(pivot.rows.index, pivot.rows.iterrows(), strict=True):
        for credit in CREDIT_TYPES:
            names = [f"{credit.lower()}{suffix}" for suffix in ("plf", "amt", "lf")]
            if any(not isinstance(row[name], str) for name in names):
                continue
            bill, amendments, voted = (
                _cell(row[name], _where(pivot, line, name)) for name in names
            )
            if bill + amendments != voted:
                off.append(line)
                break
    return off
