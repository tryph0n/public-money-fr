"""Check the totals of the stage `bill` of the bill sources against the articles of the bills.

The figures are read by hand and kept in `fixtures/bill_totals/articles.csv` with their bill,
article and URL. An article gives the total of the budget général, or of the special accounts and
the loan accounts together, so a figure is compared with the sum of the budget parts that it
names, within 0.50 euro for each non-empty cell summed. The check runs on the raw files, so it
runs only where they are fetched; the CI does not fetch them and skips it.
"""

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import TOLERANCE_PER_CELL, budget_part_of_programme, loaded_total
from core.parse.pivot import expected_year, read_pivot
from core.sources.manifest import load_manifest
from core.tables import bill_sources
from core.tables.bill_2015_2018 import BILL_COLUMNS
from tests.raw import RAW, require_pinned

FIGURES = Path(__file__).parent / "fixtures" / "bill_totals" / "articles.csv"
MANIFEST = load_manifest()
#: The bill column of each credit type in the files.
COLUMN_OF_CREDIT = {credit: column for column, (_, credit) in BILL_COLUMNS.items()}


@dataclass(frozen=True)
class Figure:
    year: int
    budget_parts: tuple[str, ...]
    credit_type: str
    amount: Decimal
    document: str
    article: str
    url: str


def read_figures() -> list[Figure]:
    with FIGURES.open(encoding="utf-8", newline="") as handle:
        return [
            Figure(
                int(r["year"]),
                tuple(r["budget_parts"].split()),
                r["credit_type"],
                Decimal(r["figure"]),
                r["document"],
                r["article"],
                r["url"],
            )
            for r in csv.DictReader(handle)
        ]


def source_of(year: int) -> str:
    (source_id,) = (
        source_id
        for source_id in bill_sources.SOURCES
        if MANIFEST[source_id].first_year <= year <= MANIFEST[source_id].last_year
    )
    return source_id


def non_empty_cells(paths: list[Path], figure: Figure, source_id: str) -> int:
    """Count the non-empty bill cells of the files, of the parts and the credit of a figure."""
    count = 0
    for path in paths:
        pivot = read_pivot(path, expected_year(MANIFEST[source_id]))
        rows = pivot.rows
        if pivot.budget_part is None:
            in_parts = rows["programme"].map(budget_part_of_programme).isin(figure.budget_parts)
        else:
            in_parts = pd.Series(pivot.budget_part in figure.budget_parts, index=rows.index)
        cells = rows[COLUMN_OF_CREDIT[figure.credit_type]].fillna("").str.strip().ne("")
        count += int((cells & in_parts).sum())
    return count


def case_of(figure: Figure) -> pytest.ParameterSet:
    parts = "+".join(figure.budget_parts)
    return pytest.param(figure, id=f"{figure.year}-{parts}-{figure.credit_type}")


@pytest.mark.parametrize("figure", [case_of(f) for f in read_figures()])
def test_the_bill_total_matches_the_article_within_the_tolerance(figure: Figure) -> None:
    source_id = source_of(figure.year)
    require_pinned(source_id)
    paths = [RAW / source_id / name for name in MANIFEST[source_id].access["files"]]
    loaded = bill_sources.load(MANIFEST[source_id], {path.name: path for path in paths})
    rows = pd.concat([rows for rows, _ in loaded], ignore_index=True)
    rows = rows[
        (rows["year"] == figure.year)
        & rows["budget_part"].isin(figure.budget_parts)
        & (rows["credit_type"] == figure.credit_type)
    ]
    cells = non_empty_cells(paths, figure, source_id)
    assert abs(loaded_total(rows) - figure.amount) <= TOLERANCE_PER_CELL * cells
