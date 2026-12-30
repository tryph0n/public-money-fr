"""Builder of `state_budget_three_way`: what the State had, what was decided, what was done.

One row for each year and series, in euros of each year, in the budget accounting of the State
(budget général), read from `legislative_texts` through the table of the same build:

- `had`: the net revenue of the budget général of the execution, minus the levies on revenue for
  the local authorities and the European Union, plus the fonds de concours. The levies go to
  others, and the executed spending holds what the fonds de concours pay. The formula is for the
  execution only: the voted fonds de concours are 0 from 2013 to 2023 and the voted balance does
  not count them.
- `decided`: the net spending of the budget général in the initial finance law (`LFI`).
- `done`: the net spending of the budget général in the execution.

The lines are selected by label and text, never by level. A total that `totals_check` marks (the
published total differs from the sum of its lines) keeps its published amount, with the sum of its
lines beside it, as the page « Recettes et solde budgétaire » shows it. A year that lacks a part of
a series has the series missing, never zero.
"""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder
from core.tables.schemas import euros_amount
from projects.public_finance.mart_limits import five_more_years
from projects.public_finance.revenue_balance import (
    DATASET,
    EXECUTED_TEXT,
    FONDS_LABEL,
    NET_REVENUE_TOTAL,
    TEXTS,
    VOTED_TEXT,
    vote_against_execution,
)
from projects.public_finance.totals_check import PSR_TOTAL, SPENDING_TOTAL, check_totals

TABLE = "state_budget_three_way"
HAD = "had"
DECIDED = "decided"
DONE = "done"
SERIES = (HAD, DECIDED, DONE)
KEY = ("year", "series")

SCHEMA = pa.DataFrameSchema(
    {
        "year": pa.Column("int16", description="Year of the budget."),
        "series": pa.Column(
            "string",
            checks=pa.Check.isin(list(SERIES)),
            description=(
                f"`{HAD}`: net revenue of the budget général of the execution, minus the levies "
                "on revenue, plus the fonds de concours. "
                f"`{DECIDED}`: net spending of the budget général in the initial finance law. "
                f"`{DONE}`: net spending of the budget général in the execution."
            ),
        ),
        "amount_eur": euros_amount(
            "Amount of the series, in euros, as published (a total that does not equal its "
            "lines keeps its published value, see `is_marked`); missing when the source lacks a "
            "part of it, never zero.",
            nullable=True,
        ),
        "is_marked": pa.Column(
            "bool",
            description=(
                "True when a published total that the series uses differs from the sum of its "
                "lines by more than 1 euro (`legislative_totals_check`): the net spending for "
                f"`{DECIDED}` and `{DONE}`, the levies on revenue for `{HAD}`."
            ),
        ),
        "lines_sum_eur": euros_amount(
            f"The series with the marked total replaced by the sum of its lines, in euros: for "
            f"`{DECIDED}` and `{DONE}` the sum of the seven lines of the net spending, for "
            f"`{HAD}` the net revenue minus the sum of the lines of the levies plus the fonds de "
            "concours. Missing when the text does not give the lines of the total, or the series "
            "is missing.",
            nullable=True,
        ),
        "gap_eur": euros_amount(
            "`amount_eur` minus `lines_sum_eur`, in euros; missing when either is.", nullable=True
        ),
        "source_id": pa.Column(
            "string", description="Manifest id of the source file that the year's rows come from."
        ),
    },
    strict=True,
    name=TABLE,
)


def _checked(texts: pd.DataFrame) -> dict[tuple[int, str, str], dict[Any, Any]]:
    """Return the rows of `check_totals` by year, text and total."""
    return {
        (int(r["year"]), r["legislative_text"], r["total_label"]): r
        for r in check_totals(texts).to_dict("records")
    }


def _lines_sum(name: str, value: Decimal | None, check: dict[Any, Any] | None) -> Decimal | None:
    """Return the series with its checked total replaced by the sum of its lines, or None.

    The net spending is its own total, so its lines sum is the one of the check. `had` holds the
    levies: replacing their total by the sum of their lines moves it by the gap of the check.
    """
    if value is None or check is None or pd.isna(check["lines_sum_eur"]):
        return None
    return Decimal(value + check["gap_eur"] if name == HAD else check["lines_sum_eur"])


def _had(amounts: dict[str, Decimal | None]) -> Decimal | None:
    net, levies, fonds = (amounts[k] for k in ("net", "levies", "fonds"))
    return None if net is None or levies is None or fonds is None else net - levies + fonds


def _year_rows(
    year: int,
    source_id: str,
    amounts: dict[str, Decimal | None],
    checked: dict[tuple[int, str, str], dict[Any, Any]],
) -> list[dict[str, Any]]:
    """Return the three rows of a year; `amounts` holds the lines that the series read."""
    series = {
        HAD: (_had(amounts), checked.get((year, EXECUTED_TEXT, PSR_TOTAL))),
        DECIDED: (amounts["decided"], checked.get((year, VOTED_TEXT, SPENDING_TOTAL))),
        DONE: (amounts["done"], checked.get((year, EXECUTED_TEXT, SPENDING_TOTAL))),
    }
    rows = []
    for name, (value, check) in series.items():
        lines = _lines_sum(name, value, check)
        rows.append(
            {
                "year": year,
                "series": name,
                "amount_eur": value,
                "is_marked": value is not None and check is not None and check["is_marked"],
                "lines_sum_eur": lines,
                "gap_eur": None if value is None or lines is None else value - lines,
                "source_id": source_id,
            }
        )
    return rows


def three_way_rows(texts: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of `state_budget_three_way`.

    Args:
        texts: The frame of `legislative_texts`.

    Returns:
        Three rows (`had`, `decided`, `done`) for each year that `LFI` or `Exécution` gives one
        of the lines that the series use, sorted by year then series.

    Raises:
        ValueError: If a text gives two rows for a line and a year, or the lines of one year come
            from several files.
    """
    labels = (NET_REVENUE_TOTAL, PSR_TOTAL, FONDS_LABEL, SPENDING_TOTAL)
    found = {(r["year"], r["line_label"]): r for r in vote_against_execution(texts, labels)}
    checked = _checked(texts)
    sources: dict[int, set[str]] = {}
    for (year, _), row in found.items():
        sources.setdefault(year, set()).add(row["source_id"])
    rows: list[dict[str, Any]] = []
    for year, ids in sorted(sources.items()):
        if len(ids) != 1:
            raise ValueError(f"the lines of {year} come from several files: {sorted(ids)}")

        def amount(label: str, stage: str, year: int = year) -> Decimal | None:
            row = found.get((year, label))
            return None if row is None else row[stage]

        amounts = {
            "net": amount(NET_REVENUE_TOTAL, "executed_eur"),
            "levies": amount(PSR_TOTAL, "executed_eur"),
            "fonds": amount(FONDS_LABEL, "executed_eur"),
            "decided": amount(SPENDING_TOTAL, "voted_eur"),
            "done": amount(SPENDING_TOTAL, "executed_eur"),
        }
        rows += _year_rows(year, next(iter(ids)), amounts, checked)
    return pd.DataFrame(rows, columns=list(SCHEMA.columns)).astype({"year": "int16"})


def builders() -> list[Builder]:
    """Return the builder of the table (entry point of the package)."""

    def assemble(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[Any, pd.DataFrame],
    ) -> pd.DataFrame:
        return three_way_rows(tables[TEXTS])

    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            max_rows=five_more_years(39, per_year=3),
            reads=(TEXTS,),
        )
    ]
