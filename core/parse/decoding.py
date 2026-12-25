"""Decode and read the delimited text files of the State budget.

The files come with different encodings (UTF-16, UTF-8, Windows-1252), delimiters, preamble
lines and line endings. These helpers hide that so that no parser repeats it. Every cell is
read as text: a code such as `07` or `348-11` is never turned into a number, and a parser
decides which texts mean a missing value.
"""

import csv
import gzip
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.parse.errors import ParserLayoutError


class DecodingError(ParserLayoutError):
    """A delimited file has no usable delimiter, a wrong record count or no preamble lines."""


GZIP_MAGIC = b"\x1f\x8b"
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")
DELIMITERS = (";", ",")

_GESTION = re.compile(r"^gestion$", re.IGNORECASE)
_BUDGET_TYPE = re.compile(r"^type budget$", re.IGNORECASE)


@dataclass(frozen=True)
class Preamble:
    """What the preamble lines of a pivot export say."""

    #: The year of the `Gestion` line.
    year: int
    #: The text of the `Type Budget` line, for example `Budget général`.
    budget_part: str


def decode(data: bytes) -> tuple[str, str]:
    """Decode the bytes of a file and return the text with the encoding name.

    A gzip stream is unpacked first: some attachments arrive compressed under a plain name.
    The first bytes then tell UTF-16 (byte-order mark), else UTF-8 (with or without a
    byte-order mark) is tried, else Windows-1252. The name is the Python codec name.

    Args:
        data: The bytes of the file.

    Returns:
        The decoded text and the name of the codec that was used.

    Raises:
        UnicodeDecodeError: If the bytes are neither UTF-16, UTF-8 nor Windows-1252.
    """
    if data.startswith(GZIP_MAGIC):
        return decode(gzip.decompress(data))
    if data.startswith(UTF16_BOMS):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252"), "cp1252"


def detect_delimiter(header_line: str) -> str:
    """Choose the delimiter of a file by counting `;` and `,` in its header line.

    Args:
        header_line: The line that holds the column names.

    Returns:
        The more frequent of `;` and `,`.

    Raises:
        ValueError: If the line holds neither, or both the same number of times.
    """
    counts = {delimiter: header_line.count(delimiter) for delimiter in DELIMITERS}
    best = max(counts, key=lambda delimiter: counts[delimiter])
    if counts[best] == 0 or list(counts.values()).count(counts[best]) > 1:
        raise DecodingError(f"Cannot choose a delimiter for the header line: {header_line!r}")
    return best


def normalise_line_ends(text: str) -> str:
    """Make every record end with LF, so that a CSV reader sees the real records.

    CRLF becomes LF. A bare CR inside a label becomes a space: the pandas C parser would
    end a record at it and split the row in two.

    Args:
        text: The decoded text of the file.

    Returns:
        The text with LF as the only line end.
    """
    return text.replace("\r\n", "\n").replace("\r", " ")


def read_text(source: bytes | Path, encoding: str | None = None) -> str:
    """Return the decoded text of a file, given its bytes or its path.

    Args:
        source: The bytes of the file, or the path to read them from.
        encoding: The codec of the file; if given, the bytes are decoded with it as they are:
            no gzip unpacking and no detection.

    Returns:
        The decoded text, with its line ends as they are in the file.
    """
    data = source.read_bytes() if isinstance(source, Path) else source
    return decode(data)[0] if encoding is None else data.decode(encoding)


def read_table(
    source: bytes | Path,
    *,
    header_line: int = 1,
    na_values: tuple[str, ...] = (),
    encoding: str | None = None,
) -> pd.DataFrame:
    """Read a delimited file as a table of text.

    Args:
        source: The bytes of the file, or the path to read them from.
        header_line: The line that holds the column names, counting from 1. The lines before
            it (the preamble) are skipped.
        na_values: The texts that mean a missing value in this file. Nothing else is missing,
            and the default list of pandas is off: `#N/A` is a code in a budget file and
            `NA` is a missing value in another. An empty cell is missing only if `""` is
            listed.
        encoding: The codec of the file; if given, the bytes are decoded with it as they are:
            no gzip unpacking and no detection.

    Returns:
        A table where every cell is text, and the missing values are NaN.
    """
    text = normalise_line_ends(read_text(source, encoding))
    lines = text.split("\n")
    delimiter = detect_delimiter(lines[header_line - 1])
    return pd.read_csv(
        io.StringIO(text),
        sep=delimiter,
        skiprows=header_line - 1,
        dtype=str,
        keep_default_na=False,
        na_values=list(na_values),
    )


def record_lines(text: str, header_line: int = 1) -> Iterator[tuple[int, list[str]]]:
    """Yield the first physical line and the cells of each record, counting LF from 1.

    A blank line gives no cells. The delimiter is detected on the header line, as
    `read_table` does.

    Args:
        text: The decoded text, with LF as the only line end (see `normalise_line_ends`).
        header_line: The line that holds the column names, counting from 1.

    Yields:
        The line where the record starts, also when a quoted cell holds a line break, and
        its cells.
    """
    lines = list(io.StringIO(text, newline="\n"))
    reader = csv.reader(lines, delimiter=detect_delimiter(lines[header_line - 1]))
    previous = 0
    for cells in reader:
        yield previous + 1, cells
        previous = reader.line_num


def read_table_by_line(
    path: Path, *, header_line: int = 1, na_values: tuple[str, ...] = ()
) -> pd.DataFrame:
    """Read a file with the line of each row as index.

    The lines that hold only separators (some files end with them) are dropped, so that no
    parser has to name a row with no cell.

    Args:
        path: The file.
        header_line: As in `read_table`; the lines before it are not rows.
        na_values: As in `read_table`.

    Returns:
        The rows as text, indexed by the physical line where their record starts (counted
        from 1 at the top of the file), also when a quoted cell holds a line break.

    Raises:
        ValueError: If the records found by the csv reader and by pandas differ in number.
    """
    table = read_table(path, header_line=header_line, na_values=na_values)
    text = normalise_line_ends(read_text(path))
    starts = [
        line for line, cells in record_lines(text, header_line) if cells and line >= header_line
    ]
    if len(starts) != len(table) + 1:
        raise DecodingError(
            f"{path.name}: the csv reader finds {len(starts) - 1} records and pandas {len(table)}"
        )
    table.index = pd.Index(starts[1:])
    return table[table.fillna("").ne("").any(axis=1)]


def read_preamble(source: bytes | Path) -> Preamble:
    """Read the year and the budget part from the preamble of a pivot export.

    The preamble is made of lines such as `Gestion;2016` and `Type Budget;Budget général`,
    in any letter case. The two lines are searched in the first ten lines.

    Args:
        source: The bytes of the file, or the path to read them from.

    Returns:
        The year and the budget part.

    Raises:
        ValueError: If the first ten lines lack one of the two lines.
    """
    year: int | None = None
    budget_part: str | None = None
    for line in normalise_line_ends(read_text(source)).split("\n")[:10]:
        key, _, rest = line.partition(";")
        value = rest.split(";")[0].strip()
        if _GESTION.match(key.strip()):
            year = int(value)
        elif _BUDGET_TYPE.match(key.strip()):
            budget_part = value
    if year is None or budget_part is None:
        raise DecodingError("The first lines hold no `Gestion` line or no `Type Budget` line")
    return Preamble(year=year, budget_part=budget_part)
