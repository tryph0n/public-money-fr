"""The row rules that every parser of staff files shares.

A parser reads the cells of its file and gives each one to `staff_row`: a cell with no value
gives no row, a cell with a value must give the expected year and a budget part of the general
budget or an annex budget, and the programme code goes through `normalise_code` and must have
three digits. The stage is a parameter, so the voted, the bill, the amendments and the
executed staff use the same rules.
"""

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

import pandas as pd

from core.parse.budget_rows import (
    budget_part_at,
    check_programme_code,
    exact_cell_amount,
)
from core.parse.errors import ParserLayoutError
from core.parse.numbers import normalise_code
from core.parse.workbook import is_empty

PARTS = ("BG", "BA")
COLUMNS = ["year", "budget_part", "programme_code", "stage", "fte"]
#: The digits that a spreadsheet shows for a number, and so the digits that a cell holds.
SHOWN_DIGITS = 15


class StaffFileError(ParserLayoutError):
    """A staff file or record breaks a rule of the staff parsers."""


def source_kind(is_records: bool) -> str:
    """Give `field` for the records of a portal and `column` for a file with columns."""
    return "field" if is_records else "column"


def one_row_sentence(subject: str, verb: str = "has") -> str:
    """Give the sentence that says a file has one row for each programme.

    Args:
        subject: What has the rows, as the note words it (`The file`, `The records file`).
        verb: `has`, or `have` for a plural subject (`The records`).
    """
    return f"{subject} {verb} one row for each programme, so nothing is summed."


def empty_value_sentence(cell: str) -> str:
    """Give the sentence on an empty value and a 0; `cell` is `cell` or `field`."""
    return f"An empty {cell} gives no row and a 0 gives a row of 0."


def not_loaded_note(stage: str, kind: str, column: str, not_loaded: str) -> str:
    """Give the first sentences that the change notes of the staff files share.

    Args:
        stage: The stage that the column or field gives.
        kind: `column` or `field`.
        column: The name of the column or field.
        not_loaded: What the file holds and is not loaded.
    """
    return (
        f"Project choices: the {kind} '{column}' gives {stage}, and {not_loaded} are not loaded, "
        "because the table is by programme and the nomenclature tables hold the codes and "
        "labels. "
    )


def staff_row(
    where: str,
    year: int,
    stage: str,
    cell_year: Any,
    budget: Any,
    programme: Any,
    fte: Decimal | None,
) -> dict[str, Any] | None:
    """Give the row of one cell of staff, or `None` when the cell has no value.

    Args:
        where: The place of the cell (file name, record number), named in the errors.
        year: The year that the row must give.
        stage: The stage of the row.
        cell_year: The year as the file gives it.
        budget: The budget part as the file gives it (a label or a code).
        programme: The programme code as the file gives it.
        fte: The ETPT, or `None` for an empty cell.

    Returns:
        The row with the columns of `COLUMNS`, or `None` for an empty cell.

    Raises:
        StaffFileError: If a cell with a value gives another year or a part that is not `BG`
            or `BA`.
        BudgetRowError: If the budget of such a cell has an unknown value, or its programme
            code is not three digits (the message starts with `where`).
    """
    if fte is None:
        return None
    if normalise_code(str(cell_year)) != str(year):
        raise StaffFileError(f"{where}: year {cell_year}, expected {year}")
    part = budget_part_at(budget, where)
    if part not in PARTS:
        raise StaffFileError(f"{where}: budget part {part} with an ETPT value")
    code = programme if is_empty(programme) else normalise_code(str(programme))
    check_programme_code(code, where)
    return {
        "year": year,
        "budget_part": part,
        "programme_code": code,
        "stage": stage,
        "fte": fte,
    }


def staff_frame(rows: Iterable[dict[str, Any] | None]) -> pd.DataFrame:
    """Join the rows of `staff_row` (`None` gives no row) into the frame of a parser."""
    return pd.DataFrame([row for row in rows if row is not None], columns=COLUMNS).astype(
        {"fte": object}
    )


def staff_cell_amount(value: Any, where: str) -> Decimal | None:
    """Read an ETPT cell of a workbook as the value that the spreadsheet shows.

    A float cell is read with `SHOWN_DIGITS` significant digits, so `4113.8099999999995`
    gives `4113.81`: the workbook computed the value with floats, and the cell shows the
    rounded one. Other cells are read as `exact_cell_amount` does.

    Args:
        value: The cell as the engine returns it.
        where: The place of the cell, named in the errors.

    Returns:
        The amount, or `None` for an empty cell.

    Raises:
        BudgetRowError: If a number has an exponent.
        AmountError: If a text cell is not an exact amount.
    """
    if isinstance(value, float):
        value = float(f"{value:.{SHOWN_DIGITS}g}")
    return exact_cell_amount(value, where)


def vote_problem(where: str, bill: Any, amendments: Any, voted: Any) -> str | None:
    """Describe why the vote of a record cannot be taken as bill plus amendments, if so.

    Args:
        where: The place of the record, named in the message.
        bill: The ETPT of the bill, or `None` when empty.
        amendments: The ETPT of the amendments, or `None` when empty.
        voted: The ETPT of the voted law, or `None` when empty.

    Returns:
        The message, or `None` when the three values are empty (the record gives no row) or
        the bill plus the amendments equals the voted law.
    """
    if bill is None and amendments is None and voted is None:
        return None
    if None in (bill, amendments, voted):
        return (
            f"{where}: bill {bill}, amendments {amendments}, voted {voted}: the check "
            "bill plus amendments equals voted cannot run on an empty value"
        )
    if bill + amendments != voted:
        return f"{where}: bill {bill} plus amendments {amendments} is not voted {voted}"
    return None


def require_fields(table: pd.DataFrame, source_id: str, names: Iterable[str]) -> None:
    """Stop when a parser needs a field that the records do not have.

    Raises:
        StaffFileError: If a name is not a column of the table; the message names the source.
    """
    missing = [name for name in names if name not in table.columns]
    if missing:
        raise StaffFileError(f"{source_id}: no field {missing} in the records")
