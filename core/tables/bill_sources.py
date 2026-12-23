"""The bill (PLF) sources of `state_budget_lines`: the datasets of the bills.

The bill of most years comes from the files of the finance law, which repeat it. For the other
years and budget parts, the Direction du budget publishes the bill in a dataset of its own.
`SOURCES` lists these datasets by source id: for each file that the project reads, its parser
and its counter of non-empty cells (a `BillFile`), the change note of the source, the files of
the manifest entry that it skips on purpose (`skipped`), and the dataset that gives the mission
codes of the year to `nomenclature` (`mission_dataset`). `load` and `count_cells` skip a file
with no entry in `files`: a dataset can hold files that give no bill credit, for example staff
files that `state_employment` reads. A test checks that `files` and `skipped` are disjoint and
together are the files that the lockfile lists for the manifest entry (the attachment titles, or
`records.json` for a records dataset), so that a file added to the manifest and forgotten here
fails the tests instead of going unread.

To add the bill of other years or budget parts, add its parser module, its manifest entry and one
entry to `SOURCES`; to read another file of a registered dataset, add the file to the manifest
entry if the entry does not list it yet, and to `files` with its parser and its counter (or to
`skipped`, if the project does not read it as a bill).
`state_budget` and the `nomenclature` build read `SOURCES` and do not change.

`load` gives a bill figure to the stage `bill` only, because a bill amount is not a voted
amount. The rule of one source for each year, stage, budget part and credit type is checked by
`state_budget.check_overlap`, on the rows of all the sources.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.budget_rows import empty_cells
from core.sources.manifest import Source
from core.tables import (
    bill_2015_2018,
    bill_2019,
    bill_2020,
    bill_2024_2025,
    bill_annex,
    bill_staff,
)
from core.tables.build import BuildError, naming_file

#: The stage of every row of a bill source.
STAGE = "bill"

#: The parser of one file of a source. It gets the file and the manifest entry, and returns
#: the rows of `state_budget_lines` and the label frame.
FileParser = Callable[[Path, Source], tuple[pd.DataFrame, pd.DataFrame]]

#: The count of the non-empty bill cells of one file, for the totals check. It gets the file and
#: the manifest entry, and returns one row for each non-empty cell, with the columns
#: `budget_part` and `credit_type`.
CellCounter = Callable[[Path, Source], pd.DataFrame]


@dataclass(frozen=True)
class BillFile:
    """How to read one file of a bill dataset: its parser and its counter of cells."""

    parse: FileParser
    cells: CellCounter


@dataclass(frozen=True)
class BillSource:
    """How to read the files of one bill dataset, and what the code changes in its data."""

    #: Each file that the project reads as a bill, by file name in the raw cache (the attachment
    #: title, or `records.json` for a records dataset).
    files: Mapping[str, BillFile]
    #: The change note of the source (`Builder.changes`).
    changes: str
    #: The files of the manifest entry that the source skips on purpose, because another loader
    #: reads them or they hold no bill credit.
    skipped: frozenset[str]
    #: For a bill whose year has no other file with mission codes, the id of its dataset.
    #: `nomenclature` then takes from its label frame the mission code of each programme of the
    #: year, and the mission label that the table lacks, and names the dataset in its change
    #: note. None for a bill that only adds the programmes that no other file of its year gives.
    mission_dataset: str | None = None


SOURCES: dict[str, BillSource] = {
    "plf-2013-bill-ba": BillSource(
        {"records.json": BillFile(bill_annex.parse_records, bill_annex.record_cells)},
        bill_annex.CHANGES["plf-2013-bill-ba"],
        frozenset(),
    ),
    "plf-2014-bill-ba": BillSource(
        {"records.json": BillFile(bill_annex.parse_records, bill_annex.record_cells)},
        bill_annex.CHANGES["plf-2014-bill-ba"],
        frozenset(),
    ),
    "plf-2015-bill": BillSource(
        {
            **dict.fromkeys(
                (
                    "PLF 2015 - Dotations du budget général (BG) suivant la nomenclature par "
                    "nature.csv",
                    "PLF 2015 - Dotations des CS et CCF suivant la nomenclature par nature.csv",
                ),
                BillFile(bill_2015_2018.parse_bill_file, bill_2015_2018.non_empty_cells),
            ),
            bill_annex.FILE_2015: BillFile(bill_annex.parse_file, bill_annex.file_cells),
            bill_annex.NOMENCLATURE_FILE: BillFile(
                bill_annex.parse_nomenclature, bill_annex.no_cells
            ),
        },
        f"{bill_2015_2018.CHANGES['plf-2015-bill']} {bill_annex.CHANGES['plf-2015-bill']}",
        frozenset(),
    ),
    "plf-2016-bill": BillSource(
        {bill_annex.FILE_2016: BillFile(bill_annex.parse_file, bill_annex.file_cells)},
        bill_annex.CHANGES["plf-2016-bill"],
        frozenset(),
    ),
    "plf-2017-bill": BillSource(
        {bill_annex.FILE_2017: BillFile(bill_annex.parse_file, bill_annex.file_cells)},
        bill_annex.CHANGES["plf-2017-bill"],
        frozenset(),
    ),
    "plf-2018-bill": BillSource(
        {
            **dict.fromkeys(
                ("PLF2018-BG-Msn-Nat.csv", "PLF2018-CS-Msn-Nat.csv", "PLF2018-CF-Msn-Nat.csv"),
                BillFile(bill_2015_2018.parse_bill_file, bill_2015_2018.non_empty_cells),
            ),
            bill_annex.FILE_2018: BillFile(bill_annex.parse_file, bill_annex.file_cells),
        },
        f"{bill_2015_2018.CHANGES['plf-2018-bill']} {bill_annex.CHANGES['plf-2018-bill']}",
        frozenset(),
    ),
    "plf-2019-bill": BillSource(
        {
            **dict.fromkeys(
                (
                    "PLF 2019 budget général par mission sur l’axe nature.csv",
                    "PLF 2019 comptes d'affectation spéciale par mission sur l’axe nature.csv",
                    "PLF 2019 comptes de concours financiers par mission sur l’axe nature.csv",
                ),
                BillFile(bill_2019.parse_bill_file, bill_2019.non_empty_cells),
            ),
            bill_annex.FILE_2019: BillFile(bill_annex.parse_flat_file, bill_annex.flat_cells),
        },
        f"{bill_2019.CHANGES['plf-2019-bill']} {bill_annex.CHANGES['plf-2019-bill']}",
        frozenset({bill_staff.FILES[2019].file_name}),
    ),
    "plf-2020-bill": BillSource(
        dict.fromkeys(
            ("PLF_2020_Credits.csv", "PLF_2020_CreditsBa.csv"),
            BillFile(bill_2020.parse_bill_file, bill_2020.non_empty_cells),
        ),
        bill_2020.CHANGES["plf-2020-bill"],
        frozenset({bill_staff.FILES[2020].file_name}),
    ),
    "plf-2024-bill": BillSource(
        {RECORDS_FILE: BillFile(bill_2024_2025.parse_bill_records, bill_2024_2025.non_empty_cells)},
        bill_2024_2025.CHANGES["plf-2024-bill"],
        frozenset(),
        mission_dataset=bill_2024_2025.DATASETS["plf-2024-bill"],
    ),
    "plf-2025-bill": BillSource(
        {RECORDS_FILE: BillFile(bill_2024_2025.parse_bill_records, bill_2024_2025.non_empty_cells)},
        bill_2024_2025.CHANGES["plf-2025-bill"],
        frozenset(),
        mission_dataset=bill_2024_2025.DATASETS["plf-2025-bill"],
    ),
}


def _read_files(source: Source, paths: Mapping[str, Path]) -> dict[str, tuple[BillFile, Path]]:
    """Keep the files that `SOURCES` has an entry for."""
    files = SOURCES[source.id].files
    return {name: (files[name], path) for name, path in paths.items() if name in files}


def load(source: Source, paths: Mapping[str, Path]) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """Read the files of a bill source with their parsers.

    Args:
        source: The manifest entry of a source of `SOURCES`.
        paths: The local files of the source, by file name. A file with no entry in the `files`
            of the source is skipped.

    Returns:
        The rows and the label frame of each file that has an entry.

    Raises:
        BuildError: If a parser fails (the message names the file), or a parser gives a row of
            another stage than `bill`.
    """
    parsed = []
    for bill_file, path in _read_files(source, paths).values():
        with naming_file(path):
            rows, labels = bill_file.parse(path, source)
        stages = sorted(set(rows["stage"]) - {STAGE})
        if stages:
            raise BuildError(f"{path.name}: a bill source gives the stages {stages}")
        parsed.append((rows, labels))
    return parsed


def count_cells(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """List the non-empty bill cells of the files of a bill source, for the totals check.

    Args:
        source: The manifest entry of a source of `SOURCES`.
        paths: The local files of the source, by file name. A file with no entry in the `files`
            of the source is skipped.

    Returns:
        A frame with the columns `budget_part` and `credit_type`, one row for each cell.

    Raises:
        BuildError: As `naming_file`, for a file (the message starts with the file name).
    """
    counted = []
    for bill_file, path in _read_files(source, paths).values():
        with naming_file(path):
            counted.append(bill_file.cells(path, source))
    return pd.concat([empty_cells(), *counted], ignore_index=True)
