"""Builder of `state_monthly`: the budget situation of the State, month by month, from 2013.

The dataset `situations-mensuelles-budgetaires-series-longues` has two files of this table: the
closed file of 2013 to 2023 and the file of 2024 onward, which gets a new month about once a
month. Both are UTF-16 files with five label columns (two level columns, the category, the
sub-category and the line label) and one column per month, and both are read through the form
`smb_month_columns` of `core.sources.periods` up to `last_update.through` of the manifest entry,
so a month that the producer adds after `through` changes no row and no checksum.

An amount is cumulative from January, so December is the total of the year (`check_cumulative`
stops the build if it stops being so), and its unit is the euro. The producer publishes some
amounts with 4 to 7 decimals; each is rounded to the cent with
`core.parse.numbers.round_to_cents`.

The build stops on a gap: a month missing between January 2013 and the last month read, for any
line, because a gap in a cumulative series reads as a fall.
"""

import logging
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from core.markdown import join_spaces
from core.parse.numbers import parse_amount, round_to_cents, to_euros
from core.sources.manifest import Source, file_periods
from core.sources.periods import PeriodsRead
from core.tables.build import Builder, BuildError, naming_file

logger = logging.getLogger(__name__)

TABLE = "state_monthly"
DATASET = "core"
SOURCE_ID = "situations-mensuelles-budgetaires-series-longues"
FILE_2013_2023 = "Séries longues SMB_DGFiP_2013-2023.csv"
FILE_2024 = "Serie longue SMB_DGFiP_2024-xx.csv"
#: The files that give the rows, oldest first; the dataset holds other files that this table does
#: not read.
FILES = (FILE_2013_2023, FILE_2024)
FIRST_MONTH = "2013-01"

#: The label columns of the form, in order.
LEVEL, LEVEL_TEXT, CATEGORY, SUB_CATEGORY, LINE_LABEL = range(5)

#: The spending lines of the general budget by nature that never fall within a year in the files
#: (checked on 2013 to October 2026): a fall means that the amounts are no longer cumulative.
CUMULATIVE_LINES = (
    "Dépenses de personnel",
    "Dépenses de fonctionnement",
    "Charges de la dette de l’Etat",
    "Dépenses d’investissement",
    "Dépenses d’intervention",
)

CHANGES = (
    "The amounts are cumulative from January and in euros, as the producer publishes them. The "
    "producer publishes some amounts with 4 to 7 decimals; each is rounded to the cent, a half "
    "cent away from zero. The extra spaces of the labels are removed. The hierarchy level is "
    "the number of the first level column (the second column gives the same level as text, such "
    "as 'Sous-total de niveau 2'). The two files are read up to the month last_update.through "
    "of each, so a month that the producer adds later is not read until a person pins it."
)


class Row(NamedTuple):
    """One amount of one line in one month."""

    period: str
    level: int
    category: str
    sub_category: str | None
    line_label: str
    amount: Decimal

    @property
    def line(self) -> tuple[str, str | None, str]:
        """The identity of the line, without its month."""
        return (self.category, self.sub_category, self.line_label)


def read_level(number: str, text: str, where: str) -> int:
    """Read the numeric level and check that the text column says the same level."""
    try:
        level = int(number)
    except ValueError:
        raise BuildError(f"{where}: the level {number!r} is not a number") from None
    expected = "Nul" if level == 0 else f"Sous-total de niveau {level}"
    if join_spaces(text) != expected:
        raise BuildError(f"{where}: the level {level} and the level text {text!r} differ")
    return level


def read_rows(data: PeriodsRead, file_name: str) -> list[Row]:
    """Turn what the form read of one file into rows, one for each line and month.

    Args:
        data: The labels and the months of the file, from `smb_month_columns`.
        file_name: The file, for the message of an error.

    Returns:
        The rows in the order of the file, each amount in euros rounded to the cent.

    Raises:
        BuildError: If a level is not a number or disagrees with its text, a label is empty or an
            amount is empty.
        AmountError: If an amount is not a number or is not in euros.
    """
    rows = []
    for number, line in enumerate(data.rows, start=2):
        labels = line.labels
        place = f"{file_name}, line {number}"
        level = read_level(labels[LEVEL], labels[LEVEL_TEXT], place)
        category, sub_category, label = (
            join_spaces(labels[i]) for i in (CATEGORY, SUB_CATEGORY, LINE_LABEL)
        )
        if not category or not label:
            raise BuildError(f"{place}: the category or the line label is empty")
        for period, cell in zip(data.periods, line.values, strict=True):
            where = f"{place}, month {period}"
            amount = parse_amount(cell or "", where)
            if amount is None:
                raise BuildError(f"{where}: the amount is empty")
            (cents,) = to_euros([round_to_cents(amount)], where)
            rows.append(Row(period, level, category, sub_category or None, label, cents))
    return rows


def months_between(first: str, last: str) -> list[str]:
    """List the months from `first` to `last`, both `YYYY-MM`, oldest first."""
    year, month = int(first[:4]), int(first[5:])
    months = []
    while f"{year:04d}-{month:02d}" <= last:
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def _previous_month(period: str) -> str:
    year, month = int(period[:4]), int(period[5:])
    return f"{year - 1:04d}-12" if month == 1 else f"{year:04d}-{month - 1:02d}"


def check_continuity(rows: list[Row]) -> None:
    """Check that every line has every month from January 2013 to the last month read, once.

    Args:
        rows: The rows of both files.

    Raises:
        BuildError: If a line has no row for a month, has two rows for a month (the two files
            overlap), or a line has two levels; the message names the month and the line.
    """
    last = max(row.period for row in rows)
    expected = months_between(FIRST_MONTH, last)
    periods: dict[tuple[str, str | None, str], list[str]] = {}
    levels: dict[tuple[str, str | None, str], int] = {}
    for row in rows:
        periods.setdefault(row.line, []).append(row.period)
        if levels.setdefault(row.line, row.level) != row.level:
            raise BuildError(f"the line {row.line_label!r} has two hierarchy levels")
    for line, found in periods.items():
        missing = sorted(set(expected) - set(found))
        if missing:
            raise BuildError(
                f"month {missing[0]} is missing for the line {line[2]!r} "
                f"(category {line[0]!r}): a gap in a cumulative series reads as a fall"
            )
        if len(found) != len(set(found)):
            raise BuildError(f"the line {line[2]!r} has two rows for one month: the files overlap")


def check_cumulative(rows: list[Row]) -> None:
    """Check that the amounts are cumulative from January, on the spending lines by nature.

    Spending by nature (staff, operating, debt charges, investment, intervention) is a flow that
    only grows within a year when the amounts are cumulative; a month under the month before it,
    in the same year, means that the producer changed to monthly amounts.

    Args:
        rows: The rows of both files.

    Raises:
        BuildError: If a line of `CUMULATIVE_LINES` is absent from the general budget spending,
            or its amount falls from one month to the next of the same year.
    """
    for label in CUMULATIVE_LINES:
        amounts = {
            row.period: row.amount
            for row in rows
            if row.category == "Dépenses"
            and row.sub_category == "Budget général"
            and row.line_label == label
        }
        if not amounts:
            raise BuildError(f"the spending line {label!r} is not in the files")
        for period, amount in amounts.items():
            before = amounts.get(_previous_month(period))
            if period[5:] != "01" and before is not None and amount < before:
                raise BuildError(
                    f"{label!r} falls from {before} to {amount} euros in {period}: the amounts "
                    "are no longer cumulative from January"
                )


def assemble(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    """Read the two files of the monthly situation and check the series.

    Args:
        files: The local files of each source, by source id.
        sources: The sources by id.

    Returns:
        The rows of `state_monthly`, with the dtypes of the schema.

    Raises:
        BuildError: If a file has no form or no `through` in the manifest, a file breaks the
            form, a month is missing, or the amounts are not cumulative.
    """
    source = sources[SOURCE_ID]
    by_name = {path.name: path for path in files[SOURCE_ID]}
    rows: list[Row] = []
    for name in FILES:
        path = by_name[name]
        periods = file_periods(source, name)
        if periods is None or periods.through is None:
            raise BuildError(f"{name}: the manifest gives no form and no last_update.through")
        with naming_file(path):
            read = periods.form.read(path.read_bytes(), periods.through)
            rows.extend(read_rows(read, name))
    check_continuity(rows)
    check_cumulative(rows)
    logger.info("%s: %d rows from %s to %s", SOURCE_ID, len(rows), FIRST_MONTH, rows[-1].period)
    return pd.DataFrame(
        {
            "year": pd.array([int(row.period[:4]) for row in rows], dtype="int16"),
            "month": pd.array([int(row.period[5:]) for row in rows], dtype="int8"),
            "hierarchy_level": pd.array([row.level for row in rows], dtype="int8"),
            "category": pd.array([row.category for row in rows], dtype="string"),
            "sub_category": pd.array([row.sub_category for row in rows], dtype="string"),
            "line_label": pd.array([row.line_label for row in rows], dtype="string"),
            "amount_eur": [row.amount for row in rows],
            "source_id": pd.array([SOURCE_ID] * len(rows), dtype="string"),
        }
    )


def builders() -> list[Builder]:
    """Return the builder of `state_monthly` (entry point of the package)."""
    return [
        Builder(TABLE, DATASET, (SOURCE_ID,), assemble, changes={SOURCE_ID: CHANGES}),
    ]
