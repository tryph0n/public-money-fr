"""The bill (PLF) sources of `state_budget_lines`: the datasets of the bills.

The bill of most years comes from the files of the finance law, which repeat it. For the other
years and budget parts, the Direction du budget publishes the bill in a dataset of its own.
`SOURCES` lists these datasets by source id: the parser of each file that the project reads, and
the change note of the source. To add the bill of other years or budget parts, a part adds its
parser module, its manifest entry and one entry to `SOURCES`; to read another file of a
registered dataset, it adds the file to the manifest entry and to `files`. `state_budget` and the
`nomenclature` build read `SOURCES` and do not change.

`load` gives a bill figure to the stage `bill` only, because a bill amount is not a voted
amount, and refuses a file of the manifest entry with no parser. The rule of one source for each
year, stage, budget part and credit type is checked by `state_budget.check_overlap`.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.sources.manifest import Source
from core.tables import bill_2015_2018, bill_2019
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
class BillSource:
    """How to read the files of one bill dataset, and what the code changes in its data."""

    #: The parser of each file that the project reads, by file name (the attachment title).
    files: Mapping[str, FileParser]
    #: The change note of the source (`Builder.changes`).
    changes: str
    #: Counts the non-empty bill cells of a file for the totals check, which allows 0.50 euro for
    #: each such cell. A source has one function, because its files share a layout.
    cells: CellCounter


SOURCES: dict[str, BillSource] = {
    "plf-2015-bill": BillSource(
        dict.fromkeys(
            (
                "PLF 2015 - Dotations du budget général (BG) suivant la nomenclature par "
                "nature.csv",
                "PLF 2015 - Dotations des CS et CCF suivant la nomenclature par nature.csv",
            ),
            bill_2015_2018.parse_bill_file,
        ),
        bill_2015_2018.CHANGES["plf-2015-bill"],
        bill_2015_2018.non_empty_cells,
    ),
    "plf-2018-bill": BillSource(
        dict.fromkeys(
            ("PLF2018-BG-Msn-Nat.csv", "PLF2018-CS-Msn-Nat.csv", "PLF2018-CF-Msn-Nat.csv"),
            bill_2015_2018.parse_bill_file,
        ),
        bill_2015_2018.CHANGES["plf-2018-bill"],
        bill_2015_2018.non_empty_cells,
    ),
    "plf-2019-bill": BillSource(
        dict.fromkeys(
            (
                "PLF 2019 budget général par mission sur l’axe nature.csv",
                "PLF 2019 comptes d'affectation spéciale par mission sur l’axe nature.csv",
                "PLF 2019 comptes de concours financiers par mission sur l’axe nature.csv",
            ),
            bill_2019.parse_bill_file,
        ),
        bill_2019.CHANGES["plf-2019-bill"],
        bill_2019.non_empty_cells,
    ),
}


def load(source: Source, paths: Mapping[str, Path]) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """Read the files of a bill source with their parsers.

    Args:
        source: The manifest entry of a source of `SOURCES`.
        paths: The local files of the source, by file name.

    Returns:
        The rows and the label frame of each file.

    Raises:
        BuildError: If a file has no parser or a parser fails (the message names the file), or
            a parser gives a row of another stage than `bill`.
    """
    parsers = SOURCES[source.id].files
    unknown = sorted(set(paths) - set(parsers))
    if unknown:
        raise BuildError(f"{source.id}: no parser for the files {unknown}")
    parsed = []
    for name, path in paths.items():
        with naming_file(path):
            rows, labels = parsers[name](path, source)
        stages = sorted(set(rows["stage"]) - {STAGE})
        if stages:
            raise BuildError(f"{path.name}: a bill source gives the stages {stages}")
        parsed.append((rows, labels))
    return parsed
