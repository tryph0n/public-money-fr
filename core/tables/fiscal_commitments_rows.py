"""The row type of `fiscal_commitments`, shared by the functions of its sources.

Each source of the table has a function that returns its rows as `Row`; `frame_of` turns the rows
of every source into the frame of the table, with the dtypes of the schema, once. The sources whose
values are typed by hand (the programmes, the plan and its reports, the laws) read their committed
rows with `committed_rows` and declare their typed files with `committed_frames`.
"""

import datetime
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from core.tables.manual import ManualFrame, read_rows, rows_file_name, typed_frame

TABLE = "fiscal_commitments"
PLACE_COLUMN = "reference"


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


def committed_frames(source_ids: tuple[str, ...]) -> tuple[ManualFrame, ...]:
    """Declare the typed file of each document of `source_ids` (`Builder.manual_frames`)."""
    return tuple(typed_frame(source_id, TABLE, PLACE_COLUMN) for source_id in source_ids)


def committed_rows(files: Mapping[str, list[Path]], source_ids: tuple[str, ...]) -> list[Row]:
    """Read the committed rows of typed documents as `Row`.

    Args:
        files: The local files of each source, by source id; for a manual source, the committed
            rows that `build` gives.
        source_ids: The documents to read.

    Returns:
        The rows of every document, in the order of `source_ids`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
    """
    rows: list[Row] = []
    for source_id in source_ids:
        (path,) = [p for p in files[source_id] if p.name == rows_file_name(TABLE)]
        frame = read_rows(path, TABLE)
        rows.extend(Row(*record) for record in frame[list(Row._fields)].itertuples(index=False))
    return rows
