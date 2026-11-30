"""Parser of the voted 2016 and 2017 files by action and title (generation G2).

Each finance law has three files, one for each budget part (budget général, special accounts,
loan accounts). A file has a preamble that gives the year and the budget part, and one row for
each programme, action and title with the bill (`AEPLF`, `CPPLF`), the amendments (`AEAMT`,
`CPAMT`) and the vote (`AELF`, `CPLF`), and the vote of the year before (`AELF 2015`, `CPLF
2015` in 2016), which this parser does not load. `core.parse.pivot` reads the file and maps
the rows.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError
from core.parse.pivot import (
    PARTS,
    VOTED_COLUMNS,
    expected_year,
    pivot_rows,
    previous_year_columns,
    read_pivot,
    rows_off_vote,
)
from core.sources.manifest import Source
from core.tables.voted_2010_2014 import check_programmes

CHANGES = (
    "The files give one row for each programme, action and title. Rows are summed to year, "
    "part, programme, title group, stage and credit type: title 2 gives T2 and the other "
    "titles give other. AEPLF and CPPLF give bill, AEAMT and CPAMT give amendments, AELF and "
    "CPLF give voted; each row is checked against bill plus amendments equal to voted, and a "
    "difference fails. The columns of the year before are not loaded. A 0 in AEAMT or CPAMT "
    "gives an amendment of 0 and a negative amendment is kept. The mission is a label, with "
    "no code. Amounts are as published."
)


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
    year = source.last_year
    pivot = read_pivot(path, expected_year(source, year))
    if pivot.budget_part not in PARTS:
        raise BudgetRowError(f"{path.name}: budget part {pivot.budget_part!r}, expected {PARTS}")
    previous_year_columns(pivot, year)
    off = rows_off_vote(pivot)
    if off:
        raise BudgetRowError(
            f"{path.name}: bill plus amendments differs from the vote on {len(off)} lines, "
            f"first lines {off[:5]}"
        )
    check_programmes(pivot.rows, pivot.budget_part, source.id)
    return pivot_rows(
        pivot,
        source_id=source.id,
        amount_columns=VOTED_COLUMNS,
        title_column="titre",
    )
