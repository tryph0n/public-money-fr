"""Stability programmes of December 1998 to April 2014 of `fiscal_commitments`, from one workbook.

The manifest entry `scp-database` is the workbook `scp_database.xlsx` of the European Commission:
the sheet `SCPs database` holds one row for each country, target year and vintage of a stability or
convergence programme, 35 variables in columns. The owner downloads the workbook by hand, because
its host refused the monthly refresh (the manifest entry gives the dates). `parse_workbook` runs in
`extract`, which commits its rows, and `scp_rows` reads the committed rows at the build.
`parse_workbook` keeps the rows of France and three variables, the ones that the methods read
(`INDICATORS`); the vintage is the text of the column `Publication_date`, read by
`publication_date`.

The codebook gives no unit for `gross_debt` and no meaning for the text `NA`. `gross_debt` is a
share of GDP: the value of the programme of April 2012 for 2011 is 85.8, the debt of 2011 over
GDP, as against 88.7 per cent of GDP for 2011 in AMECO (`FRA.1.0.319.0.UDGG` of
`ameco-gross-debt`, read on 24 December 2026) and 1,830 billion euros in AMECO in national
currency; a value in billions of euros would be in the thousands. `NA` is read as missing and
gives no row: `read_sheet` turns it, like the other texts that pandas reads as missing, into a
null before the builder sees a cell.

The file stores single-precision numbers (`-2.900000095367` for -2.9), so each value is rounded
to two decimals; a value that is not within `ROUNDING_TOLERANCE` of a number with two decimals
stops `extract`, because it would not be a single-precision copy of one.

Four `net_lending` cells of France hold a surplus where the Commission's own assessments of the
programmes give a deficit (`SIGN_CORRECTIONS`): the target 2002 of December 1998 (press release
IP/99/113), and the estimate 1999 and the targets 2000 and 2003 of March 2000 (IP/00/229). The
file prints 1.2, 2.1, 1.7 and 0.5; `parse_workbook` gives -1.2, -2.1, -1.7 and -0.5, the sign of a
deficit in this table, and keeps the size of each value, which is the one of the scenario that the
file uses in the same row. The corrections are a fixed list and not a rule on the sign, because a
programme can plan a surplus (April 2018 plans +0.3 for 2022). A listed cell that no longer holds
its printed value stops `extract`: the file changed, and a correction applied to another value
could publish a wrong sign.
"""

import datetime
import re
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from core.parse.errors import ParserLayoutError
from core.parse.workbook import is_empty, read_sheet
from core.tables.fiscal_commitments_rows import TABLE, Row, committed_rows, frame_of
from core.tables.manual import ManualFrame

SOURCE_ID = "scp-database"
COMMITMENT_TYPE = "stability_programme"
ENTRY_METHOD = "file"
SHEET = "SCPs database"
COUNTRY = "FR"
#: What the file and its producer are, as the one `document` of every row of the file: the file
#: gives no title for each programme, and `document_date` tells the vintages apart.
DOCUMENT = (
    "Stability and convergence programmes database (scp_database.xlsx), "
    "European Commission, DG Economic and Financial Affairs"
)
#: The variables of the file that the table keeps, with their unit.
INDICATORS: dict[str, str] = {
    "net_lending": "pct_gdp",
    "gross_debt": "pct_gdp",
    "real_growth": "pct",
}
#: The columns that the parser reads.
COLUMNS = ("country", "year", "Publication_date", *INDICATORS)
#: Largest distance between a stored value and its rounding to two decimals. Single-precision
#: numbers of the size of a share of GDP are within 0.00001 of the number that they stand for.
ROUNDING_TOLERANCE = 1e-4

MONTHS = (
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)


class ScpFileError(ParserLayoutError):
    """The workbook of the Commission has another layout or value than the parser expects."""


class SignCorrection(NamedTuple):
    """A cell of the file whose sign contradicts the assessment of the Commission."""

    printed: float
    value: float
    source: str


_IP_99_113 = (
    "press release IP/99/113 of 16 February 1999, https://ec.europa.eu/economy_finance/"
    "economic_governance/sgp/pdf/20_scps/1998-99/03_commission/fr_1999-02-16_recommendation_en.pdf"
)
_IP_00_229 = (
    "press release IP/00/229 of 8 March 2000, https://ec.europa.eu/economy_finance/"
    "economic_governance/sgp/pdf/20_scps/1999-00/03_commission/fr_2000-03-08_recommendation_en.pdf"
)
#: The cells of France that the file prints as a surplus and that the Commission's assessments give
#: as a deficit, by vintage (`document_date`), target year and indicator, read on 26 December 2026.
#: Only the sign changes: the size is the one of the scenario of the same row.
SIGN_CORRECTIONS: dict[tuple[datetime.date, int, str], SignCorrection] = {
    (datetime.date(1998, 12, 1), 2002, "net_lending"): SignCorrection(
        1.2, -1.2, f"{_IP_99_113}: deficit between 0.8% and 1.2% of GDP in 2002"
    ),
    (datetime.date(2000, 3, 1), 1999, "net_lending"): SignCorrection(
        2.1, -2.1, f"{_IP_00_229}: deficit outcome for 1999 lower than the 2.1% of GDP estimated"
    ),
    (datetime.date(2000, 3, 1), 2000, "net_lending"): SignCorrection(
        1.7, -1.7, f"{_IP_00_229}: deficit of 1.7% of GDP in 2000"
    ),
    (datetime.date(2000, 3, 1), 2003, "net_lending"): SignCorrection(
        0.5, -0.5, f"{_IP_00_229}: deficit between 0.3% and 0.5% of GDP by 2003"
    ),
}

_WORD = re.compile(r"[A-Za-z]+")
_YEAR = re.compile(r"\d{4}")


def publication_date(text: str, where: str) -> datetime.date:
    """Read the vintage of a programme from the text of the column `Publication_date`.

    The month is read from the first three letters of the first word, so that `Deccember 2003`
    gives December; the year is the first four digits, so that `January2001` gives 2001.

    Args:
        text: The text of the cell, for example `April 2014`.
        where: The place of the cell, for the message of an error.

    Returns:
        The first day of the month.

    Raises:
        ScpFileError: If the text holds no month or no four-digit year, because a wrong date would
            put a value in the wrong vintage; the message gives the place and the text.
    """
    word = _WORD.search(text)
    year = _YEAR.search(text)
    abbreviation = word.group()[:3].lower() if word else ""
    if abbreviation not in MONTHS or year is None:
        raise ScpFileError(f"{where}: Publication_date {text!r}: no month and year")
    return datetime.date(int(year.group()), MONTHS.index(abbreviation) + 1, 1)


def _year(cell: object, where: str) -> int:
    """Read the target year of a row."""
    try:
        return int(str(cell))
    except ValueError:
        raise ScpFileError(f"{where}: {cell!r} is not a year") from None


def _value(cell: object, where: str) -> float | None:
    """Round a cell to two decimals; None for a missing cell (a null, which includes `NA`)."""
    if is_empty(cell):
        return None
    try:
        number = float(str(cell).strip())
    except ValueError:
        raise ScpFileError(f"{where}: not a number: {cell!r}") from None
    rounded = round(number, 2)
    if abs(number - rounded) > ROUNDING_TOLERANCE:
        raise ScpFileError(f"{where}: {cell!r} is not a number with two decimals")
    return rounded


def parse_workbook(files: list[Path]) -> pd.DataFrame:
    """Read the workbook of the Commission into rows of `fiscal_commitments`, for `extract`.

    Args:
        files: The workbook, as the one file of the source.

    Returns:
        One row for each France row of the sheet and each variable of `INDICATORS` that has a
        value; a cell that is missing gives no row. The four cells of `SIGN_CORRECTIONS` give
        their corrected value, a deficit; every other value keeps its sign.

    Raises:
        WorkbookError: If the workbook lacks the sheet.
        ScpFileError: If the sheet lacks a column of `COLUMNS`, a `year` is not a whole number, a
            `Publication_date` text holds no month or no year, a value is not a number with at most
            two decimals once the single-precision noise is gone, or a cell of `SIGN_CORRECTIONS`
            does not hold its printed value (the message gives both values). The message names the
            file, the sheet and the row or the column.
    """
    [path] = files
    sheet = read_sheet(path, SHEET)
    place = f"{path.name}, sheet {SHEET}"
    missing = [column for column in COLUMNS if column not in sheet.columns]
    if missing:
        raise ScpFileError(f"{place}: no column {', '.join(missing)}")
    rows: list[Row] = []
    for number, record in enumerate(sheet.to_dict("records"), start=2):
        if record["country"] != COUNTRY:
            continue
        row = f"{place}, row {number}"
        year = _year(record["year"], row)
        date = publication_date(str(record["Publication_date"]), row)
        for indicator, unit in INDICATORS.items():
            where = f"{row}: {record['Publication_date']}, {year}, {indicator}"
            value = _value(record[indicator], where)
            correction = SIGN_CORRECTIONS.get((date, year, indicator))
            if correction is not None:
                if value != correction.printed:
                    raise ScpFileError(
                        f"{where}: the file holds {value!r}, not the printed value "
                        f"{correction.printed!r} of the sign correction; the file changed"
                    )
                value = correction.value
            if value is not None:
                rows.append(
                    Row(
                        COMMITMENT_TYPE,
                        DOCUMENT,
                        date,
                        None,
                        ENTRY_METHOD,
                        year,
                        indicator,
                        value,
                        unit,
                        SOURCE_ID,
                    )
                )
    return frame_of(rows)


def scp_frames() -> tuple[ManualFrame, ...]:
    """Declare the committed file of the workbook (`Builder.manual_frames`)."""
    return (ManualFrame(SOURCE_ID, TABLE, parse_workbook),)


def scp_rows(files: Mapping[str, list[Path]]) -> list[Row]:
    """Read the committed rows of the workbook as `Row`.

    Args:
        files: The local files of each source, by source id; for a manual source, the committed
            rows that `build` gives.

    Returns:
        The rows of the workbook, in the order of the sheet.

    Raises:
        ManualRowsError: If the committed file is for another table or a cell does not convert.
    """
    return committed_rows(files, (SOURCE_ID,))


CHANGES: dict[str, str] = {
    SOURCE_ID: (
        "The rows of France (country FR) of the sheet SCPs database are kept, and three of the "
        "35 variables: net_lending and gross_debt, as a share of GDP, and real_growth, in per "
        "cent. The text of Publication_date is read as a date, the first day of the month that "
        "it names, which is the vintage of the programme (document_date). Each value is rounded "
        "to two decimals, because the file stores single-precision numbers. The text NA is read "
        "as missing and gives no row. The document column names the file and its producer, the "
        "same on every row, because the file gives no title for each programme. "
        "Source error (European Commission, file scp_database.xlsx): four net_lending cells of "
        "France hold a surplus where the Commission's assessments give a deficit: 1.2 for 2002 "
        "in the programme of December 1998 (press release IP/99/113 of 16 February 1999: "
        "deficit between 0.8% and 1.2% of GDP in 2002), and 2.1 for 1999, 1.7 for 2000 and 0.5 "
        "for 2003 in the programme of March 2000 (press release IP/00/229 of 8 March 2000: "
        "deficit outcome for 1999 lower than the 2.1% estimated, deficit of 1.7% in 2000, "
        "between 0.3% and 0.5% by 2003). Project choice: these four values are -1.2, -2.1, -1.7 "
        "and -0.5, because net_lending is negative for a deficit in this table and only the sign "
        "is wrong: the size is the one of the scenario that the file uses in the same row. The "
        "other values keep their sign, because a programme can plan a surplus."
    )
}
