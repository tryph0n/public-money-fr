"""Stop a publish whose date of last update may be stale.

The card prints, for each input, the date of last update that the producer states, read from
the manifest field `last_update`. A person reads that date at `last_update.url` for the files
that were pinned at the time, and records the SHA-256 of those files in `last_update.files`.
When a pinned file changes afterwards (a new checksum in the lockfile, or a new `sha256` in
the manifest for a manual file), the producer may have changed the date with it, so the
publish stops until the date is read again.

For a file of a source of kind `archive`, the field `last_update.series_sha256` can give the
checksum of the selected series of the file (`core/fetch/series.py`); for a file that names a
form in `access.periods`, it gives the checksum of its periods up to `last_update.through`
(`core/sources/periods.py`). The check then compares that value with `series_sha256` of the
lockfile entry and not the checksum of the whole file, because the date is true for the data
that the project reads as long as those lines or periods do not change; a lockfile entry with no
`series_sha256` counts as changed.

The check compares checksums, never dates: `retrieved_on` of the lockfile is the day of the
first fetch too, and a date that a portal gives can be false. A source with no lockfile entry
is skipped with a warning, because nothing is pinned for it yet.
"""

import logging
from collections.abc import Iterable, Mapping

from core.fetch.adapters import file_keys
from core.fetch.lockfile import LockedFile, Lockfile
from core.publish.errors import PublishStop
from core.sources.manifest import FilePeriods, LastUpdate, Source, file_periods

logger = logging.getLogger(__name__)


class StaleDateError(PublishStop):
    """The pinned checksums of a source do not match its date of last update."""


def current_checksums(source: Source, lock: Lockfile) -> dict[str, str] | None:
    """Return the SHA-256 that each file of a source has now.

    Args:
        source: The source.
        lock: The lockfile.

    Returns:
        A mapping from file key to checksum, taken from the manifest `sha256` for a manual file
        and from the lockfile for any other file; None if the lockfile has no entry for the
        source.
    """
    if source.access["kind"] == "manual":
        return {key: source.access["sha256"] for key in file_keys(source)}
    entries = lock.entries.get(source.id)
    if entries is None:
        return None
    return {key: entry.sha256 for key, entry in entries.items()}


def _change(
    key: str,
    pinned: Mapping[str, str],
    now: Mapping[str, str],
    series: Mapping[str, str],
    entries: Mapping[str, LockedFile],
    periods: FilePeriods | None,
) -> tuple[str, bool] | None:
    """Describe the change of a pinned file, by its series checksum when the date records one.

    For a file read by periods (`periods`), the messages name its form and `through` where a file
    of a source of kind `archive` gets `access.series`.

    Returns:
        None if the file did not change; else the cause for the message and whether the person
        must run the fetch again, because the lockfile has no series checksum for the file.
    """
    covers = "selected series" if periods is None else periods.covers
    settings = "access.series" if periods is None else "access.periods, last_update.through"
    if key not in series:
        return (f"changed: {key}", False) if pinned[key] != now[key] else None
    value = entries[key].series_sha256
    if value == series[key]:
        return None
    if value is None:
        if pinned[key] == now[key]:
            return f"no series checksum: {key}, the lockfile has none for it", True
        return (
            f"changed: {key}, the lockfile has no series checksum, so nobody can tell if its "
            f"{covers} changed",
            True,
        )
    if pinned[key] == now[key]:
        return (
            f"changed: {key}, the file matches last_update.files but its series checksum in the "
            f"lockfile does not match last_update.series_sha256 (check {settings} and "
            "last_update.series_sha256)",
            False,
        )
    return f"changed: {key}, the file and its {covers}", False


def _message(
    source_id: str,
    update: LastUpdate,
    details: list[str],
    fetch: bool,
    read: bool,
    by_periods: bool,
) -> str:
    """Write the message for one source: what does not match, then what to do.

    Args:
        source_id: The source.
        update: Its `last_update`.
        details: The cause for each file.
        fetch: Whether a cause asks for a new fetch (the lockfile has no series checksum).
        read: Whether another cause asks to read the date again.
        by_periods: Whether the source has a file read by periods, so that the advice names
            `access.periods` and `last_update.through` and not `access.series`.
    """
    text = (
        f"{source_id}: the pinned checksums do not match the date of last update read on "
        f"{update.read_on.isoformat()} ({'; '.join(details)})."
    )
    if fetch:
        text += (
            f" Run `uv run python -m core fetch {source_id}` so that the lockfile gets the series "
            "checksum of the file, and commit it; "
        )
        if by_periods:
            text += (
                "if the fetch warns that it writes no period checksum, check access.periods, "
                "last_update.through and the file."
            )
        else:
            text += (
                "if the fetch warns that a listed series is missing from the file, check "
                "access.series and the file."
            )
    if read:
        fields = (
            "date, where, read_on, files"
            + (", series_sha256" if update.series_sha256 else "")
            + (", through" if update.through else "")
        )
        text += (
            f" Read the date again at {update.url}, update last_update in the manifest ({fields}) "
            "and commit it with the new lockfile in one pull request."
        )
    return text + " Nothing was uploaded."


def check_last_update(
    source_ids: Iterable[str], manifest: Mapping[str, Source], lock: Lockfile
) -> None:
    """Refuse a source whose pinned checksums do not match its date of last update.

    Args:
        source_ids: The sources that the publish uses.
        manifest: The sources by id.
        lock: The lockfile.

    Raises:
        StaleDateError: If a file differs from `last_update.files` (from `last_update.series_sha256`
            for a file that has a value there), is new, or is gone. The message names the source,
            the files, the cause of each and, when the date must be read again,
            `last_update.url`.
    """
    problems = []
    for source_id in source_ids:
        source = manifest[source_id]
        if source.last_update is None:
            continue
        now = current_checksums(source, lock)
        if now is None:
            logger.warning("%s: not in the lockfile, its last update is not checked", source_id)
            continue
        pinned = source.last_update.files
        series = source.last_update.series_sha256
        entries = lock.entries.get(source_id, {})
        causes = [
            cause
            for key in sorted(now)
            if key in pinned
            and (cause := _change(key, pinned, now, series, entries, file_periods(source, key)))
            is not None
        ]
        details = [text for text, _ in causes]
        details += [f"new: {key}" for key in sorted(now) if key not in pinned]
        details += [f"gone: {key}" for key in sorted(pinned) if key not in now]
        if details:
            fetches = sum(needs_fetch for _, needs_fetch in causes)
            problems.append(
                _message(
                    source_id,
                    source.last_update,
                    details,
                    fetches > 0,
                    read=len(details) > fetches,
                    by_periods=any(file_periods(source, key) is not None for key in now),
                )
            )
    if problems:
        raise StaleDateError("\n".join(problems))
