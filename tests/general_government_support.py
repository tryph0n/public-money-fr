"""Rows and file of a small `general_government` mart, for the tests of the page and of the site."""

from pathlib import Path

import pandas as pd

from core.tables.writer import write_table
from projects.public_finance.general_government import CHANGES, KEY, SCHEMA, SOURCE_IDS, TABLE


def line(
    year: int, indicator: str, sector: str, unit: str, value: float, forecast: bool = False
) -> dict[str, object]:
    return {
        "year": year,
        "indicator": indicator,
        "sector": sector,
        "unit": unit,
        "value": value,
        "is_forecast": forecast,
        "source_id": "test",
    }


FIRST_YEAR = 1993
DEFICIT = (-2.0, -4.0, -3.5, -1.0, 1.0)
DEBT = (40.0, 30.0, 50.0, 45.0, 42.0)
ODAC_DEBT = (4e9, 5e9, 9e9, 9.5e9, 9.8e9)
ODAC_BALANCE = (1.0e9, 1.1e9, -2.0e9, 1.2e9, 1.4e9)


def mart_rows(deficit: tuple[float, ...] = DEFICIT, debt: tuple[float, ...] = DEBT) -> pd.DataFrame:
    """Return the rows of a mart from 1993, with one forecast year after the given outturn years.

    Each series has its own values (the State, the ODAC and central government differ), so that a
    chart that swaps two series or adds a third one gives other numbers.
    """
    rows = []
    for index, (balance, level) in enumerate(zip(deficit, debt, strict=True)):
        year = FIRST_YEAR + index
        rows += [
            line(year, "net_lending", "S13", "pct_gdp", balance),
            line(year, "net_lending", "S13", "eur", balance * 1.5e9),
            line(year, "gross_debt", "S13", "pct_gdp", level),
            line(year, "gross_debt", "S13", "eur", level * 1.5e9),
            line(year, "net_lending", "S1311", "pct_gdp", -1.0),
            line(year, "net_lending", "S1311", "eur", -2e9),
            line(year, "net_lending", "S1313", "pct_gdp", -0.5),
            line(year, "net_lending", "S1314", "pct_gdp", 0.25 if year == 1996 else -0.25),
            line(year, "net_lending", "state", "eur", -3e9),
            line(year, "net_lending", "odac", "eur", ODAC_BALANCE[index]),
            line(year, "gross_debt", "state", "eur", 2e10),
            line(year, "gross_debt", "odac", "eur", ODAC_DEBT[index]),
            line(year, "gross_debt", "S1311", "eur", 3e10),
        ]
    forecast_year = FIRST_YEAR + len(deficit)
    rows += [
        line(forecast_year, "net_lending", "S13", "pct_gdp", -5.0, forecast=True),
        line(forecast_year, "net_lending", "S13", "eur", -7.5e9, forecast=True),
        line(forecast_year, "gross_debt", "S13", "pct_gdp", 60.0, forecast=True),
        line(forecast_year, "gross_debt", "S13", "eur", 9e10, forecast=True),
    ]
    return pd.DataFrame(rows)


def write_fixture_mart(folder: Path) -> None:
    """Write the mart at `<folder>/finance/general_government.parquet`, as `fixture_marts` needs."""
    path = folder / "finance" / f"{TABLE}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = mart_rows().assign(source_id=SOURCE_IDS[0])
    rows = rows.astype(
        {"year": "int16", "indicator": "string", "sector": "string", "unit": "string"}
    )
    write_table(rows, TABLE, path, list(SOURCE_IDS), schema=SCHEMA, key=KEY, changes=CHANGES)
