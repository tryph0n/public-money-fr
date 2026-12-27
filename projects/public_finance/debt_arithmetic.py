"""Builder of `debt_arithmetic`: rule B of test 3, the arithmetic of the debt, for each closed year.

For each year t, the table gives the primary balance that would have kept the debt ratio at its
level of the year before, and the gap between the actual primary balance and it, for general
government (`docs/test_3_execution.md`, "Rule B"):

    r(t)   = interest(t) / debt(t-1)                  fraction
    g(t)   = GDP(t) / GDP(t-1) - 1                    fraction, GDP at current prices
    pb*(t) = d(t-1) * (r(t) - g(t)) / (1 + g(t))      points of GDP
    gap(t) = pb(t) - pb*(t)                           points of GDP
    adjustment(t) = d(t) - d(t-1) + gap(t)            points of GDP, what the rule ignores

`d` is the debt ratio and `pb` the primary balance, in points of GDP (a surplus is positive); `r`
and `g` are fractions (0.02 for 2 %), because a percentage in their place gives a result that is
wrong by a factor of 100.

The inputs come from `macro_fr`, each series by its `source_id`, because the table also holds the
AMECO debt and other rows of general government with the same `indicator`: the interest, the
primary balance and the GDP from AMECO, the debt in euros and as a ratio from Insee (`insee-debt-
sector`, national accounts in base 2020, for every year). The AMECO debt is never used: before 1995
it is not in the base of the Insee debt. A year with `is_forecast` true has no row, and neither has
a year that lacks an input, among them the first year of the debt (1978), so the first row is 1979.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef

TABLE = "debt_arithmetic"
DATASET = "finance"
MACRO = TableRef("core", "macro_fr")
SECTOR = "S13"
AMECO_BALANCE = "ameco-net-lending"
AMECO_GDP = "ameco-gdp"
INSEE_DEBT = "insee-debt-sector"
#: Decimals kept: the fractions have more digits than the points (those of AMECO and Insee).
FRACTION_DECIMALS = 8
POINT_DECIMALS = 6

#: The series of `macro_fr` that the table reads: name, `indicator`, sector, `unit`, `source_id`.
SERIES = {
    "interest": ("interest_expenditure", SECTOR, "eur", AMECO_BALANCE),
    "primary_balance": ("primary_balance", SECTOR, "pct_gdp", AMECO_BALANCE),
    "gdp": ("gdp", None, "eur", AMECO_GDP),
    "debt": ("gross_debt", SECTOR, "eur", INSEE_DEBT),
    "debt_ratio": ("gross_debt", SECTOR, "pct_gdp", INSEE_DEBT),
}

_YEAR = pa.Column("int16", description="Year t of the outcome.")
_FRACTION = "{} (a fraction: 0.02 is 2 %)."
_POINTS = "{} in points of GDP."

SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "interest_rate": pa.Column(
            "float64",
            description=_FRACTION.format(
                "Apparent rate of the debt r(t): interest paid in year t over the debt at the "
                "end of year t-1"
            ),
        ),
        "gdp_growth": pa.Column(
            "float64",
            description=_FRACTION.format("Growth g(t) of GDP at current prices, year t over t-1"),
        ),
        "previous_debt_ratio": pa.Column(
            "float64",
            description=_POINTS.format("Debt ratio d(t-1) at the end of year t-1 (Insee)"),
        ),
        "debt_ratio": pa.Column(
            "float64",
            description=_POINTS.format("Debt ratio d(t) at the end of year t (Insee)"),
        ),
        "primary_balance": pa.Column(
            "float64",
            description=_POINTS.format("Primary balance pb(t), a surplus above zero (AMECO)"),
        ),
        "stable_primary_balance": pa.Column(
            "float64",
            description=_POINTS.format(
                "Primary balance pb*(t) that keeps the debt ratio at d(t-1): "
                "d(t-1) * (r(t) - g(t)) / (1 + g(t))"
            ),
        ),
        "gap": pa.Column(
            "float64",
            description=_POINTS.format("Gap pb(t) - pb*(t); below zero, pb was too low"),
        ),
        "stock_flow_adjustment": pa.Column(
            "float64",
            description=_POINTS.format(
                "Part of the change of the debt ratio that the gap does not explain: "
                "d(t) - d(t-1) + gap(t). The rule ignores it"
            ),
        ),
    },
    strict=True,
    name=TABLE,
)
KEY = ("year",)


def debt_arithmetic(
    interest: pd.Series,
    debt: pd.Series,
    gdp: pd.Series,
    debt_ratio: pd.Series,
    primary_balance: pd.Series,
) -> pd.DataFrame:
    """Compute r, g, pb* and the gap of each year that has all its inputs.

    Each series is indexed by year. The interest and the debt are in euros, the GDP at current
    prices in euros, the debt ratio and the primary balance in points of GDP.

    Args:
        interest: Interest paid in year t.
        debt: Gross debt at the end of year t.
        gdp: GDP at current prices of year t.
        debt_ratio: Debt ratio d(t) at the end of year t.
        primary_balance: Primary balance pb(t), a surplus above zero.

    Returns:
        One row per year with the columns of `SCHEMA`, not rounded. A year has a row when the
        interest, the primary balance, the GDP and the debt ratio of the year, and the GDP, the
        debt and the debt ratio of the year before, are all present: the first year of a series
        has none, and a missing input is never replaced.
    """
    years = interest.index.union(primary_balance.index).union(gdp.index).sort_values()
    inputs = pd.DataFrame(
        {
            "interest": interest,
            "primary_balance": primary_balance,
            "debt_ratio": debt_ratio,
            "gdp": gdp,
            "previous_gdp": _previous(gdp, years),
            "previous_debt": _previous(debt, years),
            "previous_debt_ratio": _previous(debt_ratio, years),
        },
        index=years,
    ).dropna()
    rate = inputs["interest"] / inputs["previous_debt"]
    growth = inputs["gdp"] / inputs["previous_gdp"] - 1
    stable = inputs["previous_debt_ratio"] * (rate - growth) / (1 + growth)
    frame = pd.DataFrame(
        {
            "year": inputs.index,
            "interest_rate": rate,
            "gdp_growth": growth,
            "previous_debt_ratio": inputs["previous_debt_ratio"],
            "debt_ratio": inputs["debt_ratio"],
            "primary_balance": inputs["primary_balance"],
            "stable_primary_balance": stable,
            "gap": inputs["primary_balance"] - stable,
        }
    )
    frame["stock_flow_adjustment"] = (
        frame["debt_ratio"] - frame["previous_debt_ratio"] + frame["gap"]
    )
    return frame.reset_index(drop=True)


def _previous(series: pd.Series, years: pd.Index) -> pd.Series:
    """Return the value of the year before each year, missing when the series has no such year."""
    return series.reindex(years - 1).set_axis(years)


def pick(macro: pd.DataFrame, name: str) -> pd.Series:
    """Return one series of `macro_fr` by year, for the closed years: see `SERIES`.

    Raises:
        ValueError: If two rows give one year, because the result would depend on the row that
            comes first.
    """
    indicator, sector, unit, source_id = SERIES[name]
    rows = macro[
        (macro["indicator"] == indicator)
        & (macro["sector"] == sector if sector else macro["sector"].isna())
        & (macro["unit"] == unit)
        & (macro["source_id"] == source_id)
        & macro["month"].isna()
        & ~macro["is_forecast"]
    ]
    repeated = sorted(int(year) for year in rows.loc[rows["year"].duplicated(), "year"].unique())
    if repeated:
        raise ValueError(f"macro_fr gives several {name} rows for the years {repeated}")
    return rows.set_index(rows["year"].astype("int64"))["value"].astype("float64")


def rows_of(macro: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `debt_arithmetic` from the frame of `macro_fr`."""
    series = {name: pick(macro, name) for name in SERIES}
    frame = debt_arithmetic(**series)
    for column in ("interest_rate", "gdp_growth"):
        frame[column] = frame[column].round(FRACTION_DECIMALS)
    for column in SCHEMA.columns:
        if column not in ("year", "interest_rate", "gdp_growth"):
            frame[column] = frame[column].round(POINT_DECIMALS)
    return frame.astype({"year": "int16"}).reset_index(drop=True)


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build the table from `macro_fr` of the same build (`Builder.reads`)."""
    return rows_of(tables[MACRO])


def builders() -> list[Builder]:
    """Return the builder of `debt_arithmetic` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            reads=(MACRO,),
        )
    ]
