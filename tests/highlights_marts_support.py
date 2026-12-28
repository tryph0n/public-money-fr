"""The fixture mart of the highlights: the rules on small tables that give entries of each kind."""

from dataclasses import replace
from pathlib import Path

import pandas as pd

from core.tables.build import TableRef
from projects.public_finance import debt_arithmetic
from projects.public_finance import highlights as h
from projects.public_finance.revenue_balance import NET_REVENUE_TOTAL
from tests.highlights_support import execution_figures, revenue, spending, spending_total
from tests.marts_support import write_marts

#: What the build says of these sources, whose licence asks to name the changes.
CHANGES = dict.fromkeys(
    ("ameco-gdp", "ameco-net-lending", "stability-programme-france-2021"), "one row per year"
)


def gdp(year: int, amount: float) -> pd.DataFrame:
    """Return the row of `macro_fr` that gives the GDP of a year, in euros."""
    row = {"year": year, "month": None, "indicator": "gdp", "sector": None, "unit": "eur"}
    return pd.DataFrame(
        [row | {"is_forecast": False, "value": amount, "source_id": debt_arithmetic.AMECO_GDP}]
    )


def tables() -> dict[TableRef, pd.DataFrame]:
    """Return the tables that the builder reads, with one entry or more for each rule."""
    commitments, arithmetic, growth = execution_figures(2022, 0.56, 1.46, -1.28)
    programmes = [
        *(
            spending("203", year, "4000000000.00", "8000000000.00", funds=funds)
            for year, funds in ((2021, None), (2022, None), (2023, "3900000000.00"))
        ),
        *(spending("114", year, "2500000000.00", "1700000000.00") for year in range(2020, 2023)),
        *(
            spending("821", year, "7500000000.00", "6700000000.00", part="CCF")
            for year in range(2010, 2013)
        ),
        spending("356", 2020, None, "17806210860.95"),
        spending("356", 2021, None, "2601087108.95"),
        spending("827", 2020, None, "800000000.00", part="CCF"),
        # Two files give the executed amount, and one of them the voted amount too.
        spending("854", 2010, "0.00", "4448547068.00", part="CCF")
        | {"executed_source_id": "execution-2010-ccf-cp; voted-2011-ccf"},
    ]
    return {
        h.SPENDING: pd.DataFrame(programmes),
        h.REVENUE: pd.DataFrame(
            [
                revenue(NET_REVENUE_TOTAL, 2022, "300000000000.00", "340000000000.00"),
                revenue("Impôt sur les sociétés", 2022, "40000000000.00", "62000000000.00"),
            ]
        ),
        h.TOTALS: spending_total(2020, "336000000000.00", "55000000000.00"),
        h.COMMITMENTS: commitments,
        h.ARITHMETIC: arithmetic,
        h.GROWTH: growth,
        h.MACRO: gdp(2022, 2_654_000_000_000.0),
    }


def publish(folder: Path) -> None:
    """Write the fixture mart into `<folder>/finance/`."""
    rows = h.assemble({}, {}, tables())
    sources = sorted({source for cell in rows["source_ids"] for source in cell.split("; ")})
    builders = [replace(builder, changes=CHANGES) for builder in h.builders()]
    write_marts(folder, builders, {h.TABLE: rows}, {h.TABLE: sources})
