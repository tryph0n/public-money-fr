import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.decoding import read_table
from core.parse.numbers import find_scientific_cells
from core.sources.manifest import load_manifest
from core.tables.build import load_builders
from core.tables.revenue import (
    FILE_2023,
    FILE_2024,
    FILE_2025,
    SHAPE_2023,
    SHAPE_2025,
    SOURCE_2023,
    SOURCE_2024,
    SOURCE_2025,
    TABLE,
    builders,
)

RAW = Path("data/raw")
FIGURES = Path(__file__).parent / "fixtures" / "revenue_totals" / "law_figures.csv"
TOLERANCE_PER_CELL = Decimal("0.50")
TAX = "Recettes fiscales"
FILES = {SOURCE_2023: FILE_2023, SOURCE_2024: FILE_2024, SOURCE_2025: FILE_2025}
SCIENTIFIC_SHAPES = {2023: SHAPE_2023, 2025: SHAPE_2025}
#: Result of each check: passed, failed (with the table minus the law) or not comparable (with
#: the cells in scientific notation that the total holds: line, column, text).
EXPECTED = {
    (2023, "voted"): ("failed", Decimal("7599510036.00"), []),
    (2023, "collected_gross"): ("not comparable", None, [(131, "Total_recouvrement", "1,728E+11")]),
    (2024, "voted"): ("failed", Decimal("7791909018.00"), []),
    (2024, "collected"): ("passed", Decimal("0.00"), []),
    (2024, "collected_gross"): ("passed", Decimal("0.00"), []),
    (2025, "collected_gross"): ("passed", Decimal("0.00"), []),
}


@dataclass(frozen=True)
class Figure:
    year: int
    stage: str
    amount: Decimal
    article: str
    url: str


def read_figures() -> list[Figure]:
    with FIGURES.open(encoding="utf-8", newline="") as handle:
        return [
            Figure(int(r["year"]), r["stage"], Decimal(r["amount_eur"]), r["article"], r["url"])
            for r in csv.DictReader(handle)
        ]


def tax_rows(frame: pd.DataFrame, year: int, stage: str) -> pd.DataFrame:
    """Select the rows of the tax total: level 4 in 2024, every row of the category otherwise."""
    rows = frame[(frame["year"] == year) & (frame["stage"] == stage)]
    rows = rows[rows["category"].str.startswith(TAX)]
    return rows[rows["hierarchy_level"] == 4] if year == 2024 else rows


def scientific_cells(year: int, stage: str) -> list[tuple[int, str, str]]:
    """List the cells in scientific notation of the tax rows of the column of a stage."""
    shape = SCIENTIFIC_SHAPES.get(year)
    if shape is None:
        return []
    path = RAW / shape.source_id / FILES[shape.source_id]
    column = next(name for name, value in shape.stage_columns.items() if value == stage)
    table = read_table(path)
    return [
        (cell.line, cell.column, cell.text)
        for cell in find_scientific_cells(path)
        if cell.column == column and table.iloc[cell.line - 2]["Categorie"] == TAX
    ]


def test_the_build_registers_the_revenue_table_for_the_dataset_core() -> None:
    assert [(b.table, b.dataset) for b in load_builders() if b.table == TABLE] == [(TABLE, "core")]


def test_every_cited_figure_has_an_expected_result_and_a_source() -> None:
    figures = read_figures()
    assert {(f.year, f.stage) for f in figures} == set(EXPECTED)
    assert all(f.article and f.url.startswith("https://") for f in figures)


@pytest.mark.skipif(
    not all((RAW / source / name).exists() for source, name in FILES.items()),
    reason="raw files not downloaded",
)
@pytest.mark.parametrize("figure", read_figures(), ids=lambda f: f"{f.year}-{f.stage}")
def test_the_tax_total_of_the_table_matches_the_law_within_the_tolerance(figure: Figure) -> None:
    (builder,) = builders()
    files = {sid: [RAW / sid / name] for sid, name in FILES.items()}
    frame = builder.build(files, load_manifest())
    rows = tax_rows(frame, figure.year, figure.stage)
    difference = sum(rows["amount_eur"], Decimal(0)) - figure.amount
    tolerance = TOLERANCE_PER_CELL * len(rows)
    cells = scientific_cells(figure.year, figure.stage)
    if cells:
        result = "not comparable"
    else:
        result = "passed" if abs(difference) <= tolerance else "failed"
    expected_result, expected_difference, expected_cells = EXPECTED[(figure.year, figure.stage)]
    assert (result, cells) == (expected_result, expected_cells)
    if expected_difference is not None:
        assert difference == expected_difference
