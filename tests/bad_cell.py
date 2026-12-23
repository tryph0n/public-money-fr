"""Copy a delimited file with one bad amount, and a blank line or a quoted break before it."""

import csv
import io
from pathlib import Path

from core.parse.decoding import detect_delimiter, normalise_line_ends, read_text, record_lines


def _row_text(cells: list[str], delimiter: str) -> str:
    out = io.StringIO()
    csv.writer(out, delimiter=delimiter, lineterminator="").writerow(cells)
    return out.getvalue()


def copy_with_bad_cell(
    source: Path,
    target: Path,
    *,
    amount_column: str,
    label_column: str,
    shift: str,
    only: tuple[str, str] | None = None,
    header_line: int = 1,
) -> int:
    """Write a copy of `source` whose last chosen row has an amount that is not a number.

    Args:
        source: The file to copy.
        target: Where to write the copy (UTF-8).
        amount_column: The start of the name of the column whose cell of the last row becomes
            `abc`.
        label_column: The start of the name of a text column, whose cell of the first row
            gets a line break in quotes when `shift` is `quoted-break`.
        shift: `blank-line` puts an empty line before the bad row; `quoted-break` puts a line
            break in a quoted cell of the first row.
        only: `(column start, value)`: the bad row is the last one whose cell in this column
            starts with this value (for example the annex budgets of a staff file).
        header_line: The line of the header, counting from 1 (the pivot files have a preamble).

    Returns:
        The line in the copy where the bad row starts, counted from 1.
    """
    text = normalise_line_ends(read_text(source))
    delimiter = detect_delimiter(text.split("\n")[header_line - 1])
    records = [(line, cells) for line, cells in record_lines(text, header_line) if any(cells)]
    at_header = next(i for i, (line, _) in enumerate(records) if line == header_line)
    header = records[at_header][1]

    def column(prefix: str) -> int:
        return next(i for i, name in enumerate(header) if name.strip().startswith(prefix))

    rows = records[at_header + 1 :]
    first_line, first_cells = rows[0]
    if only is not None:
        rows = [
            (n, cells) for n, cells in rows if cells[column(only[0])].strip().startswith(only[1])
        ]
    bad_line, bad_cells = rows[-1]
    lines = text.split("\n")
    bad_cells[column(amount_column)] = "abc"
    lines[bad_line - 1] = _row_text(bad_cells, delimiter)
    if shift == "blank-line":
        lines.insert(bad_line - 1, "")
        expected = bad_line + 1
    else:
        first_cells[column(label_column)] += "\nsecond line"
        lines[first_line - 1] = _row_text(first_cells, delimiter)
        expected = bad_line + 1
    target.write_text("\n".join(lines), encoding="utf-8")
    return expected
