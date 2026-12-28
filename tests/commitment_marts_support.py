"""The fixture mart of rule A: five plans, the votes and outturns of some of them."""

import datetime
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd

from projects.public_finance import commitment_deviations as cd
from tests.marts_support import write_marts

RELEASE = datetime.date(2025, 11, 14)
SOURCES = ["ameco-gross-debt", "ameco-net-lending", "scp-database"]
#: What the build says of these sources, whose licence asks to name the changes.
CHANGES = dict.fromkeys(SOURCES, "one row per year")
PROGRAMME, LAW, PLAN = "stability_programme", "programming_law", "medium_term_plan"
#: By target year: the type, title and date of the plan, its balance and its debt.
PLANS = {
    2020: (PROGRAMME, "Programme 2017", datetime.date(2017, 5, 1), -1.5, 90.0),
    2021: (LAW, "Loi de programmation", datetime.date(2018, 1, 22), -3.0, 95.0),
    2022: (PROGRAMME, "Programme 2021", datetime.date(2021, 4, 1), -5.0, 118.0),
    2023: (PLAN, "Plan 2022", datetime.date(2022, 7, 1), -4.0, 111.5),
    2024: (PLAN, "Rapport d'avancement 2023", datetime.date(2023, 8, 1), -4.5, 110.0),
}
VOTED = {2021: -8.5, 2022: -4.8, 2023: -4.0}
#: The outturn of the balance and of the debt.
OUTTURN = {2020: (-9.25, 114.75), 2021: (-6.5, 113.0), 2022: (-4.75, 111.0), 2023: (-5.5, 109.75)}


def row(
    test: int, year: int, indicator: str, compared: float | None, reason: str
) -> dict[str, Any]:
    """Return a row of the mart; the reason counts only when there is no compared value."""
    kind, document, date, balance, debt = PLANS[year]
    planned = {cd.BALANCE: balance, cd.DEBT: debt}.get(indicator, 0.7)
    missing = compared is None
    deviation = None if compared is None else round(compared - planned, 6)
    return {
        "test": test,
        "target_year": year,
        "indicator": indicator,
        "unit": cd.UNITS[indicator],
        "planned_value": planned,
        "commitment_type": kind,
        "document": document,
        "document_date": date,
        "reference": None,
        "planned_source_id": "scp-database",
        "compared_value": compared,
        "compared_source_id": None if missing else SOURCES[1],
        "outturn_release_date": RELEASE if test == cd.EXECUTION and not missing else None,
        "deviation": deviation,
        "no_deviation_reason": reason if missing else None,
    }


def frame() -> pd.DataFrame:
    """Return the rows of the two tests, with the growth of net expenditure in the last plan."""
    rows = [
        row(cd.VOTED_BUDGET, year, cd.BALANCE, VOTED.get(year), cd.REASON_NO_VOTED_VALUE)
        for year in (2020, 2021, 2022, 2023)
    ]
    rows += [row(cd.VOTED_BUDGET, year, cd.DEBT, None, cd.REASON_DEBT_IS_A_STOCK) for year in PLANS]
    for position, indicator in enumerate((cd.BALANCE, cd.DEBT)):
        rows += [
            row(
                cd.EXECUTION,
                year,
                indicator,
                OUTTURN[year][position] if year in OUTTURN else None,
                cd.REASON_NO_OUTTURN,
            )
            for year in PLANS
        ]
    rows += [
        row(test, 2024, cd.NET_EXPENDITURE[0], None, cd.REASON_NOT_IN_TABLES)
        for test in (cd.VOTED_BUDGET, cd.EXECUTION)
    ]
    return cd.SCHEMA.validate(
        pd.DataFrame(rows)
        .astype({"test": "int16", "target_year": "int16"})
        .astype(dict.fromkeys(("compared_value", "deviation"), "float64"))
        .astype(
            dict.fromkeys(
                (
                    "indicator",
                    "unit",
                    "commitment_type",
                    "document",
                    "reference",
                    "planned_source_id",
                    "compared_source_id",
                    "no_deviation_reason",
                ),
                "string",
            )
        )
    )


def publish(folder: Path) -> None:
    """Write the fixture mart into `<folder>/finance/`."""
    builders = [replace(builder, changes=CHANGES) for builder in cd.builders()]
    write_marts(folder, builders, {cd.TABLE: frame()}, {cd.TABLE: SOURCES})
