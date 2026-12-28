"""AMECO series of `macro_fr`: general government of France and its GDP, from three chapter zips.

The three manifest entries of kind `archive` hold one text file each (`AMECO16.TXT`,
`AMECO18.TXT`, `AMECO6.TXT`): one semicolon-separated line for each series of each country, one
column for each year. `ameco_rows` reads only the header line and the lines of the series that
each entry lists in `access.series` (`core.fetch.series.series_lines`), the lines that its
series checksum covers, so a change of any other line cannot reach the table.

`SERIES` is the one list of what is read: the AMECO series id, the project name of the series,
its sector and unit, and the factor from the unit of the file to the unit of the table. The
amounts are the national-currency series (`FRA.1.0.0.0.<code>`, billions of euro-denominated
francs before 1999 and of euros from then on), which start in the year of the table of the
ticket and give the euro amounts at the fixed rate of conversion; the Mrd EUR series convert the
years before 1999 at the rates of the ECU. The shares of GDP (`FRA.1.0.319.0.<code>`) are the
same on both bases.

`real_growth` is computed here: AMECO gives the level of GDP at 2020 reference levels
(`FRA.1.1.0.0.OVGD`) and no growth rate, and `macro_fr` has no unit for a level at constant prices.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from core.fetch.series import series_lines
from core.parse.decoding import read_table
from core.parse.numbers import parse_amount
from core.sources.manifest import Source
from core.tables.macro_fr_rows import BILLION, GENERAL_GOVERNMENT, Row

NET_LENDING_ID = "ameco-net-lending"
GROSS_DEBT_ID = "ameco-gross-debt"
GDP_ID = "ameco-gdp"
AMECO_IDS = (NET_LENDING_ID, GROSS_DEBT_ID, GDP_ID)

MISSING = "NA"
_PERCENT = Decimal(100)
#: The level of GDP at 2020 reference levels, from which `real_growth` is computed.
REAL_GDP_CODE = "FRA.1.1.0.0.OVGD"
_YEAR = re.compile(r"^\d{4}$")


@dataclass(frozen=True)
class Series:
    """One AMECO series that goes to the table as it is, with its name, sector and unit."""

    source_id: str
    code: str
    indicator: str
    #: None for a series of no sector (GDP, which is not a measure of general government).
    sector: str | None
    unit: str
    #: The factor from a value of the file to a value of the table.
    factor: Decimal = Decimal(1)


def _pair(source_id: str, ameco_code: str, indicator: str) -> list[Series]:
    """Give the series of general government in euros and as a share of GDP of one AMECO code."""
    return [
        Series(
            source_id, f"FRA.1.0.0.0.{ameco_code}", indicator, GENERAL_GOVERNMENT, "eur", BILLION
        ),
        Series(source_id, f"FRA.1.0.319.0.{ameco_code}", indicator, GENERAL_GOVERNMENT, "pct_gdp"),
    ]


SERIES: tuple[Series, ...] = (
    *_pair(NET_LENDING_ID, "UBLGE", "net_lending"),
    *_pair(NET_LENDING_ID, "UBLGI", "primary_balance"),
    *_pair(NET_LENDING_ID, "UYIGE", "interest_expenditure"),
    *_pair(GROSS_DEBT_ID, "UDGG", "gross_debt"),
    *_pair(GROSS_DEBT_ID, "UDGGL", "gross_debt_linked"),
    Series(GDP_ID, "FRA.1.0.0.0.UVGD", "gdp", None, "eur", BILLION),
)

CHANGES: dict[str, str] = {
    NET_LENDING_ID: (
        "Six series of France are selected from AMECO16.TXT: net lending (UBLGE), net lending "
        "excluding interest, called primary balance (UBLGI) and interest paid (UYIGE) of "
        "general government, each in national currency and as a percentage of GDP. The "
        "national-currency amounts, in billions of euros (of euro-denominated francs before "
        "1999), are multiplied by one billion to give euros; the years from the one that holds "
        "the date of last update of the entry are flagged as forecasts. One row is written for "
        "each year and series, and the years that AMECO marks NA give no row."
    ),
    GROSS_DEBT_ID: (
        "Four series of France are selected from AMECO18.TXT: the gross debt of general "
        "government (UDGG) and its linked series with former definitions (UDGGL, named "
        "gross_debt_linked), each in national currency and as a percentage of GDP. The "
        "national-currency amounts, in billions of euros (of euro-denominated francs before "
        "1999), are multiplied by one billion to give euros; the years from the one that holds "
        "the date of last update of the entry are flagged as forecasts. One row is written for "
        "each year and series, and the years that AMECO marks NA give no row. Source limit "
        "(European Commission, AMECO, file AMECO18.TXT): in each year from 1978 to 1994, UDGG in "
        "euros is 6.1 to 18.5 billion euros (2 to 8 %) above the Insee debt of base 2020 and "
        "UDGGL differs from it by 0.4 to 2.5 billion euros; from 1995 to 2025 both are equal to "
        "it within 0.011 billion euros. So for each year from 1978 to 2025 macro_fr holds three "
        "values in euros of the debt of general government, and a reader selects one source."
    ),
    GDP_ID: (
        "Two series of France are selected from AMECO6.TXT: GDP at current prices (UVGD), in "
        "national currency in billions of euros (of euro-denominated francs before 1999), "
        "multiplied by one billion to give euros, and GDP at 2020 reference levels (OVGD). The "
        "growth of real GDP is computed by the project, not published by AMECO: for each year "
        "from the second, the level of the year over the level of the year before, minus one, in "
        "per cent (series real_growth). The years from the one that holds the date of last "
        "update of the entry are flagged as forecasts. One row is written for each year and "
        "series, and the years that AMECO marks NA give no row."
    ),
}


def read_series(path: Path, codes: list[str], where: str) -> dict[str, dict[int, Decimal]]:
    """Read the lines of the listed series of an AMECO text file, and no other line.

    The lines are decoded as ISO-8859-1, the encoding that the manifest gives for the files,
    so that every byte decodes. A year cell that is `NA` once its spaces are removed is missing.

    Args:
        path: The text file of one chapter.
        codes: The series ids that the manifest entry lists in `access.series`.
        where: The source id, which starts the message of an error.

    Returns:
        For each series id, the value of each year; a year that the file marks `NA` is left out.

    Raises:
        ValueError: If a listed series has no line or a cell is not a number; the message starts
            with `where`. A cell that is `NA` or empty is left out.
    """
    lines, missing = series_lines(path.read_bytes(), codes)
    if missing:
        raise ValueError(f"{where}: no line for the series {', '.join(missing)}")
    table = read_table(b"\n".join(lines), na_values=(MISSING,), encoding="iso-8859-1")
    years = {int(name): name for name in table.columns if _YEAR.match(str(name))}
    values: dict[str, dict[int, Decimal]] = {}
    for _, row in table.iterrows():
        code = str(row["CODE"])
        series: dict[int, Decimal] = {}
        for year, column in years.items():
            cell = row[column]
            if isinstance(cell, str) and cell.strip() != MISSING:
                amount = parse_amount(cell, f"{where}: {code}, {year}")
                if amount is not None:
                    series[year] = amount
        values[code] = series
    return values


def _rows(series: Series, values: Mapping[int, Decimal], first_forecast: int) -> list[Row]:
    return [
        Row(
            year,
            None,
            series.indicator,
            series.sector,
            float(value * series.factor),
            series.unit,
            year >= first_forecast,
            series.source_id,
        )
        for year, value in values.items()
    ]


def real_growth(levels: Mapping[int, Decimal]) -> dict[int, Decimal]:
    """Compute the growth of a level on the year before, in per cent, for each year with both.

    Args:
        levels: The level of each year.

    Returns:
        The growth of each year that has a level and whose year before has one, in per cent.
    """
    return {
        year: (level / levels[year - 1] - 1) * _PERCENT
        for year, level in levels.items()
        if year - 1 in levels
    }


def ameco_rows(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> list[Row]:
    """Make the AMECO rows of `macro_fr` from the three AMECO files.

    Args:
        files: The local files of each source, by source id.
        sources: The manifest entry of each source, by source id.

    Returns:
        The rows of `macro_fr` for the three files, all with no month.

    Raises:
        ValueError: If a listed series has no line, a cell is not a number, or an entry has no
            `last_update`; the message names the source.
    """
    rows: list[Row] = []
    for source_id in AMECO_IDS:
        source = sources[source_id]
        if source.last_update is None:
            raise ValueError(f"{source_id}: no last_update in the manifest, so no forecast year")
        first_forecast = source.last_update.date.year
        listed = source.access["series"]
        wanted = [series for series in SERIES if series.source_id == source_id]
        unlisted = [series.code for series in wanted if series.code not in listed]
        if source_id == GDP_ID and REAL_GDP_CODE not in listed:
            unlisted.append(REAL_GDP_CODE)
        if unlisted:
            raise ValueError(f"{source_id}: access.series does not list {', '.join(unlisted)}")
        (path,) = files[source_id]
        values = read_series(path, listed, source_id)
        for series in wanted:
            rows += _rows(series, values[series.code], first_forecast)
        if source_id == GDP_ID:
            rows += _rows(
                Series(GDP_ID, REAL_GDP_CODE, "real_growth", None, "pct"),
                real_growth(values[REAL_GDP_CODE]),
                first_forecast,
            )
    return rows
