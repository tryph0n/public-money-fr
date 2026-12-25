"""Parse amounts and codes of the State budget files.

An amount is read as an exact `Decimal`, never as a float. A text that is not an amount is an
error that names the text, so that a parser cannot turn it into a zero by accident.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from core.parse.decoding import normalise_line_ends, read_text, record_lines
from core.parse.errors import ParserLayoutError

SPACES = "   "

_PLAIN_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
_SCIENTIFIC = re.compile(r"^-?\d+([.,]\d+)?E[+-]?\d+$", re.IGNORECASE)
_FLOAT_CODE = re.compile(r"^(\d+)\.0+$")


class AmountError(ParserLayoutError):
    """A text is not an amount that can be read exactly."""


@dataclass(frozen=True)
class ScientificCell:
    """A cell written in scientific notation, which holds an approximate amount."""

    #: The line of the cell, counting LF bytes from the first line of the file.
    line: int
    #: The position of the column, counting from 0.
    column_index: int
    #: The name of the column, from the header; empty if the header does not name it.
    column: str
    #: The text of the cell, for example `1,07584E+11`.
    text: str


def is_scientific(text: str) -> bool:
    """Tell whether a text is an amount in scientific notation, such as `1,07584E+11`."""
    return bool(_SCIENTIFIC.match(text.strip()))


def scientific_value(text: str) -> Decimal:
    """Read an amount in scientific notation as the number that it writes.

    The value is the published one, rounded by the producer, not the exact amount:
    `1,37322E+11` gives 137322000000.

    Args:
        text: The text of one cell, for which `is_scientific` is true.

    Returns:
        The number that the text writes, with a decimal comma read as a point.

    Raises:
        AmountError: If the text is not in scientific notation.
    """
    if not is_scientific(text):
        raise AmountError(f"Not an amount in scientific notation: {text!r}")
    return Decimal(text.strip().replace(",", "."))


#: Largest absolute amount, in euros, that the `amount_eur` columns hold (18 digits, 2 decimals).
MAX_EUROS = Decimal(10) ** 16
_CENT = Decimal("0.01")


def to_euros(amounts: Iterable[Decimal], source_id: str) -> list[Decimal]:
    """Convert exact amounts to the values of an `amount_eur` column, rounding nothing.

    Args:
        amounts: The exact amounts that a parser read.
        source_id: Manifest id of the source file; the error message names it.

    Returns:
        The amounts as `Decimal` values with 2 decimals, which the schema of the euro columns
        accepts and which the writer stores as a Parquet `decimal128(18, 2)`.

    Raises:
        AmountError: If an amount has more than 2 decimals or does not fit 18 digits.
    """
    values = []
    for amount in amounts:
        if abs(amount) >= MAX_EUROS or amount != amount.quantize(_CENT):
            raise AmountError(
                f"{source_id}: amount {amount} has more than 2 decimals or more than 16 digits "
                "before the point; it cannot be stored as exact euros and cents"
            )
        values.append(amount.quantize(_CENT))
    return values


def round_to_cents(amount: Decimal) -> Decimal:
    """Round an exact amount to the cent, a half cent away from zero.

    The monthly budget files of the State show noise after the cents (`-80820222556,9801`), and
    one rule rounds them all: a value exactly half a cent off goes away from zero, so that
    `40011803823.145` gives 40011803823.15 and `-0.005` gives -0.01. Each change is at most half
    a cent. Use `parse_euro_amount` for a cell that must already be in cents.

    Args:
        amount: The exact amount, as `parse_amount` reads it.

    Returns:
        The amount with 2 decimals.
    """
    return amount.quantize(_CENT, rounding=ROUND_HALF_UP)


#: A workbook amount that is more than this far from a cent, in euros, is not an amount.
_WORKBOOK_NOISE = Decimal("0.001")


def workbook_cents(value: Any, where: str, scale: Decimal = Decimal(1)) -> Decimal:
    """Read a number cell of a workbook as euros and cents.

    The producers computed the workbooks with floats, so a cell shows noise after the cents (for
    example `608373092930.0499`): the amount is rounded to the cent, and refused if it is more
    than a thousandth of a euro from a cent.

    Args:
        value: The cell, as the workbook engine reads it.
        where: The place of the cell, which starts the message of an error.
        scale: The factor that gives euros from the unit of the cell (1 000 000 for millions).

    Returns:
        The amount in euros, with 2 decimals.

    Raises:
        AmountError: If the cell is not a number, the amount is not a cent amount, or it does
            not fit an `amount_eur` column.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise AmountError(f"{where}: {value!r} is not a number")
    exact = Decimal(repr(value)) * scale
    cents = exact.quantize(_CENT)
    if abs(exact - cents) > _WORKBOOK_NOISE:
        raise AmountError(f"{where}: {value!r} is not an amount in euros and cents")
    return to_euros([cents], where)[0]


def check_euros(amount: Decimal, where: str) -> Decimal:
    """Check that an amount can be stored as exact euros and cents, and return it as it is.

    Args:
        amount: The exact amount of one cell.
        where: The place of the cell, which starts the message of the error.

    Returns:
        `amount`, unchanged: the value is checked, its scale is not changed.

    Raises:
        AmountError: If the amount has more than 2 decimals or more than 16 digits before the
            point.
    """
    to_euros([amount], where)
    return amount


def parse_euro_amount(text: str, where: str) -> Decimal | None:
    """Parse the amount of a cell and check that it can be stored as exact euros and cents.

    Args:
        text: The text of one cell.
        where: The place of the cell (source or file, row or line, column), which starts the
            message of every error.

    Returns:
        The exact amount as `parse_amount` gives it (its value is checked, its scale is not
        changed), or None for an empty cell.

    Raises:
        AmountError: If the text is not an exact amount, or the amount has more than 2
            decimals or more than 16 digits before the point; the message starts with `where`.
    """
    amount = parse_amount(text, where)
    return None if amount is None else check_euros(amount, where)


def parse_amount(text: str, where: str | None = None) -> Decimal | None:
    """Parse an amount as written in the budget files.

    Spaces and non-breaking spaces (thousands separators) are removed, then a decimal comma
    becomes a point. `42 355 399` gives 42355399, `3397166072,6` gives 3397166072.6.

    Args:
        text: The text of one cell.
        where: The place of the cell (file or source, row, column), which starts the message
            of the error, so that a reader finds the cell. None gives the text of the cell only.

    Returns:
        The exact amount, or None if the cell is empty. An empty cell is not a zero, and the
        caller decides what it means.

    Raises:
        AmountError: If the text is not an exact amount. This covers a lone `-` (padded with
            spaces or not), which is neither an empty cell nor a number, and an amount in
            scientific notation, which has lost digits.
    """
    place = f"{where}: " if where else ""
    cleaned = text.translate(str.maketrans("", "", SPACES))
    if cleaned == "":
        return None
    if is_scientific(cleaned):
        raise AmountError(f"{place}Amount in scientific notation, not exact: {text!r}")
    cleaned = cleaned.replace(",", ".")
    if not _PLAIN_NUMBER.match(cleaned):
        raise AmountError(f"{place}Not an amount: {text!r}")
    return Decimal(cleaned)


def normalise_code(text: str) -> str:
    """Return a code as text, undoing the float form of a spreadsheet.

    `7.0` becomes `7` and `2020.0` becomes `2020`. Any other code is returned as it is, after
    its surrounding spaces are removed: `07` keeps its zero, `348-11` and `#N/A` stay text.

    Args:
        text: The text of one code cell.

    Returns:
        The code as text.
    """
    stripped = text.strip(SPACES)
    match = _FLOAT_CODE.match(stripped)
    return match.group(1) if match else stripped


def find_scientific_cells(source: bytes | Path, *, header_line: int = 1) -> list[ScientificCell]:
    """List every cell of a file that is in scientific notation.

    The 2023 files write an amount in at most 11 characters, so a large amount is rounded to
    six significant digits in scientific notation, without an error. The list gives the
    totals checks every cell that cannot be read exactly.

    Args:
        source: The bytes of the file, or the path to read them from.
        header_line: The line that holds the column names, counting from 1, as in
            `read_table`. The lines before it (the preamble) hold no amount and are not
            scanned.

    Returns:
        One entry per cell, in file order. The line counts LF bytes from the first line of
        the file, so a bare CR in a label does not shift it and the line points to the same
        line in the raw file whatever the header line is. A cell in a column that the header
        does not name has an empty column name.
    """
    text = normalise_line_ends(read_text(source))
    header: list[str] = []
    found: list[ScientificCell] = []
    for line, cells in record_lines(text, header_line):
        if line < header_line:
            continue
        if line == header_line:
            header = cells
            continue
        found.extend(
            ScientificCell(line, index, header[index] if index < len(header) else "", cell)
            for index, cell in enumerate(cells)
            if is_scientific(cell)
        )
    return found
