"""Builder of `legislative_texts`: the totals of the State budget of each year, by legislative text.

The dataset `situations-mensuelles-budgetaires-series-longues` has two files of this table: the
closed file of 2013 to 2023 and the file of 2024 onward, which gets a new year once a year. Both
start with the five label columns of the monthly files (`core.tables.budget_situation`), then the
text, then one column per year, and both are read through the form `smb_year_columns` of
`core.sources.periods` up to `last_update.through` of the manifest entry.

The text is `LFI` (the initial finance law), `Dernière LFR/LFG` (the last amending law of the
year) or `Exécution` (the execution of the year, which is not a text). The unit is the euro; the
producer publishes some amounts with 3 to 8 decimals, and each is rounded to the cent. A cell
with no value gives no row: `LFI` 2015 has none for its seven lines of spending by nature. The
table keeps the values as published, also where a total is not the sum of its lines.
"""

import logging
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from core.markdown import join_spaces
from core.sources.manifest import Source
from core.sources.periods import SMB_LABEL_COLUMNS, PeriodsRead
from core.tables.budget_situation import SOURCE_ID, read_amount, read_files, read_line
from core.tables.build import Builder, BuildError

logger = logging.getLogger(__name__)

TABLE = "legislative_texts"
DATASET = "core"
FILE_2013_2023 = "textes législatifs open data_2013-2023.csv"
FILE_2024 = "textes législatifs_2024-xx.csv"
#: The files that give the rows, oldest first.
FILES = (FILE_2013_2023, FILE_2024)

#: The label column of the text, after the five label columns of the monthly files.
TEXT = SMB_LABEL_COLUMNS

CHANGES = (
    "The amounts are in euros, as the producer publishes them. The producer publishes some "
    "amounts with 3 to 8 decimals; each is rounded to the cent, a half cent away from zero. A "
    "cell with no value gives no row. The extra spaces of the labels are removed. The hierarchy "
    "level is the number of the first level column. Each of the two files is read up to the last "
    "year that a person checked in it, so a year that the producer adds later is not read until "
    "a person checks it."
)


class Row(NamedTuple):
    """One amount of one line of one text in one year."""

    year: str
    text: str
    level: int
    category: str
    sub_category: str | None
    line_label: str
    amount: Decimal


def read_rows(data: PeriodsRead, file_name: str) -> list[Row]:
    """Turn what the form read of one file into rows, one for each line, text and year.

    Args:
        data: The labels and the years of the file, from `smb_year_columns`.
        file_name: The file, for the message of an error.

    Returns:
        The rows in the order of the file, each amount in euros rounded to the cent; a cell with
        no value gives no row.

    Raises:
        BuildError: If a level is not a number or disagrees with its text, or a label is empty.
        AmountError: If an amount is not a number.
    """
    rows = []
    for number, line in enumerate(data.rows, start=2):
        place = f"{file_name}, line {number}"
        labels = read_line(line.labels, place)
        text = join_spaces(line.labels[TEXT])
        for year, cell in zip(data.periods, line.values, strict=True):
            amount = read_amount(cell, f"{place}, year {year}")
            if amount is not None:
                rows.append(Row(year, text, *labels, amount))
    return rows


def check_years(reads: list[tuple[str, PeriodsRead]]) -> None:
    """Check that the files give each year from the first to the last, in one file only.

    Args:
        reads: Each file with what its form read, oldest first.

    Raises:
        BuildError: If a year between the first and the last is in no file, or in two.
    """
    years = [int(year) for _, read in reads for year in read.periods]
    for year in range(min(years), max(years) + 1):
        if year not in years:
            raise BuildError(f"year {year} is in none of the files")
        if years.count(year) > 1:
            raise BuildError(f"year {year} is in two files: the files overlap")


def assemble(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    """Read the two files of the legislative texts.

    Args:
        files: The local files of each source, by source id.
        sources: The sources by id.

    Returns:
        The rows of `legislative_texts`, with the dtypes of the schema.

    Raises:
        BuildError: If a file has no form or no `through` in the manifest, a file breaks the
            form or a rule of its lines, or a year is missing or in two files.
    """
    reads = read_files(files, sources, FILES)
    check_years(reads)
    rows = [row for name, read in reads for row in read_rows(read, name)]
    first, last = reads[0][1].periods[0], reads[-1][1].periods[-1]
    logger.info("%s: %d rows of %s to %s", TABLE, len(rows), first, last)
    return pd.DataFrame(
        {
            "year": pd.array([int(row.year) for row in rows], dtype="int16"),
            "legislative_text": pd.array([row.text for row in rows], dtype="string"),
            "hierarchy_level": pd.array([row.level for row in rows], dtype="int8"),
            "category": pd.array([row.category for row in rows], dtype="string"),
            "sub_category": pd.array([row.sub_category for row in rows], dtype="string"),
            "line_label": pd.array([row.line_label for row in rows], dtype="string"),
            "amount_eur": [row.amount for row in rows],
            "source_id": pd.array([SOURCE_ID] * len(rows), dtype="string"),
        }
    )


def builders() -> list[Builder]:
    """Return the builder of `legislative_texts` (entry point of the package)."""
    return [
        Builder(TABLE, DATASET, (SOURCE_ID,), assemble, changes={SOURCE_ID: CHANGES}),
    ]
