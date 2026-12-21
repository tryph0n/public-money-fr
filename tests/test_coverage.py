from pathlib import Path

import pandas as pd
import pytest

from core.tables.coverage import (
    COVERAGE_TABLES,
    DEFAULT_COVERAGE_DIR,
    SOURCES_FILE,
    STAGES_FILE,
    CoverageError,
    CoverageTable,
    check_summaries,
    source_matrix,
    stage_matrix,
    write_summaries,
)

TABLES = (
    CoverageTable("lines", "core", ("voted", "executed")),
    CoverageTable("staff", "core", ("voted",)),
)


def frame(*rows: tuple[int, str, str, str]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["year", "budget_part", "stage", "source_id"])


def small_frames() -> dict[str, pd.DataFrame]:
    return {
        "lines": frame(
            (2010, "BG", "voted", "a"),
            (2010, "BG", "voted", "a"),
            (2011, "BA", "executed", "b"),
        ),
        "staff": frame((2025, "CCF", "voted", "c")),
    }


def cell(matrix: pd.DataFrame, year: int, **key: str) -> int:
    row = matrix
    for column, value in key.items():
        row = row[row[column] == value]
    assert len(row) == 1
    return int(row[str(year)].iloc[0])


def test_stage_matrix_has_one_row_per_table_stage_and_budget_part_and_a_column_per_year() -> None:
    matrix = stage_matrix(small_frames(), TABLES)

    assert len(matrix) == (2 + 1) * 4
    assert list(matrix.columns) == ["table", "stage", "budget_part", *map(str, range(2010, 2026))]
    assert matrix.iloc[0][["table", "stage", "budget_part"]].tolist() == ["lines", "voted", "BG"]
    assert cell(matrix, 2010, table="lines", stage="voted", budget_part="BG") == 2
    assert cell(matrix, 2011, table="lines", stage="executed", budget_part="BA") == 1
    assert cell(matrix, 2025, table="staff", stage="voted", budget_part="CCF") == 1
    assert cell(matrix, 2011, table="lines", stage="voted", budget_part="BG") == 0
    assert cell(matrix, 2010, table="staff", stage="voted", budget_part="BG") == 0


def test_source_matrix_has_one_row_per_table_and_manifest_id() -> None:
    matrix = source_matrix(small_frames(), TABLES)

    assert matrix[["table", "source_id"]].values.tolist() == [
        ["lines", "a"],
        ["lines", "b"],
        ["staff", "c"],
    ]
    assert cell(matrix, 2010, table="lines", source_id="a") == 2
    assert cell(matrix, 2011, table="lines", source_id="a") == 0
    assert cell(matrix, 2011, table="lines", source_id="b") == 1


@pytest.mark.parametrize(
    ("row", "message"),
    [
        pytest.param((2026, "BG", "voted", "a"), "outside 2010-2025", id="year-after-the-range"),
        pytest.param((2009, "BG", "voted", "a"), "outside 2010-2025", id="year-before-the-range"),
        pytest.param((2020, "BG", "bill", "a"), "does not allow", id="stage-not-in-the-list"),
        pytest.param((2020, "XX", "voted", "a"), "does not allow", id="unknown-budget-part"),
    ],
)
def test_a_row_that_the_matrix_cannot_hold_is_an_error_not_a_dropped_count(
    row: tuple[int, str, str, str], message: str
) -> None:
    frames = small_frames()
    frames["lines"] = frame(row)

    with pytest.raises(CoverageError, match=message):
        stage_matrix(frames, TABLES)


def test_the_written_summaries_have_lf_endings_and_pass_their_own_check(tmp_path: Path) -> None:
    paths = write_summaries(small_frames(), TABLES, tmp_path)

    assert [path.name for path in paths] == [STAGES_FILE, SOURCES_FILE]
    for path in paths:
        assert b"\r" not in path.read_bytes()
    assert check_summaries(small_frames(), TABLES, tmp_path) == []


def test_check_names_the_cell_of_a_removed_row_and_a_changed_source(tmp_path: Path) -> None:
    write_summaries(small_frames(), TABLES, tmp_path)
    changed = small_frames()
    changed["lines"] = changed["lines"].iloc[1:]

    problems = check_summaries(changed, TABLES, tmp_path)

    assert [problem.split(": ", 1)[1] for problem in problems] == [
        "cell lines, voted, BG, 2010: committed 2, built 1",
        "cell lines, a, 2010: committed 2, built 1",
    ]


def test_check_names_a_missing_summary_file(tmp_path: Path) -> None:
    write_summaries(small_frames(), TABLES, tmp_path)
    (tmp_path / SOURCES_FILE).unlink()

    problems = check_summaries(small_frames(), TABLES, tmp_path)

    assert len(problems) == 1
    assert str(tmp_path / SOURCES_FILE) in problems[0]


def test_the_committed_summaries_have_the_rows_that_the_schema_constants_give() -> None:
    stages = pd.read_csv(DEFAULT_COVERAGE_DIR / STAGES_FILE)
    sources = pd.read_csv(DEFAULT_COVERAGE_DIR / SOURCES_FILE)

    assert len(stages) == (10 + 4 + 4) * 4
    assert list(stages.columns[3:]) == [str(year) for year in range(2010, 2026)]
    assert set(sources["table"]) == {item.table for item in COVERAGE_TABLES}
    assert b"\r" not in (DEFAULT_COVERAGE_DIR / STAGES_FILE).read_bytes()
