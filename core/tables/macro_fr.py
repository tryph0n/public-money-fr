"""Builder of `macro_fr`: the macro-economic series of France, one function for each source.

The build refuses two builders of one table in one dataset, so this module holds the one builder
of the table. Each source adds a function that returns its rows as `Row`
(`core.tables.macro_fr_rows`), and `assemble` joins them: AMECO (`core.tables.macro_fr_ameco`) is
the first, Insee (`core.tables.macro_fr_insee`, and its two workbooks by sub-sector in
`core.tables.macro_fr_insee_sectors`) the second and Eurostat (`core.tables.macro_fr_eurostat`)
the third. A source that comes later adds one
call to `assemble`, its source ids to `SOURCE_IDS` and its change notes to `CHANGES`.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.sources.manifest import Source
from core.tables.build import Builder
from core.tables.macro_fr_ameco import AMECO_IDS, ameco_rows
from core.tables.macro_fr_ameco import CHANGES as AMECO_CHANGES
from core.tables.macro_fr_eurostat import CHANGES as EUROSTAT_CHANGES
from core.tables.macro_fr_eurostat import EUROSTAT_IDS, long_term_rate_rows
from core.tables.macro_fr_insee import CHANGES as INSEE_CHANGES
from core.tables.macro_fr_insee import INSEE_IDS, net_debt_rows, state_debt_rows
from core.tables.macro_fr_insee_sectors import CHANGES as INSEE_SECTOR_CHANGES
from core.tables.macro_fr_insee_sectors import INSEE_SECTOR_IDS, insee_sector_rows, manual_frames
from core.tables.macro_fr_rows import frame_of

TABLE = "macro_fr"
DATASET = "core"
SOURCE_IDS = (*AMECO_IDS, *INSEE_IDS, *INSEE_SECTOR_IDS, *EUROSTAT_IDS)
CHANGES: dict[str, str] = {
    **AMECO_CHANGES,
    **INSEE_CHANGES,
    **INSEE_SECTOR_CHANGES,
    **EUROSTAT_CHANGES,
}


def assemble(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    """Join the rows of every source of the table.

    Args:
        files: The local files of each source, by source id.
        sources: The sources by id.

    Returns:
        The rows of `macro_fr`, with the dtypes of the schema.

    Raises:
        ValueError: If a source breaks a rule of its reader (`BuildError` is one); the message
            names the source.
    """
    return frame_of(
        [
            *ameco_rows(files, sources),
            *net_debt_rows(files, sources),
            *state_debt_rows(files, sources),
            *insee_sector_rows(files),
            *long_term_rate_rows(files, sources),
        ]
    )


def builders() -> list[Builder]:
    """Return the builder of `macro_fr` (entry point of the package)."""
    return [
        Builder(
            TABLE, DATASET, SOURCE_IDS, assemble, changes=CHANGES, manual_frames=manual_frames()
        )
    ]
