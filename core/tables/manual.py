"""Committed rows of manual sources.

A source of kind `manual` is a file that the owner downloads by hand; the refresh runner has
no copy of it. The project parser of that file runs on the machine of the owner, and
`extract_rows` writes its rows to one JSON Lines file for each source and table, which a pull
request commits. The build reads that file with `read_rows` and never the raw file.

File format: the first line is a header with the source id, the table name and the SHA-256 of
the raw file (for typed rows also `place_column`, the column of the page or the article, which
`build` refuses empty); each other line is one row, an object whose keys follow the column
order of the parser frame. Dates are ISO strings. The text is UTF-8, so accents stay readable. The
writer is deterministic (same rows, same bytes). A float is written with the shortest
text that reads back as the same number; an exact decimal (an `amount_eur` cell) is written
as a JSON number with its exact text, for example `2824855.80`. The reader gives every JSON
number with decimals as a `Decimal`.

Typed rows: the values of a source that only exist in a document (a PDF) are typed by hand in a
CSV file of the repository, `core/sources/typed/<source id>/<name>.csv`. Its first line is
`# sha256: <64 hex digits>`, the SHA-256 of the document that the values were read from; then
come a header line with the columns of the frame and one line for each row. A column of the
frame holds the page or the article of each value (`place_column`), and an empty cell there is an
error. `extract` turns the file into the committed rows above, with no copy of the document.
"""

import csv
import datetime
import json
import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pandera_pd

from core.fetch import adapters
from core.fetch.fetcher import DEFAULT_MANUAL_DIR
from core.sources.manifest import Source
from core.tables.schemas import SCHEMAS
from core.tables.writer import TableError, validate_table

logger = logging.getLogger(__name__)

DEFAULT_ROWS_DIR = Path(__file__).parents[1] / "sources" / "rows"
DEFAULT_TYPED_DIR = Path(__file__).parents[1] / "sources" / "typed"
_TYPED_PIN = re.compile(r"^# sha256: ([0-9a-f]{64})$")

# A parser of a manual source gets its raw files and returns the rows of one table.
RowParser = Callable[[list[Path]], pd.DataFrame]


@dataclass(frozen=True)
class ManualFrame:
    """One committed file of a manual source.

    It is a frame that a parser gives from the raw file, or that a typed file gives
    (`typed_frame`).
    """

    source_id: str
    #: The name of the file and of the `table` field of its header: the table of the rows, or
    #: the name of another frame of the source.
    name: str
    parse: RowParser
    #: Schema and key of a project table or of a frame; both None for a shared table.
    schema: pandera_pd.DataFrameSchema | None = None
    key: tuple[str, ...] | None = None
    #: The CSV file of typed rows, for a frame whose values are typed by hand (`typed_frame`).
    typed_file: Path | None = None
    #: The column of a typed frame that holds the page or the article of each value.
    place_column: str | None = None


class ManualRowsError(ValueError):
    """The committed rows of a manual source are missing, stale or do not fit the table."""


def rows_file_name(table: str) -> str:
    """Return the name of the committed file of a table or a frame."""
    return f"{table}.jsonl"


def rows_path(rows_dir: Path, source_id: str, table: str) -> Path:
    """Return the committed file of a source and a table."""
    return rows_dir / source_id / rows_file_name(table)


def _cell(value: object) -> object:
    """Return the JSON value of a cell."""
    if value is None or value is pd.NA or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, datetime.date):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def _json(value: object) -> str:
    """Return the JSON text of a cell; a `Decimal` keeps its exact text."""
    if isinstance(value, Decimal):
        return format(value, "f")
    return json.dumps(value, ensure_ascii=False)


def render_rows(
    frame: pd.DataFrame,
    source_id: str,
    table: str,
    sha256: str,
    place_column: str | None = None,
) -> str:
    """Return the text of a committed file.

    Args:
        frame: The rows that the parser gives.
        source_id: Id of the manual source.
        table: Name of the frame.
        sha256: SHA-256 of the raw file that the rows come from.
        place_column: For typed rows, the column that holds the page or the article; the header
            names it, so that `check_header` refuses a row with none.

    Returns:
        A header line and one line for each row, each ending with a newline.
    """
    header = {"source_id": source_id, "table": table, "sha256": sha256}
    if place_column:
        header["place_column"] = place_column
    lines = [json.dumps(header, ensure_ascii=False)]
    columns = list(frame.columns)
    for values in frame.itertuples(index=False, name=None):
        cells = (
            f"{json.dumps(c, ensure_ascii=False)}: {_json(_cell(v))}"
            for c, v in zip(columns, values, strict=True)
        )
        lines.append("{" + ", ".join(cells) + "}")
    return "\n".join(lines) + "\n"


def _read_lines(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the header and the rows of a committed file."""
    try:
        text = path.read_text(encoding="utf-8")
        parsed = [
            json.loads(line, parse_float=Decimal) for line in text.removesuffix("\n").split("\n")
        ]
    except (OSError, ValueError) as error:
        raise ManualRowsError(f"{path}: cannot be read as committed rows: {error}") from error
    if not parsed or not all(isinstance(item, dict) for item in parsed):
        raise ManualRowsError(f"{path}: a header line and one JSON object per row are expected")
    return parsed[0], parsed[1:]


def check_header(path: Path, source: Source, table: str, extract: str | None = None) -> None:
    """Refuse a committed file that is missing, for another source or table, or stale.

    Args:
        path: The committed file.
        source: The manual source, with the SHA-256 that the manifest pins.
        table: The table or the frame that the file is for.
        extract: The table to name in `run extract`, if it is not `table`.

    Raises:
        ManualRowsError: If the file is missing or names another source or table, or records
            a SHA-256 other than the one of the manifest (the message gives both).
    """
    if not path.is_file():
        raise ManualRowsError(
            f"source {source.id}: no committed rows for table {table!r} at {path}; "
            f"run extract {extract or table}"
        )
    header, rows = _read_lines(path)
    if header.get("source_id") != source.id or header.get("table") != table:
        raise ManualRowsError(
            f"{path}: header names source {header.get('source_id')!r} and table "
            f"{header.get('table')!r}, not {source.id!r} and {table!r}"
        )
    expected = source.access["sha256"]
    if header.get("sha256") != expected:
        raise ManualRowsError(
            f"source {source.id}: committed rows {path} come from a file with SHA-256 "
            f"{header.get('sha256')}, the manifest pins {expected}; extract the rows again"
        )
    place = header.get("place_column")
    if place:
        _check_places(path, place, rows)


def _place_is_missing(value: object) -> bool:
    """Return whether a page or article cell is empty: null, or text with no character."""
    return value is None or (isinstance(value, str) and not value.strip())


def _no_place_message(where: str, column: str) -> str:
    return (
        f"{where}: no page or article in column {column!r}; a typed value needs the place "
        "where the document prints it"
    )


def _check_places(path: Path, column: str, rows: list[dict[str, Any]]) -> None:
    """Refuse a typed row with no page or article, naming the file and the line."""
    for number, row in enumerate(rows, start=2):
        value = row.get(column)
        if _place_is_missing(value):
            raise ManualRowsError(_no_place_message(f"{path}:{number}", column))


_EUROS_DTYPE = "Decimal(18, 2)"
_INT_RANGES = {"int8": 8, "Int8": 8, "int16": 16}


def _convert(value: object, dtype: str, nullable: bool, where: str) -> object:
    """Return a cell as the Python value of a column type, or raise."""
    if value is None:
        if not nullable:
            raise ManualRowsError(f"{where}: null in a column that does not allow null")
        return None
    if dtype.startswith("string"):
        ok = isinstance(value, str)
    elif dtype in _INT_RANGES:
        bits = _INT_RANGES[dtype]
        ok = (
            isinstance(value, int)
            and not isinstance(value, bool)
            and -(2 ** (bits - 1)) <= value < 2 ** (bits - 1)
        )
    elif dtype == "float64":
        ok = isinstance(value, int | float | Decimal) and not isinstance(value, bool)
        value = float(value) if ok else value  # type: ignore[arg-type]
    elif dtype == _EUROS_DTYPE:
        ok = isinstance(value, int | Decimal) and not isinstance(value, bool)
        value = Decimal(value) if ok else value  # type: ignore[arg-type]
    elif dtype == "bool":
        ok = isinstance(value, bool)
    elif dtype == "date":
        ok = False
        if isinstance(value, str):
            try:
                return datetime.date.fromisoformat(value)
            except ValueError:
                pass
    else:
        raise ManualRowsError(f"{where}: column type {dtype!r} is not supported")
    if not ok:
        raise ManualRowsError(f"{where}: {value!r} does not convert to the type {dtype}")
    return value


def _column(values: list[object], dtype: str) -> "pd.Series[Any]":
    """Return the cells of a column as a pandas column of the given type."""
    if dtype in ("date", _EUROS_DTYPE):
        return pd.Series(values, dtype=object)
    return pd.Series(pd.array(values, dtype=dtype))  # type: ignore[call-overload]


def read_rows(
    path: Path,
    table: str,
    *,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Read the committed rows of a source and check them against the schema of the frame.

    A builder calls this on the file that `build_tables` gives it; the build has already run
    `check_header`, so this function does not look at the SHA-256.

    Args:
        path: The committed file.
        table: Name of the frame.
        schema: Schema of the frame; omit it only when the frame is a shared table of `SCHEMAS`.
        key: Key of the frame, given with `schema`.

    Returns:
        The rows, with the column types of the schema.

    Raises:
        ManualRowsError: If the file is for another table, a row lacks a column or has
            another one, or a cell does not convert to its column type.
        TableError: If the rows break the schema or the key; the message names the source
            and the file.
    """
    header, rows = _read_lines(path)
    if header.get("table") != table:
        raise ManualRowsError(
            f"{path}: the file is for table {header.get('table')!r}, not {table!r}"
        )
    origin = f"source {header.get('source_id')}: {path}"
    return _frame(list(enumerate(rows, start=2)), table, schema, key, origin)


def _frame(
    rows: list[tuple[int, dict[str, Any]]],
    table: str,
    schema: pandera_pd.DataFrameSchema | None,
    key: tuple[str, ...] | None,
    origin: str,
) -> pd.DataFrame:
    """Return the checked frame of rows given with their line numbers."""
    columns = (schema or SCHEMAS[table]).columns
    data: dict[str, list[object]] = {name: [] for name in columns}
    for number, row in rows:
        if set(row) != set(columns):
            raise ManualRowsError(
                f"{origin}:{number}: columns {sorted(row)} differ from those of table {table!r}"
            )
        for name, column in columns.items():
            where = f"{origin}:{number}: column {name!r}"
            data[name].append(_convert(row[name], str(column.dtype), column.nullable, where))
    frame = pd.DataFrame(
        {name: _column(values, str(columns[name].dtype)) for name, values in data.items()}
    )
    try:
        return validate_table(frame, table, schema=schema, key=key)
    except TableError as error:
        raise TableError(f"{origin}: {error}") from error


def _typed_value(text: str, dtype: str, where: str) -> object:
    """Return the value that a cell of a typed file gives; an empty cell is null."""
    if text == "":
        return None
    try:
        if dtype in _INT_RANGES:
            return int(text)
        if dtype in ("float64", _EUROS_DTYPE):
            return Decimal(text)
    except (ArithmeticError, ValueError):
        raise ManualRowsError(f"{where}: {text!r} is not a number") from None
    if dtype == "bool":
        if text not in ("true", "false"):
            raise ManualRowsError(f"{where}: {text!r} is not true or false")
        return text == "true"
    return text


def read_typed(
    path: Path,
    table: str,
    place_column: str,
    source_id: str,
    *,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
) -> tuple[str, pd.DataFrame]:
    """Read a CSV file of typed rows and check it against the schema of the frame.

    Args:
        path: The typed file.
        table: Name of the frame: a table, or another name when the builder computes the table
            from the frame.
        place_column: The column that holds the page or the article of each value.
        source_id: Id of the source that pins the document; a `source_id` cell must equal it.
        schema: Schema of the frame; omit it only when the frame is a shared table of `SCHEMAS`.
        key: Key of the frame, given with `schema`.

    Returns:
        The SHA-256 of the document that the file records, and the rows.

    Raises:
        ManualRowsError: If the file cannot be read, has no SHA-256 line, has other columns than
            the frame, has a cell that does not convert, has a row with an empty
            `place_column`, or has a `source_id` cell other than `source_id`; the message names the
            file and the line.
        TableError: If the rows break the schema or the key.
    """
    columns = (schema or SCHEMAS[table]).columns
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as error:
        raise ManualRowsError(f"{path}: cannot be read as typed rows: {error}") from error
    pin = _TYPED_PIN.match(lines[0]) if lines else None
    if pin is None:
        raise ManualRowsError(f"{path}:1: the first line must be '# sha256: <64 hex digits>'")
    reader = csv.reader(lines[1:])
    names = next(reader, None)
    if names is None or sorted(names) != sorted(columns):
        raise ManualRowsError(f"{path}:2: the columns {names} differ from those of table {table!r}")
    if place_column not in columns:
        raise ManualRowsError(f"{path}: {place_column!r} is not a column of table {table!r}")
    rows: list[tuple[int, dict[str, Any]]] = []
    for cells in reader:
        number = reader.line_num + 1
        if len(cells) != len(names):
            raise ManualRowsError(f"{path}:{number}: {len(cells)} cells, {len(names)} expected")
        row = dict(zip(names, cells, strict=True))
        if _place_is_missing(row[place_column]):
            raise ManualRowsError(_no_place_message(f"{path}:{number}", place_column))
        if "source_id" in row and row["source_id"] != source_id:
            raise ManualRowsError(
                f"{path}:{number}: source_id {row['source_id']!r} is not the document of the "
                f"file, {source_id!r}"
            )
        where = f"{path}:{number}: column "
        typed = {
            name: _typed_value(cell, str(columns[name].dtype), where + repr(name))
            for name, cell in row.items()
        }
        rows.append((number, typed))
    return pin[1], _frame(rows, table, schema, key, f"{path}")


def typed_frame(
    source_id: str,
    name: str,
    place_column: str,
    *,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
    typed_dir: Path = DEFAULT_TYPED_DIR,
) -> ManualFrame:
    """Declare the committed rows of a manual source that are typed by hand.

    Args:
        source_id: Id of the manual source that pins the document.
        name: The name of the frame, as for any `ManualFrame`: the table, or another name when
            the builder computes the table from the frame. The typed file is
            `<typed_dir>/<source_id>/<name>.csv`.
        place_column: The column of the frame that holds the page or the article.
        schema: Schema of the frame; omit it only when the frame is a shared table of `SCHEMAS`.
        key: Key of the frame, given with `schema`.
        typed_dir: The folder of the typed files.

    Returns:
        A frame that `extract` writes from the typed file, with no copy of the document.
    """
    path = typed_dir / source_id / f"{name}.csv"
    return ManualFrame(
        source_id,
        name,
        lambda _files: read_typed(path, name, place_column, source_id, schema=schema, key=key)[1],
        schema,
        key,
        typed_file=path,
        place_column=place_column,
    )


def typed_rows_text(frame: ManualFrame, source: Source) -> str:
    """Return the text of the committed file that the typed file of a frame gives.

    Raises:
        ManualRowsError: As `read_typed`, or if the typed file records another SHA-256 than the
            one that the manifest pins; the message names the source and both checksums.
        TableError: If the rows break the schema or the key.
    """
    if frame.typed_file is None or frame.place_column is None:
        raise ValueError(f"frame {frame.name} of {frame.source_id} is not a typed frame")
    pinned, rows = read_typed(
        frame.typed_file,
        frame.name,
        frame.place_column,
        frame.source_id,
        schema=frame.schema,
        key=frame.key,
    )
    expected = source.access["sha256"]
    if pinned != expected:
        raise ManualRowsError(
            f"source {source.id}: typed rows {frame.typed_file} were read from a file with "
            f"SHA-256 {pinned}, the manifest pins {expected}; read the values again in the "
            "new file and record its SHA-256"
        )
    return render_rows(rows, source.id, frame.name, pinned, frame.place_column)


def extract_frame(
    frame: ManualFrame, source: Source, rows_dir: Path, manual_dir: Path = DEFAULT_MANUAL_DIR
) -> Path:
    """Write the committed file of a frame: from its typed file, else from the raw file."""
    if frame.typed_file is None:
        return extract_rows(
            frame.parse,
            source,
            frame.name,
            rows_dir,
            manual_dir,
            schema=frame.schema,
            key=frame.key,
        )
    text = typed_rows_text(frame, source)
    path = rows_path(rows_dir, source.id, frame.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    logger.info("%s: wrote typed rows to %s", source.id, path)
    return path


def typed_rows_differences(frame: ManualFrame, source: Source, rows_dir: Path) -> list[str]:
    """Compare the committed file of a typed frame with what its typed file gives.

    Returns:
        One line for each problem; empty if the committed file is the extraction of the typed
        file.

    Raises:
        ManualRowsError: As `typed_rows_text` and `check_header`.
    """
    path = rows_path(rows_dir, source.id, frame.name)
    check_header(path, source, frame.name)
    if path.read_text(encoding="utf-8") != typed_rows_text(frame, source):
        return [f"{path} differs from {frame.typed_file}; run extract {frame.name}"]
    return []


def raw_files(source: Source, manual_dir: Path) -> list[Path] | None:
    """Find the raw files of a manual source in the manual folder.

    Args:
        source: The manual source.
        manual_dir: The folder where the owner puts the raw files.

    Returns:
        The files, or None if one is not in the folder.

    Raises:
        ManualRowsError: If a file cannot be read (for example a broken link), or has a
            SHA-256 other than the one of the manifest.
    """
    paths: list[Path] = []
    for name in adapters.file_keys(source):
        try:
            found = adapters.find_manual_file(manual_dir, name, source.id)
        except adapters.ManualFileError as error:
            raise ManualRowsError(f"source {error}") from error
        if found is None:
            return None
        try:
            adapters.check_manual_file(source, found.path, found.data)
        except adapters.ManualFileError as error:
            raise ManualRowsError(f"source {error}") from error
        paths.append(found.path)
    return paths


def _parse(
    parse: RowParser,
    table: str,
    files: list[Path],
    schema: pandera_pd.DataFrameSchema | None,
    key: tuple[str, ...] | None,
) -> pd.DataFrame:
    """Run the parser and check its rows against the schema of the frame."""
    return validate_table(parse(files), table, schema=schema, key=key)


def extract_rows(
    parse: RowParser,
    source: Source,
    table: str,
    rows_dir: Path,
    manual_dir: Path = DEFAULT_MANUAL_DIR,
    *,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
) -> Path:
    """Run the parser on the raw file and write the committed file.

    Args:
        parse: The project parser of the source for this table.
        source: The manual source.
        table: Name of the frame.
        rows_dir: The folder of the committed files.
        manual_dir: The folder where the owner puts the raw files.
        schema: Schema of the frame; omit it only when the frame is a shared table of `SCHEMAS`.
        key: Key of the frame, given with `schema`.

    Returns:
        The committed file.

    Raises:
        ManualRowsError: If the raw file is not in the manual folder or has another SHA-256.
        TableError: If the rows break the schema or the key.
    """
    files = raw_files(source, manual_dir)
    if files is None:
        names = ", ".join(adapters.file_keys(source))
        raise ManualRowsError(
            f"source {source.id}: the raw file is not in {manual_dir}; put {names} there, "
            f"under that exact name (download page: {source.access['page_url']})"
        )
    frame = _parse(parse, table, files, schema, key)
    path = rows_path(rows_dir, source.id, table)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_rows(frame, source.id, table, source.access["sha256"]), encoding="utf-8")
    logger.info("%s: wrote %d rows to %s", source.id, len(frame), path)
    return path


def compare_rows(
    parse: RowParser,
    source: Source,
    table: str,
    rows_dir: Path,
    manual_dir: Path = DEFAULT_MANUAL_DIR,
    *,
    schema: pandera_pd.DataFrameSchema | None = None,
    key: tuple[str, ...] | None = None,
) -> list[str] | None:
    """Compare the parser output with the committed file.

    Args:
        parse: The project parser of the source for this table.
        source: The manual source.
        table: Name of the frame.
        rows_dir: The folder of the committed files.
        manual_dir: The folder where the owner puts the raw files.
        schema: Schema of the frame; omit it only when the frame is a shared table of `SCHEMAS`.
        key: Key of the frame, given with `schema`.

    Returns:
        None if the raw file is not in the manual folder (nothing to compare); else one line
        for each difference, naming the row and the column; empty if the rows are equal.
    """
    files = raw_files(source, manual_dir)
    if files is None:
        return None
    path = rows_path(rows_dir, source.id, table)
    check_header(path, source, table)
    committed = read_rows(path, table, schema=schema, key=key)
    parsed = _parse(parse, table, files, schema, key)
    lines: list[str] = []
    if len(committed) != len(parsed):
        lines.append(f"committed file has {len(committed)} rows, parser gives {len(parsed)}")
    for number in range(min(len(committed), len(parsed))):
        old, new = committed.iloc[number], parsed.iloc[number]
        for column in committed.columns:
            old_null, new_null = pd.isna(old[column]), pd.isna(new[column])
            if old_null != new_null or (not old_null and old[column] != new[column]):
                lines.append(
                    f"row {number + 1}, column {column!r}: committed {old[column]!r}, "
                    f"parser {new[column]!r}"
                )
    return lines
