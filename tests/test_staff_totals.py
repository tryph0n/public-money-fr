"""Check the totals of `state_employment` against the figures of the laws and the bills.

The figures are read by hand and kept in `fixtures/staff_totals/ceilings.csv` with their
document, article or page, and URL. The general budget and the annex budgets are each compared
with their own figure, which is stricter than their sum. The check runs on the raw files, so it
runs only where they are fetched; the CI does not fetch them and skips it, except the executed
years whose rows are committed (2021 to 2025).
"""

import csv
import functools
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.lockfile import Lockfile
from core.parse.budget_rows import TOLERANCE_PER_CELL
from core.sources.manifest import load_manifest
from core.tables import bill_staff
from core.tables.build import builder_files, declared_manual_frames, load_builders
from core.tables.state_employment import SOURCES, TABLE
from tests.raw import LOCK, RAW, downloaded, require_pinned

FIGURES = Path(__file__).parent / "fixtures" / "staff_totals" / "ceilings.csv"
#: The cells that one row of the table sums, where it is not one: the voted rows of the general
#: budget of 2013 are the cell of the bill plus the cell of the amendments.
CELLS_PER_ROW = {("voted-2013-staff-bg", "voted"): 2}
#: Result of each check: passed, failed or not comparable. The annex budgets of voted 2011 have
#: no file, so the total has no row to compare.
EXPECTED = {
    (2011, "voted", "BG"): "passed",
    (2011, "voted", "BA"): "not comparable",
    (2012, "voted", "BG"): "passed",
    (2012, "voted", "BA"): "passed",
    (2013, "voted", "BG"): "passed",
    (2013, "voted", "BA"): "passed",
    (2014, "voted", "BG"): "passed",
    (2014, "voted", "BA"): "passed",
    (2015, "voted", "BG"): "passed",
    (2015, "voted", "BA"): "passed",
    (2016, "voted", "BG"): "passed",
    (2016, "voted", "BA"): "passed",
    (2017, "voted", "BG"): "passed",
    (2017, "voted", "BA"): "passed",
    (2018, "voted", "BG"): "passed",
    (2018, "voted", "BA"): "passed",
    (2019, "voted", "BG"): "passed",
    (2019, "voted", "BA"): "passed",
    (2020, "voted", "BG"): "passed",
    (2020, "voted", "BA"): "passed",
    (2021, "voted", "BG"): "passed",
    (2021, "voted", "BA"): "passed",
    (2022, "voted", "BG"): "passed",
    (2022, "voted", "BA"): "passed",
    (2023, "voted", "BG"): "passed",
    (2023, "voted", "BA"): "passed",
    (2019, "bill", "BG"): "passed",
    (2019, "bill", "BA"): "passed",
    (2020, "bill", "BG"): "passed",
    (2020, "bill", "BA"): "passed",
    (2021, "bill", "BG"): "passed",
    (2021, "bill", "BA"): "passed",
    (2022, "bill", "BG"): "passed",
    (2022, "bill", "BA"): "passed",
    (2017, "executed", "BG"): "passed",
    (2017, "executed", "BA"): "passed",
    (2018, "executed", "BG"): "passed",
    (2018, "executed", "BA"): "failed",
    (2019, "executed", "BG"): "passed",
    (2019, "executed", "BA"): "passed",
    (2020, "executed", "BG"): "passed",
    (2020, "executed", "BA"): "passed",
    (2021, "executed", "BG"): "passed",
    (2021, "executed", "BA"): "passed",
    (2022, "executed", "BG"): "passed",
    (2022, "executed", "BA"): "passed",
    (2023, "executed", "BG"): "passed",
    (2023, "executed", "BA"): "passed",
    (2024, "executed", "BG"): "passed",
    (2024, "executed", "BA"): "passed",
    (2025, "executed", "BG"): "passed",
    (2025, "executed", "BA"): "passed",
}
#: The 2018 executed annex budgets sum 11,010 against 11,002 in the settlement bill of 2018. The
#: line "Soutien aux prestations de l'aviation civile" (programme 613) is 10,423 in that bill and
#: 10,431 in the bill of 2019 for the same year; the table has the second figure.
FAILED_PROGRAMME = ("613", Decimal("10431"), Decimal("10423"))
MANIFEST = load_manifest()
#: Every source that the build downloads (a manual source gives committed rows).
DOWNLOADED = downloaded(SOURCES)


@dataclass(frozen=True)
class Figure:
    year: int
    stage: str
    budget_part: str
    amount: Decimal
    document: str
    article: str
    url: str


@dataclass(frozen=True)
class Check:
    """The comparison of one total of the table with its figure."""

    figure: Figure
    table_sum: Decimal
    cells: int

    @property
    def difference(self) -> Decimal:
        """The sum of the table less the figure."""
        return self.table_sum - self.figure.amount

    @property
    def tolerance(self) -> Decimal:
        """0.5 ETPT for each non-empty cell summed."""
        return TOLERANCE_PER_CELL * self.cells

    @property
    def result(self) -> str:
        """`passed`, `failed` or `not comparable` (no row to compare)."""
        if self.cells == 0:
            return "not comparable"
        return "passed" if abs(self.difference) <= self.tolerance else "failed"


def read_figures() -> list[Figure]:
    with FIGURES.open(encoding="utf-8", newline="") as handle:
        return [
            Figure(
                int(r["year"]),
                r["stage"],
                r["budget_part"],
                Decimal(r["figure"]),
                r["document"],
                r["article_or_page"],
                r["url"],
            )
            for r in csv.DictReader(handle)
        ]


def stage_of(source_id: str) -> str:
    """Give the kind of a source of `state_employment` from its id, not the stage of its rows.

    `voted` for an id that starts with `voted`, `bill` for an id that ends with `-bill`, else
    `executed`. A `voted-*` source also gives rows of the stage `bill`.
    """
    if source_id.startswith("voted"):
        return "voted"
    return "bill" if source_id.endswith("-bill") else "executed"


def sources_of(year: int, stage: str) -> tuple[str, ...]:
    """List the sources that give the rows of a year and a stage: voted, bill or executed files.

    A source gives a year inside its years (the entry `voted-2016` covers 2015 and 2016).
    """
    return tuple(
        source_id
        for source_id in SOURCES
        if MANIFEST[source_id].first_year <= year <= MANIFEST[source_id].last_year
        and stage_of(source_id) == stage
    )


@functools.cache
def loaded_rows(source_ids: tuple[str, ...]) -> pd.DataFrame:
    """Read the given staff sources at the grain of their files, with the cells of each row."""
    registered = load_builders()
    (builder,) = (b for b in registered if b.table == TABLE)
    files = builder_files(
        replace(builder, source_ids=source_ids),
        Lockfile.load(LOCK),
        RAW,
        MANIFEST,
        declared_manual_frames(registered),
    )
    parts = []
    for source_id, paths in files.items():
        rows = SOURCES[source_id].load(MANIFEST[source_id], {path.name: path for path in paths})
        cells = [CELLS_PER_ROW.get((source_id, stage), 1) for stage in rows["stage"]]
        exact = rows["fte"].map(lambda value: Decimal(str(value)))
        parts.append(rows.assign(fte=exact, source_id=source_id, cells=cells))
    return pd.concat(parts, ignore_index=True)


def check_of(figure: Figure) -> Check:
    rows = loaded_rows(sources_of(figure.year, figure.stage))
    rows = rows[
        (rows["year"] == figure.year)
        & (rows["stage"] == figure.stage)
        & (rows["budget_part"] == figure.budget_part)
    ]
    return Check(figure, sum(rows["fte"], Decimal(0)), int(rows["cells"].sum()))


def case_of(figure: Figure) -> pytest.ParameterSet:
    """Make the case of a figure."""
    return pytest.param(figure, id=f"{figure.year}-{figure.stage}-{figure.budget_part}")


def test_the_ceilings_of_the_bill_change_notes_are_the_figures_of_the_fixture() -> None:
    figures = {(f.year, f.budget_part): f for f in read_figures() if f.stage == "bill"}
    for year, (general, annex, article) in bill_staff.CEILINGS.items():
        assert Decimal(general) == figures[(year, "BG")].amount
        assert Decimal(annex) == figures[(year, "BA")].amount
        assert figures[(year, "BG")].article.startswith(f"article {article},")
        assert figures[(year, "BA")].article.startswith(f"article {article},")


def test_every_cited_figure_has_an_expected_result_and_a_source() -> None:
    figures = read_figures()
    assert {(f.year, f.stage, f.budget_part) for f in figures} == set(EXPECTED)
    assert all(f.document and f.article and f.url.startswith("http") for f in figures)


@pytest.mark.parametrize("figure", [case_of(f) for f in read_figures()])
def test_the_total_of_the_table_matches_the_figure_within_the_tolerance(figure: Figure) -> None:
    require_pinned(*downloaded(sources_of(figure.year, figure.stage)))
    check = check_of(figure)
    assert check.result == EXPECTED[(figure.year, figure.stage, figure.budget_part)]


def test_every_voted_and_executed_total_of_the_table_has_a_figure() -> None:
    require_pinned(*DOWNLOADED)
    rows = loaded_rows(tuple(SOURCES))
    bill_of_a_bill_source = (rows["stage"] == "bill") & rows["source_id"].map(
        lambda source_id: stage_of(source_id) == "bill"
    )
    rows = rows[rows["stage"].isin(("voted", "executed")) | bill_of_a_bill_source]
    keys = set(zip(rows["year"], rows["stage"], rows["budget_part"], strict=True))
    assert keys <= set(EXPECTED)


def test_the_failed_total_differs_by_the_two_figures_of_one_programme() -> None:
    require_pinned(*downloaded(sources_of(2018, "executed")))
    (figure,) = (
        f for f in read_figures() if (f.year, f.stage, f.budget_part) == (2018, "executed", "BA")
    )
    code, in_table, in_bill = FAILED_PROGRAMME
    rows = loaded_rows(sources_of(2018, "executed"))
    row = rows[
        (rows["year"] == 2018)
        & (rows["stage"] == "executed")
        & (rows["budget_part"] == "BA")
        & (rows["programme_code"] == code)
    ]
    assert list(row["fte"]) == [in_table]
    assert check_of(figure).difference == in_table - in_bill
