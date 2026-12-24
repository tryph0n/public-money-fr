"""Parser of the staff files with one row for each programme and one column of ETPT.

`parse_staff_file` reads the files and the records of any stage (voted, bill, executed) from
the layout of a `StaffFile`: the columns or fields that give the year, the budget part, the
programme and the ETPT, and the stage. The voted files of 2018 to 2022
(`core.tables.voted_staff_one_column`), the bill files (`core.tables.bill_staff`) and the
executed file of 2017 and records of 2018 (`core.tables.executed_staff`) use it. The row rules
are those of `core.tables.staff_rows.staff_row`.
"""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.markdown import join_spaces
from core.parse.decoding import read_table_by_line
from core.parse.numbers import parse_amount
from core.parse.records import read_records
from core.tables.staff_rows import StaffFileError, require_fields, staff_frame, staff_row

#: The word that a phase cell of a layout with `year_in_phase` starts with.
BILL_PHASE = "PLF"


@dataclass(frozen=True)
class StaffFile:
    """The layout of one staff file.

    Column names are compared with each run of whitespace joined into one space and none at
    the ends, because the 2018 file has a leading space (` AE HORS T2 LFI 2018`) and the header
    cells of the executed file of 2017 hold line breaks.
    """

    file_name: str
    year_column: str
    budget_column: str
    programme_column: str
    etpt_column: str
    #: The columns that the file holds and that are not loaded, for the change note.
    not_loaded: str
    stage: str = "voted"
    #: Whether the year cell holds a phase and the year (`PLF 2019`): the year is its last word.
    year_in_phase: bool = False

    @property
    def is_records(self) -> bool:
        """Whether the file is the `records.json` export of a portal, with fields as columns."""
        return self.file_name == RECORDS_FILE


def _etpt(cell: Any, where: str) -> Decimal | None:
    """Give the ETPT of a cell of a file (text) or of a field of the records (`Decimal` or null)."""
    if isinstance(cell, str):
        return parse_amount(cell, where)
    return None if pd.isna(cell) else cell


def _cell_year(cell: Any, layout: StaffFile, where: str) -> Any:
    """Give the year of a year cell: the cell, or the year of its phase (`PLF 2019`).

    Raises:
        StaffFileError: If the layout holds the year in a phase and the cell is not the word
            `PLF` and a year (the message names `where`).
    """
    if layout.year_in_phase and isinstance(cell, str):
        words = cell.split()
        if len(words) != 2 or words[0] != BILL_PHASE or not words[1].isdigit():
            raise StaffFileError(f"{where}: phase {cell!r}, expected {BILL_PHASE} and a year")
        return words[1]
    return cell


def parse_staff_file(path: Path, layout: StaffFile, year: int, source_id: str) -> pd.DataFrame:
    """Parse one staff file, or the records of a source, with one column or field of ETPT.

    Args:
        path: The file, or the `records.json` of a layout that names it.
        layout: Its layout.
        year: The finance-law year that the year column must give.
        source_id: The manifest id, named in the errors.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` (that of the
        layout) and `fte` (a `Decimal`). An empty ETPT cell gives no row.

    Raises:
        StaffFileError: If a column or field of the layout is missing, a phase cell is not `PLF`
            and a year (layout with `year_in_phase`), or a row with an ETPT value gives another
            year or is not of the general or an annex budget. The message names the source and the
            line of a file or the record.
        BudgetRowError: If the budget column of such a row has an unknown value, or its
            programme code is not three digits.
        AmountError: If a cell is not an exact amount (the message names the source, the line
            and the column).
        RecordsError: If a field of the records has an exponent or is not an exact amount.
    """
    where = source_id
    wanted = [
        layout.year_column,
        layout.budget_column,
        layout.programme_column,
        layout.etpt_column,
    ]
    if layout.is_records:
        table = read_records(
            path,
            where,
            amount_fields=[layout.etpt_column],
            code_fields=[layout.programme_column],
        )
        require_fields(table, where, wanted)
    else:
        table = read_table_by_line(path)
        table.columns = [join_spaces(name) for name in table.columns]
        missing = [name for name in wanted if name not in table.columns]
        if missing:
            raise StaffFileError(f"{where}: no column {missing} in the header")
    place = "record" if layout.is_records else "line"
    rows = []
    for position, row in table.iterrows():
        here = f"{where}: {place} {position}"
        parsed = staff_row(
            here,
            year,
            layout.stage,
            _cell_year(row[layout.year_column], layout, here),
            row[layout.budget_column],
            row[layout.programme_column],
            _etpt(row[layout.etpt_column], f"{here}, column {layout.etpt_column!r}"),
        )
        rows.append(parsed)
    return staff_frame(rows)
