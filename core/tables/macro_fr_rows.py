"""The row type of `macro_fr`, shared by the functions of its sources.

Each source of the table has a function that returns its rows as `Row`, with the month set for a
monthly series and `None` for a yearly one. `frame_of` turns the rows of every source into the
frame of the table, with the dtypes of the schema, once.
"""

from collections.abc import Iterable
from decimal import Decimal
from typing import NamedTuple

import pandas as pd

#: A value in billions (Mrd) to the unit `eur` of the table, which is euros.
BILLION = Decimal(10) ** 9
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
