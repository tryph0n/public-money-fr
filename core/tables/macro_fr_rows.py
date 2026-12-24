"""The row type of `macro_fr`, shared by the functions of its sources.

Each source of the table has a function that returns its rows as `Row`, with the month set for a
monthly series and `None` for a yearly one. `frame_of` turns the rows of every source into the
frame of the table, with the dtypes of the schema, once. `monthly_rows` makes the rows of one
monthly series of a file read by periods, so that the sources of monthly series share it.
"""

from collections.abc import Iterable
from decimal import Decimal
from typing import NamedTuple

import pandas as pd

from core.parse.numbers import parse_amount
from core.sources.periods import PeriodRow, PeriodsRead
from core.tables.build import BuildError

#: A value in billions (Mrd) to the unit `eur` of the table, which is euros.
BILLION = Decimal(10) ** 9
#: A value in millions to the unit `eur` of the table.
MILLION = Decimal(10) ** 6
#: The sector of general government in ESA 2010.
GENERAL_GOVERNMENT = "S13"


class Row(NamedTuple):
    """One row of `macro_fr`: the columns of the table in their order."""

    year: int
    month: int | None
    indicator: str
    sector: str | None
    value: float
    unit: str
    is_forecast: bool
    source_id: str


def frame_of(rows: Iterable[Row]) -> pd.DataFrame:
    """Build the frame of `macro_fr` from the rows of every source.

    Args:
        rows: The rows of all the sources.

    Returns:
        The frame with the columns and dtypes of the schema of `macro_fr`.
    """
    frame = pd.DataFrame(list(rows), columns=list(Row._fields))
    frame["year"] = frame["year"].astype("int16")
    frame["month"] = frame["month"].astype("Int8")
    for column in ("indicator", "sector", "unit", "source_id"):
        frame[column] = frame[column].astype("string")
    return frame


def period_amount(cell: str, where: str) -> Decimal:
    """Parse the cell of one period of a series read by periods.

    Args:
        cell: The text of the observation.
        where: The place of the cell (source id and period), which starts the message of an error.

    Returns:
        The exact amount.

    Raises:
        BuildError: If the cell is empty; the message starts with `where`. `parse_amount` raises
            `AmountError` for a text that is not a number.
    """
    amount = parse_amount(cell, where)
    if amount is None:
        raise BuildError(f"{where}: the value is empty")
    return amount


def monthly_rows(
    read: PeriodsRead,
    line: PeriodRow,
    *,
    indicator: str,
    sector: str | None,
    unit: str,
    factor: Decimal,
    source_id: str,
) -> list[Row]:
    """Make the rows of one monthly series of a file read by periods, one for each month.

    Args:
        read: What the form of the file read, up to `last_update.through`.
        line: The line of the series.
        indicator: The indicator of the rows.
        sector: The sector of the rows, or None for a series with no sector.
        unit: The unit of the rows.
        factor: The number that turns a value of the file into the unit of the table.
        source_id: The source id of the rows; it starts the message of an error.

    Returns:
        One row for each month with an observation, `is_forecast` false.

    Raises:
        BuildError: If an observation is empty or not a number; the message gives the source and
            the month.
    """
    rows = []
    for period, cell in zip(read.periods, line.values, strict=True):
        if cell is None:
            continue
        amount = period_amount(cell, f"{source_id}: {period}")
        year, month = period.split("-")
        rows.append(
            Row(
                int(year),
                int(month),
                indicator,
                sector,
                float(amount * factor),
                unit,
                False,
                source_id,
            )
        )
    return rows
