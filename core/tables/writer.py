"""Write a table to Parquet after it passes its schema.

`write_table` validates the frame against the schema of the table, checks the key, and
stores the source ids, the change notes, the build date, the commit and the key in the file.
A shared table takes its schema and key from `core.tables.schemas`; a project table passes
its own schema and key, under a name that no shared table has.
`read_metadata` reads them back without loading the rows.
"""

import datetime
import json
import logging
import subprocess
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.errors
import pandera.pandas as pandera_pd
import pyarrow as pa
import pyarrow.parquet as pq

from core.tables.schemas import KEYS, SCHEMAS, frame_check_columns, source_columns

logger = logging.getLogger(__name__)

METADATA_KEY = b"public_money_fr"

_COLUMN_PRESENCE_CHECKS = ("column_in_schema", "column_in_dataframe")

_ARROW_TYPES: dict[str, pa.DataType] = {
    "int8": pa.int8(),
    "Int8": pa.int8(),
    "int16": pa.int16(),
    "float64": pa.float64(),
    "Decimal(18, 2)": pa.decimal128(18, 2),
    "bool": pa.bool_(),
    "date": pa.date32(),
}


class TableError(ValueError):
    """A frame breaks the contract of its table; the message names the table and column."""


@dataclass(frozen=True)
class TableMetadata:
    """What a written table says about itself.

    The fields are the table name, the manifest ids of the source files (sorted, without
    duplicates), the build date (ISO 8601), the git commit of the code that built it, the
    change notes, and the key of the table (None for a file written before the writer stored
    the key).
    """

    table: str
    source_ids: tuple[str, ...]
    build_date: str
    commit: str
    #: What the code that built the table changed in the data of a source, by source id.
    changes: Mapping[str, str] = field(default_factory=dict)
    #: Columns of the key of the table, in the order of the key; one row for each combination.
    key: tuple[str, ...] | None = None


def current_commit() -> str:
    """Return the full SHA of the checked-out commit.

    Returns:
        The commit SHA.

    Raises:
        RuntimeError: If git cannot give the commit.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(f"cannot read the git commit: {error}") from error
    return result.stdout.strip()


def _describe_failure(row: Any) -> str:
    """Describe one failure case, naming the column that breaks the schema."""
    if row.check in _COLUMN_PRESENCE_CHECKS:
        kind = "missing" if row.check == "column_in_dataframe" else "unexpected"
        return f"column {row.failure_case!r}: {kind} column ({row.check})"
    return f"column {row.column!r}: {row.check} (failure case: {row.failure_case!r})"


def _describe_frame_rule(check: str, cases: pd.DataFrame, rule_columns: dict[str, str]) -> str:
    """Describe a failed rule of the whole frame: its columns and each bad row once."""
    columns = rule_columns.get(check, "")
    rows = sorted(set(cases["index"].dropna()))
    where = f"rows {', '.join(str(row) for row in rows)}" if rows else "the frame as a whole"
    return f"rule {check} on columns ({columns}) fails for {where}"


def _describe_failures(
    failure_cases: pd.DataFrame, schema: pandera_pd.DataFrameSchema
) -> list[str]:
    """Describe all failure cases: a line for each cell, a line for each frame-level rule."""
    is_frame_rule = (failure_cases["schema_context"] == "DataFrameSchema") & ~failure_cases[
        "check"
    ].isin(_COLUMN_PRESENCE_CHECKS)
    rule_columns = {
        check.name: ", ".join(columns)
        for check in schema.checks
        if check.name and (columns := frame_check_columns(check)) is not None
    }
    lines = [_describe_failure(row) for row in failure_cases[~is_frame_rule].itertuples()]
    for check, cases in failure_cases[is_frame_rule].groupby("check", sort=False):
        lines.append(_describe_frame_rule(str(check), cases, rule_columns))
    return lines


def resolve_schema(
    table: str,
    schema: pandera_pd.DataFrameSchema | None,
    key: tuple[str, ...] | None,
) -> tuple[pandera_pd.DataFrameSchema, tuple[str, ...]]:
    """Return the schema and key of a table: the shared ones, or the ones the caller gives."""
    if schema is None:
        if key is not None:
            raise TableError(f"table {table!r}: a key needs a schema; a shared table has its own")
        if table not in SCHEMAS:
            raise TableError(
                f"unknown table {table!r}; known tables: {', '.join(sorted(SCHEMAS))}; "
                "a project table passes its schema and key"
            )
        return SCHEMAS[table], KEYS[table]
    if table in SCHEMAS:
        raise TableError(f"table {table!r} is a shared table; a project table needs another name")
    if key is None:
        raise TableError(f"table {table!r}: a project table needs a key")
    if not key:
        raise TableError(
            f"table {table!r}: the key of a project table needs at least one column; "
            "the key says what one row is"
        )
    unknown = [name for name in key if name not in schema.columns]
    if unknown:
        raise TableError(f"table {table!r}: key columns not in the schema: {', '.join(unknown)}")
    return schema, key


def validate_table(
    frame: pd.DataFrame,
    table: str,
    *,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Check a frame against the schema and the key of its table.

    Args:
        frame: The rows to check.
        table: Name of the table. A shared table keeps its schema and key; a project table
            has a name that no shared table has.
        schema: Schema of a project table; omit it for a shared table.
        key: Columns of the key of a project table; required with `schema`.

    Returns:
        The frame, unchanged.

    Raises:
        TableError: If the table is unknown, a project table takes the name of a shared
            table or has no key (or an empty one), a column breaks the schema, or the key has
            duplicates. A null counts as one key value.
    """
    schema, key = resolve_schema(table, schema, key)
    try:
        schema.validate(frame, lazy=True)
    except pandera.errors.SchemaErrors as error:
        lines = _describe_failures(error.failure_cases, schema)
        raise TableError(f"table {table!r} breaks its schema:\n" + "\n".join(lines)) from error
    duplicated = frame.duplicated(subset=list(key), keep=False)
    if duplicated.any():
        raise TableError(
            f"table {table!r} has {int(duplicated.sum())} rows with a repeated key "
            f"({', '.join(key)}); a null counts as one value"
        )
    return frame


def arrow_type(table: str, column: str, dtype: object) -> pa.DataType:
    """Return the Parquet type that the file gets for a column of a schema.

    Args:
        table: The table, for the error message.
        column: The column, for the error message.
        dtype: The type of the column in its pandera schema; `Int8` and `int8` both give `int8`.

    Returns:
        The Arrow type that `write_table` writes.

    Raises:
        TableError: If the writer cannot convert the type.
    """
    name = str(dtype)
    if name.startswith("string"):
        return pa.string()
    if name not in _ARROW_TYPES:
        raise TableError(
            f"table {table!r}: column {column!r} has type {name!r}, which the writer cannot "
            f"convert; supported: string, {', '.join(_ARROW_TYPES)}"
        )
    return _ARROW_TYPES[name]


def _to_arrow(frame: pd.DataFrame, table: str, schema: pandera_pd.DataFrameSchema) -> pa.Table:
    """Convert a valid frame to Arrow with the types of the schema.

    An all-null nullable string column has no type of its own in pandas; the schema gives
    it, so the file reads back with the same types that the schema checks.
    """
    wanted_types = {name: arrow_type(table, name, c.dtype) for name, c in schema.columns.items()}
    arrow = pa.Table.from_pandas(frame, preserve_index=False)
    for name, wanted in wanted_types.items():
        index = arrow.schema.get_field_index(name)
        if arrow.schema.field(index).type != wanted:
            arrow = arrow.set_column(
                index, pa.field(name, wanted), arrow.column(index).cast(wanted)
            )
    return arrow


def check_changes(
    table: str, source_ids: Collection[str], changes: Mapping[str, str]
) -> dict[str, str]:
    """Refuse a change note that no reader could use.

    Args:
        table: Name of the table, for the message.
        source_ids: Manifest ids of the sources of the table.
        changes: The change notes of the table, by source id.

    Returns:
        The notes, sorted by source id.

    Raises:
        TableError: If a note names a source that is not in `source_ids`, or is empty or
            blank. The message names the table and each source id.
    """
    stray = sorted(set(changes) - set(source_ids))
    if stray:
        raise TableError(
            f"table {table!r}: change notes for sources it does not use: {', '.join(stray)}"
        )
    notes = dict(sorted(changes.items()))
    empty = [source_id for source_id, note in notes.items() if not note.strip()]
    if empty:
        raise TableError(f"table {table!r}: empty change notes for: {', '.join(empty)}")
    return notes


def named_sources(frame: pd.DataFrame, columns: Iterable[str]) -> set[str]:
    """Return the source ids that some columns of a frame hold.

    Args:
        frame: The rows of a table.
        columns: The columns that name a source (`source_columns` of the schema of the table).

    Returns:
        The ids, once each; a null names no source.
    """
    return {str(value) for column in columns for value in frame[column].dropna().unique()}


def check_row_sources(
    frame: pd.DataFrame,
    table: str,
    source_ids: Collection[str],
    schema: pandera_pd.DataFrameSchema | None = None,
) -> None:
    """Refuse rows that name a source that `source_ids` does not list.

    Args:
        frame: The rows of the table, valid against its schema.
        table: Name of the table.
        source_ids: Manifest ids of the sources of the table.
        schema: Schema of a project table; omit it for a shared table. Its `source_columns` are
            the columns to check; a table with none passes.

    Raises:
        TableError: If a source column holds an id that is not in `source_ids`. The message
            names the table and each such id.
    """
    columns = source_columns(SCHEMAS[table] if schema is None else schema)
    stray = sorted(named_sources(frame, columns) - set(source_ids))
    if stray:
        raise TableError(
            f"table {table!r}: rows of sources that its source ids do not list: {', '.join(stray)}"
        )


def write_table(
    frame: pd.DataFrame,
    table: str,
    path: Path,
    source_ids: list[str],
    *,
    changes: Mapping[str, str] | None = None,
    build_date: datetime.date | None = None,
    commit: str | None = None,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
) -> TableMetadata:
    """Validate a frame and write it as a Parquet file with metadata.

    Nothing is written when the frame breaks its schema or its key.

    Args:
        frame: The rows to write.
        table: Name of the table; a project table has a name that no shared table has.
        path: Parquet file to write.
        source_ids: Manifest ids of the source files that the rows come from.
        changes: What the code that builds the table changes in the data of a source, by
            source id: the series or rows it keeps, how it reshapes and converts them. The
            dataset card prints these notes; it needs one for each input whose licence asks that
            changes be indicated (`core/publish/licence_duties.py`).
        build_date: Date of the build; today when omitted.
        commit: Git commit of the code; the checked-out commit when omitted.
        schema: Schema of a project table; omit it for a shared table.
        key: Columns of the key of a project table; required with `schema`.

    Returns:
        The metadata stored in the file.

    Raises:
        TableError: If the frame breaks the contract of the table, the project table takes
            the name of a shared table or has no key (or an empty one), a column has a type
            that the writer cannot convert to Arrow, a source column holds an id that
            is not in `source_ids`, or a change note is empty or names a source that is not
            in `source_ids`.
        RuntimeError: If `commit` is omitted and git cannot give it.
    """
    validate_table(frame, table, schema=schema, key=key)
    check_row_sources(frame, table, source_ids, schema)
    notes = check_changes(table, source_ids, changes or {})
    resolved_schema, resolved_key = resolve_schema(table, schema, key)
    metadata = TableMetadata(
        table=table,
        source_ids=tuple(sorted(set(source_ids))),
        build_date=(build_date or datetime.date.today()).isoformat(),
        commit=commit or current_commit(),
        changes=notes,
        key=resolved_key,
    )
    arrow = _to_arrow(frame, table, resolved_schema)
    stored = {
        METADATA_KEY: json.dumps(
            {
                "table": metadata.table,
                "source_ids": list(metadata.source_ids),
                "build_date": metadata.build_date,
                "commit": metadata.commit,
                "changes": notes,
                "key": list(resolved_key),
            }
        ).encode()
    }
    arrow = arrow.replace_schema_metadata({**(arrow.schema.metadata or {}), **stored})
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(arrow, path)
    logger.info("wrote %d rows of %s to %s", len(frame), table, path)
    return metadata


def read_metadata(path: Path) -> TableMetadata:
    """Read the metadata of a table written by `write_table`.

    Args:
        path: Parquet file to read.

    Returns:
        The metadata stored in the file.

    Raises:
        TableError: If the file is not Parquet or has no metadata of this project.
    """
    try:
        raw = (pq.read_schema(path).metadata or {}).get(METADATA_KEY)
    except (pa.ArrowException, OSError) as error:
        raise TableError(f"{path} is not a readable Parquet file: {error}") from error
    if raw is None:
        raise TableError(f"{path} has no table metadata; it was not written by write_table")
    data = json.loads(raw)
    return TableMetadata(
        table=data["table"],
        source_ids=tuple(data["source_ids"]),
        build_date=data["build_date"],
        commit=data["commit"],
        changes=data.get("changes", {}),
        key=tuple(data["key"]) if data.get("key") is not None else None,
    )
