"""Fetch the sources of the manifest into the raw cache and pin them in the lockfile.

Files go under `<raw_dir>/<source id>/`. A file that the lockfile lists, and whose bytes still
match, is never fetched again. The offline mode uses the cache only. A file that a host will
not serve (kind `manual`) is placed by hand and checked against the checksum of the manifest.
"""

import dataclasses
import enum
import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from core.fetch import adapters
from core.fetch.host_limit import HostLimit
from core.fetch.http import FetchError, HostUnavailableError, HttpClient, OfflineError
from core.fetch.lockfile import LockedFile, Lockfile, sha256_of, today_iso
from core.fetch.series import series_checksum
from core.json_file import JsonFileError, read_object
from core.sources.manifest import FilePeriods, Source, file_periods
from core.sources.periods import PeriodFormError

logger = logging.getLogger(__name__)

DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_MANUAL_DIR = Path("data/manual")
DEFAULT_LOCK_PATH = Path("sources.lock.json")


class Origin(enum.StrEnum):
    """Where a file of one `fetch` run came from."""

    DOWNLOADED = "downloaded"
    COPIED = "copied"
    CACHED = "cached"


@dataclass(frozen=True)
class FetchedFile:
    """One file of the raw cache."""

    source_id: str
    key: str
    path: Path
    size: int
    sha256: str
    #: Downloaded or copied from the manual folder by this run (stored), or already in the cache.
    origin: Origin


@dataclass(frozen=True)
class UnavailableSource:
    """A source that `fetch_all` could not download because its host was unavailable.

    `limit` is the answer of a host that limits the rate of requests or asks to wait, and None for
    a host that did not answer. A row of the list of unavailable sources holds these fields.
    """

    host: str
    source: str
    url: str
    limit: HostLimit | None


def write_unavailable(path: Path, items: Iterable[UnavailableSource]) -> None:
    """Write the list of unavailable sources as JSON, sorted by source.

    Args:
        path: The file to write; its folder is created.
        items: The unavailable sources, possibly none.
    """
    rows = [dataclasses.asdict(item) for item in sorted(items, key=lambda item: item.source)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"unavailable": rows}, sort_keys=True, indent=2) + "\n")


class UnavailableListError(ValueError):
    """A list of unavailable sources cannot be used; the message names the file."""


def _limit_of(row: dict[str, object], path: Path) -> HostLimit | None:
    """Return the `limit` of a row; a row without that key is refused.

    Else a host that limits the rate of requests would pass for one that did not answer.
    """
    match row:
        case {"limit": None}:
            return None
        case {"limit": {"status": int(status), "retry_after": str() | None as retry_after}}:
            return HostLimit(status, retry_after)
    raise UnavailableListError(
        f"{path}: the 'limit' of a row of 'unavailable' is not null or an object with a number "
        "'status' and a 'retry_after'"
    )


def unavailable_sources(rows: object, path: Path) -> list[UnavailableSource]:
    """Check the rows of a list of unavailable sources and return them.

    The rows are the value of the key `unavailable` of the file of `write_unavailable`, or of the
    report of the pin check, whose rows hold more fields.

    Args:
        rows: The value of the key `unavailable`.
        path: The file that holds it, for the messages.

    Returns:
        One item for each row, in the order of the rows.

    Raises:
        UnavailableListError: If the value is not a list, or a row is not an object whose
            `host`, `source` and `url` are texts and whose `limit` is null or a limit.
    """
    if not isinstance(rows, list):
        raise UnavailableListError(f"{path}: the value of 'unavailable' is not a list")
    items: list[UnavailableSource] = []
    for row in rows:
        if not isinstance(row, dict) or not all(
            isinstance(row.get(name), str) for name in ("host", "source", "url")
        ):
            raise UnavailableListError(
                f"{path}: a row of 'unavailable' is not an object with a text 'host', 'source' "
                "and 'url'"
            )
        items.append(
            UnavailableSource(row["host"], row["source"], row["url"], _limit_of(row, path))
        )
    return items


def read_unavailable(path: Path) -> list[UnavailableSource]:
    """Read the file of `write_unavailable`.

    Args:
        path: The file.

    Returns:
        The unavailable sources, possibly none.

    Raises:
        UnavailableListError: If the file is missing or unreadable, is not JSON, has no key
            `unavailable`, or that key does not have the form of `write_unavailable`.
    """
    try:
        data = read_object(path, "unavailable")
    except JsonFileError as error:
        raise UnavailableListError(str(error)) from error
    return unavailable_sources(data["unavailable"], path)


class Fetcher:
    """Fill the raw cache and keep the lockfile."""

    def __init__(
        self,
        *,
        raw_dir: Path = DEFAULT_RAW_DIR,
        manual_dir: Path = DEFAULT_MANUAL_DIR,
        lock_path: Path = DEFAULT_LOCK_PATH,
        client: HttpClient | None = None,
        offline: bool = False,
        force: bool = False,
        skip_manual: bool = False,
        base_urls: dict[str, str] | None = None,
        today: Callable[[], str] | None = None,
    ) -> None:
        """Set the folders and the mode.

        Args:
            raw_dir: The raw cache, one folder per source id.
            manual_dir: Where files fetched by hand wait; searched for a `manual` source.
            lock_path: The lockfile.
            client: The HTTP client; a default one if omitted.
            offline: Use the cache only; a missing file is an error and nothing is fetched.
            force: Fetch again the files that the cache already has.
            skip_manual: Skip the sources of kind `manual` with a notice, for a machine that
                has no copy of such a file; their lockfile entries stay as they are.
            base_urls: Base URL of a portal by portal name; see `adapters.download`.
            today: Gives the retrieval date; tests replace it.
        """
        self.raw_dir = raw_dir
        self.manual_dir = manual_dir
        self.lock_path = lock_path
        self.client = client if client is not None else HttpClient()
        self.offline = offline
        self.force = force
        self.skip_manual = skip_manual
        self._base_urls = base_urls if base_urls is not None else adapters.DEFAULT_BASE_URLS
        self._today = today if today is not None else today_iso
        self.lock = Lockfile.load(lock_path)
        #: The sources that `fetch_all` skipped because their host was unavailable.
        self.unavailable: list[UnavailableSource] = []

    def fetch_all(self, sources: Iterable[Source]) -> list[FetchedFile]:
        """Fetch several sources and save the lockfile after each one.

        A source whose host did not answer or limits the rate of requests
        (`HostUnavailableError`) is logged as an error, added to `unavailable` and skipped: none
        of its files is stored and its lockfile entries stay as they are. The fetch goes on with
        the other sources.

        Args:
            sources: The sources.

        Returns:
            The files of the sources that were fetched.

        Raises:
            FetchError: At the first source that fails for another reason; the lockfile keeps
                the sources that were done.
        """
        results: list[FetchedFile] = []
        for source in sources:
            try:
                results.extend(self.fetch(source))
            except HostUnavailableError as error:
                logger.error("%s (source %s is unavailable)", error, source.id)
                self.unavailable.append(
                    UnavailableSource(error.host, source.id, error.url, error.limit)
                )
        return results

    def fetch(self, source: Source) -> list[FetchedFile]:
        """Make sure every file of a source is in the cache and in the lockfile.

        Args:
            source: The source.

        Returns:
            One entry per file, in the order of the manifest; none for a skipped manual source.

        Raises:
            OfflineError: In offline mode, if a file is not in the cache.
            HostUnavailableError: If a host does not answer or limits the rate of requests;
                nothing of the source is stored.
            RefusalError: If a host refuses; the message names the host.
            FetchError: On any other failure, or if a manual file does not match its checksum.
        """
        if self.skip_manual and source.access["kind"] == "manual":
            logger.warning(
                "%s: manual source skipped, no copy of its file on this machine", source.id
            )
            return []
        keys = adapters.file_keys(source)
        locked = self.lock.entries.get(source.id, {})
        cached: dict[str, LockedFile] = {}
        if not self.force:
            for key in keys:
                found = self._cached_entry(source, key, locked)
                if found is not None:
                    cached[key] = found
        missing = [key for key in keys if key not in cached]
        fresh: dict[str, tuple[str, bytes]] = {}
        manual = source.access["kind"] == "manual"
        if missing and self.offline and not manual:
            names = ", ".join(missing)
            raise OfflineError(f"{source.id}: offline mode, not in the cache: {names}")
        if missing and not manual:
            fresh = adapters.download(source, missing, self.client, self._base_urls)
        entries: dict[str, LockedFile] = {}
        results: list[FetchedFile] = []
        for key in keys:
            if key in fresh:
                name, data = fresh[key]
                entry, path = self._store(source, key, name, data, locked.get(key))
                entry = self._with_series(source, key, entry, data)
                origin = Origin.DOWNLOADED
            elif manual and key in missing:
                entry, path = self._register_manual(source, key, locked.get(key))
                origin = Origin.COPIED
            else:
                entry = cached[key]
                path = self.raw_dir / source.id / entry.path
                origin = Origin.CACHED
            entries[key] = entry
            results.append(FetchedFile(source.id, key, path, entry.size, entry.sha256, origin))
        self.lock.entries[source.id] = entries
        self.lock.save(self.lock_path)
        return results

    def _cached_entry(
        self, source: Source, key: str, locked: dict[str, LockedFile]
    ) -> LockedFile | None:
        """Return the entry of a cached file whose bytes match the lockfile, or None."""
        entry = locked.get(key)
        if entry is None:
            return None
        if source.access["kind"] == "manual" and entry.sha256 != source.access["sha256"]:
            return None
        path = self.raw_dir / source.id / entry.path
        if not path.is_file() or path.stat().st_size != entry.size:
            return None
        try:
            data = path.read_bytes()
        except OSError as error:
            logger.warning("%s: %s cannot be read (%s)", source.id, entry.path, error.strerror)
            return None
        if sha256_of(data) != entry.sha256:
            logger.warning("%s: %s does not match the lockfile", source.id, entry.path)
            return None
        return self._with_series(source, key, entry, data)

    def _with_periods(
        self, source: Source, key: str, entry: LockedFile, data: bytes, periods: FilePeriods
    ) -> LockedFile:
        """Give an entry of a file read by periods the checksum of its periods up to `through`.

        The fetch writes no value, and logs a warning that names the source, the file and the
        reason, when the manifest gives no `through` or the form cannot read the file: the
        pin check then compares the SHA-256 alone, and the publish stops while
        `last_update.series_sha256` names the file (docs/develop.md, section "Changed pins and
        the series checksum").
        """
        checksum = None
        try:
            if periods.through is None:
                raise PeriodFormError("last_update.through gives no period for this file")
            checksum = periods.form.checksum(data, periods.through)
        except PeriodFormError as error:
            logger.warning(
                "%s: %s: no period checksum is written (form %s): %s",
                source.id,
                key,
                periods.form_name,
                error,
            )
        return dataclasses.replace(entry, series_sha256=checksum)

    def _with_series(self, source: Source, key: str, entry: LockedFile, data: bytes) -> LockedFile:
        """Give an entry its series checksum: of the periods read or of the selected series."""
        periods = file_periods(source, key)
        if periods is not None:
            return self._with_periods(source, key, entry, data, periods)
        if source.access["kind"] != "archive":
            return entry
        checksum, missing = series_checksum(data, source.access["series"])
        if missing:
            logger.warning(
                "%s: %s has no line for the series %s; no series checksum is written for it, so "
                "check access.series and the file",
                source.id,
                entry.path,
                ", ".join(missing),
            )
        return dataclasses.replace(entry, series_sha256=checksum)

    def _store(
        self, source: Source, key: str, name: str, data: bytes, old: LockedFile | None
    ) -> tuple[LockedFile, Path]:
        path = self.raw_dir / source.id / name
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".part")
        temporary.write_bytes(data)
        temporary.replace(path)
        digest = sha256_of(data)
        if old is not None and old.sha256 != digest:
            logger.warning("%s: %s changed upstream since the lockfile", source.id, key)
        retrieved_on = (
            old.retrieved_on if old is not None and old.sha256 == digest else self._today()
        )
        logger.info("%s: stored %s (%d bytes)", source.id, name, len(data))
        return LockedFile(name, len(data), digest, retrieved_on), path

    def _register_manual(
        self, source: Source, key: str, old: LockedFile | None
    ) -> tuple[LockedFile, Path]:
        placed = self.raw_dir / source.id / key
        copy_error: FetchError | None = None
        if placed.is_file():
            try:
                data = placed.read_bytes()
                adapters.check_manual_file(source, placed, data)
            except OSError as error:
                copy_error = FetchError(f"{source.id}: {placed} cannot be read ({error.strerror})")
            except FetchError as error:
                copy_error = error
            else:
                return self._store(source, key, key, data, old)
        found = adapters.find_manual_file(self.manual_dir, key, source.id)
        if found is not None:
            adapters.check_manual_file(source, found.path, found.data)
            return self._store(source, key, key, found.data, old)
        if copy_error is not None:
            raise FetchError(
                f"{copy_error}; put the file that the manifest pins in {self.manual_dir} "
                f"(any subfolder) or in place of {placed}"
            ) from copy_error
        raise FetchError(
            f"{source.id}: file placed by hand is missing: put {key} in {self.manual_dir} "
            f"(any subfolder) or in {placed.parent} "
            f"(download page: {source.access['page_url']})"
        )
