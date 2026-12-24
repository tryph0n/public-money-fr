"""Forms of a file read by periods, by name.

A file read by periods holds one value for each period (a month or a quarter) and gets a new
period at each update. A manifest entry names the form of such a file and the last period that a
person read, `through`. The form reads the file and gives the labels and the value of each period
up to `through`; the checksum hashes a fixed text of that result, so a later period changes the
SHA-256 of the file but not this checksum, and a changed value of a period up to `through`
changes both. The checksum and a builder take the periods from the same function, `read`, so
that they cannot disagree on which periods are read, and a builder reads no period after
`through`.

A further format adds one form and one name in `FORMS`; no caller changes. The module imports
nothing of the project, so the manifest can ask the form of a file whether its `through` is one
of its periods without loading the fetch layer.
"""

import datetime
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass


class PeriodFormError(ValueError):
    """A form cannot read a file, or `through` is not a period of it; the message says why."""


@dataclass(frozen=True)
class PeriodRow:
    """One line of a file read by periods.

    Attributes:
        labels: The label cells of the line, as text.
        values: The cells of the periods read, as text, in the order of `PeriodsRead.periods`.
    """

    labels: tuple[str, ...]
    values: tuple[str, ...]


@dataclass(frozen=True)
class PeriodsRead:
    """What the project reads of a file: its labels and its periods up to `through`.

    Attributes:
        periods: The periods read, oldest first (`YYYY-MM` for a month).
        rows: The lines, in the order of the file.
    """

    periods: tuple[str, ...]
    rows: tuple[PeriodRow, ...]


@dataclass(frozen=True)
class PeriodForm:
    """A form: how to read a file by periods and how to check a period.

    Attributes:
        read: Reads the bytes of a file up to a period `through`; raises `PeriodFormError`.
        check_period: Raises `PeriodFormError` when a text is not a period of this form.
    """

    read: Callable[[bytes, str], PeriodsRead]
    check_period: Callable[[str], None]

    def checksum(self, data: bytes, through: str) -> str:
        """Return the checksum of what `read` gives for a file.

        The values are taken by line (its labels) and then by period, not in the order of the
        file, and as text with no parse of the amounts, so that a change of any digit of a value
        read is a change and another order of the same values is not.

        Args:
            data: The bytes of the file.
            through: The last period read.

        Returns:
            The SHA-256 of the fixed text, as lowercase hexadecimal.

        Raises:
            PeriodFormError: If the form cannot read the file up to `through`.
        """
        periods = self.read(data, through)
        lines = sorted(
            (
                list(row.labels),
                [[p, v] for p, v in sorted(zip(periods.periods, row.values, strict=True))],
            )
            for row in periods.rows
        )
        text = json.dumps(lines, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


SMB_LABEL_COLUMNS = 5
_BYTE_ORDER_MARKS = (b"\xff\xfe", b"\xfe\xff")
_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_DAY_MONTH_YEAR = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def check_month(text: str) -> None:
    """Raise `PeriodFormError` when a text is not a month written `YYYY-MM`."""
    if not _MONTH.match(text):
        raise PeriodFormError(f"{text!r} is not a month written YYYY-MM")


def _header_month(header: str) -> str:
    match = _DAY_MONTH_YEAR.match(header)
    if match:
        day, month, year = (int(group) for group in match.groups())
        try:
            datetime.date(year, month, day)
        except ValueError:
            pass
        else:
            return f"{year:04d}-{month:02d}"
    raise PeriodFormError(f"the header {header!r} is not a date written DD/MM/YYYY")


def smb_month_columns(data: bytes, through: str) -> PeriodsRead:
    """Read a monthly budget file of the State (`Serie longue SMB_DGFiP`) up to a month.

    The file is UTF-16 with a byte-order mark, `;`-separated, with five label columns and then
    one column per month, named by the last day of the month. The period of a column is the month
    and the year of its header, not the day. A last column whose header and cells are all empty,
    and a line whose cells are all empty, are left out: the closed file of 2013 to 2023 has both.
    Any other empty header is an error.

    Args:
        data: The bytes of the file.
        through: The last month read, `YYYY-MM`.

    Returns:
        The labels of each line and its cells from the first month to `through`, oldest first.

    Raises:
        PeriodFormError: If `through` is not a month, the file is not UTF-16 with a byte-order
            mark, a line has another number of cells than the header, a header after the labels
            is not a date, an empty last header has a cell that is not empty, two headers are of
            one month, or no column is of the month `through`.
    """
    check_month(through)
    if not data.startswith(_BYTE_ORDER_MARKS):
        raise PeriodFormError("the file is not UTF-16 with a byte-order mark")
    try:
        text = data.decode("utf-16")
    except UnicodeDecodeError as error:
        raise PeriodFormError("the file does not decode as UTF-16") from error
    lines = [line.split(";") for line in text.splitlines()]
    if not lines:
        raise PeriodFormError("the file has no header")
    header, body = lines[0], lines[1:]
    width = len(header)
    lines_kept: list[list[str]] = []
    for number, cells in enumerate(body, start=2):
        if not any(cell.strip() for cell in cells):
            continue
        if len(cells) != width:
            raise PeriodFormError(f"line {number} has {len(cells)} cells, the header has {width}")
        lines_kept.append(cells)
    if width > SMB_LABEL_COLUMNS and not header[-1].strip():
        if any(cells[-1].strip() for cells in lines_kept):
            raise PeriodFormError("the last header is empty and a cell of its column is not")
        header = header[:-1]
        lines_kept = [cells[:-1] for cells in lines_kept]
    if len(header) <= SMB_LABEL_COLUMNS:
        raise PeriodFormError("the file has no month column")
    columns: dict[str, int] = {}
    for index in range(SMB_LABEL_COLUMNS, len(header)):
        if not header[index].strip():
            raise PeriodFormError(f"the header of column {index + 1} is empty")
        month = _header_month(header[index])
        if month in columns:
            raise PeriodFormError(f"two headers are of the month {month}")
        columns[month] = index
    if through not in columns:
        raise PeriodFormError(f"no column is of the month {through}")
    months = sorted(month for month in columns if month <= through)
    rows = tuple(
        PeriodRow(
            labels=tuple(cells[:SMB_LABEL_COLUMNS]),
            values=tuple(cells[columns[month]] for month in months),
        )
        for cells in lines_kept
    )
    return PeriodsRead(periods=tuple(months), rows=rows)


#: Each form by the name that a manifest entry gives it.
FORMS: dict[str, PeriodForm] = {
    "smb_month_columns": PeriodForm(read=smb_month_columns, check_period=check_month)
}
