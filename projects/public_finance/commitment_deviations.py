"""Builder of `commitment_deviations`: rule A of tests 2 and 3, the commitments of the State.

For each target year t, the table compares the value that the State planned for general government
with the balance that the finance law of the year voted (test 2) and with the outturn (test 3), in
points of GDP (`docs/test_3_execution.md` and `docs/test_2_voted_budget.md`, "Rule A"):

    test 2: deviation(t) = voted(t) - planned(t)
    test 3: deviation(t) = outturn(t) - planned(t)

A deviation above zero means a smaller deficit (or a larger surplus) than planned for the balance,
and more debt than planned for the debt.

`planned_values` chooses the plan, the same for the two tests. The plans and the voted balances
come from `fiscal_commitments`, the outturn from the AMECO rows of `macro_fr`. The builder also
reads the manifest entries of the two AMECO files, for the date of the release, because a later
release can revise a past year.

A pair of a test and an indicator that cannot be computed keeps its rows, with the plan, an empty
deviation and a code in `no_deviation_reason`: a pair with no row would read as a forgotten one.
"""

import datetime
import logging
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.schemas import value_source
from projects.public_finance.macro_series import closed_series
from projects.public_finance.mart_limits import five_more_years

logger = logging.getLogger(__name__)

TABLE = "commitment_deviations"
DATASET = "finance"
MACRO = TableRef("core", "macro_fr")
COMMITMENTS = TableRef("core", "fiscal_commitments")
SECTOR = "S13"

VOTED_BUDGET = 2
EXECUTION = 3
BALANCE = "net_lending"
DEBT = "gross_debt"
NET_EXPENDITURE = ("net_primary_expenditure_growth", "net_primary_expenditure_growth_council")
#: The indicators that rule A compares, with the AMECO file that gives the outturn of each.
OUTTURN_SOURCES = {BALANCE: "ameco-net-lending", DEBT: "ameco-gross-debt"}
#: The sources of `fiscal_commitments` that give the plan of the balance of a year, closed or still
#: open: add a new one with its rows, so that nothing is left to do when the year closes. A test
#: compares the list with the committed rows.
BALANCE_PLANS = (
    "scp-database",
    "programming-law-2009-2012",
    "stability-programme-france-2004-12",
    "stability-programme-france-2006-12",
    "stability-programme-france-2007-11",
    *(f"stability-programme-france-{year}" for year in (*range(2015, 2020), *range(2021, 2025))),
    "progress-report-france-2025",
)
#: The sources of the balance of test 3, plan and outturn: a mart that reads only these rows
#: declares them.
EXECUTION_BALANCE_SOURCES = (*BALANCE_PLANS, OUTTURN_SOURCES[BALANCE])
#: The sources of `fiscal_commitments` that give a plan or a vote of the table
#: (`Builder.uses_sources`). Add each new finance law here, and a plan that gives no balance:
#: without it, the build stops when the source gives a number.
COMMITMENT_SOURCES = (
    *BALANCE_PLANS,
    "stability-programme-france-2001-01",
    *(f"finance-law-{year}" for year in range(2014, 2027)),
)
UNITS = dict.fromkeys(OUTTURN_SOURCES, "pct_gdp") | dict.fromkeys(NET_EXPENDITURE, "pct")

#: The types of document in which the State sets targets for several years. The list is closed: a
#: new type counts only when the method page adds it.
PLAN_TYPES = ("stability_programme", "programming_law", "medium_term_plan")
VOTE_TYPE = "finance_law"
#: Month and day of the cut, in the year before the target year: the earliest day on which the
#: budget bill can be due (LOLF, article 39).
CUT_MONTH, CUT_DAY = 10, 1

REASON_NO_VOTED_VALUE = "no_voted_value"
REASON_DEBT_IS_A_STOCK = "debt_is_a_stock"
REASON_NO_OUTTURN = "no_outturn"
REASON_NOT_IN_TABLES = "not_in_tables"
REASONS = (
    REASON_NO_VOTED_VALUE,
    REASON_DEBT_IS_A_STOCK,
    REASON_NO_OUTTURN,
    REASON_NOT_IN_TABLES,
)
#: Decimals of the AMECO values (six): the rounding removes only the float noise of the subtraction.
POINT_DECIMALS = 6

SCHEMA = pa.DataFrameSchema(
    {
        "test": pa.Column(
            "int16",
            pa.Check.isin([VOTED_BUDGET, EXECUTION]),
            description="Test of the method: 2 compares the voted budget with the plan, 3 the "
            "outturn.",
        ),
        "target_year": pa.Column("int16", description="Year t of the plan and of the result."),
        "indicator": pa.Column(
            "string",
            pa.Check.isin(list(UNITS)),
            description="Indicator of general government (S13), as in `fiscal_commitments`: the "
            "balance (`net_lending`, a surplus above zero), the debt or the growth of net primary "
            "expenditure.",
        ),
        "unit": pa.Column(
            "string", description="Unit of the two values: `pct_gdp` or `pct` (a growth)."
        ),
        "planned_value": pa.Column(
            "float64",
            description="Value for year t in the latest plan that gives it and is dated before 1 "
            "October of year t-1.",
        ),
        "commitment_type": pa.Column(
            "string", pa.Check.isin(PLAN_TYPES), description="Type of the document of the plan."
        ),
        "document": pa.Column(
            "string",
            description="Document of the plan, as in `fiscal_commitments`: a row of the "
            "Commission's database names the database, and `document_date` tells the programme.",
        ),
        "document_date": pa.Column(
            pa.Date,
            description="Date of the document of the plan; the first day of the month when only "
            "the month is known.",
        ),
        "reference": pa.Column(
            "string",
            nullable=True,
            description="Place of the planned value in its document; missing for the rows of the "
            "Commission's database.",
        ),
        "planned_source_id": value_source(
            "Manifest id of the source of the planned value and of its document.",
            (
                "planned_value",
                "commitment_type",
                "document",
                "document_date",
                "reference",
                "deviation",
            ),
        ),
        "compared_value": pa.Column(
            "float64",
            nullable=True,
            description="Test 2: the balance that the initial finance law of year t gives for "
            "general government. Test 3: the outturn, the closed year in AMECO. Missing when "
            "`no_deviation_reason` is set.",
        ),
        "compared_source_id": value_source(
            "Manifest id of the source of `compared_value`; missing when `no_deviation_reason` is "
            "set.",
            ("compared_value", "outturn_release_date", "deviation"),
            nullable=True,
        ),
        "outturn_release_date": pa.Column(
            pa.Date,
            nullable=True,
            description="Test 3: date of the AMECO release that gives the outturn.",
        ),
        "deviation": pa.Column(
            "float64",
            nullable=True,
            description="`compared_value` minus `planned_value`, in points of GDP. Above zero: a "
            "smaller deficit or a larger surplus than planned for the balance, more debt than "
            "planned for the debt. Missing when `no_deviation_reason` is set.",
        ),
        "no_deviation_reason": pa.Column(
            "string",
            pa.Check.isin(REASONS),
            nullable=True,
            description="Why there is no deviation: `no_voted_value` (no finance law of the "
            "tables gives the balance), `debt_is_a_stock` (the gap of a debt ratio does not "
            "measure a vote), `no_outturn` (the AMECO rows give no outturn of the year, for "
            "example because it is not closed), "
            "`not_in_tables` (no table holds a voted value or an outturn). Missing when "
            "`deviation` is given.",
        ),
    },
    strict=True,
    name=TABLE,
)
KEY = ("test", "target_year", "indicator")


class Plans(NamedTuple):
    """The planned values that `planned_values` chose.

    Attributes:
        values: One row of `fiscal_commitments` for each indicator and target year with a plan.
        unplanned: The other pairs (indicator, target year) of the counted documents: each
            document that gives them is dated from the cut on.
    """

    values: pd.DataFrame
    unplanned: list[tuple[str, int]]


def cut_of(target_year: int) -> datetime.date:
    """Return the first day that is too late for a document to be the plan of a year."""
    return datetime.date(target_year - 1, CUT_MONTH, CUT_DAY)


def planned_values(commitments: pd.DataFrame) -> Plans:
    """Choose the planned value of each indicator for each target year: the vintage rule.

    The plan is the latest document of a counted type (`PLAN_TYPES`) that gives the indicator for
    the year and is dated before the cut (`cut_of`). A later document that gives the year for
    another indicator only does not replace it. An indicator that rule A does not read (`UNITS`)
    has no plan here.

    Args:
        commitments: Rows of `fiscal_commitments`.

    Returns:
        The rows that hold the planned values, by indicator and target year, and the pairs with
        no document before the cut.

    Raises:
        ValueError: If two rows of the latest date give one indicator for one year, because the
            plan would depend on the row that comes first.
    """
    pair = ["indicator", "target_year"]
    counted = commitments[
        commitments["commitment_type"].isin(PLAN_TYPES)
        & (commitments["unit"] == commitments["indicator"].map(UNITS))
    ]
    cuts = counted["target_year"].map(cut_of)
    before = counted[counted["document_date"] < cuts]
    latest = before.groupby(pair)["document_date"].transform("max")
    values = before[before["document_date"] == latest].sort_values(pair)
    repeated = values.loc[values.duplicated(pair), pair]
    if not repeated.empty:
        raise ValueError(
            "fiscal_commitments gives several values of the latest document before the cut for "
            f"{_pairs(repeated)}"
        )
    given = set(_pairs(counted))
    return Plans(values.reset_index(drop=True), sorted(given - set(_pairs(values))))


def _pairs(rows: pd.DataFrame) -> list[tuple[str, int]]:
    """Return the indicator and the target year of each row."""
    return [
        (str(indicator), int(year))
        for indicator, year in zip(rows["indicator"], rows["target_year"], strict=True)
    ]


def voted_balances(commitments: pd.DataFrame) -> pd.DataFrame:
    """Return the balance of general government that each initial finance law gives.

    Returns:
        A row for each year, with the columns that `deviations` takes; a vote has no
        release date.
    """
    rows = commitments[
        (commitments["commitment_type"] == VOTE_TYPE)
        & (commitments["indicator"] == BALANCE)
        & (commitments["unit"] == UNITS[BALANCE])
    ]
    return pd.DataFrame(
        {
            "test": VOTED_BUDGET,
            "target_year": rows["target_year"],
            "indicator": BALANCE,
            "compared_value": rows["value"],
            "compared_source_id": rows["source_id"],
            "outturn_release_date": None,
        }
    )


def outturns(macro: pd.DataFrame, indicator: str, release_date: datetime.date) -> pd.DataFrame:
    """Return the outturn of an indicator for each closed year, from its AMECO series.

    Returns:
        A row for each year, with the columns that `deviations` takes.
    """
    source_id = OUTTURN_SOURCES[indicator]
    series = closed_series(
        macro,
        indicator,
        indicator,
        UNITS[indicator],
        sector=SECTOR,
        source_id=source_id,
        annual=True,
    )
    return pd.DataFrame(
        {
            "test": EXECUTION,
            "target_year": series.index,
            "indicator": indicator,
            "compared_value": series.to_numpy(),
            "compared_source_id": source_id,
            "outturn_release_date": release_date,
        }
    )


def reason_without_value(test: int, indicator: str) -> str:
    """Say why a test has nothing to compare with the plan of an indicator."""
    if indicator in NET_EXPENDITURE:
        return REASON_NOT_IN_TABLES
    if test == EXECUTION:
        return REASON_NO_OUTTURN
    return REASON_NO_VOTED_VALUE if indicator == BALANCE else REASON_DEBT_IS_A_STOCK


def deviations(plans: pd.DataFrame, compared: pd.DataFrame) -> pd.DataFrame:
    """Compare each planned value with the value of each test.

    Args:
        plans: The rows of `planned_values`.
        compared: The rows of `voted_balances` and `outturns`.

    Returns:
        The rows of `commitment_deviations`, up to the last year of `compared`: the plan of a
        later year can still change.

    Raises:
        ValueError: If two rows of `compared` give one value, because the result would depend on
            the row that comes first.
    """
    tests = pd.DataFrame({"test": [VOTED_BUDGET, EXECUTION]})
    planned = plans[plans["target_year"] <= compared["target_year"].max()]
    planned = planned.rename(columns={"value": "planned_value", "source_id": "planned_source_id"})
    frame = planned.merge(tests, how="cross").merge(
        compared, how="left", on=list(KEY), validate="one_to_one"
    )
    frame["deviation"] = (frame["compared_value"] - frame["planned_value"]).round(POINT_DECIMALS)
    frame["no_deviation_reason"] = [
        reason_without_value(test, indicator) if missing else None
        for test, indicator, missing in zip(
            frame["test"], frame["indicator"], frame["deviation"].isna(), strict=True
        )
    ]
    types = {
        name: "string" for name, column in SCHEMA.columns.items() if str(column.dtype) == "string"
    }
    result: pd.DataFrame = frame[list(SCHEMA.columns)].astype(
        {**types, "test": "int16", "target_year": "int16"}
    )
    return result.sort_values(list(KEY)).reset_index(drop=True)


def release_date_of(source: Source) -> datetime.date:
    """Return the date of the release that an AMECO file comes from.

    Raises:
        ValueError: If the manifest entry has no `last_update`.
    """
    if source.last_update is None:
        raise ValueError(f"{source.id}: no last_update in the manifest, so no release date")
    return source.last_update.date


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build the table from `fiscal_commitments` and `macro_fr` of the same build.

    The build logs each indicator and year that the documents give after the cut only: they have no
    row.
    """
    plans = planned_values(tables[COMMITMENTS])
    if plans.unplanned:
        logger.warning("no document before the cut, no row: %s", plans.unplanned)
    compared = [voted_balances(tables[COMMITMENTS])] + [
        outturns(tables[MACRO], indicator, release_date_of(sources[source_id]))
        for indicator, source_id in OUTTURN_SOURCES.items()
    ]
    return deviations(plans.values, pd.concat(compared, ignore_index=True))


def builders() -> list[Builder]:
    """Return the builder of `commitment_deviations` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            tuple(OUTTURN_SOURCES.values()),
            assemble,
            schema=SCHEMA,
            key=KEY,
            max_rows=five_more_years(104, per_year=8),
            reads=(COMMITMENTS, MACRO),
            uses_sources={
                COMMITMENTS: COMMITMENT_SOURCES,
                MACRO: tuple(OUTTURN_SOURCES.values()),
            },
        )
    ]
