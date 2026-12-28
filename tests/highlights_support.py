"""Rows of the marts that the rules of the highlights read, with the columns that they read."""

from decimal import Decimal

import pandas as pd

from projects.public_finance import commitment_deviations
from projects.public_finance.gaps import percent_of_voted
from projects.public_finance.highlights_entries import Entry
from projects.public_finance.totals_check import SPENDING_LINES, SPENDING_TOTAL, check_totals

FILE = "situations-mensuelles-budgetaires-series-longues"
#: The files of a year whose id is not `voted-<year>` or `execution-<year>`.
VOTED_FILES = {2010: "voted-2011-ccf", 2012: "voted-2012-ccf", 2023: "voted-2023-credits"}
EXECUTED_FILES = {
    2010: "execution-2010-ccf-cp",
    2012: "execution-2012-cp",
    2021: "rap-synthese-2021",
    2022: "rap-synthese-2022",
}


def spending(
    code: str,
    year: int,
    voted: str | None,
    executed: str,
    *,
    funds: str | None = None,
    part: str = "BG",
) -> Entry:
    """Return the columns of `spending_voted_executed_programme` that the rules read."""
    vote, spent = None if voted is None else Decimal(voted), Decimal(executed)
    return {
        "year": year,
        "budget_part": part,
        "programme_code": code,
        "programme_label": f"Programme {code}, libellé de {year}",
        "voted": vote,
        "executed": spent,
        "gap_eur": None if vote is None else spent - vote,
        "gap_pct": percent_of_voted(spent - vote, vote) if vote else None,
        "funds_attached": None if funds is None else Decimal(funds),
        "voted_source_id": None if vote is None else VOTED_FILES.get(year, f"voted-{year}"),
        "executed_source_id": EXECUTED_FILES.get(year, f"execution-{year}"),
    }


def revenue(label: str, year: int, voted: str, executed: str) -> Entry:
    """Return the columns of `revenue_vote_execution` that rule 2 reads."""
    gap = Decimal(executed) - Decimal(voted)
    return {
        "year": year,
        "line_label": label,
        "voted_eur": Decimal(voted),
        "executed_eur": Decimal(executed),
        "gap_eur": gap,
        "gap_pct": percent_of_voted(gap, Decimal(voted)),
        "source_id": FILE,
    }


def execution_figures(
    year: int, a: float | None, b: float | None, c: float | None
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return the tables that rule 3 reads, with the figures A, B and C of one year.

    The table of A also holds the rows that the rule must not read: another test and the debt.
    """
    deviations = [
        (commitment_deviations.EXECUTION, commitment_deviations.BALANCE, a),
        (commitment_deviations.EXECUTION, "debt", 9.0),
        (2, commitment_deviations.BALANCE, -9.0),
    ]
    commitments = pd.DataFrame(
        [
            {
                "test": test,
                "target_year": year,
                "indicator": indicator,
                "deviation": deviation,
                "planned_source_id": f"stability-programme-france-{year - 1}",
                "compared_source_id": "ameco-net-lending",
            }
            for test, indicator, deviation in deviations
        ]
    )
    return (
        commitments,
        pd.DataFrame([{"year": year, "gap": b}]),
        pd.DataFrame([{"year": year, "growth_error": c, "source_id": f"resf-plf-{year}"}]),
    )


def spending_total(year: int, total: str, line: str) -> pd.DataFrame:
    """Return the check of a net spending whose seven lines are each `line`."""
    covered = {SPENDING_TOTAL: total} | dict.fromkeys(SPENDING_LINES, line)
    return check_totals(
        pd.DataFrame(
            [
                {
                    "year": year,
                    "legislative_text": "Exécution",
                    "line_label": label,
                    "amount_eur": Decimal(amount),
                    "source_id": FILE,
                }
                for label, amount in covered.items()
            ]
        )
    )
