"""Check the totals of `state_employment` against the figures of the laws and the bills.

The figures are read by hand and kept in `fixtures/staff_totals/ceilings.csv` with their
document, article or page, and URL. The general budget and the annex budgets are each compared
with their own figure, which is stricter than their sum. The check runs on the raw files, so it
runs only where they are fetched; the CI does not fetch them and skips it.
"""

import csv
import functools
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.fetch.lockfile import Lockfile
from core.parse.numbers import find_scientific_cells
from core.parse.pivot import expected_year, read_pivot
from core.sources.manifest import load_manifest
from core.tables import executed_staff, voted_staff_2016_2017, voted_staff_one_column
from core.tables.build import builder_files, declared_manual_frames, load_builders
from core.tables.state_employment import SOURCES, TABLE
from tests.raw import needs_raw

RAW = Path("data/raw")
LOCK = Path("sources.lock.json")
FIGURES = Path(__file__).parent / "fixtures" / "staff_totals" / "ceilings.csv"
#: One cell given to the unit is rounded by at most 0.5, so each non-empty cell summed adds 0.5.
TOLERANCE_PER_CELL = Decimal("0.5")
#: The cells that one row of the table sums, where it is not one: the voted rows of the general
#: budget of 2013 are the cell of the bill plus the cell of the amendments.
CELLS_PER_ROW = {("voted-2013-staff-bg", "voted"): 2}
#: The staff files that are read as a table with a header line: a cell in scientific notation
#: is searched in them. The files that the other sources give (records, workbooks, committed
#: rows) are read by readers that stop on an exponent.
CSV_STAGES = ("voted", "executed")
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
#: Every source that the build downloads (a manual source gives committed rows).
DOWNLOADED = [
    source_id for source_id in SOURCES if load_manifest()[source_id].access["kind"] != "manual"
]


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
    #: Cells in scientific notation of the staff column of the year and stage: file, line, text.
    scientific: tuple[tuple[str, int, str], ...]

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
        """`passed`, `failed` or `not comparable` (no row, or a cell in scientific notation)."""
        if self.cells == 0 or self.scientific:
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


@functools.cache
def loaded_rows() -> pd.DataFrame:
    """Read every staff source at the grain of its files, with the cells that each row sums."""
    manifest = load_manifest()
    registered = load_builders()
    (builder,) = (b for b in registered if b.table == TABLE)
    files = builder_files(
        builder, Lockfile.load(LOCK), RAW, manifest, declared_manual_frames(registered)
    )
    parts = []
    for source_id, paths in files.items():
        rows = SOURCES[source_id].load(manifest[source_id], {path.name: path for path in paths})
        cells = [CELLS_PER_ROW.get((source_id, stage), 1) for stage in rows["stage"]]
        exact = rows["fte"].map(lambda value: Decimal(str(value)))
        parts.append(rows.assign(fte=exact, source_id=source_id, cells=cells))
    return pd.concat(parts, ignore_index=True)


def csv_columns(source_id: str) -> list[tuple[str, str, int]]:
    """List the staff column of the voted or executed stage of the CSV files of a source.

    Returns:
        The file name, the column name (white space joined, lower case) and the header line of
        each file; empty for a source that is not read as a CSV table.
    """
    source = load_manifest()[source_id]
    year = source.last_year
    if source_id in ("voted-2016", "voted-2017"):
        names = [voted_staff_2016_2017.FILE_NAME.format(year=year, part=p) for p in ("BG", "BA")]
        return [(name, "etplf", pivot_header_line(source_id, name)) for name in names]
    if source_id == "execution-2017":
        layout = executed_staff.CSV_2017
    elif source_id in ("voted-2018", "voted-2020", "voted-2021", "voted-2022"):
        layout = voted_staff_one_column.FILES[year]
    else:
        return []
    return [(layout.file_name, " ".join(layout.etpt_column.split()).lower(), 1)]


def pivot_header_line(source_id: str, name: str) -> int:
    """Give the header line of a G2 staff file (its preamble comes before)."""
    source = load_manifest()[source_id]
    year = expected_year(source, source.last_year)
    return read_pivot(RAW / source_id / name, year, drop_totals=True).header_line


@functools.cache
def scientific_cells() -> dict[tuple[int, str], tuple[tuple[str, int, str], ...]]:
    """List the cells in scientific notation of the staff columns, by year and stage."""
    found: dict[tuple[int, str], list[tuple[str, int, str]]] = {}
    manifest = load_manifest()
    for source_id in DOWNLOADED:
        for name, column, header_line in csv_columns(source_id):
            for cell in find_scientific_cells(RAW / source_id / name, header_line=header_line):
                if " ".join(cell.column.split()).lower() != column:
                    continue
                stage = "executed" if source_id.startswith("execution") else "voted"
                key = (manifest[source_id].last_year, stage)
                found.setdefault(key, []).append((name, cell.line, cell.text))
    return {key: tuple(cells) for key, cells in found.items()}


def check_of(figure: Figure) -> Check:
    rows = loaded_rows()
    rows = rows[
        (rows["year"] == figure.year)
        & (rows["stage"] == figure.stage)
        & (rows["budget_part"] == figure.budget_part)
    ]
    return Check(
        figure,
        sum(rows["fte"], Decimal(0)),
        int(rows["cells"].sum()),
        scientific_cells().get((figure.year, figure.stage), ()),
    )


def test_every_cited_figure_has_an_expected_result_and_a_source() -> None:
    figures = read_figures()
    assert {(f.year, f.stage, f.budget_part) for f in figures} == set(EXPECTED)
    assert all(f.document and f.article and f.url.startswith("http") for f in figures)


@needs_raw(*DOWNLOADED)
@pytest.mark.parametrize(
    "figure", read_figures(), ids=lambda f: f"{f.year}-{f.stage}-{f.budget_part}"
)
def test_the_total_of_the_table_matches_the_figure_within_the_tolerance(figure: Figure) -> None:
    check = check_of(figure)
    assert check.result == EXPECTED[(figure.year, figure.stage, figure.budget_part)]
    assert check.scientific == ()


@needs_raw(*DOWNLOADED)
def test_every_voted_and_executed_total_of_the_table_has_a_figure() -> None:
    rows = loaded_rows()
    rows = rows[rows["stage"].isin(("voted", "executed"))]
    keys = set(zip(rows["year"], rows["stage"], rows["budget_part"], strict=True))
    assert keys <= set(EXPECTED)


@needs_raw(*DOWNLOADED)
def test_the_failed_total_differs_by_the_two_figures_of_one_programme() -> None:
    (figure,) = (
        f for f in read_figures() if (f.year, f.stage, f.budget_part) == (2018, "executed", "BA")
    )
    code, in_table, in_bill = FAILED_PROGRAMME
    rows = loaded_rows()
    row = rows[
        (rows["year"] == 2018)
        & (rows["stage"] == "executed")
        & (rows["budget_part"] == "BA")
        & (rows["programme_code"] == code)
    ]
    assert list(row["fte"]) == [in_table]
    assert check_of(figure).difference == in_table - in_bill
