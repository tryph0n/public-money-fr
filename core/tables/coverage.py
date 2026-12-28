"""Row counts of the State budget tables by year, as two committed summaries.

The summaries show, for each year from 2010 to 2025, which stages and budget parts of each table
have rows, and which source gives each year. They are CSV files in a wide layout (one column for
each year) that a documentation page can render, because the documentation build has no built
table. They hold counts only: a cell with no row is 0, so a hole is visible, also for a source
of the table that gives no row. To count the rows of another table, add one
`CoverageTable` to `COVERAGE_TABLES`; to count a year after 2025, add it to `YEARS` (a row of
another year stops the command).

`write_summaries` writes the files from the built tables and the source ids of the tables;
`check_summaries` compares them with the built tables and names each key or cell that differs.
`read_summaries` reads the committed files back, for the check and for a page that shows them.
"""

import csv
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from core.tables.build import Builder, TableRef, table_makers, table_path, table_sources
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
_SUMMARY_KEYS = {STAGES_FILE: _STAGE_KEYS, SOURCES_FILE: _SOURCE_KEYS}
_COUNT = re.compile(r"0|[1-9][0-9]*")


class CoverageError(ValueError):
    """The summaries cannot be written or checked: a table file is missing or unreadable."""


@dataclass(frozen=True)
class CoverageTable:
    """A table to count: where its file is and the stages its schema allows."""

    table: str
    dataset: str
    stages: tuple[str, ...]

    @property
    def ref(self) -> TableRef:
        """The dataset and the name of the table."""
        return TableRef(self.dataset, self.table)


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


def check_distinct_names(tables: Sequence[CoverageTable]) -> None:
    """Refuse counted tables of one name, because the summaries and the notes key them by name.

    Args:
        tables: The tables to count.

    Raises:
        CoverageError: If two tables have one name; the message names the table and both datasets.
    """
    datasets: dict[str, str] = {}
    for item in tables:
        if item.table in datasets:
            raise CoverageError(
                f"two counted tables are named {item.table!r}, of {datasets[item.table]} and of "
                f"{item.dataset}; the summaries key the tables by name, so each name needs one "
                "counted table"
            )
        datasets[item.table] = item.dataset


def counted_builders(
    builders: Sequence[Builder], tables: Sequence[CoverageTable]
) -> dict[TableRef, Builder]:
    """Return the registered builder of each counted table, by its dataset and its table.

    This is the one place that takes a builder of a counted table and that refuses a table with
    none, for the command `coverage` and for the page "Coverage and quality".

    Args:
        builders: The registered builders.
        tables: The tables to count.

    Returns:
        The builder of each table, by `TableRef`, in the order of `tables`.

    Raises:
        CoverageError: If two tables have one name (`check_distinct_names`), or a table has no
            registered builder in its dataset; the message names the table and the dataset.
    """
    check_distinct_names(tables)
    makers = table_makers(builders)
    missing = [f"{item.table!r} of {item.dataset}" for item in tables if item.ref not in makers]
    if missing:
        raise CoverageError(f"no registered builder for table {', '.join(missing)}")
    return {item.ref: makers[item.ref] for item in tables}


def source_ids_of(
    builders: Sequence[Builder], tables: Sequence[CoverageTable]
) -> dict[str, tuple[str, ...]]:
    """Return the source ids of each table, those of the tables that it reads included.

    The ids are those of its registered builder, then those that it uses of the tables that it
    reads (`table_sources`).

    Args:
        builders: The registered builders.
        tables: The tables to count.

    Returns:
        The source ids by table name, in the order of the builder.

    Raises:
        CoverageError: See `counted_builders`.
    """
    found = counted_builders(builders, tables)
    return {item.table: table_sources(found[item.ref], builders).source_ids for item in tables}


def source_matrix(
    frames: Mapping[str, pd.DataFrame],
    tables: Sequence[CoverageTable],
    source_ids: Mapping[str, Sequence[str]],
) -> pd.DataFrame:
    """Count the rows for each table, manifest id and year.

    Args:
        frames: The built tables by name, with the columns `year` and `source_id`.
        tables: The tables to count, in the order of the result.
        source_ids: The source ids of each table (`source_ids_of`), by table name.

    Returns:
        One row for each table and source id of its table (ids in alphabetical order), then
        one column for each year from 2010 to 2025 with its row count; 0 where there is no row,
        so a source that gives no row shows as a line of 0.

    Raises:
        CoverageError: If a table is missing from `frames` or from `source_ids`, has a year
            outside the columns, or has a row of a source id that is not a source of its table.
    """
    parts = []
    for item in tables:
        frame = _table_frame(frames, item)
        if item.table not in source_ids:
            raise CoverageError(f"table {item.table!r}: no source ids given")
        unknown = sorted(set(frame["source_id"]) - set(source_ids[item.table]))
        if unknown:
            raise CoverageError(
                f"table {item.table!r}: rows of source ids that are not sources of its table: "
                f"{', '.join(unknown)}"
            )
        index = pd.MultiIndex.from_arrays(
            [sorted(set(source_ids[item.table]))], names=["source_id"]
        )
        counts = _counts(frame, ["source_id"], index, item.table)
        counts.insert(0, "table", item.table)
        parts.append(counts.reset_index())
    return pd.concat(parts, ignore_index=True)[[*_SOURCE_KEYS, *map(str, YEARS)]]


def _summaries(
    frames: Mapping[str, pd.DataFrame],
    tables: Sequence[CoverageTable],
    source_ids: Mapping[str, Sequence[str]],
) -> dict[str, pd.DataFrame]:
    return {
        STAGES_FILE: stage_matrix(frames, tables),
        SOURCES_FILE: source_matrix(frames, tables, source_ids),
    }


def write_summaries(
    frames: Mapping[str, pd.DataFrame],
    tables: Sequence[CoverageTable],
    source_ids: Mapping[str, Sequence[str]],
    output_dir: Path,
) -> list[Path]:
    """Write the two summaries as CSV files.

    The files have one line ending (LF) and a stable order, so they do not depend on the machine.
    Both are computed before the first is written, so a failure leaves no file.

    Args:
        frames: The built tables by name.
        tables: The tables to count.
        source_ids: The source ids of each table (`source_ids_of`), by table name.
        output_dir: The folder of the summaries; created if missing.

    Returns:
        The paths written.

    Raises:
        CoverageError: See `stage_matrix` and `source_matrix`.
    """
    summaries = _summaries(frames, tables, source_ids)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, matrix in summaries.items():
        path = output_dir / name
        path.write_text(
            matrix.to_csv(index=False, lineterminator="\n"), encoding="utf-8", newline=""
        )
        paths.append(path)
    return paths


def read_summary(coverage_dir: Path, name: str) -> pd.DataFrame:
    """Read one committed summary back, refusing a file that the writer could not have written.

    Args:
        coverage_dir: The folder of the committed summaries.
        name: `STAGES_FILE` or `SOURCES_FILE`.

    Returns:
        The summary, with the key columns as text and one integer column for each year.

    Raises:
        CoverageError: If the file is missing or empty, has other columns than the writer gives,
            has a row of another length, a cell that is not a plain count (digits only, no
            leading zero), or two rows with one key. The message names the file, and the row
            or the cell when there is one.
    """
    path = coverage_dir / name
    keys = _SUMMARY_KEYS[name]
    columns = [*keys, *map(str, YEARS)]
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            lines = list(csv.reader(handle))
    except FileNotFoundError as error:
        raise CoverageError(f"{path}: missing; run the coverage command to write it") from error
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise CoverageError(f"{path}: cannot be read: {error}") from error
    if not lines:
        raise CoverageError(f"{path}: empty; run the coverage command to write it")
    if lines[0] != columns:
        raise CoverageError(f"{path}: columns are {lines[0]}, expected {columns}")
    seen: set[tuple[str, ...]] = set()
    rows = []
    for number, line in enumerate(lines[1:], start=2):
        if len(line) != len(columns):
            raise CoverageError(
                f"{path}: line {number} has {len(line)} fields, expected {len(columns)}"
            )
        key = tuple(line[: len(keys)])
        if key in seen:
            raise CoverageError(f"{path}: line {number}: duplicate row {', '.join(key)}")
        seen.add(key)
        for year, value in zip(YEARS, line[len(keys) :], strict=True):
            if not _COUNT.fullmatch(value):
                raise CoverageError(
                    f"{path}: line {number}: cell {', '.join(key)}, {year}: {value!r} "
                    "is not a plain count"
                )
        rows.append([*key, *map(int, line[len(keys) :])])
    return pd.DataFrame(rows, columns=columns)


def read_summaries(coverage_dir: Path) -> dict[str, pd.DataFrame]:
    """Read both committed summaries back.

    Args:
        coverage_dir: The folder of the committed summaries.

    Returns:
        The summaries by file name.

    Raises:
        CoverageError: For the first file that `read_summary` refuses.
    """
    return {name: read_summary(coverage_dir, name) for name in _SUMMARY_KEYS}


def counts_by_key(summary: pd.DataFrame) -> dict[tuple[str, ...], dict[int, int]]:
    """Return the counts of a summary by its key columns, then by year.

    Args:
        summary: One of the two summaries, computed or read back.

    Returns:
        The counts, in the order of the rows. The key is the table, stage and budget part, or the
        table and source id.
    """
    years = {str(year): year for year in YEARS}
    keys = [column for column in summary.columns if column not in years]
    return {
        tuple(str(row[key]) for key in keys): {
            year: int(row[column]) for column, year in years.items()
        }
        for _, row in summary.iterrows()
    }


def _years_with_rows(counts: Mapping[int, int]) -> str:
    years = [str(year) for year, count in counts.items() if count]
    return ", ".join(years) if years else "none"


def check_summaries(
    frames: Mapping[str, pd.DataFrame],
    tables: Sequence[CoverageTable],
    source_ids: Mapping[str, Sequence[str]],
    output_dir: Path,
    ignored: Collection[str] = (),
) -> list[str]:
    """Compare the committed summaries with the built tables.

    Args:
        frames: The built tables by name.
        tables: The tables to count.
        source_ids: The source ids of each table (`source_ids_of`), by table name.
        output_dir: The folder of the committed summaries.
        ignored: Tables left out of the check, because the run did not build them (the pin
            report blocked their dataset): their rows of the committed files are not compared.

    Returns:
        The problems, each on one line that names the file; empty if the summaries match. A file
        that `read_summary` refuses gives one line, and the other file is still checked. A key
        (stage and budget part, or source id) on one side only gives one line that says on which
        side it is and its years with rows; a key on both sides gives one line for each cell that
        differs, with the committed and the built count.

    Raises:
        CoverageError: See `stage_matrix` and `source_matrix`.
    """
    problems = []
    for name, built in _summaries(frames, tables, source_ids).items():
        path = output_dir / name
        try:
            committed = read_summary(output_dir, name)
        except CoverageError as error:
            problems.append(str(error))
            continue
        old = {k: v for k, v in counts_by_key(committed).items() if k[0] not in ignored}
        new = counts_by_key(built)
        for key in sorted(old.keys() | new.keys()):
            label = ", ".join(key)
            if key not in new:
                problems.append(
                    f"{path}: row {label} is only in the committed file "
                    f"(years with rows: {_years_with_rows(old[key])})"
                )
            elif key not in old:
                problems.append(
                    f"{path}: row {label} is only in the built tables "
                    f"(years with rows: {_years_with_rows(new[key])})"
                )
            else:
                problems.extend(
                    f"{path}: cell {label}, {year}: committed {old[key][year]}, "
                    f"built {new[key][year]}"
                    for year in YEARS
                    if old[key][year] != new[key][year]
                )
    return problems
