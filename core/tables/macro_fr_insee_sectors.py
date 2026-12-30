"""Insee files of `macro_fr`: the deficit and the debt of general government by sub-sector.

The manifest entries `insee-deficit-sector` and `insee-debt-sector` are two workbooks of Insee
(national accounts, base 2020) that the owner downloads by hand, because the robots file of
www.insee.fr refuses `.xlsx` files to robots. Each has the sheets `Figure 1` (billions of euros)
and `Figure 2` (points of GDP), with the years in row 4 and the sectors in rows 5 to 10.
`sector_parser` reads one workbook into rows of `macro_fr`, `extract` commits them, and
`insee_sector_rows` reads the committed rows at the build.

A cell `nd` (no data available) gives no row, except from 1978 in central government, the State and
the ODAC, where it stops `extract`. The amounts of `Figure 1` are multiplied by one billion to give
the unit `eur`; those of `Figure 2` are the unit `pct_gdp`. The sign is kept: the
deficit file gives net lending, negative for a net borrowing.

The State and the ODAC rows start in 1978: before, in the deficit file, central government is not
the State plus the ODAC, so one of the two is wrong and the file does not say which. From 1978 the
parser checks that identity in each year, and stops when it breaks.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.errors import ParserLayoutError
from core.parse.workbook import column_letters, is_empty, read_sheet
from core.tables.macro_fr_rows import BILLION, GENERAL_GOVERNMENT, Row, frame_of
from core.tables.manual import ManualFrame, RowParser, read_rows

TABLE = "macro_fr"
DEFICIT_ID = "insee-deficit-sector"
DEBT_ID = "insee-debt-sector"
#: The indicator of the rows of each source.
INDICATORS = {DEFICIT_ID: "net_lending", DEBT_ID: "gross_debt"}
INSEE_SECTOR_IDS = tuple(INDICATORS)

#: The label of rows 5 to 10 (compared without the spaces at both ends) and the sector of each.
_ROWS: tuple[tuple[str, str], ...] = (
    ("Administration publique centrale", "S1311"),
    ("État", "state"),
    ("Organismes divers d'administration centrale", "odac"),
    ("Administrations publiques locales", "S1313"),
    ("Administrations de sécurité sociale", "S1314"),
    ("Ensemble", GENERAL_GOVERNMENT),
)
_FIRST_ROW = 5
_YEAR_ROW = 4
_UNIT_ROW = 3
_NO_DATA = "nd"
#: The first year of the State and the ODAC rows and of the check that central government is
#: the State plus the ODAC. A fixed year, not found from the identity: a year from 1978 that
#: breaks it must stop `extract`, not drop its rows.
FIRST_YEAR_STATE_ODAC = 1978
_STATE_ODAC_SECTORS = frozenset({"state", "odac"})


class SectorFileError(ParserLayoutError):
    """A sheet of an Insee sub-sector workbook has another layout than the reader expects."""


@dataclass(frozen=True)
class Sheet:
    """One sheet of the two workbooks: its unit line, its unit in the table and its factor."""

    name: str
    unit_line: str
    unit: str
    factor: Decimal
    #: Largest gap, in the unit of the sheet, between central government and the State plus the
    #: ODAC (the rounding of the cells).
    tolerance: Decimal


SHEETS = (
    Sheet("Figure 1", "en milliards d'euros", "eur", BILLION, Decimal("0.1")),
    Sheet("Figure 2", "en % du PIB", "pct_gdp", Decimal(1), Decimal("0.1")),
)

CHANGES: dict[str, str] = {
    DEFICIT_ID: (
        "The net lending (+) or net borrowing (-) of the sheets Figure 1 and Figure 2 of the "
        "workbook of Insee (national accounts, base 2020) is read "
        "for general government, central government, the State, the organismes divers "
        "d'administration centrale (odac), local government and social security funds. The "
        "amounts in billions of euros are multiplied by one billion to give euros, and the "
        "values in per cent of GDP are kept as pct_gdp. A cell nd (no data available) gives no "
        "row, except from 1978 in central government, the State and the ODAC, where the extraction "
        "stops. Source limit (Insee, file econ-fin-pub-deficit-secteur.xlsx): in each year from "
        "1959 to 1977, central government differs from the State plus the ODAC by 1.126 to 6.502 "
        "billion euros (0.5 to 5.0 points of GDP), so one of the two rows is wrong and the file "
        "does not say which; from 1978 the gap is at most 0.001 billion euros and 0.1 point. "
        "Choice of the project: the State and the ODAC start in 1978, so that the table holds no "
        "value that its own source contradicts, and the parser stops when the identity breaks "
        "from 1978 (more than 0.1 billion euros or 0.1 point). "
        "Source limit (Insee, file fichemethodo17_B2020_retropolation.pdf, fiche "
        "méthodologique n°17): the years of base 2020 before 2019 are given by a back cast, "
        "not by the usual production process, and the revisions of base 2020 that Insee "
        "documents (note of March 2024) start in 1995. "
        "The provisional and semi-definitive years that the page marks are not marked."
    ),
    DEBT_ID: (
        "The Maastricht debt at 31 December of the sheets Figure 1 and Figure 2 of the workbook "
        "of Insee (national accounts, base 2020) is read for general "
        "government, central government, the State, the organismes divers d'administration "
        "centrale (odac, read from 1978 like the State), local government and social security "
        "funds. The amounts in billions of euros are multiplied by one billion to give euros, "
        "and the values in per cent of GDP are kept as pct_gdp. "
        "Source limit (Insee, file fichemethodo17_B2020_retropolation.pdf, fiche "
        "méthodologique n°17): the years of base 2020 before 2019 are given by a back cast, "
        "not by the usual production process, and the revisions of base 2020 that Insee "
        "documents (note of March 2024) start in 1995. "
        "The provisional and semi-definitive years that the page marks are not marked."
    ),
}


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
            raise SectorFileError(f"{where}: {cell!r} is not a whole year")
        if years and int(cell) != years[-1] + 1:
            raise SectorFileError(f"{where}: year {int(cell)} does not follow {years[-1]}")
        years.append(int(cell))
    if not years:
        raise SectorFileError(f"{_place(path, sheet, _YEAR_ROW, 1)}: no year")
    for column in range(len(years) + 1, frame.shape[1]):
        if not is_empty(_cell(frame, _YEAR_ROW, column)):
            raise SectorFileError(f"{_place(path, sheet, _YEAR_ROW, column)}: a year after a gap")
    return years


def _amount(cell: Any, where: str) -> Decimal | None:
    """Return the amount of a cell, or None for `nd`."""
    if isinstance(cell, str) and cell.strip() == _NO_DATA:
        return None
    if isinstance(cell, bool) or not isinstance(cell, int | float) or is_empty(cell):
        raise SectorFileError(f"{where}: {cell!r} is neither a number nor {_NO_DATA}")
    return Decimal(repr(cell))


def _check_central_government(
    frame: pd.DataFrame, sheet: Sheet, path: Path, years: list[int]
) -> None:
    """Check that central government is the State plus the ODAC in each year from 1978.

    The cells are compared as `Decimal`, in the unit of the sheet.

    Raises:
        SectorFileError: If one of the three cells of a year is `nd` or not a number, or if the
            gap is above the tolerance of the sheet.
    """
    for column, year in enumerate(years, start=1):
        if year < FIRST_YEAR_STATE_ODAC:
            continue
        amounts = []
        for number in (_FIRST_ROW, _FIRST_ROW + 1, _FIRST_ROW + 2):
            where = _place(path, sheet.name, number, column)
            amount = _amount(_cell(frame, number, column), where)
            if amount is None:
                raise SectorFileError(
                    f"{where}: nd in {year}, so central government cannot be checked against "
                    "the State plus the ODAC"
                )
            amounts.append(amount)
        central, state, odac = amounts
        if abs(central - state - odac) > sheet.tolerance:
            raise SectorFileError(
                f"{path.name}, sheet {sheet.name}, year {year}: central government {central} is "
                f"not the State {state} plus the ODAC {odac} within {sheet.tolerance}"
            )


def parse_sheet(frame: pd.DataFrame, sheet: Sheet, path: Path, source_id: str) -> list[Row]:
    """Read the rows of one sheet of a workbook.

    Args:
        frame: The cells of the sheet, from `read_sheet` with `header=None`.
        sheet: The sheet that it is.
        path: The workbook, for the message of an error.
        source_id: The source id of the rows.

    Returns:
        One row for each sector, year and amount that is not `nd`, without the State and the
        ODAC before 1978.

    Raises:
        SectorFileError: If the unit line is not the one expected, the years are not consecutive
            whole years, a label of rows 5 to 10 is missing or in another row, or an amount is
            neither a number nor `nd`, or, from 1978, central government, the State or the ODAC
            is `nd`, or central government differs from the State plus the ODAC by more than the
            tolerance of the sheet; the message gives the file, the sheet and the cell or year.
    """
    unit_cell = _cell(frame, _UNIT_ROW, 0)
    if _text(unit_cell) != sheet.unit_line:
        where = _place(path, sheet.name, _UNIT_ROW, 0)
        raise SectorFileError(f"{where}: the unit line is {unit_cell!r}, not {sheet.unit_line!r}")
    years = _read_years(frame, path, sheet.name)
    rows = []
    for offset, (label, sector) in enumerate(_ROWS):
        number = _FIRST_ROW + offset
        found = _cell(frame, number, 0)
        if _text(found) != label:
            where = _place(path, sheet.name, number, 0)
            raise SectorFileError(f"{where}: the label is {found!r}, not {label!r}")
        for column, year in enumerate(years, start=1):
            where = _place(path, sheet.name, number, column)
            amount = _amount(_cell(frame, number, column), where)
            too_early = sector in _STATE_ODAC_SECTORS and year < FIRST_YEAR_STATE_ODAC
            if amount is not None and not too_early:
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
    _check_central_government(frame, sheet, path, years)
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
