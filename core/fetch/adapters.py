"""One adapter per access kind of the source manifest.

An adapter turns the `access` block of a source into downloads. Dataset ids, portal names and
file URLs come from the manifest; this module knows only the shape of each portal API.
"""

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from core.fetch.http import EmptyBodyError, FetchError, HttpClient, host_of
from core.fetch.lockfile import sha256_of
from core.sources import canonical
from core.sources.manifest import Source, is_file_name, manual_file_name

#: Name of the data.gouv.fr API in `base_urls`; the manifest gives no portal for this kind.
DATA_GOUV = "data.gouv.fr"

#: Where a portal API lives when the caller gives no other base URL. An Opendatasoft portal
#: is `https://<portal>`, with the portal name taken from the manifest.
DEFAULT_BASE_URLS = {DATA_GOUV: "https://www.data.gouv.fr"}

#: Key and file name of the records export, which has no name in the manifest.
RECORDS_KEY = "records"
RECORDS_FILE = "records.json"


def manual_name(source: Source) -> str:
    """Return the file name of a file placed by hand.

    Args:
        source: A source of kind `manual`.

    Returns:
        The `filename` parameter of the download URL, else the last part of its path.

    Raises:
        ManifestError: If that name is not a plain file name. The message names the source.
    """
    return manual_file_name(source.access["download_url"], f"source {source.id}")


class ManualFileError(FetchError):
    """The path found under the expected name in the manual folder cannot be read."""


@dataclass(frozen=True)
class ManualFile:
    """A file found in the manual folder, with its bytes."""

    path: Path
    data: bytes


def find_manual_file(manual_dir: Path, name: str, source_id: str) -> ManualFile | None:
    """Search the manual folder and its subfolders for a file name and read the first path.

    Args:
        manual_dir: The folder where the owner puts the files placed by hand.
        name: The expected file name (see `manual_name`).
        source_id: Id of the source, named in the error.

    Returns:
        The first path in sorted order with its bytes, or None if no path has that name.

    Raises:
        ManualFileError: If the path found cannot be read, for example a broken link.
    """
    found = sorted(manual_dir.rglob(name)) if manual_dir.is_dir() else []
    if not found:
        return None
    try:
        return ManualFile(found[0], found[0].read_bytes())
    except OSError as error:
        raise ManualFileError(
            f"{source_id}: {found[0]} cannot be read ({error.strerror}); "
            f"put the file there under the name {name}, or fix the link"
        ) from error


def check_manual_file(source: Source, path: Path, data: bytes) -> None:
    """Check that the bytes of a file placed by hand are the file that the manifest pins.

    Args:
        source: The manual source.
        path: Where the file is, named in the error.
        data: The bytes of the file.

    Raises:
        ManualFileError: If the file is empty, or its SHA-256 is not the one of the manifest.
    """
    if not data:
        raise ManualFileError(f"{source.id}: {path} is a zero-byte file")
    digest = sha256_of(data)
    if digest != source.access["sha256"]:
        raise ManualFileError(
            f"{source.id}: {path} has SHA-256 {digest}, the manifest pins {source.access['sha256']}"
        )


def file_keys(source: Source) -> tuple[str, ...]:
    """Return the keys of the files of a source, without any network call.

    A key is the name that the manifest gives the file: the title for an attachment or a
    data.gouv.fr resource, the member for an archive, the file name for a manual file or a file
    at a URL.

    Args:
        source: Any source.

    Returns:
        The keys, in the order of the manifest.
    """
    kind = source.access["kind"]
    if kind == "records":
        return (RECORDS_KEY,)
    if kind in ("attachments", "data_gouv"):
        return tuple(source.access["files"])
    if kind == "archive":
        return (source.access["member"],)
    if kind == "url_file":
        return (source.access["file_name"],)
    return (manual_name(source),)


def _base(portal: str, base_urls: dict[str, str]) -> str:
    return base_urls.get(portal, f"https://{portal}").rstrip("/")


def _json(client: HttpClient, url: str) -> Any:
    try:
        return json.loads(client.get(url))
    except json.JSONDecodeError as error:
        raise FetchError(f"{host_of(url)}: the answer is not JSON: {url}") from error


def _safe_name(name: str, url: str) -> str:
    if not is_file_name(name):
        raise FetchError(f"{host_of(url)}: unsafe file name {name!r} from {url}")
    return name


def canonical_records(data: bytes, url: str) -> bytes:
    """Return a records export in a fixed form: sorted fields, sorted records, compact JSON.

    The portal gives no order, so two exports of the same records can differ in their bytes.
    The form depends only on the records, so the SHA-256 changes only when the data changes.

    Args:
        data: The JSON export, a list of objects.
        url: Where it came from, for the error message.

    Returns:
        The UTF-8 bytes of the records, each with its fields sorted, the records sorted by
        their own text.

    Raises:
        FetchError: If the export is not a JSON list.
    """
    try:
        records = json.loads(data)
    except json.JSONDecodeError as error:
        raise FetchError(f"{host_of(url)}: the export is not JSON: {url}") from error
    if not isinstance(records, list):
        raise FetchError(f"{host_of(url)}: the export is not a list of records: {url}")
    lines = sorted(
        json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        for record in records
    )
    return f"[{','.join(lines)}]".encode()


def _records(
    source: Source, client: HttpClient, base_urls: dict[str, str]
) -> dict[str, tuple[str, bytes]]:
    base = _base(source.access["portal"], base_urls)
    dataset = quote(source.access["dataset_id"])
    url = f"{base}/api/explore/v2.1/catalog/datasets/{dataset}/exports/json"
    return {RECORDS_KEY: (RECORDS_FILE, canonical_records(client.get(url), url))}


def _attachments(
    source: Source, keys: list[str], client: HttpClient, base_urls: dict[str, str]
) -> dict[str, tuple[str, bytes]]:
    base = _base(source.access["portal"], base_urls)
    listing_url = (
        f"{base}/api/explore/v2.1/catalog/datasets/{quote(source.access['dataset_id'])}/attachments"
    )
    listed = _json(client, listing_url).get("attachments", [])
    by_title = {item["metas"]["title"]: item["href"] for item in listed}
    found: dict[str, tuple[str, bytes]] = {}
    for title in keys:
        if title not in by_title:
            raise FetchError(f"{host_of(listing_url)}: no attachment titled {title!r}")
        found[title] = (_safe_name(title, listing_url), client.get(by_title[title]))
    return found


def _data_gouv(
    source: Source, keys: list[str], client: HttpClient, base_urls: dict[str, str]
) -> dict[str, tuple[str, bytes]]:
    base = _base(DATA_GOUV, base_urls)
    dataset_url = f"{base}/api/1/datasets/{quote(source.access['dataset_id'])}/"
    resources = _json(client, dataset_url).get("resources", [])
    by_title: dict[str, list[str]] = {}
    for resource in resources:
        by_title.setdefault(resource["title"], []).append(resource["url"])
    found: dict[str, tuple[str, bytes]] = {}
    for title in keys:
        urls = by_title.get(title, [])
        if len(urls) != 1:
            raise FetchError(
                f"{host_of(dataset_url)}: {len(urls)} resources titled {title!r}, expected one"
            )
        name = unquote(PurePosixPath(urlsplit(urls[0]).path).name)
        found[title] = (_safe_name(name, urls[0]), client.get(urls[0]))
    return found


def _archive(source: Source, client: HttpClient) -> dict[str, tuple[str, bytes]]:
    url = source.access["download_url"]
    member = source.access["member"]
    try:
        with zipfile.ZipFile(io.BytesIO(client.get(url))) as archive:
            data = archive.read(member)
    except zipfile.BadZipFile as error:
        raise FetchError(f"{host_of(url)}: not a zip file: {url}") from error
    except KeyError as error:
        raise FetchError(f"{host_of(url)}: no member {member!r} in the archive {url}") from error
    if not data:
        raise EmptyBodyError(f"{host_of(url)}: zero-byte member {member!r} in {url}")
    return {member: (_safe_name(member, url), data)}


def _url_file(source: Source, client: HttpClient) -> dict[str, tuple[str, bytes]]:
    url = source.access["download_url"]
    name = source.access["file_name"]
    data = client.get(url)
    form = source.access.get("canonical")
    if form is not None:
        try:
            data = canonical.FORMS[form](data)
        except canonical.CanonicalFormError as error:
            raise FetchError(f"{host_of(url)}: {error}: {url}") from error
    return {name: (_safe_name(name, url), data)}


def download(
    source: Source,
    keys: list[str],
    client: HttpClient,
    base_urls: dict[str, str] = DEFAULT_BASE_URLS,
) -> dict[str, tuple[str, bytes]]:
    """Download some files of a source.

    Args:
        source: A source of kind `records`, `attachments`, `data_gouv`, `archive` or `url_file`.
        keys: The keys to download, taken from `file_keys`.
        client: The HTTP client.
        base_urls: Base URL of a portal by portal name (and of data.gouv.fr by `DATA_GOUV`).
            A portal that is not listed is `https://<portal>`.

    Returns:
        For each key, the file name to store and the bytes.

    Raises:
        FetchError: If a file cannot be found or is not what the manifest says.
        RefusalError: If a host refuses.
        HostUnavailableError: If a host does not answer.
    """
    kind = source.access["kind"]
    if kind == "records":
        return _records(source, client, base_urls)
    if kind == "attachments":
        return _attachments(source, keys, client, base_urls)
    if kind == "data_gouv":
        return _data_gouv(source, keys, client, base_urls)
    if kind == "archive":
        return _archive(source, client)
    if kind == "url_file":
        return _url_file(source, client)
    raise FetchError(f"{source.id}: kind {kind!r} cannot be downloaded")
