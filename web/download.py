"""The download of a page as a CSV file: what the build checks and writes, one place.

A page declares `Content.download` (`web.model.Download`): its rows, and the filters that choose
among them. This module makes from it, with no HTML:

- the data file of the page, read by `web/static/download.js` when the reader asks for the CSV file,
  and not put in the page, because a page of 16 years of programmes would send all its rows to each
  reader (page weight, #52);
- the settings that the script reads in the page: the address of the data file, the filters with the
  elements that hold their choices, the start of the file name and the credit lines;
- the credit lines, which come from the facts of the block « Sources et méthode »
  (`web.sources.SourcesNote`), so the block and the file give one credit.

The file follows RFC 4180: commas, CRLF, a field with a comma, a quote or a line break between
quotes, and a quote doubled. Its credit lines come first, each with the prefix `#`, which the W3C
model "Model for Tabular Data and Metadata on the Web" (section 8, `commentPrefix`) gives to a
comment line, then the header. A byte order mark opens the file: Excel on Windows reads a file as
UTF-8 only with it, and reads the accents of a file without it in the code page of the system.
"""

import json
import math
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Any

import pandas as pd

from web.exhibits import exhibits_of
from web.model import SITE_NAME, Content, Download, Filter, Page
from web.sources import SourcesNote

DATA_SUFFIX = ".data.json"
COMMENT_PREFIX = "# "
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_EXACT = 2**53
"""The largest integer that a JSON number holds in the browser (a double) with no loss."""


class DownloadError(ValueError):
    """The download of a page is declared in a way that the script could not apply.

    The cases: a name that is not ASCII, a filter whose column the rows lack or whose values are not
    of the kind of its options, a filter that no chart of the page shows or that a chart shows and
    the declaration leaves out, a value that a JSON number does not hold exactly, a page with no
    block « Sources et méthode ». The build stops on it as on a `SourceError`.
    """


def data_file(page: Page) -> str:
    """Return the data file name, next to the page: `depenses.data.json` for `depenses.html`."""
    return f"{PurePosixPath(page.path).stem}{DATA_SUFFIX}"


def _json_value(page: Page, column: str, value: Any) -> Any:
    """Return a value of the rows as a JSON value that the browser writes in the CSV as it is."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, bool | str):
        return value
    if isinstance(value, Decimal):
        number = float(value)
        if not math.isfinite(number) or Decimal(repr(number)) != value:
            raise DownloadError(
                f"page {page.path!r}, column {column!r}: {value} is not exact as a double"
            )
        return number
    if isinstance(value, datetime | date | pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item"):
        return _json_value(page, column, value.item())
    if isinstance(value, int):
        if abs(value) > MAX_EXACT:
            raise DownloadError(
                f"page {page.path!r}, column {column!r}: {value} is larger than 2**53, which the "
                "browser would round"
            )
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DownloadError(f"page {page.path!r}, column {column!r}: {value} is not a number")
        return value
    raise DownloadError(f"page {page.path!r}, column {column!r}: cannot write {value!r} in a CSV")


def _table(page: Page, download: Download) -> dict[str, Any]:
    frame = download.rows
    columns = [str(column) for column in frame.columns]
    rows = [
        [_json_value(page, column, value) for column, value in zip(columns, row, strict=True)]
        for row in frame.astype(object).itertuples(index=False, name=None)
    ]
    return {"columns": columns, "rows": rows}


def _check_filter(page: Page, filter_: Filter, table: dict[str, Any]) -> None:
    control = filter_.control
    where = f"page {page.path!r}, filter {control.name!r}"
    if control.name not in table["columns"]:
        raise DownloadError(
            f"{where}: the rows of the download have no column {control.name!r} "
            f"(columns: {', '.join(table['columns'])})"
        )
    place = table["columns"].index(control.name)
    for row in table["rows"]:
        value = row[place]
        if value is None:
            continue
        fits = (
            isinstance(value, int | float) and not isinstance(value, bool)
            if control.is_numeric
            else isinstance(value, str)
        )
        if not fits:
            kind = "numbers" if control.is_numeric else "texts"
            raise DownloadError(f"{where}: its options are {kind} and the column holds {value!r}")
    if filter_.unfiltered is not None and filter_.unfiltered not in [
        option.value for option in control.options
    ]:
        raise DownloadError(f"{where}: {filter_.unfiltered!r} is not one of its options")


def data_table(page: Page, content: Content, note: SourcesNote | None) -> dict[str, Any] | None:
    """Check the download of a page and return its rows as `{"columns": [...], "rows": [[...]]}`.

    Returns:
        None for a page that declares no download.

    Raises:
        DownloadError: If the name is not made of ASCII letters, digits and hyphens, the page has no
            block « Sources et méthode » (`note` is None), a filter names a column that the rows
            lack,
            a filter holds values of another kind than its column, an `unfiltered` value is not an
            option, two filters have one name, a chart of the page shows a control that the
            download leaves out, a filter is shown by no chart, or a value is not exact in JSON.
            The message names the page and the filter.
    """
    download = content.download
    if download is None:
        return None
    if not NAME.fullmatch(download.name):
        raise DownloadError(
            f"page {page.path!r}: the download name {download.name!r} must be lower-case ASCII "
            "letters and digits, with single hyphens"
        )
    if note is None:
        raise DownloadError(
            f"page {page.path!r} declares a download and has no block « Sources et méthode »: "
            "the file needs the credit of its sources, so declare it only when a mart is published"
        )
    table = _table(page, download)
    shown = {c.name: c for chart in exhibits_of(content).charts for c in chart.controls}
    names = [f.control.name for f in download.filters]
    for name in names:
        if names.count(name) > 1:
            raise DownloadError(f"page {page.path!r}, filter {name!r}: declared twice")
    for filter_ in download.filters:
        _check_filter(page, filter_, table)
        if shown.get(filter_.control.name) != filter_.control:
            raise DownloadError(
                f"page {page.path!r}, filter {filter_.control.name!r}: no chart of the page shows "
                "this control, so the reader could not choose"
            )
    for name in shown:
        if name not in names:
            raise DownloadError(
                f"page {page.path!r}, filter {name!r}: a chart shows this control and the download "
                "leaves it out, so the file would hold rows that the page does not show"
            )
    return table


def data_text(table: dict[str, Any]) -> str:
    """Return the data file as JSON text."""
    return json.dumps(table, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _line(text: str) -> str:
    return COMMENT_PREFIX + " ".join(text.split())


def credit_lines(page: Page, note: SourcesNote) -> list[str]:
    """Return the lines that open the file, each with the comment prefix, from the block of sources.

    The sources are grouped as in the block, and in French as there. The change notes, the notices
    and the disclaimers stay in English, as the licence and the manifest give them.
    """
    lines = [
        f"{SITE_NAME}, page « {page.title} ». Les lignes sont celles que la page affiche.",
        f"Méthode : {note.method.label}, {note.method_url}",
    ]
    for group in note.groups:
        first = group[0]
        lines.append(f"Source : {first.producer}" + (f", {first.title}" if len(group) == 1 else ""))
        if first.licence_url:
            lines.append(f"Licence : {first.licence}, {first.licence_url}")
        else:
            lines.append(first.licence)
        if first.credit:
            lines.append(f"Crédit : {first.credit}")
        lines += [text for text in (first.notice, first.disclaimer) if text]
        lines += [f"Modifications faites par ce site : {change}" for change in first.changes]
        dated = any(source.last_update for source in group)
        ids = ", ".join(
            source.id
            + (
                f" (dernière mise à jour du producteur : {source.last_update.isoformat()})"
                if source.last_update
                else ""
            )
            for source in group
        )
        label = "Identifiant" if len(group) == 1 else "Identifiants"
        lines.append(f"{label}{' et dates' if dated else ''} : {ids}")
    return [_line(text) for text in lines]


def settings(page: Page, download: Download, note: SourcesNote) -> dict[str, Any]:
    """Return what `download.js` reads in the page, as JSON.

    The address of the data file is relative to the page: the site is online under
    `/public-money-fr/`, and an absolute path would answer 404 there.
    """
    return {
        "data": data_file(page),
        "name": download.name,
        "credit": credit_lines(page, note),
        "filters": [
            {
                "column": f.control.name,
                "element": f.control.element_id,
                "numeric": f.control.is_numeric,
                "unfiltered": f.unfiltered,
            }
            for f in download.filters
        ],
    }
