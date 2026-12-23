"""Parser of the voted 2015 to 2017 files by action and title (generation G2).

Each finance law has three files, one for each budget part (budget général, special accounts,
loan accounts). A file has a preamble that gives the year and the budget part, and one row for
each programme, action and title with the bill (`AEPLF`, `CPPLF`), the amendments (`AEAMT`,
`CPAMT`) and the vote (`AELF`, `CPLF`), and the vote of the year before (`AELF 2015`, `CPLF
2015` in 2016). `parse_voted_file` loads the year of the file. `parse_voted_year_before` loads
the vote of the year before, the only source of voted 2015. `core.parse.pivot` reads the file
and maps the rows.
"""

from dataclasses import replace
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError
from core.parse.pivot import (
    PARTS,
    VOTED_COLUMNS,
    PivotFile,
    expected_year,
    pivot_rows,
    previous_year_columns,
    read_pivot,
    rows_off_vote,
)
from core.sources.manifest import Source
from core.tables.annex import check_programmes

CHANGES = (
    "The files give one row for each programme, action and title. Rows are summed to year, "
    "part, programme, title group, stage and credit type: title 2 gives T2 and the other "
    "titles give other. AEPLF and CPPLF give bill, AEAMT and CPAMT give amendments, AELF and "
    "CPLF give voted; each row is checked against bill plus amendments equal to voted, and a "
    "difference fails. The columns of the year before give voted of that year, from the 2016 "
    "files of the budget général and the CCF only, because of the gap of the CAS file. Source "
    "gap (Direction du budget, file LFI2016-CAS-Action_Titre.csv): the file has no row for "
    "programme 762, so its columns of the year before are not those of the law. A 0 in AEAMT "
    "or CPAMT gives an amendment of 0 and a negative amendment is kept. Source gap (Direction "
    "du budget, the files of this source): they give the mission as a label, with no code. "
    "Amounts are as published."
)
YEAR_BEFORE_PARTS = ("BG", "CCF")


def _read_voted(path: Path, source: Source) -> PivotFile:
    pivot = read_pivot(path, expected_year(source, source.last_year))
    if pivot.budget_part not in PARTS:
        raise BudgetRowError(f"{path.name}: budget part {pivot.budget_part!r}, expected {PARTS}")
    check_programmes(pivot.rows, pivot.budget_part, source.id, row_name="line")
    return pivot


def parse_voted_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse one voted file of 2016 or 2017.

    Args:
        path: The file (one budget part).
        source: The manifest entry of the file (`voted-2016` or `voted-2017`); its last year
            is the finance-law year that the preamble must give (the entry of 2016 also
            covers 2015, which the columns of the year before hold).

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        PivotError: As `read_pivot` (wrong year, unknown part, amount in scientific notation),
            or a column is missing or the column of the year before is not the year before.
        BudgetRowError: If the file holds no budget part among BG, CAS and CCF, a programme
            code is of another part, a title is not 1 to 7 (the message names it), or a row's
            bill plus amendments is not its vote (the message gives the lines).
        AmountError: If a cell is not an exact amount.
    """
    pivot = _read_voted(path, source)
    previous_year_columns(pivot, source.last_year)
    off = rows_off_vote(pivot)
    if off:
        raise BudgetRowError(
            f"{path.name}: bill plus amendments differs from the vote on {len(off)} lines, "
            f"first lines {off[:5]}"
        )
    return pivot_rows(
        pivot,
        source_id=source.id,
        amount_columns=VOTED_COLUMNS,
        title_column="titre",
    )


def parse_voted_year_before(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse the vote of the year before in a voted file (voted 2015 from the 2016 files).

    The columns `AELF 2015` and `CPLF 2015` give `voted` of 2015 in AE and in CP. The vote of
    the year before has no bill and no amendments.

    Args:
        path: The file of the budget général or of the CCF.
        source: The manifest entry of the file (`voted-2016`); the year before its last year
            must be inside its years.

    Returns:
        The rows of `state_budget_lines`, with the year before, and the label frame.

    Raises:
        PivotError: As `parse_voted_file`, or the year before is outside the entry.
        BudgetRowError: As `parse_voted_file`, or the budget part is the CAS, whose file lacks
            programme 762 and so does not give the vote of the year before.
        AmountError: If a cell is not an exact amount.
    """
    year_before = source.last_year - 1
    expected_year(source, year_before)
    pivot = _read_voted(path, source)
    if pivot.budget_part not in YEAR_BEFORE_PARTS:
        raise BudgetRowError(
            f"{path.name}: budget part {pivot.budget_part!r}, the year before is loaded for "
            f"{YEAR_BEFORE_PARTS} only (the CAS file lacks programme 762)"
        )
    return pivot_rows(
        replace(pivot, year=year_before),
        source_id=source.id,
        amount_columns=previous_year_columns(pivot, source.last_year),
        title_column="titre",
    )
