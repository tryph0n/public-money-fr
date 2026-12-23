"""Builder of `state_employment`: the State staff in ETPT by programme, year and stage.

Each source of staff files has a parser that returns its rows at the grain of its files, with
the columns `year`, `budget_part`, `programme_code`, `stage` and `fte` (a `Decimal`), and a change
note. `SOURCES` lists them by source id. To add the files of other years, a part adds its
parser module and one entry to `SOURCES`; the build step below does not change. It sums the
rows by programme and stage (the table is by programme), sets the `source_id` and leaves the
check of the key to `write_table`, so two sources for the same year, budget part, programme and
stage fail the build.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.sources.manifest import Source
from core.tables import (
    bill_staff,
    executed_staff,
    rap_synthese,
    voted_staff_2016_2017,
    voted_staff_2023,
    voted_staff_one_column,
    voted_staff_records,
)
from core.tables.build import Builder, naming_file
from core.tables.manual import ManualFrame, read_rows, rows_file_name

logger = logging.getLogger(__name__)

TABLE = "state_employment"
DATASET = "core"
SUM_KEY = ["year", "budget_part", "programme_code", "stage"]


@dataclass(frozen=True)
class StaffSource:
    """How to read one source of staff files, and what the code changes in its data."""

    #: Gets the manifest entry and the local files by file name; returns the rows at the grain
    #: of the files.
    load: Callable[[Source, Mapping[str, Path]], pd.DataFrame]
    #: The change note of the source (`Builder.changes`).
    changes: str


def load_committed(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Read the committed rows of a manual source (the refresh runner has no raw file).

    Args:
        source: The manifest entry.
        paths: The committed files that builders declare for the source, by file name.

    Returns:
        The rows of the file `state_employment.jsonl`, with the columns of the table.
    """
    path = paths[rows_file_name(TABLE)]
    with naming_file(path):
        return read_rows(path, TABLE)


SOURCES: dict[str, StaffSource] = {
    "voted-2016": StaffSource(
        voted_staff_2016_2017.load_staff, voted_staff_2016_2017.changes(2016)
    ),
    "voted-2017": StaffSource(
        voted_staff_2016_2017.load_staff, voted_staff_2016_2017.changes(2017)
    ),
    "voted-2018": StaffSource(
        voted_staff_one_column.load_staff, voted_staff_one_column.changes(2018)
    ),
    "voted-2019-staff": StaffSource(
        voted_staff_one_column.load_staff, voted_staff_one_column.changes(2019)
    ),
    "voted-2020": StaffSource(
        voted_staff_one_column.load_staff, voted_staff_one_column.changes(2020)
    ),
    "voted-2021": StaffSource(
        voted_staff_one_column.load_staff, voted_staff_one_column.changes(2021)
    ),
    "voted-2022": StaffSource(
        voted_staff_one_column.load_staff, voted_staff_one_column.changes(2022)
    ),
    "voted-2023-staff": StaffSource(voted_staff_2023.load_staff, voted_staff_2023.CHANGES),
    **{
        source_id: StaffSource(
            voted_staff_records.load_staff,
            voted_staff_records.changes(source_id),
        )
        for source_id in voted_staff_records.FILES
    },
    **{
        source_id: StaffSource(bill_staff.load_staff, bill_staff.changes(year))
        for year, source_id in bill_staff.SOURCE_IDS.items()
    },
    "execution-2017": StaffSource(executed_staff.load_staff, executed_staff.changes(2017)),
    "execution-2018-staff": StaffSource(executed_staff.load_staff, executed_staff.changes(2018)),
    "execution-2019": StaffSource(executed_staff.load_staff, executed_staff.changes(2019)),
    "execution-2020": StaffSource(executed_staff.load_staff, executed_staff.changes(2020)),
    **{
        source_id: StaffSource(load_committed, rap_synthese.EMPLOYMENT_CHANGES[source_id])
        for source_id in rap_synthese.STAFF_YEARS
    },
}


def assemble(files: Mapping[str, list[Path]], manifest: Mapping[str, Source]) -> pd.DataFrame:
    """Read each source, sum its rows by programme and stage, and join them.

    Args:
        files: The local files of each source, by source id.
        manifest: The sources by id.

    Returns:
        The rows of `state_employment`, with the dtypes of the schema.
    """
    parts = []
    for source_id, paths in files.items():
        rows = SOURCES[source_id].load(manifest[source_id], {path.name: path for path in paths})
        summed = rows.groupby(SUM_KEY, as_index=False, dropna=False).agg(fte=("fte", "sum"))
        logger.info("%s: %d rows", source_id, len(summed))
        parts.append(summed.assign(source_id=source_id))
    table = pd.concat(parts, ignore_index=True)
    return table.astype({"year": "int16", "fte": "float64"})


def builders() -> list[Builder]:
    """Return the builder of `state_employment` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            tuple(SOURCES),
            assemble,
            changes={source_id: source.changes for source_id, source in SOURCES.items()},
            manual_frames=tuple(
                ManualFrame(source_id, TABLE, rap_synthese.employment_parser(source_id))
                for source_id in rap_synthese.STAFF_YEARS
            ),
        )
    ]
