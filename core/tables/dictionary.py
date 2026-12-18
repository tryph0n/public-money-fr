"""Write the data dictionary page of the documentation from the table schemas.

One section for each table: its columns with type, null rule, description and checks, its key,
the rules on the whole table and the path of its file in a dataset. The Sphinx build writes the
page before it reads the sources, so a change of `SCHEMAS` or `KEYS` shows on the page with no
edit of the documentation. The page states nothing that a publish changes (whether a table is
published, its rows or years); it links the file list of each dataset.
"""

import re
from collections.abc import Mapping

import pandera.pandas as pa

from core.publish.card import NAMESPACE
from core.publish.hf_check import DATASET_NAMES, repo_id
from core.tables.schemas import KEYS, SCHEMAS, frame_check_columns

_SPECIAL = re.compile(r"([\\`*_{}\[\]<>|#])")
_TYPE_NAMES = {"string[pyarrow]": "string"}


def _escape(text: str) -> str:
    """Escape the characters that Markdown reads as markup, and join the lines."""
    return _SPECIAL.sub(r"\\\1", " ".join(text.split()))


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
        if "allowed_values" in stats:
            values = ", ".join(_code(value) for value in stats["allowed_values"])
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
        _escape(column.description or ""),
        "; ".join(_check_lines(column)).replace("|", "\\|") or "none",
    ]
    return f"| {' | '.join(cells)} |"


def _table_section(name: str, schema: pa.DataFrameSchema, key: tuple[str, ...] | None) -> list[str]:
    lines = [
        f"## {name}",
        "",
        f"File of the table in a dataset: {_code(f'data/{name}.parquet')}.",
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
    schemas: Mapping[str, pa.DataFrameSchema], keys: Mapping[str, tuple[str, ...]]
) -> str:
    """Render the Markdown text of the data dictionary page.

    Args:
        schemas: The schema of each table, by table name.
        keys: The columns of the key of each table; a table that is not in it has no key.

    Returns:
        The text of the page, with an introduction that links the file list of each dataset, then
        one section for each table.
    """
    datasets = ", ".join(
        f"[{repo_id(dataset)}](https://huggingface.co/datasets/{repo_id(dataset)}/tree/main)"
        for dataset in DATASET_NAMES
    )
    lines = [
        "# Data dictionary",
        "",
        "The columns of each shared table, generated from the table schemas "
        "(`core/tables/schemas.py`) when the docs are built. A null counts as one key value. "
        f"The file list of each dataset, in the namespace `{NAMESPACE}`, shows which tables it "
        f"holds: {datasets}.",
        "",
    ]
    for name, schema in schemas.items():
        lines.extend(_table_section(name, schema, keys.get(name)))
    return "\n".join(lines)


def dictionary_page() -> str:
    """Return the data dictionary page of the shared tables (`SCHEMAS` and `KEYS`)."""
    return render_dictionary(SCHEMAS, KEYS)
