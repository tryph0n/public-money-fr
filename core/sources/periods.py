"""Forms of a file read by periods, by name.

A file read by periods holds one value for each period (a month, a quarter or a year) and gets
a new period at each update. A manifest entry names the form of such a file and the last period
that a person read, `through`. The form reads the file and gives the labels, the value of each
period up to `through` and, for an SDMX answer, the attributes of each observation. The checksum
hashes a fixed text of that result, so a later period changes the SHA-256 of the file but not
this checksum, and a changed value of a period up to `through` changes both. The checksum and a
builder take the periods from the same function, `read`, so that they cannot disagree on which
periods are read, and a builder reads no period after `through`.

A further format adds one form and one name in `FORMS`; no caller changes. The module imports
nothing of the project, so the manifest can ask the form of a file whether its `through` is one
of its periods without loading the fetch layer.
"""

import csv
import datetime
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field


class PeriodFormError(ValueError):
    """A form cannot read a file, or `through` is not a period of it; the message says why."""


Flags = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class PeriodRow:
    """One line of a file read by periods."""

    #: The label cells of the line, as text.
    labels: tuple[str, ...]
    #: The cells of the periods read, as text, in the order of `PeriodsRead.periods`. `None` is a
    #: period with no observation for this line (the series of one file may cover different
    #: periods); it is not the same as an observation with an empty value, which is `""`.
    values: tuple[str | None, ...]
    #: The attributes of each observation that the project keeps next to its value (a status, a
    #: quality) as (name, value) pairs sorted by name, in the order of `periods`; empty when the
    #: form has none. They are part of the checksum, so a change of one of them counts as a change.
    flags: tuple[Flags, ...] = ()


@dataclass(frozen=True)
class PeriodsRead:
    """What the project reads of a file: its labels and its periods up to `through`."""

    #: The periods read, oldest first (`YYYY-MM` for a month).
    periods: tuple[str, ...]
    #: The lines, in the order of the file.
    rows: tuple[PeriodRow, ...]


@dataclass(frozen=True)
class PeriodForm:
    """A form: how to read a file by periods and how to check a period."""

    #: Reads the bytes of a file up to a period `through`; raises `PeriodFormError`.
    read: Callable[[bytes, str], PeriodsRead]
    #: Raises `PeriodFormError` when a text is not a period of this form.
    check_period: Callable[[str], None]
    #: The attributes or columns that the form leaves out of what it reads, each with the reason,
    #: because a field that moves at each release with no change of a value would block each
    #: release.
    left_out: Mapping[str, str] = field(default_factory=dict)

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
        lines = sorted(_fixed_text(periods.periods, row) for row in periods.rows)
        text = "[" + ",".join(lines) + "]"
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _fixed_text(periods: tuple[str, ...], row: PeriodRow) -> str:
    flags: tuple[Flags, ...] = row.flags or ((),) * len(periods)
    cells = sorted(zip(periods, row.values, flags, strict=True), key=lambda cell: cell[0])
    entries = [[p, v, [list(pair) for pair in f]] if row.flags else [p, v] for p, v, f in cells]
    return json.dumps([list(row.labels), entries], ensure_ascii=False, separators=(",", ":"))


SMB_LABEL_COLUMNS = 5
#: The label columns of a file of legislative texts, those of the monthly files and then
#: `Texte législatif`.
SMB_TEXT_LABEL_COLUMNS = SMB_LABEL_COLUMNS + 1
_BYTE_ORDER_MARKS = (b"\xff\xfe", b"\xfe\xff")
_MONTH = re.compile(r"([0-9]{4})-(0[1-9]|1[0-2])")
_YEAR = re.compile(r"[0-9]{4}")
_DAY_MONTH_YEAR = re.compile(r"([0-9]{2})/([0-9]{2})/([0-9]{4})")


def check_month(text: str) -> None:
    """Raise `PeriodFormError` when a text is not a month written `YYYY-MM`."""
    if not _MONTH.fullmatch(text):
        raise PeriodFormError(f"{text!r} is not a month written YYYY-MM")


def check_year(text: str) -> None:
    """Raise `PeriodFormError` when a text is not a year written `YYYY`."""
    if not _YEAR.fullmatch(text):
        raise PeriodFormError(f"{text!r} is not a year written YYYY")


def _month_of_date(header: str) -> str | None:
    match = _DAY_MONTH_YEAR.fullmatch(header)
    if match:
        day, month, year = (int(group) for group in match.groups())
        try:
            datetime.date(year, month, day)
        except ValueError:
            return None
        return f"{year:04d}-{month:02d}"
    return None


def _year_of_header(header: str) -> str | None:
    return header if _YEAR.fullmatch(header) else None


@dataclass(frozen=True)
class _PeriodColumns:
    """How a file with one column per period names its columns."""

    #: The name of a period in the messages: `month` or `year`.
    kind: str
    label_columns: int
    #: The period of a header, or None when the header is not one.
    period_of: Callable[[str], str | None]
    #: How a header of a period is written, for the messages.
    written: str


def _read_period_columns(data: bytes, through: str, columns: _PeriodColumns) -> PeriodsRead:
    """Read a UTF-16 `;`-separated file of label columns and then one column per period."""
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
    end = width
    while end > columns.label_columns and not header[end - 1].strip():
        if any(cells[end - 1].strip() for cells in lines_kept):
            raise PeriodFormError(
                f"the header of column {end} is empty and a cell of its column is not"
            )
        end -= 1
    header = header[:end]
    if len(header) <= columns.label_columns:
        raise PeriodFormError(f"the file has no {columns.kind} column")
    for index, name in enumerate(header):
        if not name.strip():
            raise PeriodFormError(f"the header of column {index + 1} is empty")
    for name in header[: columns.label_columns]:
        if columns.period_of(name) is not None:
            raise PeriodFormError(
                f"the label header {name!r} reads as a {columns.kind}, a label column is lost"
            )
    at: dict[str, int] = {}
    for index in range(columns.label_columns, len(header)):
        period = columns.period_of(header[index])
        if period is None:
            raise PeriodFormError(f"the header {header[index]!r} is not {columns.written}")
        if period in at:
            raise PeriodFormError(f"two headers are of the {columns.kind} {period}")
        at[period] = index
    if through not in at:
        raise PeriodFormError(f"no column is of the {columns.kind} {through}")
    periods = sorted(period for period in at if period <= through)
    rows = tuple(
        PeriodRow(
            labels=tuple(cells[: columns.label_columns]),
            values=tuple(cells[at[period]] for period in periods),
        )
        for cells in lines_kept
    )
    return PeriodsRead(periods=tuple(periods), rows=rows)


_SMB_MONTHS = _PeriodColumns(
    "month", SMB_LABEL_COLUMNS, _month_of_date, "a date written DD/MM/YYYY"
)
_SMB_YEARS = _PeriodColumns("year", SMB_TEXT_LABEL_COLUMNS, _year_of_header, "a year written YYYY")


def smb_month_columns(data: bytes, through: str) -> PeriodsRead:
    """Read a monthly budget file of the State (`Serie longue SMB_DGFiP`) up to a month.

    The file is UTF-16 with a byte-order mark, `;`-separated, with five label columns and then
    one column per month, named by the last day of the month. The period of a column is the month
    and the year of its header, not the day. The last columns whose header and cells are all
    empty, and a line whose cells are all empty, are left out: the closed file of 2013 to 2023
    has both. Any other empty header is an error, and so is a label header that reads as a date
    (a lost label column). Every header and every line is checked, also after `through`.

    Args:
        data: The bytes of the file.
        through: The last month read, `YYYY-MM`.

    Returns:
        The labels of each line and its cells from the first month to `through`, oldest first.

    Raises:
        PeriodFormError: If `through` is not a month, the file is not UTF-16 with a byte-order
            mark, a line has another number of cells than the header, a header is empty, a label
            header is a date, a header after the labels is not a date, an empty last header has
            a cell that is not empty, two headers are of one month, or no column is of the
            month `through`.
    """
    check_month(through)
    return _read_period_columns(data, through, _SMB_MONTHS)


def smb_year_columns(data: bytes, through: str) -> PeriodsRead:
    """Read a file of the totals by legislative text (`textes législatifs`) up to a year.

    The file is written like a file of `smb_month_columns`, with six label columns (the five of
    the monthly files, then `Texte législatif`) and one column per year, named `YYYY`. The last
    columns whose header and cells are all empty, and a line whose cells are all empty, are left
    out: the closed file of 2013 to 2023 has 160 columns, of which the last 143 are empty. The
    other checks are those of `smb_month_columns`, with a year for a month.

    Args:
        data: The bytes of the file.
        through: The last year read, `YYYY`.

    Returns:
        The labels of each line and its cells from the first year to `through`, oldest first.

    Raises:
        PeriodFormError: If `through` is not a year, or for a cause that `smb_month_columns`
            names, with a header that is not a year for one that is not a date.
    """
    check_year(through)
    return _read_period_columns(data, through, _SMB_YEARS)


INSEE_LEFT_OUT = {
    "LAST_UPDATE": "the date of the export of a series; it moves at each update with no change "
    "of a value",
    "OBS_REV": "marks only the observations that the last release revised, so it moves at the "
    "next release with no change of a value, and a revised value already changes the checksum",
}
INSEE_NOT_FLAGS = ("TIME_PERIOD", "OBS_VALUE")
_QUARTER = re.compile(r"([0-9]{4})-Q[1-4]")
EUROSTAT_LEFT_OUT = {
    "LAST UPDATE": "the date of the export of a row; it moves at each update with no change of "
    "a value",
}
EUROSTAT_OBS_COLUMNS = ("OBS_FLAG", "CONF_STATUS", "OBS_STATUS")


def check_month_or_quarter(text: str) -> None:
    """Raise `PeriodFormError` when a text is neither `YYYY-MM` nor `YYYY-Qn` (`n` from 1 to 4)."""
    if not (_MONTH.fullmatch(text) or _QUARTER.fullmatch(text)):
        raise PeriodFormError(f"{text!r} is not a month YYYY-MM or a quarter YYYY-Qn")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


Cells = dict[str, tuple[str, Flags]]


def _gather(through: str, series: list[tuple[tuple[str, ...], Cells]]) -> PeriodsRead:
    """Put lines that cover different periods on one list of periods, up to `through`.

    A line with no observation for a period of the list has `None` there. A line with no
    observation up to `through` is left out: none of its values is read, and a later change still
    shows, because the line appears or goes. Every row has flags, also when none has an
    attribute, so that whether a row has flags never depends on the periods after `through`.
    """
    periods = sorted({p for _, cells in series for p in cells if p <= through})
    if through not in periods:
        raise PeriodFormError(f"no observation is of the period {through}")
    rows = tuple(
        PeriodRow(
            labels=labels,
            values=tuple(cells[p][0] if p in cells else None for p in periods),
            flags=tuple(cells[p][1] if p in cells else () for p in periods),
        )
        for labels, cells in series
        if any(p in cells for p in periods)
    )
    return PeriodsRead(periods=tuple(periods), rows=rows)


def insee_sdmx_periods(data: bytes, through: str) -> PeriodsRead:
    """Read an Insee SDMX-ML answer (`StructureSpecificData`) up to a month or a quarter.

    A line is a `Series`: its labels are its attributes, `NAME=value` in the order of the names,
    without `LAST_UPDATE`. A period is the `TIME_PERIOD` of an `Obs` (`2026-10` or `2026-Q3`),
    its value is `OBS_VALUE` as text and its flags are its other attributes, `(name, value)`
    sorted by name, without `OBS_REV`. The answer lists the observations from the newest one, and
    the order of the file is not kept. A series with no observation for a period of another
    series has `None` there, and a series with no observation up to `through` is left out. Every
    `Obs` is checked, also after `through`.

    Args:
        data: The bytes of the answer.
        through: The last period read, of the same frequency as the answer.

    Returns:
        The lines and their periods from the first one to `through`, oldest first.

    Raises:
        PeriodFormError: If `through` is not a month or a quarter, the answer is not readable
            XML, has no `Series`, an `Obs` has no `TIME_PERIOD` or one that is not a period of
            the frequency of `through`, a series has two observations of one period or two series
            have the same attributes, or no observation is of the period `through`.
    """
    check_month_or_quarter(through)
    quarterly = "Q" in through
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise PeriodFormError(f"the answer is not SDMX-ML (not readable XML: {error})") from error
    series_elements = [e for e in root.iter() if _local(e.tag) == "Series"]
    if not series_elements:
        raise PeriodFormError("the answer is not SDMX-ML: it has no Series")
    series: list[tuple[tuple[str, ...], Cells]] = []
    seen: set[tuple[str, ...]] = set()
    for element in series_elements:
        labels = tuple(
            f"{name}={value}"
            for name, value in sorted(element.attrib.items())
            if name not in INSEE_LEFT_OUT
        )
        if labels in seen:
            raise PeriodFormError(f"two series have the same attributes: {labels[:2]}")
        seen.add(labels)
        cells: Cells = {}
        for obs in element:
            if _local(obs.tag) != "Obs":
                continue
            period = obs.attrib.get("TIME_PERIOD")
            if period is None:
                raise PeriodFormError("an Obs has no TIME_PERIOD")
            check_month_or_quarter(period)
            if ("Q" in period) != quarterly:
                raise PeriodFormError(f"the period {period} is not of the frequency of {through}")
            if period in cells:
                raise PeriodFormError(f"a series has two observations of the period {period}")
            flags = tuple(
                sorted(
                    (name, value)
                    for name, value in obs.attrib.items()
                    if name not in INSEE_NOT_FLAGS and name not in INSEE_LEFT_OUT
                )
            )
            cells[period] = (obs.attrib.get("OBS_VALUE", ""), flags)
        series.append((labels, cells))
    return _gather(through, series)


def eurostat_sdmx_csv_periods(data: bytes, through: str) -> PeriodsRead:
    """Read a Eurostat SDMX-CSV answer up to a month.

    One row is one period of one series. The period is the column `TIME_PERIOD` and the value is
    `OBS_VALUE` as text. The columns `OBS_FLAG`, `CONF_STATUS` and `OBS_STATUS` are the flags of
    the observation; `LAST UPDATE` is left out; every other column names the series, so its
    labels are `NAME=value` in the order of the header. A column that is not in this list reads
    as a label of the series: a new one changes the checksum (fail closed), and a value that
    differs from one period to another splits the series. A header with two columns of one name
    is refused (fail closed): the form would read only the first of two `TIME_PERIOD` or
    `OBS_VALUE` columns, and would not see two flag columns of one name swap their values.

    Args:
        data: The bytes of the answer, UTF-8.
        through: The last month read, `YYYY-MM`.

    Returns:
        The series and their periods from the first one to `through`, oldest first.

    Raises:
        PeriodFormError: If `through` is not a month, the answer is not UTF-8 CSV, has no header,
            has two columns of one name or no column `TIME_PERIOD` or `OBS_VALUE`, a row has
            another number of cells than the header or a `TIME_PERIOD` that is not a month, a
            series has two rows of one period, or no row is of the month `through`.
    """
    check_month(through)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise PeriodFormError("the answer does not decode as UTF-8") from error
    try:
        records = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as error:
        raise PeriodFormError(f"the answer is not CSV: {error}") from error
    if not records:
        raise PeriodFormError("the answer has no header")
    header, records = records[0], records[1:]
    if len(set(header)) != len(header):
        raise PeriodFormError("the header has two columns of one name")
    for name in ("TIME_PERIOD", "OBS_VALUE"):
        if name not in header:
            raise PeriodFormError(f"the answer has no column {name}")
    period_at, value_at = header.index("TIME_PERIOD"), header.index("OBS_VALUE")
    not_labels = (*EUROSTAT_LEFT_OUT, *EUROSTAT_OBS_COLUMNS, "TIME_PERIOD", "OBS_VALUE")
    label_columns = [i for i, name in enumerate(header) if name not in not_labels]
    flag_columns = [i for i, name in enumerate(header) if name in EUROSTAT_OBS_COLUMNS]
    by_series: dict[tuple[str, ...], Cells] = {}
    for number, cells in enumerate(records, start=2):
        if not cells:
            continue
        if len(cells) != len(header):
            raise PeriodFormError(
                f"line {number} has {len(cells)} cells, the header has {len(header)}"
            )
        period = cells[period_at]
        check_month(period)
        labels = tuple(f"{header[i]}={cells[i]}" for i in label_columns)
        flags = tuple(sorted((header[i], cells[i]) for i in flag_columns))
        series_cells = by_series.setdefault(labels, {})
        if period in series_cells:
            raise PeriodFormError(f"line {number}: a series has two rows of the period {period}")
        series_cells[period] = (cells[value_at], flags)
    return _gather(through, list(by_series.items()))


#: Each form by the name that a manifest entry gives it.
FORMS: dict[str, PeriodForm] = {
    "smb_month_columns": PeriodForm(read=smb_month_columns, check_period=check_month),
    "smb_year_columns": PeriodForm(read=smb_year_columns, check_period=check_year),
    "insee_sdmx_periods": PeriodForm(
        read=insee_sdmx_periods, check_period=check_month_or_quarter, left_out=INSEE_LEFT_OUT
    ),
    "eurostat_sdmx_csv_periods": PeriodForm(
        read=eurostat_sdmx_csv_periods, check_period=check_month, left_out=EUROSTAT_LEFT_OUT
    ),
}
