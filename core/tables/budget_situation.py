"""What the two tables of the monthly budget situation of the State read in the same way.

The dataset `situations-mensuelles-budgetaires-series-longues` gives `state_monthly` (its files by
month) and `legislative_texts` (its files of totals by legislative text, by year). The files of
both start with the same five label columns (two level columns, the category, the sub-category
and the line label), write an amount in the same way, and are read through a form of
`core.sources.periods` up to `last_update.through` of the one manifest entry. A rule of these
files changes here, for both tables.
"""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

from core.markdown import join_spaces
from core.parse.numbers import parse_amount, round_to_cents, to_euros
from core.sources.manifest import Source, file_periods
from core.sources.periods import PeriodsRead
from core.tables.build import BuildError, naming_file

SOURCE_ID = "situations-mensuelles-budgetaires-series-longues"

#: The label columns that the files of both tables start with, in order.
LEVEL, LEVEL_TEXT, CATEGORY, SUB_CATEGORY, LINE_LABEL = range(5)


class Line(NamedTuple):
    """The labels of one line of a file, as the tables keep them."""

    level: int
    category: str
    sub_category: str | None
    line_label: str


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


def read_line(labels: tuple[str, ...], where: str) -> Line:
    """Read the five label columns of a line, with the extra spaces of each label removed.

    Args:
        labels: The label cells of the line, from the form; cells after the fifth are not read.
        where: The file and the line, for the message of an error.

    Returns:
        The level and the labels; an empty sub-category is None.

    Raises:
        BuildError: If the level is not a number or disagrees with its text, or the category or
            the line label is empty.
    """
    level = read_level(labels[LEVEL], labels[LEVEL_TEXT], where)
    category, sub_category, label = (
        join_spaces(labels[i]) for i in (CATEGORY, SUB_CATEGORY, LINE_LABEL)
    )
    if not category or not label:
        raise BuildError(f"{where}: the category or the line label is empty")
    return Line(level, category, sub_category or None, label)


def read_amount(cell: str | None, where: str) -> Decimal | None:
    """Read an amount in euros, rounded to the cent, a half cent away from zero.

    The producer publishes some amounts with more than two decimals; `round_to_cents` rounds
    each, so that the two tables cannot round one amount in two ways.

    Args:
        cell: The cell as the form read it.
        where: The file, the line and the period, for the message of an error.

    Returns:
        The amount, or None for an empty cell.

    Raises:
        AmountError: If the cell is not a number.
    """
    amount = parse_amount(cell or "", where)
    if amount is None:
        return None
    (cents,) = to_euros([round_to_cents(amount)], where)
    return cents


def read_files(
    files: Mapping[str, list[Path]], sources: Mapping[str, Source], names: tuple[str, ...]
) -> list[tuple[str, PeriodsRead]]:
    """Read files of the dataset through the form that the manifest entry gives each.

    Args:
        files: The local files of each source, by source id.
        sources: The sources by id.
        names: The files to read, in the order of the rows.

    Returns:
        Each name with what its form read up to `last_update.through`, in the order of `names`.

    Raises:
        BuildError: If a file has no form or no `through` in the manifest, or breaks its form;
            the message names the file.
    """
    source = sources[SOURCE_ID]
    by_name = {path.name: path for path in files[SOURCE_ID]}
    read = []
    for name in names:
        path = by_name[name]
        periods = file_periods(source, name)
        if periods is None or periods.through is None:
            raise BuildError(f"{name}: the manifest gives no form and no last_update.through")
        with naming_file(path):
            read.append((name, periods.form.read(path.read_bytes(), periods.through)))
    return read
