"""Builder of `fiscal_commitments`: what each stability programme planned for France.

The build refuses two builders of one table in one dataset, so this module holds the one builder of
the table. Each source adds a function that returns its rows as `Row`
(`core.tables.fiscal_commitments_rows`), and `assemble` joins them: the workbook of the European
Commission (`core.tables.fiscal_commitments_scp`), downloaded by hand, is the first, and the
fourteen programmes, the plan of 2024 and its two progress reports, typed by hand
(`core.tables.fiscal_commitments_typed`), the second, the six programming laws
(`core.tables.fiscal_commitments_laws`), typed by hand, the third, and the thirteen initial finance
laws of 2014 to 2026 (`core.tables.fiscal_commitments_finance_laws`), typed by hand, the fourth.
Every source is of the kind `manual`: `extract` writes its rows, from the workbook or from a typed
file, and the build reads the committed rows. A source that comes later adds one call to `assemble`,
its source ids to `SOURCE_IDS`, its frames to `manual_frames` and its change notes to `CHANGES`.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.sources.manifest import Source
from core.tables.build import Builder
from core.tables.fiscal_commitments_finance_laws import SOURCE_IDS as FINANCE_LAW_IDS
from core.tables.fiscal_commitments_finance_laws import finance_law_frames, finance_law_rows
from core.tables.fiscal_commitments_laws import SOURCE_IDS as LAW_IDS
from core.tables.fiscal_commitments_laws import law_frames, law_rows
from core.tables.fiscal_commitments_rows import frame_of
from core.tables.fiscal_commitments_scp import CHANGES as SCP_CHANGES
from core.tables.fiscal_commitments_scp import SOURCE_ID as SCP_ID
from core.tables.fiscal_commitments_scp import scp_frames, scp_rows
from core.tables.fiscal_commitments_typed import SOURCE_IDS as TYPED_IDS
from core.tables.fiscal_commitments_typed import typed_frames, typed_rows

TABLE = "fiscal_commitments"
DATASET = "core"
SOURCE_IDS = (SCP_ID, *TYPED_IDS, *LAW_IDS, *FINANCE_LAW_IDS)
CHANGES: dict[str, str] = {**SCP_CHANGES}


def assemble(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    """Join the rows of every source of the table.

    Args:
        files: The committed rows of each source, by source id.
        sources: The sources by id.

    Returns:
        The rows of `fiscal_commitments`, with the dtypes of the schema.

    Raises:
        ValueError: If a source breaks a rule of its reader.
    """
    return frame_of(
        [
            *scp_rows(files),
            *typed_rows(files),
            *law_rows(files),
            *finance_law_rows(files),
        ]
    )


def builders() -> list[Builder]:
    """Return the builder of `fiscal_commitments` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            SOURCE_IDS,
            assemble,
            changes=CHANGES,
            manual_frames=(*scp_frames(), *typed_frames(), *law_frames(), *finance_law_frames()),
        )
    ]
