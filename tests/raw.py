"""Skip a full-file test unless the raw files that it reads are the pinned ones.

A full-file test compares values measured on the pinned file. A file that changed upstream is
tested again only when `last_update.files` of its source holds the SHA-256 of the new file (a pull
request that pins the new file in the lockfile alone leaves the test skipped), so until then the
test skips: it names the source and the file in its reason, and `pytest -rs` lists it.
"""

import functools
from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

from core.fetch.fetcher import DEFAULT_LOCK_PATH, DEFAULT_MANUAL_DIR, DEFAULT_RAW_DIR
from core.fetch.lockfile import Lockfile, sha256_of
from core.sources.manifest import Source, load_manifest
from core.tables.manual import raw_files

RAW = DEFAULT_RAW_DIR
LOCK = DEFAULT_LOCK_PATH


@functools.cache
def _manifest() -> Mapping[str, Source]:
    return load_manifest()


@functools.cache
def _digest(path: Path) -> str:
    """Return the SHA-256 of a file, read once for the whole run."""
    return sha256_of(path.read_bytes())


@functools.cache
def _lock() -> Lockfile:
    return Lockfile.load(LOCK)


def _files_of(name: str, raw_dir: Path, lock: Lockfile) -> list[Path]:
    """List the files that a test reads for a name: the file, or each file of a source.

    A source gives the files of its folder and the files that the lockfile lists for it, so a
    file that the cache lacks is found.
    """
    if "/" in name:
        return [raw_dir / name]
    folder = raw_dir / name
    found = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    found |= {entry.path for entry in lock.entries.get(name, {}).values()}
    return [folder / file_name for file_name in sorted(found)]


def unpinned_reason(
    names: tuple[str, ...], raw_dir: Path, manifest: Mapping[str, Source], lock: Lockfile
) -> str | None:
    """Say why a test cannot run on the raw files, or give None when each one is pinned.

    Args:
        names: Each path below `raw_dir` that the test reads: a source id for each file of the
            source, or `<source id>/<file name>` for one file.
        raw_dir: The raw cache.
        manifest: The sources by id.
        lock: The lockfile, for the files of a source.

    Returns:
        The reason, naming the source and the file, for the first file that is missing, of a source
        with no `last_update`, or whose SHA-256 is not one of `last_update.files`; else None.
    """
    for name in names:
        source_id = name.split("/", 1)[0]
        files = _files_of(name, raw_dir, lock)
        if not files:
            return f"{source_id}: no file in the raw cache"
        for path in files:
            where = f"{source_id}: {path.name}"
            source = manifest.get(source_id)
            if not path.is_file():
                return f"{where} is not in the raw cache"
            if source is None or source.last_update is None:
                return f"{where}: the source has no last_update that pins a file"
            if _digest(path) not in source.last_update.files.values():
                return (
                    f"{where} changed upstream: its SHA-256 is not one of last_update.files, "
                    "so the test skips until last_update.files of the source holds the SHA-256 "
                    "of the file"
                )
    return None


def require_pinned(
    *names: str,
    raw_dir: Path = RAW,
    manifest: Mapping[str, Source] | None = None,
    lock: Lockfile | None = None,
) -> None:
    """Skip the running test unless each raw file that it reads is the pinned one.

    Call it at the start of a full-file test, after the parameters are known. See
    `unpinned_reason` for `names`.
    """
    reason = unpinned_reason(
        names,
        raw_dir,
        _manifest() if manifest is None else manifest,
        _lock() if lock is None else lock,
    )
    if reason is not None:
        pytest.skip(reason)


def manual_files(
    source_id: str,
    manual_dir: Path = DEFAULT_MANUAL_DIR,
    manifest: Mapping[str, Source] | None = None,
) -> list[Path]:
    """Give the raw files of a manual source, or skip the running test when one is not there.

    Args:
        source_id: Id of the manual source.
        manual_dir: The folder of manual files.
        manifest: The sources by id.

    Returns:
        The files that the manifest names, found in `manual_dir`.

    Raises:
        ManualRowsError: If a file has a SHA-256 other than the one of the manifest: the test
            fails, as `build` refuses such a file.
    """
    source = (_manifest() if manifest is None else manifest)[source_id]
    files = raw_files(source, manual_dir)
    if files is None:
        pytest.skip(f"{source_id}: a raw file is not in the folder of manual files {manual_dir}")
    return files


def downloaded(source_ids: Iterable[str]) -> list[str]:
    """Keep the sources of which the files are downloaded, not the committed rows of manual ones."""
    manifest = _manifest()
    return [s for s in source_ids if manifest[s].access["kind"] != "manual"]
