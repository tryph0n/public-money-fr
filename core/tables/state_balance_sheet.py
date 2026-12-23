"""Builder of `state_balance_sheet`: the balance sheet and the income statement of the State.

The workbook `2006-2024 Bilan, CDR, solde.xlsx` of the dataset `balances_des_comptes_etat` has
one sheet for each statement, with one column for each year. Its header says "En millions
d'euros", but the producer wrote some year columns in euros and the others in millions of
euros, and the unit changes from a year to the next: `UNITS` records the unit of each year
column of each sheet. It was decided from the ratio of the totals of a column to those of its
neighbour (a column in millions is about one million times smaller), and the build checks the
decision again on every total line (`check_total_jumps`), so a new file whose units differ stops
the build. One function, `to_euros_amount`, converts every cell.

The layout of the sheets differs, so the year columns are found from their headers (`31/12/2024
publié net` or `2024 publié`, with spaces at the end for some), and the label columns are the
columns left of the first year that hold text. The balance sheet has one label column, and the
income statement has two: the group label, given on the first row of the group, and the line
label.

Run `uv run python -m core.tables.state_balance_sheet --table <state_balance_sheet.parquet>` to
print the total assets, the total liabilities and the net position of each year.
"""

import argparse
import logging
import re
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.numbers import to_euros
from core.parse.workbook import read_sheet
from core.sources.manifest import Source
from core.tables.build import Builder, BuildError, naming_file

logger = logging.getLogger(__name__)

TABLE = "state_balance_sheet"
DATASET = "core"
SOURCE_ID = "state-balance-sheet"
FILE = "2006-2024 Bilan, CDR, solde.xlsx"

BALANCE_SHEET = "balance_sheet"
INCOME_STATEMENT = "income_statement"
#: The sheet of each statement.
SHEETS = {BALANCE_SHEET: "Bilan", INCOME_STATEMENT: "Compte de résultat"}
#: The number of label columns of each sheet: the line label, and for the income statement the
#: group label before it.
LABEL_COLUMNS = {BALANCE_SHEET: 1, INCOME_STATEMENT: 2}

EUROS = "euros"
MILLIONS = "millions"
_FACTOR = {EUROS: Decimal(1), MILLIONS: Decimal(1_000_000)}
_ALL_YEARS = range(2006, 2025)
_MILLIONS_YEARS = frozenset(range(2006, 2018))
#: The unit of each year column of each sheet. In the balance sheet 2023 is in millions and
#: 2018 to 2022 and 2024 in euros; in the income statement 2018 to 2024 are in euros. The years
#: 2006 to 2017 are in millions in both sheets.
UNITS: dict[str, dict[int, str]] = {
    BALANCE_SHEET: {
        year: MILLIONS if year in _MILLIONS_YEARS | {2023} else EUROS for year in _ALL_YEARS
    },
    INCOME_STATEMENT: {year: MILLIONS if year in _MILLIONS_YEARS else EUROS for year in _ALL_YEARS},
}

#: A total line moves between two neighbouring years by a factor above this, or below its
#: inverse, only when a unit is wrong.
MAX_JUMP = Decimal(100)
#: Net position and total assets minus total liabilities may differ by this much, in euros: the
#: producer rounds the totals of the older years to the million.
BALANCE_TOLERANCE = Decimal(1_000_000)

_YEAR_HEADER = re.compile(r"^\s*(?:31/12/)?(\d{4})\b")
_TOTAL_PREFIXES = ("Total", "TOTAL")
_EXTRA_TOTALS = {
    "SITUATION NETTE (III = I - II)",
    "SOLDE DES OPÉRATIONS DE L'EXERCICE (XVI - XII)",
}
_TOTAL_ASSETS = "TOTAL ACTIF"
_TOTAL_LIABILITIES = "TOTAL PASSIF"
_NET_POSITION = "SITUATION NETTE"
_ASSETS, _LIABILITIES, _NET = "assets", "liabilities", "net_position"

CHANGES = (
    "Each year column of each sheet of the workbook is converted to euros with the unit of its "
    "column (the producer wrote some columns in euros and others in millions of euros), the "
    "converted amounts are rounded to the cent, and a line with no value in a year gives no "
    "row. The extra spaces of the labels are removed. The balance sheet lines get the section "
    "assets, liabilities or net_position from their place against the total assets and the "
    "total liabilities; the lines of the income statement get the label of their group as "
    "section."
)


def to_euros_amount(value: Any, unit: str, where: str) -> Decimal:
    """Convert the amount of a cell to euros, from the unit of its year column.

    Args:
        value: The cell, a number as the workbook engine reads it.
        unit: `EUROS` or `MILLIONS`.
        where: The place of the cell, which starts the message of an error.

    Returns:
        The amount in euros, rounded to the cent (the rounding removes the noise of the binary
        number, at most a cent for an amount in millions with 8 decimals).

    Raises:
        BuildError: If the cell is not a number, or the amount does not fit the column.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise BuildError(f"{where}: {value!r} is not a number")
    amount = (Decimal(repr(value)) * _FACTOR[unit]).quantize(Decimal("0.01"))
    try:
        return to_euros([amount], where)[0]
    except ValueError as error:
        raise BuildError(str(error)) from error


def _label(cell: Any, where: str) -> str | None:
    if cell is None or (isinstance(cell, float) and pd.isna(cell)):
        return None
    if not isinstance(cell, str):
        raise BuildError(f"{where}: {cell!r} is not a text")
    return " ".join(cell.split()) or None


def _year_columns(frame: pd.DataFrame, sheet: str) -> tuple[int, dict[int, int]]:
    """Find the header row and the column of each year, from the headers."""
    for row in range(min(len(frame), 10)):
        found: dict[int, int] = {}
        for column, cell in frame.iloc[row].items():
            match = _YEAR_HEADER.match(cell) if isinstance(cell, str) else None
            if match:
                year = int(match.group(1))
                if year in found:
                    raise BuildError(f"sheet {sheet!r}: the year {year} has two columns")
                found[year] = int(column)  # type: ignore[call-overload]
        if len(found) > 1:
            return row, found
    raise BuildError(f"sheet {sheet!r}: no row of year headers in its first ten rows")


def _check_units(statement: str, years: Mapping[int, int]) -> None:
    unknown = sorted(set(years) - set(UNITS[statement]))
    if unknown:
        raise BuildError(
            f"sheet {SHEETS[statement]!r}: no unit in UNITS for the year(s) "
            f"{', '.join(map(str, unknown))}; decide it from the ratio of the totals to the "
            "neighbouring year and add it"
        )


def _balance_sections(labels: list[str]) -> list[str]:
    """Give the section of each line of the balance sheet, from its place against the totals."""
    sections = []
    section = _ASSETS
    for label in labels:
        sections.append(section)
        if section == _ASSETS and label.startswith(_TOTAL_ASSETS):
            section = _LIABILITIES
        elif section == _LIABILITIES and label.startswith(_TOTAL_LIABILITIES):
            section = _NET
    if section != _NET:
        raise BuildError(
            f"sheet {SHEETS[BALANCE_SHEET]!r}: no line {_TOTAL_ASSETS!r} followed by a line "
            f"{_TOTAL_LIABILITIES!r}"
        )
    return sections


def parse_statement(frame: pd.DataFrame, statement: str) -> pd.DataFrame:
    """Read the lines of one sheet as rows, in euros, one for each line and year with a value.

    Args:
        frame: The cells of the sheet, with no header row (`read_sheet(..., header=None)`).
        statement: `BALANCE_SHEET` or `INCOME_STATEMENT`.

    Returns:
        The columns `year`, `statement`, `section`, `line_label` and `amount_eur`.

    Raises:
        BuildError: If the year headers or the label columns are not found, a year has no unit
            in `UNITS`, a cell is not a number, or the lines of the balance sheet have no
            total assets followed by total liabilities.
    """
    sheet = SHEETS[statement]
    header, years = _year_columns(frame, sheet)
    _check_units(statement, years)
    body = frame.iloc[header + 1 :]
    first_year = min(years.values())
    label_columns = [
        column
        for column in range(first_year)
        if any(isinstance(cell, str) for cell in body.iloc[:, column])
    ]
    if len(label_columns) != LABEL_COLUMNS[statement]:
        raise BuildError(
            f"sheet {sheet!r}: {len(label_columns)} label column(s) left of the first year, "
            f"{LABEL_COLUMNS[statement]} expected"
        )
    lines: list[tuple[int, str, str | None]] = []
    group: str | None = None
    for row in body.index:
        where = f"sheet {sheet!r}, row {row + 1}"
        cells = [_label(body.at[row, column], where) for column in label_columns]
        label = cells[-1]
        section = None
        if len(cells) == 2:
            if cells[0] is not None and cells[1] is not None:
                group = cells[0]
            elif cells[0] is not None:
                group = None
                label = cells[0]
            section = group if cells[1] is not None else None
        if label is None:
            continue
        lines.append((row, label, section))
    if statement == BALANCE_SHEET:
        sections = _balance_sections([label for _, label, _ in lines])
        lines = [(row, label, part) for (row, label, _), part in zip(lines, sections, strict=True)]
    rows = []
    for row, label, section in lines:
        for year, column in years.items():
            cell = body.at[row, column]
            if cell is None or (isinstance(cell, float) and pd.isna(cell)):
                continue
            where = f"sheet {sheet!r}, row {row + 1}, year {year}"
            rows.append(
                (
                    year,
                    statement,
                    section,
                    label,
                    to_euros_amount(cell, UNITS[statement][year], where),
                )
            )
    return pd.DataFrame(rows, columns=["year", "statement", "section", "line_label", "amount_eur"])


def is_total(label: str) -> bool:
    """Tell whether a line label is a total line, which the unit check compares between years."""
    return label.startswith(_TOTAL_PREFIXES) or label in _EXTRA_TOTALS


def check_total_jumps(rows: pd.DataFrame) -> None:
    """Refuse a total line that moves by more than a factor 100 between two neighbouring years.

    Such a move is a unit error, not a change of the accounts. The factor is the ratio of the
    absolute values after conversion; a pair with a zero amount has no ratio and is not
    compared. Detail lines are not compared, because some move by more than that in the real
    accounts.

    Args:
        rows: The rows of the table.

    Raises:
        BuildError: If a total line moves too much; the message names the line and the years.
    """
    totals = rows[rows["line_label"].map(is_total)].sort_values("year")
    for (statement, section, label), line in totals.groupby(
        ["statement", "section", "line_label"], dropna=False
    ):
        previous: tuple[int, Decimal] | None = None
        for year, amount in zip(line["year"], line["amount_eur"], strict=True):
            if previous is not None and previous[1] and amount:
                factor = abs(amount) / abs(previous[1])
                if factor > MAX_JUMP or factor < 1 / MAX_JUMP:
                    raise BuildError(
                        f"{statement}: the total line {label!r} (section {section}) moves by a "
                        f"factor {factor:.4g} between {previous[0]} and {year}: a unit error"
                    )
            previous = (int(year), amount)


def check_net_position(rows: pd.DataFrame) -> None:
    """Check that the net position is the total assets minus the total liabilities, each year.

    Args:
        rows: The rows of the table.

    Raises:
        BuildError: If a year of the balance sheet has no total assets, total liabilities or net
            position, or they differ by more than `BALANCE_TOLERANCE`; the message names the
            year.
    """
    sheet = rows[rows["statement"] == BALANCE_SHEET]
    for year, lines in sheet.groupby("year"):
        found = {}
        for name in (_TOTAL_ASSETS, _TOTAL_LIABILITIES, _NET_POSITION):
            amounts = lines.loc[lines["line_label"].str.startswith(name), "amount_eur"]
            if len(amounts) != 1:
                raise BuildError(f"balance sheet {year}: {len(amounts)} line(s) {name!r}, 1 needed")
            found[name] = amounts.iloc[0]
        gap = found[_NET_POSITION] - (found[_TOTAL_ASSETS] - found[_TOTAL_LIABILITIES])
        if abs(gap) > BALANCE_TOLERANCE:
            raise BuildError(
                f"balance sheet {year}: net position {found[_NET_POSITION]} differs from total "
                f"assets {found[_TOTAL_ASSETS]} minus total liabilities "
                f"{found[_TOTAL_LIABILITIES]} by {gap} euros (more than {BALANCE_TOLERANCE})"
            )


def assemble(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    """Read the two sheets of the workbook and check the result.

    Args:
        files: The local files of each source, by source id.
        sources: The sources by id.

    Returns:
        The rows of `state_balance_sheet`, with the dtypes of the schema.

    Raises:
        BuildError: If the workbook breaks a rule of this module.
    """
    path = next(path for path in files[SOURCE_ID] if path.name == FILE)
    parts = []
    with naming_file(path):
        for statement, sheet in SHEETS.items():
            rows = parse_statement(read_sheet(path, sheet, header=None), statement)
            logger.info("%s: sheet %s gives %d rows", SOURCE_ID, sheet, len(rows))
            parts.append(rows)
        table = pd.concat(parts, ignore_index=True).assign(source_id=SOURCE_ID)
        check_total_jumps(table)
        check_net_position(table)
    table["year"] = table["year"].astype("int16")
    for column in ("statement", "section", "line_label", "source_id"):
        table[column] = table[column].astype("string")
    return table


def builders() -> list[Builder]:
    """Return the builder of `state_balance_sheet` (entry point of the package)."""
    return [Builder(TABLE, DATASET, (SOURCE_ID,), assemble, changes={SOURCE_ID: CHANGES})]


def totals_by_year(rows: pd.DataFrame) -> pd.DataFrame:
    """Give the total assets, the total liabilities and the net position of each year.

    Args:
        rows: The rows of the table.

    Returns:
        One row for each year, in euros, with the columns `total_assets`, `total_liabilities`
        and `net_position`.
    """
    sheet = rows[rows["statement"] == BALANCE_SHEET]
    columns = {
        "total_assets": _TOTAL_ASSETS,
        "total_liabilities": _TOTAL_LIABILITIES,
        "net_position": _NET_POSITION,
    }
    return pd.DataFrame(
        {
            name: sheet[sheet["line_label"].str.startswith(label)].set_index("year")["amount_eur"]
            for name, label in columns.items()
        }
    )


def main(argv: list[str] | None = None) -> None:
    """Print the totals of each year of a built `state_balance_sheet.parquet`."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[-1])
    parser.add_argument("--table", type=Path, required=True, help="the built Parquet file")
    arguments = parser.parse_args(argv)
    print(totals_by_year(pd.read_parquet(arguments.table)).to_string())


if __name__ == "__main__":
    main()
