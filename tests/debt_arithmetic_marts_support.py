"""The fixture mart of rule B: four years that hold the break of 1995 and the years around 1996."""

from dataclasses import replace
from pathlib import Path

import pandas as pd

from projects.public_finance import debt_arithmetic as da
from tests.marts_support import write_marts

YEARS = [1994, 1995, 1996, 1997]
ADJUSTMENTS = [0.5, 2.82, -0.4, 0.2]
SOURCES = [da.AMECO_BALANCE, da.AMECO_GDP, da.INSEE_DEBT]
#: What the build says of these sources, whose licence asks to name the changes.
CHANGES = dict.fromkeys(SOURCES, "one row per year")


def frame() -> pd.DataFrame:
    """Return the rows of the mart, with the types of its schema."""
    return da.SCHEMA.validate(
        pd.DataFrame(
            {
                "year": YEARS,
                "interest_rate": [0.07, 0.069, 0.064, 0.06],
                "gdp_growth": [0.03, 0.035, 0.027, 0.034],
                "previous_debt_ratio": [41.0, 48.2, 51.6, 57.8],
                "debt_ratio": [48.2, 51.6, 57.8, 60.6],
                "primary_balance": [-2.1, -1.65, -0.28, -0.16],
                "stable_primary_balance": [1.8, 1.72, 2.08, 1.55],
                "gap": [-3.9, -3.38, -2.36, -1.71],
                "stock_flow_adjustment": ADJUSTMENTS,
            }
        ).astype({"year": "int16"})
    )


def frame_over(first_year: int, last_year: int) -> pd.DataFrame:
    """Return the rows of `frame`, with its first row repeated for each year from `first_year` and
    its last row for each year to `last_year`."""
    rows = frame()
    before, after = YEARS[0] - first_year, last_year - YEARS[-1]
    places = [0] * before + list(range(len(rows))) + [len(rows) - 1] * after
    years = pd.Series(range(first_year, last_year + 1), dtype="int16")
    return rows.iloc[places].reset_index(drop=True).assign(year=years)


def publish(folder: Path) -> None:
    """Write the fixture mart into `<folder>/finance/`, with the years of the real one, because the
    drawing names the year 1995 at its place among them."""
    builders = [replace(builder, changes=CHANGES) for builder in da.builders()]
    write_marts(folder, builders, {da.TABLE: frame_over(1979, 2025)}, {da.TABLE: SOURCES})
