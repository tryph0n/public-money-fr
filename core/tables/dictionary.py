"""Write the data dictionary page of the documentation from the table schemas.

One section for each shared table (`SCHEMAS`) and one for each project table of a registered
builder (the schema and the key of its `Builder`), with its dataset: its columns with type, null
rule, description and checks, its key, the rules on the whole table and the path of its file in a
dataset. The Sphinx build writes the page before it reads the sources, so a change of `SCHEMAS`,
`KEYS` or a builder shows on the page with no edit of the documentation. The page states nothing
that a publish changes (whether a table is published, its rows or years); it links the file list
of each dataset.
"""

import re
from collections.abc import Mapping, Sequence

import pandera.pandas as pa

from core.markdown import escape
from core.publish.hub import DATASET_NAMES, NAMESPACE, files_url, repo_id, table_file
from core.tables.build import Builder, load_builders
from core.tables.schemas import KEYS, SCHEMAS, check_allowed_values, frame_check_columns

_TYPE_NAMES = {"string[pyarrow]": "string"}


def _code(value: object) -> str:
    """Return a value as inline code, with a fence longer than any backtick run of the text."""
    text = str(value)
    fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    return f"{fence} {text} {fence}"


def _type_name(column: pa.Column) -> str:
    name = str(column.dtype)
    return _TYPE_NAMES.get(name, name)


def _check_lines(column: pa.Column) -> list[str]:
    """Describe the checks of a column: allowed values, pattern and range."""
    lines = []
    for check in column.checks:
        stats = check.statistics or {}
        allowed = check_allowed_values(check)
        if allowed is not None:
            values = ", ".join(_code(value) for value in allowed)
            lines.append(f"allowed values: {values}")
        elif "pattern" in stats:
            lines.append(f"pattern: {_code(stats['pattern'])}")
        elif "min_value" in stats and "max_value" in stats:
            low = ">=" if stats.get("include_min", True) else ">"
            high = "<=" if stats.get("include_max", True) else "<"
            lines.append(
                f"range: {low} {_code(stats['min_value'])} and {high} {_code(stats['max_value'])}"
            )
        else:
            lines.append(f"check: {_code(check.name)}")
    return lines


def _column_row(name: str, column: pa.Column) -> str:
    cells = [
        _code(name),
        _code(_type_name(column)),
        "may be empty" if column.nullable else "never empty",
        escape(column.description or ""),
        "; ".join(_check_lines(column)).replace("|", "\\|") or "none",
    ]
    return f"| {' | '.join(cells)} |"


def _table_section(
    name: str,
    schema: pa.DataFrameSchema,
    key: tuple[str, ...] | None,
    dataset: str | None = None,
) -> list[str]:
    """Return the section of a table; a project table has its dataset in its heading."""
    heading = name if dataset is None else f"{dataset}: {name}"
    lines = [
        f"## {heading}",
        "",
        *([f"Dataset: {_code(repo_id(dataset))}.", ""] if dataset else []),
        f"File of the table in a dataset: {_code(table_file(name))}.",
        "",
        "| Column | Type | Null | Description | Checks |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines.extend(_column_row(column_name, column) for column_name, column in schema.columns.items())
    lines.append("")
    if not schema.strict:
        lines.extend(["The table may hold columns that this list does not define.", ""])
    if key:
        lines.append(f"Key (one row for each combination of values): {', '.join(map(_code, key))}.")
    else:
        lines.append("Key: none.")
    lines.append("")
    if schema.checks:
        lines.extend(["Rules on the whole table:", ""])
        for check in schema.checks:
            columns = frame_check_columns(check)
            reads = f" (reads {', '.join(map(_code, columns))})" if columns else ""
            lines.append(f"- {_code(check.name)}{reads}")
        lines.append("")
    else:
        lines.extend(["Rules on the whole table: none.", ""])
    return lines


def render_dictionary(
    schemas: Mapping[str, pa.DataFrameSchema],
    keys: Mapping[str, tuple[str, ...]],
    builders: Sequence[Builder] = (),
) -> str:
    """Render the Markdown text of the data dictionary page.

    Args:
        schemas: The schema of each shared table, by table name.
        keys: The columns of the key of each shared table; a table that is not in it has no key.
        builders: The registered builders; each one with a schema is a project table, which gets
            a section titled with its dataset and its table, so that one table name in two
            datasets gives two headings.

    Returns:
        The text of the page, with an introduction that links the file list of each dataset, then
        one section for each table.
    """
    datasets = ", ".join(
        f"[{repo_id(dataset)}]({files_url(repo_id(dataset))})" for dataset in DATASET_NAMES
    )
    lines = [
        "# Data dictionary",
        "",
        "The columns of each table, generated when the docs are built: from the table schemas "
        "(`core/tables/schemas.py`) for the shared tables, and from the schema and the key of "
        "its builder for each project table. A null counts as one key value. "
        f"The file list of each dataset, in the namespace `{NAMESPACE}`, shows which tables it "
        f"holds: {datasets}.",
        "",
    ]
    for name, schema in schemas.items():
        lines.extend(_table_section(name, schema, keys.get(name)))
    for builder in builders:
        if builder.schema is not None:
            lines.extend(
                _table_section(builder.table, builder.schema, builder.key, builder.dataset)
            )
    return "\n".join(lines)


def dictionary_page() -> str:
    """Return the data dictionary page of the shared and the project tables.

    The project tables come from the builders that `load_builders` finds.
    """
    return render_dictionary(SCHEMAS, KEYS, load_builders())
