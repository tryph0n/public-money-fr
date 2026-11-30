"""Parser of the execution 2015 and 2016 files by mission (generation G2).

Each year has six files of the settlement law (PLR), one for each budget part (budget général,
special accounts, loan accounts) and credit type (AE, CP). A file has a preamble that gives the
year and the budget part, the credit type on the line above the header, and one row for each
programme and action with a column for each title (`T1` to `T7`; the columns differ from file
to file) and `Total général`. `core.parse.pivot` reads the file and maps the rows.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError
from core.parse.pivot import (
    CREDIT_TYPES,
    expected_year,
    pivot_rows,
    read_pivot,
    rows_off_total,
    title_cells_to_long,
)
from core.sources.manifest import Source

STAGE = "executed"
PARTS = ("BG", "CAS", "CCF")

CHANGES = (
    "The files give one row for each programme and action, with a column for each title. Rows "
    "are summed to year, part, programme, title group and credit type: title 2 gives T2 and the "
    "other titles give other. An empty title cell gives no row, a published 0 gives a row of 0 "
    "and a negative amount is kept. The column Total général is not loaded; each row is checked "
    "against it and a difference fails. The mission is a label, with no code. Amounts are as "
    "published."
)


def parse_execution_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse one execution file of 2015 or 2016.

    Args:
        path: The file (one budget part and one credit type).
        source: The manifest entry of the file (`plr-2015-execution` or `execution-2016`); its
            year is the year that the preamble must give.

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        PivotError: As `read_pivot` (wrong year, unknown part, amount in scientific notation).
        BudgetRowError: If the file holds no budget part among BG, CAS and CCF or no credit
            type, a title column is not 1 to 7 (the message names it), or a row has a
            `Total général` that is not the sum of its title cells (the message gives the
            lines).
        AmountError: If a cell is not an exact amount.
    """
    pivot = read_pivot(path, expected_year(source))
    if pivot.budget_part not in PARTS:
        raise BudgetRowError(f"{path.name}: budget part {pivot.budget_part!r}, expected {PARTS}")
    if pivot.credit_type not in CREDIT_TYPES:
        raise BudgetRowError(f"{path.name}: no credit type AE or CP above the header")
    off = rows_off_total(pivot)
    if off:
        raise BudgetRowError(
            f"{path.name}: Total général differs from the sum of the titles on {len(off)} "
            f"lines, first lines {off[:5]}"
        )
    return pivot_rows(
        title_cells_to_long(pivot),
        source_id=source.id,
        amount_columns={"amount": (STAGE, pivot.credit_type)},
        title_column="title",
        programme_label_column="libellé programme",
    )
