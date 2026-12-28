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


def publish(folder: Path) -> None:
    """Write the fixture mart into `<folder>/finance/`."""
    builders = [replace(builder, changes=CHANGES) for builder in da.builders()]
    write_marts(folder, builders, {da.TABLE: frame()}, {da.TABLE: SOURCES})
