"""Row counts of the State budget tables by year, as two committed summaries.

The summaries show, for each year from 2010 to 2025, which stages and budget parts of each table
have rows, and which source gives each year. They are CSV files in a wide layout (one column for
each year) that a documentation page can render, because the documentation build has no built
table. They hold counts only: a cell with no row is 0, so a hole is visible. To count the rows of
another table, add one `CoverageTable` to `COVERAGE_TABLES`.

`write_summaries` writes the files from the built tables; `check_summaries` compares them with
the built tables and names each cell that differs.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from core.tables.build import table_path
from core.tables.schemas import (
    BUDGET_PARTS,
    BUDGET_STAGES,
    EMPLOYMENT_STAGES,
    REVENUE_STAGES,
)

DEFAULT_COVERAGE_DIR = Path(__file__).parents[2] / "docs" / "coverage"
STAGES_FILE = "rows_by_stage.csv"
SOURCES_FILE = "rows_by_source.csv"
YEARS = tuple(range(2010, 2026))
_COLUMNS = ["year", "budget_part", "stage", "source_id"]
_STAGE_KEYS = ["table", "stage", "budget_part"]
_SOURCE_KEYS = ["table", "source_id"]


class CoverageError(ValueError):
    """The summaries cannot be written or checked: a table file is missing or unreadable."""


@dataclass(frozen=True)
class CoverageTable:
    """A table to count: where its file is and the stages its schema allows."""

    table: str
    dataset: str
    stages: tuple[str, ...]


COVERAGE_TABLES = (
    CoverageTable("state_budget_lines", "core", BUDGET_STAGES),
    CoverageTable("state_revenue_lines", "core", REVENUE_STAGES),
    CoverageTable("state_employment", "core", EMPLOYMENT_STAGES),
)


def load_frames(build_dir: Path, tables: Sequence[CoverageTable]) -> dict[str, pd.DataFrame]:
    """Read the columns that the counts need from the built tables.

    Args:
        build_dir: The build folder.
        tables: The tables to read.

    Returns:
        The frames by table name.

    Raises:
        CoverageError: If a table file is missing or is not readable Parquet; the message names
            the file.
    """
    frames = {}
    for item in tables:
        path = table_path(build_dir, item.dataset, item.table)
        if not path.is_file():
            raise CoverageError(f"{path}: missing; build table {item.table!r}")
        try:
            frames[item.table] = pq.read_table(path, columns=_COLUMNS).to_pandas()
        except (pa.ArrowException, OSError) as error:
            raise CoverageError(f"{path}: {error}") from error
    return frames


def _counts(frame: pd.DataFrame, keys: list[str], index: pd.MultiIndex, table: str) -> pd.DataFrame:
    """Count the rows of a frame for each key and year, 0 where there is none."""
    outside = sorted(set(frame["year"]) - set(YEARS))
    if outside:
        raise CoverageError(
            f"table {table!r}: rows of years outside {YEARS[0]}-{YEARS[-1]}: {outside}"
        )
    counts = frame.groupby([*keys, "year"]).size().unstack("year", fill_value=0)
    counts = counts.reindex(index=index, columns=list(YEARS), fill_value=0).astype("int64")
    counts.columns = [str(year) for year in YEARS]
    return counts


def _table_frame(frames: Mapping[str, pd.DataFrame], item: CoverageTable) -> pd.DataFrame:
    if item.table not in frames:
        raise CoverageError(f"table {item.table!r}: no frame given")
    return frames[item.table]


def stage_matrix(
    frames: Mapping[str, pd.DataFrame], tables: Sequence[CoverageTable]
) -> pd.DataFrame:
    """Count the rows for each table, stage, budget part and year.

    Args:
        frames: The built tables by name, with the columns `year`, `stage` and `budget_part`.
        tables: The tables to count, in the order of the result.

    Returns:
        One row for each table, stage and budget part, then one column for each year from 2010
        to 2025 with its row count; 0 where there is no row.

    Raises:
        CoverageError: If a table is missing from `frames`, or has a year, a stage or a budget
            part that the matrix does not hold (its rows would be left out of it).
    """
    parts = []
    for item in tables:
        frame = _table_frame(frames, item)
        index = pd.MultiIndex.from_product(
            [item.stages, BUDGET_PARTS], names=["stage", "budget_part"]
        )
        counts = _counts(frame, ["stage", "budget_part"], index, item.table)
        if int(counts.to_numpy().sum()) != len(frame):
            raise CoverageError(
                f"table {item.table!r}: rows with a stage or a budget part that the schema "
                "does not allow"
            )
        counts.insert(0, "table", item.table)
        parts.append(counts.reset_index())
    return pd.concat(parts, ignore_index=True)[[*_STAGE_KEYS, *map(str, YEARS)]]


def source_matrix(
    frames: Mapping[str, pd.DataFrame], tables: Sequence[CoverageTable]
) -> pd.DataFrame:
    """Count the rows for each table, manifest id and year.

    Args:
        frames: The built tables by name, with the columns `year` and `source_id`.
        tables: The tables to count, in the order of the result.

    Returns:
        One row for each table and manifest id found in it (ids in alphabetical order), then one
        column for each year from 2010 to 2025 with its row count; 0 where there is no row.

    Raises:
        CoverageError: If a table is missing from `frames` or has a year outside the columns.
    """
    parts = []
    for item in tables:
        frame = _table_frame(frames, item)
        index = pd.MultiIndex.from_arrays([sorted(set(frame["source_id"]))], names=["source_id"])
        counts = _counts(frame, ["source_id"], index, item.table)
        counts.insert(0, "table", item.table)
        parts.append(counts.reset_index())
    return pd.concat(parts, ignore_index=True)[[*_SOURCE_KEYS, *map(str, YEARS)]]


def _summaries(
    frames: Mapping[str, pd.DataFrame], tables: Sequence[CoverageTable]
) -> dict[str, pd.DataFrame]:
    return {
        STAGES_FILE: stage_matrix(frames, tables),
        SOURCES_FILE: source_matrix(frames, tables),
    }


def write_summaries(
    frames: Mapping[str, pd.DataFrame], tables: Sequence[CoverageTable], output_dir: Path
) -> list[Path]:
    """Write the two summaries as CSV files.

    The files have one line ending (LF) and a stable order, so they do not depend on the machine.
    Both are computed before the first is written, so a failure leaves no file.

    Args:
        frames: The built tables by name.
        tables: The tables to count.
        output_dir: The folder of the summaries; created if missing.

    Returns:
        The paths written.

    Raises:
        CoverageError: See `stage_matrix` and `source_matrix`.
    """
    summaries = _summaries(frames, tables)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, matrix in summaries.items():
        path = output_dir / name
        path.write_text(
            matrix.to_csv(index=False, lineterminator="\n"), encoding="utf-8", newline=""
        )
        paths.append(path)
    return paths


def _cells(matrix: pd.DataFrame, keys: list[str]) -> dict[tuple[str, ...], int]:
    """Return the count of each cell, by its key columns and year."""
    return {
        (*(str(row[key]) for key in keys), str(year)): int(row[str(year)])
        for _, row in matrix.iterrows()
        for year in YEARS
    }


def check_summaries(
    frames: Mapping[str, pd.DataFrame], tables: Sequence[CoverageTable], output_dir: Path
) -> list[str]:
    """Compare the committed summaries with the built tables.

    Args:
        frames: The built tables by name.
        tables: The tables to count.
        output_dir: The folder of the committed summaries.

    Returns:
        One line for each cell that differs, or for each file that is missing or has other
        columns; empty if the summaries match. A cell is named by its table, stage and budget
        part (or manifest id), and year, with the committed and the built count.

    Raises:
        CoverageError: See `stage_matrix` and `source_matrix`.
    """
    problems = []
    for name, built in _summaries(frames, tables).items():
        path = output_dir / name
        if not path.is_file():
            problems.append(f"{path}: missing; run the coverage command to write it")
            continue
        keys = _STAGE_KEYS if name == STAGES_FILE else _SOURCE_KEYS
        committed = pd.read_csv(path, dtype={key: str for key in keys})
        if list(committed.columns) != list(built.columns):
            problems.append(
                f"{path}: columns are {list(committed.columns)}, expected {list(built.columns)}"
            )
            continue
        old, new = _cells(committed, keys), _cells(built, keys)
        problems.extend(
            f"{path}: cell {', '.join(cell)}: committed {old.get(cell, 'none')}, "
            f"built {new.get(cell, 'none')}"
            for cell in sorted(old.keys() | new.keys())
            if old.get(cell) != new.get(cell)
        )
    return problems
