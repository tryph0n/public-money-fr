import re
from collections.abc import Callable, Mapping
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import Source
from core.tables.build import Builder
from core.tables.coverage import (
    COVERAGE_TABLES,
    DEFAULT_COVERAGE_DIR,
    SOURCES_FILE,
    STAGES_FILE,
    CoverageError,
    CoverageTable,
    check_summaries,
    read_summaries,
    source_ids_of,
    source_matrix,
    stage_matrix,
    write_summaries,
)

TABLES = (
    CoverageTable("lines", "core", ("voted", "executed")),
    CoverageTable("staff", "core", ("voted",)),
)
SOURCE_IDS = {"lines": ("a", "b", "z"), "staff": ("c",)}


def stub_builder(table: str, source_ids: tuple[str, ...], dataset: str = "core") -> Builder:
    def build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        raise AssertionError("never run")

    return Builder(table, dataset, source_ids, build)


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


def test_source_matrix_has_one_row_per_table_and_source_of_the_builder_with_0_for_no_row() -> None:
    matrix = source_matrix(small_frames(), TABLES, SOURCE_IDS)

    assert matrix[["table", "source_id"]].values.tolist() == [
        ["lines", "a"],
        ["lines", "b"],
        ["lines", "z"],
        ["staff", "c"],
    ]
    assert cell(matrix, 2010, table="lines", source_id="a") == 2
    assert cell(matrix, 2011, table="lines", source_id="a") == 0
    assert cell(matrix, 2011, table="lines", source_id="b") == 1
    assert matrix[matrix["source_id"] == "z"].iloc[0, 2:].tolist() == [0] * 16


def test_a_row_of_a_source_that_the_builder_does_not_read_is_an_error() -> None:
    frames = small_frames()
    frames["staff"] = frame((2020, "BG", "voted", "q"))

    with pytest.raises(CoverageError, match="table 'staff'.*not sources of its table: q"):
        source_matrix(frames, TABLES, SOURCE_IDS)


def test_source_ids_come_from_the_registered_builder_of_each_table() -> None:
    builders = [stub_builder("lines", ("a", "b")), stub_builder("other", ("x",))]

    assert source_ids_of(builders, TABLES[:1]) == {"lines": ("a", "b")}
    with pytest.raises(CoverageError, match="no registered builder for table 'staff' of core"):
        source_ids_of(builders, TABLES)


@pytest.mark.parametrize("core_first", [True, False], ids=["core-first", "core-last"])
def test_source_ids_come_from_the_builder_of_the_dataset_of_the_table(core_first: bool) -> None:
    core = stub_builder("lines", ("core-source",))
    other = stub_builder("lines", ("other-source",), dataset="finance")
    builders = [core, other] if core_first else [other, core]

    assert source_ids_of(builders, TABLES[:1]) == {"lines": ("core-source",)}


def test_a_table_of_a_dataset_with_no_builder_of_that_name_is_refused() -> None:
    builders = [stub_builder("lines", ("core-source",))]
    elsewhere = [CoverageTable("lines", "security", TABLES[0].stages)]

    with pytest.raises(CoverageError, match="no registered builder for table 'lines' of security"):
        source_ids_of(builders, elsewhere)


@pytest.mark.parametrize(
    ("row", "message"),
    [
        pytest.param((2026, "BG", "voted", "a"), "outside 2010-2025", id="year-after-the-range"),
        pytest.param((2009, "BG", "voted", "a"), "outside 2010-2025", id="year-before-the-range"),
        pytest.param((2020, "XX", "bill", "a"), "does not allow", id="stage-or-part-not-allowed"),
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
    paths = write_summaries(small_frames(), TABLES, SOURCE_IDS, tmp_path)

    assert [path.name for path in paths] == [STAGES_FILE, SOURCES_FILE]
    for path in paths:
        assert b"\r" not in path.read_bytes()
    assert check_summaries(small_frames(), TABLES, SOURCE_IDS, tmp_path) == []


def test_check_names_the_cell_of_a_removed_row_and_a_changed_source(tmp_path: Path) -> None:
    write_summaries(small_frames(), TABLES, SOURCE_IDS, tmp_path)
    changed = small_frames()
    changed["lines"] = changed["lines"].iloc[1:]

    problems = check_summaries(changed, TABLES, SOURCE_IDS, tmp_path)

    assert [problem.split(": ", 1)[1] for problem in problems] == [
        "cell lines, voted, BG, 2010: committed 2, built 1",
        "cell lines, a, 2010: committed 2, built 1",
    ]


def written(tmp_path: Path) -> Path:
    write_summaries(small_frames(), TABLES, SOURCE_IDS, tmp_path)
    return tmp_path


def edit(path: Path, change: Callable[[list[str]], list[str]]) -> None:
    lines = path.read_text(encoding="utf-8").split("\n")
    # surrogateescape writes the character U+DCFF as the byte 0xFF, which UTF-8 never holds
    path.write_text("\n".join(change(lines)), encoding="utf-8", errors="surrogateescape")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param(lambda lines: lines[:0], "empty", id="empty-file"),
        pytest.param(
            lambda lines: [lines[0].replace("2025", "2026"), *lines[1:]],
            "columns are",
            id="other-columns",
        ),
        pytest.param(
            lambda lines: [*lines[:-2], lines[-2][: lines[-2].rindex(",")], ""],
            "line 5 has 17 fields, expected 18",
            id="truncated-row",
        ),
        pytest.param(
            lambda lines: [lines[0], lines[1].replace(",2,", ",1.5,", 1), *lines[2:]],
            "line 2: cell lines, a, 2010: '1.5' is not a plain count",
            id="cell-not-a-plain-count",
        ),
        pytest.param(
            lambda lines: [*lines[:2], lines[1], *lines[2:]],
            "line 3: duplicate row lines, a",
            id="duplicate-key",
        ),
        pytest.param(lambda lines: [*lines, "\udcff"], "cannot be read", id="not-utf-8"),
    ],
)
def test_a_committed_summary_that_the_writer_could_not_have_written_is_refused_with_its_name(
    tmp_path: Path, change: Callable[[list[str]], list[str]], message: str
) -> None:
    edit(written(tmp_path) / SOURCES_FILE, change)

    with pytest.raises(CoverageError, match=re.escape(f"{tmp_path / SOURCES_FILE}: ") + message):
        read_summaries(tmp_path)


def test_a_missing_summary_file_is_refused_with_its_name(tmp_path: Path) -> None:
    (written(tmp_path) / STAGES_FILE).unlink()

    with pytest.raises(CoverageError, match=re.escape(f"{tmp_path / STAGES_FILE}: missing")):
        read_summaries(tmp_path)


def test_check_gives_one_line_for_an_unreadable_file_and_still_checks_the_other(
    tmp_path: Path,
) -> None:
    (written(tmp_path) / STAGES_FILE).write_text("", encoding="utf-8")
    changed = small_frames()
    changed["lines"] = changed["lines"].iloc[1:]

    problems = check_summaries(changed, TABLES, SOURCE_IDS, tmp_path)

    assert [problem.split(": ", 1)[1] for problem in problems] == [
        "empty; run the coverage command to write it",
        "cell lines, a, 2010: committed 2, built 1",
    ]


@pytest.mark.parametrize(
    ("committed_has_it", "side"),
    [
        pytest.param(True, "the committed file", id="only-committed"),
        pytest.param(False, "the built tables", id="only-built"),
    ],
)
def test_a_key_on_one_side_only_gives_one_line_with_its_side_and_years(
    tmp_path: Path, committed_has_it: bool, side: str
) -> None:
    staff = small_frames()["staff"]
    with_z = ({"lines": frame(*[(2012, "BG", "voted", "z")] * 3), "staff": staff}, SOURCE_IDS)
    without_z = (
        {"lines": frame((2010, "BG", "voted", "a")), "staff": staff},
        {"lines": ("a", "b"), "staff": ("c",)},
    )
    committed, built = (with_z, without_z) if committed_has_it else (without_z, with_z)
    write_summaries(committed[0], TABLES, committed[1], tmp_path)

    problems = [
        problem
        for problem in check_summaries(built[0], TABLES, built[1], tmp_path)
        if SOURCES_FILE in problem and ", z" in problem
    ]

    assert [problem.split(": ", 1)[1] for problem in problems] == [
        f"row lines, z is only in {side} (years with rows: 2012)"
    ]


def test_the_committed_summaries_have_the_rows_that_the_schema_constants_give() -> None:
    stages = pd.read_csv(DEFAULT_COVERAGE_DIR / STAGES_FILE)
    sources = pd.read_csv(DEFAULT_COVERAGE_DIR / SOURCES_FILE)

    assert len(stages) == (10 + 4 + 4) * 4
    assert list(stages.columns[3:]) == [str(year) for year in range(2010, 2026)]
    assert set(sources["table"]) == {item.table for item in COVERAGE_TABLES}
    assert b"\r" not in (DEFAULT_COVERAGE_DIR / STAGES_FILE).read_bytes()


def test_a_table_left_out_of_the_check_is_not_compared_with_its_committed_rows(
    tmp_path: Path,
) -> None:
    write_summaries(small_frames(), TABLES, SOURCE_IDS, tmp_path)
    kept = (TABLES[0],)
    frames = {"lines": small_frames()["lines"]}

    left_in = check_summaries(frames, kept, SOURCE_IDS, tmp_path)
    left_out = check_summaries(frames, kept, SOURCE_IDS, tmp_path, ignored=["staff"])

    assert any(
        "staff" in problem and "only in the committed file" in problem for problem in left_in
    )
    assert left_out == []
