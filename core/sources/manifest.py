"""Load and validate the source manifest.

The manifest is one YAML file per source in this folder. It is the only place where a
dataset id, a URL and a licence are written: code and tickets refer to a manifest id. A
file that breaks a rule stops the load with an error that names the file and the field.

The field `last_update` holds the date of the last update that the producer states, and where
it was read; the dataset card prints it. It is empty (null) when the producer states no usable
date, and a card then refuses the source. The files are pinned by checksum in
`sources.lock.json`. `last_update.files` records the SHA-256 of the files the date was read for,
and `last_update.series_sha256` can record the series checksum of a file of a source of kind
`archive`, or the period checksum of a file that names a form in `access.periods` (with its last
period in `last_update.through`); a publish stops when the pinned checksums do not match them
(`core/publish/freshness.py`; the rule: docs/develop.md, section "Changed pins and the series
checksum").

An `access` block has a `kind` and the keys of that kind (`ACCESS_KINDS`; a key in
`ACCESS_OPTIONAL` may be left out):

- `records`: `portal`, `dataset_id`.
- `attachments`: `portal`, `dataset_id`, `files`; the optional `periods` maps a file key to the
  name of a form of `core.sources.periods`, for a file read by periods.
- `data_gouv`: `dataset_id`, `files`.
- `archive`: `download_url`, `member`, `series`.
- `manual`: `page_url`, `download_url`, `sha256`. The name of the file placed by hand is the
  `filename` parameter of `download_url`, else the decoded last part of its path; it must be a
  plain file name (`is_file_name`), and the load refuses another.
- `url_file`: one file at a fixed URL, for an answer that is neither an attachment of a portal
  nor a member of a zip. `download_url` is the URL; `file_name` is the name of the stored file
  and its key in `sources.lock.json`, a name and not a path, because an API URL gives none;
  `page_url` is the page for a reader, that the dataset card links; the optional `canonical` is
  the name of a canonical form (`core.sources.canonical`), so that the stored file changes only when
  the data change. The only form is `insee_sdmx`: the SDMX-ML answer of Insee without the
  `message:ID` and `message:Prepared` elements of its header, which hold the time of the request.
  A host that answers HTTP 401, 403 or 429 stops `fetch`; a source whose host refuses scripts is
  `manual`. The optional `periods` is as for `attachments`.
"""

import datetime
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from core.sources.canonical import FORMS
from core.sources.periods import FORMS as PERIOD_FORMS
from core.sources.periods import PeriodForm, PeriodFormError
from core.yaml_file import (
    YamlFileError,
    check_keys,
    check_mapping,
    check_text,
    check_text_list,
    check_years,
    read_mapping,
)

MANIFEST_DIR = Path(__file__).parent

#: Licence name that a portal reports for a dataset with no declared licence. The loader
#: compares it after it removes the case and the extra spaces.
NOT_DECLARED = "notspecified"

STATUSES = ("verified", "reported")

#: For each kind of access, the keys it needs.
ACCESS_KINDS: dict[str, tuple[str, ...]] = {
    "records": ("portal", "dataset_id"),
    "attachments": ("portal", "dataset_id", "files"),
    "data_gouv": ("dataset_id", "files"),
    "archive": ("download_url", "member", "series"),
    "manual": ("page_url", "download_url", "sha256"),
    "url_file": ("download_url", "file_name", "page_url"),
}

#: For each kind of access, the keys it may have.
ACCESS_OPTIONAL: dict[str, tuple[str, ...]] = {
    "attachments": ("periods",),
    "url_file": ("canonical", "periods"),
}

_FIELDS = (
    "id",
    "title",
    "producer",
    "access",
    "licence",
    "last_update",
    "grain",
    "years",
    "format",
    "encoding",
    "generation",
    "traps",
    "status",
    "verified_on",
)
_LICENCE_REQUIRED = ("name", "url", "read_on")
_LICENCE_BASIS = ("basis", "decision")
_LICENCE_OPTIONAL = ("basis", "decision", "notice")
_LAST_UPDATE = ("date", "url", "where", "read_on", "files")
_LAST_UPDATE_OPTIONAL = ("series_sha256", "through")
_SHA256 = re.compile(r"[0-9a-f]{64}")


class ManifestError(ValueError):
    """A manifest file breaks a rule; the message names the file and the field."""


def is_file_name(name: str) -> bool:
    """Tell whether a text is a plain file name, not a path.

    Args:
        name: The text.

    Returns:
        True if the text is not empty, has no folder part and is not `.` or `..`.
    """
    return bool(name) and PurePosixPath(name).name == name and name not in (".", "..")


def is_not_declared(name: str) -> bool:
    """Tell whether a licence name is the one a portal reports for no declared licence.

    Args:
        name: The licence name of a manifest entry.

    Returns:
        True if the name is `notspecified`, ignoring the case and the extra spaces.
    """
    return " ".join(name.split()).casefold() == NOT_DECLARED


@dataclass(frozen=True)
class Licence:
    """The licence of a source and where and when it was read."""

    name: str
    #: The producer's page that states the licence.
    url: str
    read_on: datetime.date
    #: The legal basis of reuse, for a source with no declared licence.
    basis: str | None = None
    #: Who allowed the reuse and when (for example "Project owner, 26 November 2026"), for a
    #: source with no declared licence.
    decision: str | None = None
    #: Optional. The copyright and disclaimer notice as the licensor states it, for a licence
    #: that asks the reuser to keep it (CC BY 4.0, section 3(a)(1)). The dataset card prints it
    #: word for word, and the catalogue page of the source shows it. Give the text read on
    #: `read_on` and set `read_on` to the day of the read; an empty value is refused.
    notice: str | None = None


@dataclass(frozen=True)
class LastUpdate:
    """The date of the last update that the producer states, and where it was read."""

    date: datetime.date
    #: The page, API answer or document that states the date.
    url: str
    #: Where the date is on that page or in that document, for example the field name.
    where: str
    read_on: datetime.date
    #: SHA-256 of each file of the source (by file key) that the date was read for. A publish
    #: stops when a pinned file differs from this record (but see `series_sha256`).
    files: dict[str, str]
    #: Optional, for a source of kind `archive` or a file that names a form in `access.periods`:
    #: the series checksum (`core.fetch.series`) or the period checksum
    #: (`core.sources.periods`) of the files that the date was read for, by file key. For a file
    #: that has a value here, the
    #: freshness check compares it with the lockfile instead of `files` (docs/develop.md,
    #: section "Changed pins and the series checksum").
    series_sha256: dict[str, str] = field(default_factory=dict)
    #: Optional, for a file that names a form in `access.periods`: the last period that the date
    #: was read for, by file key (`core.sources.periods`). The checksum of the file covers its
    #: periods up to this one.
    through: dict[str, str] = field(default_factory=dict)


def manual_file_name(download_url: str, where: str) -> str:
    """Return the file name of a file placed by hand, and refuse a name that is not a file name.

    Args:
        download_url: The `download_url` of a source of kind `manual`.
        where: What the error names: the manifest file, or the source.

    Returns:
        The `filename` parameter of the URL, else the decoded last part of its path.

    Raises:
        ManifestError: If that name is not a plain file name (`is_file_name`): empty, with a
            folder part, absolute, `.` or `..`. The message names `where` and the name.
    """
    parts = urlsplit(download_url)
    names = parse_qs(parts.query).get("filename")
    name = names[0] if names else unquote(PurePosixPath(parts.path).name)
    if not is_file_name(name):
        raise ManifestError(
            f"{where}: access.download_url: the name of the file {name!r} must be a file name, "
            "not a path"
        )
    return name


@dataclass(frozen=True)
class Source:
    """One entry of the manifest."""

    id: str
    title: str
    producer: str
    access: dict[str, Any]
    licence: Licence
    #: None when the producer states no usable date; a dataset card then refuses the source.
    last_update: LastUpdate | None
    grain: str
    first_year: int
    last_year: int
    format: str
    encoding: str
    #: `G1` to `G5` for a State budget file of one of the five generations
    #: (docs/state_budget_model.md); `not applicable` for any other source, such as a RAP
    #: synthesis workbook, an AMECO series or the State balance sheet. The load takes any text.
    generation: str
    traps: tuple[str, ...]
    status: str
    verified_on: datetime.date


@dataclass(frozen=True)
class FilePeriods:
    """The form that a manifest entry names for a file, and the last period read."""

    #: The name in `access.periods`.
    form_name: str
    form: PeriodForm
    #: `last_update.through` of the file; None when the manifest gives none.
    through: str | None

    @property
    def covers(self) -> str:
        """What the checksum of the file covers, for a message that replaces `access.series`."""
        if self.through is None:
            return f"periods (form {self.form_name}, last_update.through is not set)"
        return f"periods up to {self.through} (form {self.form_name})"


def file_periods(source: Source, key: str) -> FilePeriods | None:
    """Return the form of a file read by periods, or None for any other file.

    Args:
        source: A loaded source.
        key: The file key.

    Returns:
        The form, its name and the `through` of the file; None if `access.periods` has no
        entry for the key.
    """
    name = source.access.get("periods", {}).get(key)
    if name is None:
        return None
    through = source.last_update.through.get(key) if source.last_update is not None else None
    return FilePeriods(name, PERIOD_FORMS[name], through)


def _date(value: Any, where: str, path: Path) -> datetime.date:
    if not isinstance(value, datetime.date) or isinstance(value, datetime.datetime):
        raise ManifestError(f"{path.name}: {where}: must be a date written YYYY-MM-DD")
    if value > datetime.date.today():
        raise ManifestError(f"{path.name}: {where}: must not be in the future")
    return value


def listed_file_keys(access: Mapping[str, Any]) -> tuple[str, ...]:
    """Return the file keys that an `access` block lists.

    Args:
        access: A validated `access` block.

    Returns:
        The titles of `files` for `attachments` and `data_gouv`, `(member,)` for `archive` and
        `(file_name,)` for `url_file`.

    Raises:
        ManifestError: If the kind lists no file keys (`records`, `manual`).
    """
    kind = access["kind"]
    if kind in ("attachments", "data_gouv"):
        return tuple(access["files"])
    if kind == "archive":
        return (access["member"],)
    if kind == "url_file":
        return (access["file_name"],)
    raise ManifestError(f"the kind {kind!r} lists no file keys")


def _access(value: Any, path: Path) -> dict[str, Any]:
    access = check_mapping(value, "access", path)
    kind = access.get("kind")
    if kind not in ACCESS_KINDS:
        raise ManifestError(
            f"{path.name}: access.kind: must be one of {', '.join(ACCESS_KINDS)}, got {kind!r}"
        )
    required = ACCESS_KINDS[kind]
    check_keys(
        {key: item for key, item in access.items() if key != "kind"},
        required,
        ACCESS_OPTIONAL.get(kind, ()),
        "access",
        path,
    )
    for key in required:
        if key in ("files", "series"):
            check_text_list(access[key], f"access.{key}", path)
        else:
            check_text(access[key], f"access.{key}", path)
    if kind == "url_file":
        _url_file(access, path)
    if "periods" in access:
        _periods(access, path)
    if kind == "manual":
        manual_file_name(access["download_url"], path.name)
    return access


def _url_file(access: dict[str, Any], path: Path) -> None:
    name = access["file_name"]
    if not is_file_name(name):
        raise ManifestError(f"{path.name}: access.file_name: must be a file name, not a path")
    if "canonical" in access:
        form = check_text(access["canonical"], "access.canonical", path)
        if form not in FORMS:
            raise ManifestError(
                f"{path.name}: access.canonical: must be one of {', '.join(FORMS)}, got {form!r}"
            )


def _periods(access: dict[str, Any], path: Path) -> None:
    forms = check_mapping(access["periods"], "access.periods", path)
    try:
        keys = listed_file_keys(access)
    except ManifestError as error:
        raise ManifestError(f"{path.name}: access.periods: {error}") from error
    for key, name in forms.items():
        if key not in keys:
            raise ManifestError(f"{path.name}: access.periods.{key}: must be a file of the source")
        form = check_text(name, f"access.periods.{key}", path)
        if form not in PERIOD_FORMS:
            raise ManifestError(
                f"{path.name}: access.periods.{key}: must be one of {', '.join(PERIOD_FORMS)}, "
                f"got {form!r}"
            )


def _licence(value: Any, path: Path) -> Licence:
    data = check_mapping(value, "licence", path)
    check_keys(data, _LICENCE_REQUIRED, _LICENCE_OPTIONAL, "licence", path)
    name = check_text(data["name"], "licence.name", path)
    basis = data.get("basis")
    decision = data.get("decision")
    notice = data.get("notice")
    if is_not_declared(name):
        for key in _LICENCE_BASIS:
            if key not in data:
                raise ManifestError(
                    f"{path.name}: licence.{key}: missing; a source with no declared licence "
                    "needs the basis of reuse and the decision that allows it"
                )
    return Licence(
        name=name,
        url=check_text(data["url"], "licence.url", path),
        read_on=_date(data["read_on"], "licence.read_on", path),
        basis=None if basis is None else check_text(basis, "licence.basis", path),
        decision=None if decision is None else check_text(decision, "licence.decision", path),
        notice=None if notice is None else check_text(notice, "licence.notice", path),
    )


def _last_update(value: Any, path: Path) -> LastUpdate | None:
    if value is None:
        return None
    data = check_mapping(value, "last_update", path)
    check_keys(data, _LAST_UPDATE, _LAST_UPDATE_OPTIONAL, "last_update", path)
    date = _date(data["date"], "last_update.date", path)
    read_on = _date(data["read_on"], "last_update.read_on", path)
    if date > read_on:
        raise ManifestError(f"{path.name}: last_update.date: must not be after its read_on date")
    files = check_mapping(data["files"], "last_update.files", path)
    if not files:
        raise ManifestError(f"{path.name}: last_update.files: must not be empty")
    series = check_mapping(data.get("series_sha256", {}), "last_update.series_sha256", path)
    for field_name, mapping in (("files", files), ("series_sha256", series)):
        for key, digest in mapping.items():
            if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
                raise ManifestError(
                    f"{path.name}: last_update.{field_name}.{key}: must be a SHA-256 in "
                    "lowercase hexadecimal"
                )
    for key in series:
        if key not in files:
            raise ManifestError(
                f"{path.name}: last_update.series_sha256.{key}: must be a key of last_update.files"
            )
    through = check_mapping(data.get("through", {}), "last_update.through", path)
    for key, period in through.items():
        check_text(period, f"last_update.through.{key}", path)
    return LastUpdate(
        date=date,
        url=check_text(data["url"], "last_update.url", path),
        where=check_text(data["where"], "last_update.where", path),
        read_on=read_on,
        files=dict(files),
        series_sha256=dict(series),
        through=dict(through),
    )


def _check_periods_pins(access: dict[str, Any], last_update: LastUpdate, path: Path) -> None:
    """Check `last_update.through` and the series checksums against the forms of `access`."""
    forms: dict[str, str] = access.get("periods", {})
    for key, period in last_update.through.items():
        if key not in forms:
            raise ManifestError(
                f"{path.name}: last_update.through.{key}: allowed only for a file that names a "
                "form in access.periods"
            )
        try:
            PERIOD_FORMS[forms[key]].check_period(period)
        except PeriodFormError as error:
            raise ManifestError(f"{path.name}: last_update.through.{key}: {error}") from error
    if access["kind"] != "archive" and any(key not in forms for key in last_update.series_sha256):
        raise ManifestError(
            f"{path.name}: last_update.series_sha256: allowed only for a source of kind archive "
            "or for a file that names a form in access.periods"
        )


def _source(path: Path) -> Source:
    data = read_mapping(path)
    check_keys(data, _FIELDS, (), "", path)
    source_id = check_text(data["id"], "id", path)
    if source_id != path.stem:
        raise ManifestError(f"{path.name}: id: {source_id!r} must equal the file name")
    status = check_text(data["status"], "status", path)
    if status not in STATUSES:
        raise ManifestError(f"{path.name}: status: must be one of {', '.join(STATUSES)}")
    first_year, last_year = check_years(data["years"], "years", path)
    access = _access(data["access"], path)
    last_update = _last_update(data["last_update"], path)
    if last_update is not None:
        _check_periods_pins(access, last_update, path)
    return Source(
        id=source_id,
        title=check_text(data["title"], "title", path),
        producer=check_text(data["producer"], "producer", path),
        access=access,
        licence=_licence(data["licence"], path),
        last_update=last_update,
        grain=check_text(data["grain"], "grain", path),
        first_year=first_year,
        last_year=last_year,
        format=check_text(data["format"], "format", path),
        encoding=check_text(data["encoding"], "encoding", path),
        generation=check_text(data["generation"], "generation", path),
        traps=check_text_list(data["traps"], "traps", path),
        status=status,
        verified_on=_date(data["verified_on"], "verified_on", path),
    )


def load_source(path: Path) -> Source:
    """Read and validate one manifest file.

    Args:
        path: The YAML file. Its name without the extension must equal the `id` field.

    Returns:
        The validated source.

    Raises:
        ManifestError: If the file is not valid YAML or breaks a rule. The message starts
            with the file name and names the field.
    """
    try:
        return _source(path)
    except YamlFileError as error:
        raise ManifestError(str(error)) from error


def load_manifest(directory: Path = MANIFEST_DIR) -> dict[str, Source]:
    """Read and validate every `*.yaml` file of a folder.

    Args:
        directory: The folder of the manifest files.

    Returns:
        The sources by id, in the order of the file names.

    Raises:
        ManifestError: If a file is not valid, with the file name and the field.
    """
    return {source.id: source for source in map(load_source, sorted(directory.glob("*.yaml")))}
