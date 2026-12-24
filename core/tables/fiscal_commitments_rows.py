"""The row type of `fiscal_commitments`, shared by the functions of its sources.

Each source of the table has a function that returns its rows as `Row`; `frame_of` turns the rows
of every source into the frame of the table, with the dtypes of the schema, once.
"""

import datetime
from collections.abc import Iterable
from typing import NamedTuple

import pandas as pd


class Row(NamedTuple):
    """One row of `fiscal_commitments`: the columns of the table in their order."""

    commitment_type: str
    document: str
    document_date: datetime.date
    #: None for a row read from a file.
    reference: str | None
    entry_method: str
    target_year: int
    indicator: str
    value: float
    unit: str
    source_id: str


def frame_of(rows: Iterable[Row]) -> pd.DataFrame:
    """Build the frame of `fiscal_commitments` from the rows of every source.

    Args:
        rows: The rows of all the sources.

    Returns:
        The frame with the columns and dtypes of the schema of `fiscal_commitments`.
    """
    frame = pd.DataFrame(list(rows), columns=list(Row._fields))
    frame["target_year"] = frame["target_year"].astype("int16")
    frame["value"] = frame["value"].astype("float64")
    for column in (
        "commitment_type",
        "document",
        "reference",
        "entry_method",
        "indicator",
        "unit",
        "source_id",
    ):
        frame[column] = frame[column].astype("string")
    return frame
