"""Insee files of `macro_fr`: the deficit and the debt of general government by sub-sector.

The manifest entries `insee-deficit-sector` and `insee-debt-sector` are two workbooks of Insee
(national accounts, base 2020) that the owner downloads by hand, because the robots file of
www.insee.fr refuses `.xlsx` files to robots. Each has the sheets `Figure 1` (billions of euros)
and `Figure 2` (points of GDP), with the years in row 4 and the sectors in rows 5 to 10.
`sector_parser` reads one workbook into rows of `macro_fr`, `extract` commits them, and
`insee_sector_rows` reads the committed rows at the build.

A cell `nd` (no data available) gives no row. The amounts of `Figure 1` are multiplied by one
billion to give the unit `eur`; those of `Figure 2` are the unit `pct_gdp`. The sign is kept: the
deficit file gives net lending, negative for a net borrowing.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.workbook import is_empty, read_sheet
from core.tables.build import BuildError
from core.tables.macro_fr_rows import BILLION, GENERAL_GOVERNMENT, Row, frame_of
from core.tables.manual import ManualFrame, RowParser, read_rows

TABLE = "macro_fr"
DEFICIT_ID = "insee-deficit-sector"
DEBT_ID = "insee-debt-sector"
INSEE_SECTOR_IDS = (DEFICIT_ID, DEBT_ID)
#: The indicator of the rows of each source.
INDICATORS = {DEFICIT_ID: "net_lending", DEBT_ID: "gross_debt"}

#: The label of rows 5 to 10 (compared without the spaces at both ends) and the sector of each;
#: the ODAC (row 7) has none, because no ticket reads it.
_ROWS: tuple[tuple[str, str | None], ...] = (
    ("Administration publique centrale", "S1311"),
    ("État", "state"),
    ("Organismes divers d'administration centrale", None),
    ("Administrations publiques locales", "S1313"),
    ("Administrations de sécurité sociale", "S1314"),
    ("Ensemble", GENERAL_GOVERNMENT),
)
_FIRST_ROW = 5
_YEAR_ROW = 4
_UNIT_ROW = 3
_NO_DATA = "nd"


@dataclass(frozen=True)
class Sheet:
    """One sheet of the two workbooks: its unit line, its unit in the table and its factor."""

    name: str
    unit_line: str
    unit: str
    factor: Decimal


SHEETS = (
    Sheet("Figure 1", "en milliards d'euros", "eur", BILLION),
    Sheet("Figure 2", "en % du PIB", "pct_gdp", Decimal(1)),
)

CHANGES: dict[str, str] = {
    DEFICIT_ID: (
        "The net lending (+) or net borrowing (-) of the sheets Figure 1 and Figure 2 of the "
        "workbook of Insee (national accounts, base 2020, released on 28 August 2026) is read "
        "for general government, central government, the State, local government and social "
        "security funds; the organismes divers d'administration centrale are not read. The "
        "amounts in billions of euros are multiplied by one billion to give euros, and the "
        "points of GDP are kept as pct_gdp. A cell nd (no data available) gives no row. "
        "The provisional and semi-definitive years that the page marks are not marked."
    ),
    DEBT_ID: (
        "The Maastricht debt at 31 December of the sheets Figure 1 and Figure 2 of the workbook "
        "of Insee (national accounts, base 2020, released on 28 August 2026) is read for general "
        "government, central government, the State, local government and social security funds; "
        "the organismes divers d'administration centrale are not read. The amounts in billions "
        "of euros are multiplied by one billion to give euros, and the points of GDP are kept as "
        "pct_gdp. The provisional and semi-definitive years that the page marks are not marked."
    ),
}


def column_letters(index: int) -> str:
    """Return the name of a column of a sheet: 0 gives `A`, 26 gives `AA`."""
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(ord("A") + rest) + name
    return name


def _place(path: Path, sheet: str, row: int, column: int) -> str:
    """Return the place of a cell for a message: file, sheet and cell."""
    return f"{path.name}, sheet {sheet}, cell {column_letters(column)}{row}"


def _text(cell: Any) -> str | None:
    return cell.strip() if isinstance(cell, str) else None


def _cell(frame: pd.DataFrame, row: int, column: int) -> Any:
    """Return the cell at a row (from 1) and a column (from 0), or None outside the sheet."""
    if row > frame.shape[0] or column >= frame.shape[1]:
        return None
    return frame.iat[row - 1, column]


def _read_years(frame: pd.DataFrame, path: Path, sheet: str) -> list[int]:
    """Return the years of row 4: consecutive whole years from column B up to the last one."""
    years: list[int] = []
    for column in range(1, frame.shape[1]):
        cell = _cell(frame, _YEAR_ROW, column)
        if is_empty(cell):
            break
        where = _place(path, sheet, _YEAR_ROW, column)
        is_number = isinstance(cell, int | float) and not isinstance(cell, bool)
        if not is_number or cell != int(cell):
            raise BuildError(f"{where}: {cell!r} is not a whole year")
        if years and int(cell) != years[-1] + 1:
            raise BuildError(f"{where}: year {int(cell)} does not follow {years[-1]}")
        years.append(int(cell))
    if not years:
        raise BuildError(f"{_place(path, sheet, _YEAR_ROW, 1)}: no year")
    for column in range(len(years) + 1, frame.shape[1]):
        if not is_empty(_cell(frame, _YEAR_ROW, column)):
            raise BuildError(f"{_place(path, sheet, _YEAR_ROW, column)}: a year after a gap")
    return years


def _amount(cell: Any, where: str) -> Decimal | None:
    """Return the amount of a cell, or None for `nd`."""
    if isinstance(cell, str) and cell.strip() == _NO_DATA:
        return None
    if isinstance(cell, bool) or not isinstance(cell, int | float) or is_empty(cell):
        raise BuildError(f"{where}: {cell!r} is neither a number nor {_NO_DATA}")
    return Decimal(repr(cell))


def parse_sheet(frame: pd.DataFrame, sheet: Sheet, path: Path, source_id: str) -> list[Row]:
    """Read the rows of one sheet of a workbook.

    Args:
        frame: The cells of the sheet, from `read_sheet` with `header=None`.
        sheet: The sheet that it is.
        path: The workbook, for the message of an error.
        source_id: The source id of the rows.

    Returns:
        One row for each sector, year and amount that is not `nd`.

    Raises:
        BuildError: If the unit line is not the one expected, the years are not consecutive
            whole years, a label of rows 5 to 10 is missing or in another row, or an amount is
            neither a number nor `nd`; the message gives the file, the sheet and the cell.
    """
    unit_cell = _cell(frame, _UNIT_ROW, 0)
    if _text(unit_cell) != sheet.unit_line:
        where = _place(path, sheet.name, _UNIT_ROW, 0)
        raise BuildError(f"{where}: the unit line is {unit_cell!r}, not {sheet.unit_line!r}")
    years = _read_years(frame, path, sheet.name)
    rows = []
    for offset, (label, sector) in enumerate(_ROWS):
        number = _FIRST_ROW + offset
        found = _cell(frame, number, 0)
        if _text(found) != label:
            where = _place(path, sheet.name, number, 0)
            raise BuildError(f"{where}: the label is {found!r}, not {label!r}")
        if sector is None:
            continue
        for column, year in enumerate(years, start=1):
            where = _place(path, sheet.name, number, column)
            amount = _amount(_cell(frame, number, column), where)
            if amount is not None:
                value = float(amount * sheet.factor)
                rows.append(
                    Row(
                        year,
                        None,
                        INDICATORS[source_id],
                        sector,
                        value,
                        sheet.unit,
                        False,
                        source_id,
                    )
                )
    return rows


def sector_parser(source_id: str) -> RowParser:
    """Return the parser of one workbook, for a `ManualFrame`.

    Args:
        source_id: `insee-deficit-sector` or `insee-debt-sector`.

    Returns:
        A function from the workbook to its rows of `macro_fr`.
    """

    def parse(files: list[Path]) -> pd.DataFrame:
        [path] = files
        rows: list[Row] = []
        for sheet in SHEETS:
            frame = read_sheet(path, sheet.name, header=None)
            rows.extend(parse_sheet(frame, sheet, path, source_id))
        return frame_of(rows)

    return parse


def manual_frames() -> tuple[ManualFrame, ...]:
    """Return the committed files of the two workbooks, for `Builder.manual_frames`."""
    return tuple(
        ManualFrame(source_id, TABLE, sector_parser(source_id)) for source_id in INDICATORS
    )


def insee_sector_rows(files: Mapping[str, list[Path]]) -> list[Row]:
    """Make the rows of the deficit and the debt by sub-sector from the committed rows.

    Args:
        files: The local files of each source, by source id; for these sources the committed
            file `macro_fr.jsonl`, whose SHA-256 the build has checked against the manifest.

    Returns:
        The rows of both workbooks, in euros and in points of GDP.
    """
    rows: list[Row] = []
    for source_id in INSEE_SECTOR_IDS:
        (path,) = files[source_id]
        frame = read_rows(path, TABLE)
        rows.extend(
            Row(
                int(r["year"]),
                None,
                str(r["indicator"]),
                str(r["sector"]),
                float(r["value"]),
                str(r["unit"]),
                bool(r["is_forecast"]),
                str(r["source_id"]),
            )
            for r in frame.to_dict("records")
        )
    return rows
