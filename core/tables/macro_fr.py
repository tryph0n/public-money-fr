"""Builder of `macro_fr`: the macro-economic series of France, one function for each source.

The build refuses two builders of one table in one dataset, so this module holds the one builder
of the table. Each source adds a function that returns its rows as the columns of the table, and
`assemble` joins them: AMECO (`core.tables.macro_fr_ameco`) is the first. A source that comes
later adds its function to `assemble`, its source ids to `SOURCE_IDS` and its change notes to
`CHANGES`.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.sources.manifest import Source
from core.tables.build import Builder, BuildError
from core.tables.macro_fr_ameco import AMECO_IDS, ameco_rows
from core.tables.macro_fr_ameco import CHANGES as AMECO_CHANGES

TABLE = "macro_fr"
DATASET = "core"
SOURCE_IDS = (*AMECO_IDS,)
CHANGES: dict[str, str] = {**AMECO_CHANGES}


def assemble(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    """Join the rows of every source of the table.

    Args:
        files: The local files of each source, by source id.
        sources: The sources by id.

    Returns:
        The rows of `macro_fr`, with the dtypes of the schema; `month` is null for the yearly
        series.

    Raises:
        BuildError: If a source breaks a rule of its reader; the message names the source.
    """
    try:
        frame = ameco_rows(files, sources)
    except ValueError as error:
        raise BuildError(str(error)) from error
    frame.insert(1, "month", pd.Series(pd.NA, index=frame.index, dtype="Int8"))
    frame["year"] = frame["year"].astype("int16")
    for column in ("indicator", "sector", "unit", "source_id"):
        frame[column] = frame[column].astype("string")
    return frame


def builders() -> list[Builder]:
    """Return the builder of `macro_fr` (entry point of the package)."""
    return [Builder(TABLE, DATASET, SOURCE_IDS, assemble, changes=CHANGES)]
