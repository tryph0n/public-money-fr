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


def mart_rows() -> pd.DataFrame:
    rows = []
    for year in range(1978, 1983):
        rows += [
            line(year, "net_lending", "S13", "pct_gdp", -2.0),
            line(year, "net_lending", "S13", "eur", -2e9),
            line(year, "gross_debt", "S13", "pct_gdp", 30.0),
            line(year, "gross_debt", "S13", "eur", 3e10),
        ]
        for sector, size in (("S1311", -1.0), ("S1313", -0.5), ("S1314", -0.5)):
            rows.append(line(year, "net_lending", sector, "pct_gdp", size))
        for sector in ("state", "odac"):
            rows.append(line(year, "net_lending", sector, "eur", -1e9))
            rows.append(line(year, "gross_debt", sector, "eur", 1e10))
    rows += [
        line(1983, "net_lending", "S13", "pct_gdp", -5.0, forecast=True),
        line(1983, "net_lending", "S13", "eur", -5e9, forecast=True),
        line(1983, "gross_debt", "S13", "pct_gdp", 35.0, forecast=True),
        line(1983, "gross_debt", "S13", "eur", 3.5e10, forecast=True),
    ]
    return pd.DataFrame(rows)


def write_fixture_mart(folder: Path) -> None:
    """Write the mart at `<folder>/finance/general_government.parquet`, as `fixture_marts` needs."""
    path = folder / "finance" / f"{TABLE}.parquet"
    path.parent.mkdir(parents=True)
    rows = mart_rows().assign(source_id=SOURCE_IDS[0])
    rows = rows.astype(
        {"year": "int16", "indicator": "string", "sector": "string", "unit": "string"}
    )
    write_table(rows, TABLE, path, list(SOURCE_IDS), schema=SCHEMA, key=KEY, changes=CHANGES)
