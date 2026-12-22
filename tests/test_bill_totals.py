"""Check the totals of the stage `bill` of the bill sources against the articles of the bills.

The figures are read by hand and kept in `fixtures/bill_totals/articles.csv` with their bill,
article and URL. An article gives the total of one budget part, or of several parts together (the
special accounts and the loan accounts of 2015 to 2019), so a figure is compared with the sum of
the budget parts that it names, within 0.50 euro for each non-empty cell summed (the cells come
from the files: `BillFile.cells`). A figure that the files do not match stays as published:
`EXPECTED` says `failed` for it and `FAILED_PROGRAMME` names the programme that holds the
difference. The check
runs on the raw files, so it runs only where they are fetched; the CI does not fetch them and
skips it.

To add a figure, add its row to the CSV and its result to `EXPECTED`.
"""

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.lockfile import Lockfile
from core.parse.budget_rows import TOLERANCE_PER_CELL, loaded_total
from core.sources.manifest import load_manifest
from core.tables import bill_sources
from core.tables.build import raw_cache_files
from tests.raw import LOCK, RAW, require_pinned

FIGURES = Path(__file__).parent / "fixtures" / "bill_totals" / "articles.csv"
MANIFEST = load_manifest()
#: The key of a figure: year, budget parts and credit type.
Key = tuple[int, tuple[str, ...], str]
#: Result of each check: `passed` or `failed`. The figures of the annex budgets of 2013 to 2016
#: fail on programme 613; every other figure passes today.
EXPECTED: dict[Key, str] = {
    (2013, ("BA",), "AE"): "failed",
    (2013, ("BA",), "CP"): "failed",
    (2014, ("BA",), "AE"): "failed",
    (2014, ("BA",), "CP"): "failed",
    (2015, ("BG",), "AE"): "passed",
    (2015, ("BG",), "CP"): "passed",
    (2015, ("CAS", "CCF"), "AE"): "passed",
    (2015, ("CAS", "CCF"), "CP"): "passed",
    (2015, ("BA",), "AE"): "failed",
    (2015, ("BA",), "CP"): "failed",
    (2016, ("BA",), "AE"): "failed",
    (2016, ("BA",), "CP"): "failed",
    (2017, ("BA",), "AE"): "passed",
    (2017, ("BA",), "CP"): "passed",
    (2018, ("BG",), "AE"): "passed",
    (2018, ("BG",), "CP"): "passed",
    (2018, ("CAS", "CCF"), "AE"): "passed",
    (2018, ("CAS", "CCF"), "CP"): "passed",
    (2018, ("BA",), "AE"): "passed",
    (2018, ("BA",), "CP"): "passed",
    (2019, ("BG",), "AE"): "passed",
    (2019, ("BG",), "CP"): "passed",
    (2019, ("CAS", "CCF"), "AE"): "passed",
    (2019, ("CAS", "CCF"), "CP"): "passed",
    (2019, ("BA",), "AE"): "passed",
    (2019, ("BA",), "CP"): "passed",
    (2020, ("BG",), "AE"): "passed",
    (2020, ("BG",), "CP"): "passed",
    (2020, ("BA",), "AE"): "passed",
    (2020, ("BA",), "CP"): "passed",
    (2020, ("CAS",), "AE"): "passed",
    (2020, ("CAS",), "CP"): "passed",
    (2020, ("CCF",), "AE"): "passed",
    (2020, ("CCF",), "CP"): "passed",
    (2024, ("BG",), "AE"): "passed",
    (2024, ("BG",), "CP"): "passed",
    (2024, ("BA",), "AE"): "passed",
    (2024, ("BA",), "CP"): "passed",
    (2024, ("CAS",), "AE"): "passed",
    (2024, ("CAS",), "CP"): "passed",
    (2024, ("CCF",), "AE"): "passed",
    (2024, ("CCF",), "CP"): "passed",
    (2025, ("BG",), "AE"): "passed",
    (2025, ("BG",), "CP"): "passed",
    (2025, ("BA",), "AE"): "passed",
    (2025, ("BA",), "CP"): "passed",
    (2025, ("CAS",), "AE"): "passed",
    (2025, ("CAS",), "CP"): "passed",
    (2025, ("CCF",), "AE"): "passed",
    (2025, ("CCF",), "CP"): "passed",
}
#: For each figure that fails: the programme that holds the difference, its sum in the files and
#: its amount in the bill, in euros. The difference of the figure is the first less the second.
FAILED_PROGRAMME: dict[Key, tuple[str, Decimal, Decimal]] = {
    (2013, ("BA",), "AE"): ("613", Decimal("1735928902"), Decimal("1543928902")),
    (2013, ("BA",), "CP"): ("613", Decimal("1735928902"), Decimal("1543928902")),
    (2014, ("BA",), "AE"): ("613", Decimal("1723586511"), Decimal("1558086511")),
    (2014, ("BA",), "CP"): ("613", Decimal("1722923511"), Decimal("1557423511")),
    (2015, ("BA",), "AE"): ("613", Decimal("1724032847"), Decimal("1558192847")),
    (2015, ("BA",), "CP"): ("613", Decimal("1724032847"), Decimal("1558192847")),
    (2016, ("BA",), "AE"): ("613", Decimal("1696376987"), Decimal("1536376987")),
    (2016, ("BA",), "CP"): ("613", Decimal("1695956130"), Decimal("1535956130")),
}


@dataclass(frozen=True)
class Figure:
    year: int
    budget_parts: tuple[str, ...]
    credit_type: str
    amount: Decimal
    document: str
    article: str
    url: str

    @property
    def key(self) -> Key:
        return (self.year, self.budget_parts, self.credit_type)


@dataclass(frozen=True)
class Check:
    """The comparison of one figure with the rows of the table."""

    figure: Figure
    rows: pd.DataFrame
    cells: int

    @property
    def difference(self) -> Decimal:
        """The sum of the table less the figure."""
        return loaded_total(self.rows) - self.figure.amount

    @property
    def result(self) -> str:
        """`passed` or `failed`."""
        return "passed" if abs(self.difference) <= TOLERANCE_PER_CELL * self.cells else "failed"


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


def sources_of(year: int) -> list[str]:
    """The bill sources whose years include `year`; their rows are summed for a figure."""
    return [
        source_id
        for source_id in bill_sources.SOURCES
        if MANIFEST[source_id].first_year <= year <= MANIFEST[source_id].last_year
    ]


def check_of(figure: Figure) -> Check:
    loaded: list[pd.DataFrame] = []
    counted: list[pd.DataFrame] = []
    lock = Lockfile.load(LOCK)
    for source_id in sources_of(figure.year):
        source = MANIFEST[source_id]
        paths = {path.name: path for path in raw_cache_files(source_id, lock, RAW)}
        loaded.extend(rows for rows, _ in bill_sources.load(source, paths))
        counted.append(bill_sources.count_cells(source, paths))
    rows = pd.concat(loaded, ignore_index=True)
    rows = rows[
        (rows["year"] == figure.year)
        & rows["budget_part"].isin(figure.budget_parts)
        & (rows["credit_type"] == figure.credit_type)
    ]
    cells = pd.concat(counted)
    cells_of_figure = int(
        (
            cells["budget_part"].isin(figure.budget_parts)
            & (cells["credit_type"] == figure.credit_type)
        ).sum()
    )
    return Check(figure, rows, cells_of_figure)


def case_of(figure: Figure) -> pytest.ParameterSet:
    parts = "+".join(figure.budget_parts)
    return pytest.param(figure, id=f"{figure.year}-{parts}-{figure.credit_type}")


def test_every_cited_figure_has_an_expected_result_and_a_source() -> None:
    figures = read_figures()
    assert {f.key for f in figures} == set(EXPECTED)
    assert all(f.document and f.article and f.url.startswith("http") for f in figures)


def test_each_failed_figure_names_its_programme_and_no_other_does() -> None:
    assert {key for key, result in EXPECTED.items() if result == "failed"} == set(FAILED_PROGRAMME)


@pytest.mark.parametrize("figure", [case_of(f) for f in read_figures()])
def test_the_bill_total_gives_the_expected_result(figure: Figure) -> None:
    for source_id in sources_of(figure.year):
        require_pinned(source_id)
    assert check_of(figure).result == EXPECTED[figure.key]


@pytest.mark.parametrize(
    "key", [pytest.param(key, id="-".join(map(str, key))) for key in FAILED_PROGRAMME]
)
def test_the_difference_of_a_failed_figure_is_the_two_figures_of_one_programme(key: Key) -> None:
    (figure,) = (f for f in read_figures() if f.key == key)
    for source_id in sources_of(figure.year):
        require_pinned(source_id)
    code, in_files, in_bill = FAILED_PROGRAMME[key]
    check = check_of(figure)
    row = check.rows[check.rows["programme_code"] == code]
    assert loaded_total(row) == in_files
    assert check.difference == in_files - in_bill
