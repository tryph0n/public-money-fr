"""The downloads of a page as CSV files: what the build checks and writes, one place.

A page declares `Content.downloads` (`web.model.Download`): for each file, its rows, its marts and
the filters that choose among the rows. Rows of a table of the page may carry `keys`
(`web.model.Row`), the same choices, and so may the readings of a chart (`web.model.Reading`). This
module makes from them, with no HTML:

- the data file of each download, read by `web/static/download.js` when the reader asks for the CSV
  file, and not put in the page, because a page of 16 years of programmes would send all its rows to
  each reader (page weight, #52). The page gives the columns of its mart, and this module writes
  their French names and the words of their codes (`web.file_columns`);
- the settings that the script reads in the page: the controls with the value that keeps every row,
  and for each file the address of its data file, its filters and its credit lines;
- the credit lines, which come from the facts of the block « Sources et méthode »
  (`web.sources.SourcesNote`) computed for the marts of the file, so the block and the file give one
  credit.

The file follows RFC 4180: commas, CRLF, a field with a comma, a quote or a line break between
quotes, and a quote doubled. Its credit lines come first, each with the prefix `#`, which the W3C
model "Model for Tabular Data and Metadata on the Web" (section 8, `commentPrefix`) gives to a
comment line, then the header. A byte order mark opens the file: Excel on Windows reads a file as
UTF-8 only with it, and reads the accents of a file without it in the code page of the system.
"""

import itertools
import json
import math
import re
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from numbers import Real
from pathlib import PurePosixPath
from typing import Any

import pandas as pd

from web import model
from web.exhibits import exhibits_of
from web.file_columns import FileColumn, file_column
from web.model import Chart, Content, Download, Filter, Page, Reading, Select
from web.sources import SourcesNote

DATA_SUFFIX = ".data.json"
COMMENT_PREFIX = "# "
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
MAX_EXACT = 2**53
"""The largest integer that a JSON number holds in the browser (a double) with no loss."""


class DownloadError(ValueError):
    """The download of a page is declared in a way that the script could not apply.

    The cases: a name that is not ASCII or is used twice, a filter whose column the rows lack or
    whose values are not of the kind of its options, a filter that no chart of the page shows, a
    control that a chart shows and no download declares, two downloads that give a control a
    different `unfiltered` value, a key of a table row that names no control of the page, is of
    another kind than its options or is not one of them, a choice for which a chart has no figure
    and sentence of its own or has two, a download with none of its marts
    published or that names a mart the page does not declare, a value that a JSON number does not
    hold exactly, a column with no French name, two columns with one French name, a code with no
    French words, a page with no block « Sources et méthode » or that shows a chart or a table and
    declares no download. The build stops on it as on a `SourceError`.
    """


def data_file(page: Page, download: Download) -> str:
    """Return the data file name, next to the page: `depenses.revenus.data.json`.

    The page `depenses.html` and its download `revenus` give that name.
    """
    return f"{PurePosixPath(page.path).stem}.{download.name}{DATA_SUFFIX}"


def whole_file(content: Content, download: Download) -> Download:
    """Return the file of the page that says it holds every row of a download.

    The data file of a download with filters holds every row, but its title can name the choice
    (« Solde budgétaire de chaque mois, année choisie »), which a reader without JavaScript cannot
    make. When the page has a file of the same rows with no filter, that file is the answer; else
    the download itself.
    """
    if not download.filters:
        return download
    return next(
        (
            other
            for other in content.downloads
            if not other.filters
            and other.marts == download.marts
            and other.rows.equals(download.rows)
        ),
        download,
    )


def whole_files(content: Content) -> tuple[Download, ...]:
    """Return the files that a page names without JavaScript, each set of rows once."""
    return tuple(item for item in content.downloads if whole_file(content, item) is item)


def _json_value(page: Page, column: str, value: Any) -> Any:
    """Return a value of the rows as a JSON value that the browser writes in the CSV as it is."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, bool):
        return "oui" if value else "non"
    if isinstance(value, str):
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


def _file_column(page: Page, download: Download, column: str) -> FileColumn:
    """Return the French name of a column of the rows, and the words of its codes."""
    found = file_column((ref.table for ref in download.marts), column)
    if found is None:
        raise DownloadError(
            f"page {page.path!r}, download {download.name!r}: the column {column!r} has no French "
            "name: add it to `web/file_columns.py`"
        )
    return found


def _table(page: Page, download: Download) -> dict[str, Any]:
    """Return the rows of a file, with the French names and words (`web.file_columns`)."""
    where = f"page {page.path!r}, download {download.name!r}"
    columns = [str(column) for column in download.rows.columns]
    in_french = [_file_column(page, download, column) for column in columns]
    names = [column.name for column in in_french]
    for column, name in zip(columns, names, strict=True):
        if names.count(name) > 1:
            raise DownloadError(
                f"{where}: the column {column!r} and another one have the French name {name!r}"
            )

    def written(column: str, words: Mapping[Any, str] | None, value: Any) -> Any:
        plain = _json_value(page, column, value)
        if words is None or plain is None:
            return plain
        if plain not in words:
            raise DownloadError(
                f"{where}, column {column!r}: the code {plain!r} has no French words: add them to "
                "`web/file_columns.py`"
            )
        return words[plain]

    rows = [
        [
            written(column, french.words, value)
            for column, french, value in zip(columns, in_french, row, strict=True)
        ]
        for row in download.rows.astype(object).itertuples(index=False, name=None)
    ]
    return {"columns": names, "rows": rows}


def _check_filter(page: Page, download: Download, filter_: Filter, table: dict[str, Any]) -> None:
    control = filter_.control
    column = filter_.column_name
    where = f"page {page.path!r}, download {download.name!r}, filter {control.name!r}"
    columns = [str(name) for name in download.rows.columns]
    if column not in columns:
        raise DownloadError(
            f"{where}: the rows of the download have no column {column!r} "
            f"(columns: {', '.join(columns)})"
        )
    place = columns.index(column)
    for row in table["rows"]:
        value = row[place]
        if value is None:
            continue
        fits = isinstance(value, int | float) if control.is_numeric else isinstance(value, str)
        if not fits:
            kind = "numbers" if control.is_numeric else "texts"
            raise DownloadError(f"{where}: its options are {kind} and the column holds {value!r}")
    if filter_.unfiltered is not None and filter_.unfiltered not in [
        option.value for option in control.options
    ]:
        raise DownloadError(f"{where}: {filter_.unfiltered!r} is not one of its options")


def _check_download(
    page: Page, download: Download, note: SourcesNote | None, controls: dict[str, Select]
) -> dict[str, Any]:
    """Check one download of a page and return its rows."""
    where = f"page {page.path!r}, download {download.name!r}"
    if not NAME.fullmatch(download.name):
        raise DownloadError(
            f"page {page.path!r}: the download name {download.name!r} must be lower-case ASCII "
            "letters and digits, with single hyphens"
        )
    if not download.title.strip():
        raise DownloadError(f"{where}: the title is empty")
    if not download.marts:
        raise DownloadError(f"{where}: it names no mart, so its file would have no credit")
    for ref in download.marts:
        if ref not in page.marts:
            raise DownloadError(
                f"{where}: the mart {ref.table!r} is not one of the marts of the page"
            )
    if note is None:
        raise DownloadError(
            f"{where}: none of its marts is published, so its file would have no credit: declare "
            "the download only when a mart is published"
        )
    table = _table(page, download)
    names = [f.control.name for f in download.filters]
    for filter_ in download.filters:
        name = filter_.control.name
        if names.count(name) > 1:
            raise DownloadError(f"{where}, filter {name!r}: declared twice")
        _check_filter(page, download, filter_, table)
        if controls.get(name) != filter_.control:
            raise DownloadError(
                f"{where}, filter {name!r}: no chart of the page shows this control, so the "
                "reader could not choose"
            )
    return table


def _unfiltered(page: Page, downloads: tuple[Download, ...]) -> dict[str, str | float | None]:
    """Return the value that keeps every row of each control, the same in each download."""
    values: dict[str, str | float | None] = {}
    for download in downloads:
        for filter_ in download.filters:
            name = filter_.control.name
            if name in values and values[name] != filter_.unfiltered:
                raise DownloadError(
                    f"page {page.path!r}, filter {name!r}: two downloads give it a different "
                    f"`unfiltered` ({values[name]!r} and {filter_.unfiltered!r}), so a table "
                    "could not follow both"
                )
            values[name] = filter_.unfiltered
    return values


def opening_choices(
    page: Page, content: Content
) -> dict[str, tuple[str | float, str | float | None]]:
    """Return the choice of each control at opening, with the value that keeps every row.

    The writer hides, in the HTML, the rows of a table that these choices drop, so a page read
    without JavaScript shows the rows of the opening choices, as `download.js` does with it.
    """
    unfiltered = _unfiltered(page, content.downloads)
    return {
        control.name: (control.chosen, unfiltered[control.name])
        for chart in exhibits_of(content).charts
        for control in chart.controls
        if not control.view
    }


def row_shown(
    keys: Mapping[str, str | float],
    choices: Mapping[str, tuple[str | float, str | float | None]],
) -> bool:
    """Whether the choices keep a row with these keys: the same test as `keeps` of `download.js`."""
    return all(
        name not in choices or choices[name][0] in (key, choices[name][1])
        for name, key in keys.items()
    )


def reading_shown(reading: Reading, chart: Chart) -> bool:
    """Whether the page shows a reading of a chart at opening: `showReadings` of `download.js`.

    Its choices must be the ones made, also for the value that keeps every row.
    """
    chosen = {control.name: control.chosen for control in chart.controls}
    return all(chosen.get(name) == key for name, key in reading.keys.items())


def _check_keys(where: str, keys: Mapping[str, str | float], controls: dict[str, Select]) -> None:
    for name, key in keys.items():
        place = f"{where}, key {name!r}"
        control = controls.get(name)
        if control is None:
            raise DownloadError(f"{place}: no control of the page has this name")
        numeric = isinstance(key, Real) and not isinstance(key, bool)
        if numeric != control.is_numeric:
            kind = "numbers" if control.is_numeric else "texts"
            raise DownloadError(f"{place}: the options of the control are {kind}, not {key!r}")
        if key not in [option.value for option in control.options]:
            raise DownloadError(f"{place}: {key!r} is not one of the options of the control")


def _check_readings(page: Page, chart: Chart, unfiltered: dict[str, str | float | None]) -> None:
    """Check that each choice that a reader can make shows one reading of the chart.

    Without it, a chart would keep the figure of another choice, or show none.
    """
    where = f"page {page.path!r}, chart {chart.title!r}"
    named = {name for reading in chart.readings for name in reading.keys}
    if chart.controls and not named:
        raise DownloadError(
            f"{where}: it follows a choice and its readings name none: give one for each choice"
        )
    for reading in chart.readings:
        _check_keys(where, reading.keys, {c.name: c for c in chart.controls})
    controls = [control for control in chart.controls if control.name in named]
    for options in itertools.product(*(control.options for control in controls)):
        choice = {c.name: option.value for c, option in zip(controls, options, strict=True)}
        if not all(
            control.follows is None
            or control.follows.name not in choice
            or control.shows(
                option, choice[control.follows.name], unfiltered.get(control.follows.name)
            )
            for control, option in zip(controls, options, strict=True)
        ):
            continue
        found = sum(
            all(choice[name] == key for name, key in reading.keys.items())
            for reading in chart.readings
        )
        if found != 1:
            raise DownloadError(f"{where}: {found} readings for the choice {choice}, not one")


def _check_follows(
    page: Page, controls: dict[str, Select], unfiltered: dict[str, str | float | None]
) -> None:
    """Check each control that follows another.

    The leader is shown by a chart of the page, before the follower, and the option chosen at
    opening shows for the choice of the leader at opening.
    """
    names = list(controls)
    for control in controls.values():
        leader = control.follows
        if leader is None:
            continue
        where = f"page {page.path!r}, control {control.name!r}"
        if controls.get(leader.name) != leader:
            raise DownloadError(
                f"{where}: the control that it follows ({leader.name!r}) is not shown by a chart"
            )
        if names.index(leader.name) > names.index(control.name):
            raise DownloadError(
                f"{where}: the control that it follows ({leader.name!r}) must come before it"
            )
        chosen = next(o for o in control.options if o.value == control.chosen)
        if not control.shows(chosen, leader.chosen, unfiltered.get(leader.name)):
            raise DownloadError(
                f"{where}: the option chosen at opening does not show for the choice "
                f"{leader.chosen!r} of {leader.name!r}"
            )


def data_tables(
    page: Page, content: Content, note: SourcesNote | None, file_notes: Mapping[str, SourcesNote]
) -> dict[str, dict[str, Any]]:
    """Check the downloads and the tables of a page and return the rows of each file.

    Args:
        page: The page.
        content: What the page shows.
        note: The block « Sources et méthode » of the page; None when no mart is published.
        file_notes: The credit of each file, by the name of its download: the sources of its marts.

    Returns:
        For each download, by its name, `{"columns": [...], "rows": [[...]]}` with the French names
        of the columns and the words of their codes. Empty for a page that declares none.

    Raises:
        DownloadError: If a name is not made of ASCII letters, digits and hyphens or is used twice,
            the page has no block « Sources et méthode » (`note` is None) or a file has none, a
            download names a mart that the page does not read, a column or a code of a file has no
            French name, two columns have the same one, a filter names a column that the rows
            lack, holds values of another kind than its column, an `unfiltered` value is not an
            option or differs between two downloads, a control that a chart shows is no view and is
            declared by no download, a filter is shown by no chart, a key of a row names a view or a
            control that the page lacks, a chart names no file of the page or has not one reading
            for each choice, a value is not exact in JSON, or the page shows a chart or a table, has
            a block of sources and declares no download. The message names the page, and the
            download, the filter or the chart.
    """
    exhibits = exhibits_of(content)
    shown = bool(exhibits.charts or exhibits.tables)
    if not content.downloads:
        if note is not None and shown:
            raise DownloadError(
                f"page {page.path!r} shows a chart or a table, has a block « Sources et méthode » "
                "and declares no download: set `Content.downloads`"
            )
        return {}
    if note is None:
        raise DownloadError(
            f"page {page.path!r} declares a download and has no block « Sources et méthode »: "
            "the file needs the credit of its sources, so declare it only when a mart is published"
        )
    names = [d.name for d in content.downloads]
    for name in names:
        if names.count(name) > 1:
            raise DownloadError(f"page {page.path!r}: two downloads are named {name!r}")
    controls = {c.name: c for chart in exhibits.charts for c in chart.controls}
    tables = {
        d.name: _check_download(page, d, file_notes.get(d.name), controls)
        for d in content.downloads
    }
    for chart in exhibits.charts:
        if chart.file not in tables:
            raise DownloadError(
                f"page {page.path!r}, chart {chart.title!r}: `file` is {chart.file!r}, which is "
                f"not a download of the page ({', '.join(tables)})"
            )
    declared = _unfiltered(page, content.downloads)
    _check_follows(page, controls, declared)
    for name, control in controls.items():
        if name not in declared and not control.view:
            raise DownloadError(
                f"page {page.path!r}, filter {name!r}: a chart shows this control and no download "
                "declares it, so a file would hold rows that the page does not show"
            )
    for chart in exhibits.charts:
        _check_readings(page, chart, declared)
    of_rows = {name: control for name, control in controls.items() if not control.view}
    for table in [*exhibits.tables, *(c.table for c in exhibits.charts if c.table)]:
        for row in table.rows:
            _check_keys(f"page {page.path!r}, row {row.name!r}", row.keys, of_rows)
    return tables


def data_text(table: dict[str, Any]) -> str:
    """Return the data file as JSON text."""
    return json.dumps(table, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _line(text: str) -> str:
    return COMMENT_PREFIX + " ".join(text.split())


def credit_lines(page: Page, download: Download, note: SourcesNote) -> list[str]:
    """Return the lines that open a file, each with the comment prefix, from its sources.

    The sources are those of the marts of the file, grouped as in the block and in French as there.
    The change notes, the notices and the disclaimers stay in English, as the licence and the
    manifest give them.
    """
    follows = (
        "Les lignes sont celles que la page affiche avec les choix du lecteur."
        if download.filters
        else "Ce fichier ne dépend d’aucun choix de la page."
    )
    lines = [
        f"{model.SITE_NAME}, page « {page.title} », fichier « {download.title} ». {follows}",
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
        lines += [f"Modifications (en anglais) : {change}" for change in first.changes]
        dated = any(source.last_update for source in group)
        ids = "; ".join(
            source.id
            + (
                f" (dernière mise à jour du producteur : {source.last_update.isoformat()})"
                if source.last_update
                else ""
            )
            + f", {source.page_url}"
            for source in group
        )
        label = "Identifiant" if len(group) == 1 else "Identifiants"
        lines.append(f"{label}{' et dates' if dated else ''} : {ids}")
    return [_line(text) for text in lines]


def settings(page: Page, content: Content, file_notes: Mapping[str, SourcesNote]) -> dict[str, Any]:
    """Return what `download.js` reads in the page, as JSON.

    The controls are those that the charts of the page show, each with the value that keeps every
    row; a table with keys and each file read them. The address of a data file is relative to the
    page: the site is online under `/public-money-fr/`, and an absolute path would answer 404 there.
    """
    unfiltered = _unfiltered(page, content.downloads)
    controls = {c.name: c for chart in exhibits_of(content).charts for c in chart.controls}
    return {
        "controls": [
            {
                "name": name,
                "element": control.element_id,
                "numeric": control.is_numeric,
                "unfiltered": unfiltered.get(name),
                "follows": control.follows.name if control.follows else None,
            }
            for name, control in controls.items()
        ],
        "downloads": [
            {
                "id": d.name,
                "data": data_file(page, d),
                "credit": credit_lines(page, d, file_notes[d.name]),
                "filters": [
                    {
                        "control": f.control.name,
                        "column": _file_column(page, d, f.column_name).name,
                    }
                    for f in d.filters
                ],
            }
            for d in content.downloads
        ],
    }
