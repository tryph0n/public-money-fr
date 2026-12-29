"""The shape of a published table: its key, its columns, their file types, empty cells and values.

A reader builds on the shape of a table, so the version of a dataset (`core/publish/versions.py`)
follows it. It is read from the schema and the key of each registered builder, with the type
that the Parquet file gets (`core.tables.writer.arrow_type`), not the type of the schema: the
schema names a small integer `Int8` when it accepts empty cells and `int8` when it does not, and
both are `int8` in the file. A check other than the allowed values (a pattern, a range) changes no
value that a reader sees, so it is not part of the shape.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.tables.build import Builder
from core.tables.schemas import check_allowed_values
from core.tables.writer import arrow_type, resolve_schema


@dataclass(frozen=True)
class ColumnShape:
    """What a reader sees of one column."""

    #: The type in the Parquet file, for example `int16` or `decimal128(18, 2)`.
    type: str
    #: Whether a cell can be empty.
    nullable: bool
    #: The allowed values, sorted; None for a column that lists none.
    allowed: tuple[str, ...] | None = None


@dataclass(frozen=True)
class TableShape:
    """The key of a table and its columns."""

    #: The columns that identify one row.
    key: tuple[str, ...]
    columns: Mapping[str, ColumnShape]


def table_shape(builder: Builder) -> TableShape:
    """Return the shape of the table that a builder makes.

    Args:
        builder: The builder; a shared table has no schema on it, and gets its own.

    Returns:
        The key and the columns of the table.

    Raises:
        TableError: If the type of a column has no Parquet type in the writer.
    """
    schema, key = resolve_schema(builder.table, builder.schema, builder.key)
    columns = {}
    for name, column in schema.columns.items():
        allowed = [
            str(value) for check in column.checks for value in check_allowed_values(check) or ()
        ]
        columns[name] = ColumnShape(
            type=str(arrow_type(builder.table, name, column.dtype)),
            nullable=column.nullable,
            allowed=tuple(sorted(set(allowed))) if allowed else None,
        )
    return TableShape(key=tuple(key), columns=columns)


def dataset_shape(dataset: str, builders: Sequence[Builder]) -> dict[str, TableShape]:
    """Return the shape of each table of a dataset.

    Args:
        dataset: One of the dataset names.
        builders: The registered builders.

    Returns:
        The shape of each table, by table name, sorted by name; empty for a dataset with no
        builder.
    """
    shapes = {item.table: table_shape(item) for item in builders if item.dataset == dataset}
    return dict(sorted(shapes.items()))
