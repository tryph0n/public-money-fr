import dataclasses
import datetime
from pathlib import Path

import pytest

from core.fetch.adapters import manual_name
from core.fetch.lockfile import LockedFile, Lockfile, sha256_of
from core.sources.manifest import LastUpdate, Source, load_manifest
from core.tables.manual import ManualRowsError
from tests.raw import manual_files, require_pinned

SOURCE_ID = "ameco-net-lending"
PINNED = b"pinned bytes"
CHANGED = b"bytes that changed upstream"


def source_with(files: dict[str, str] | None):
    last_update = None
    if files is not None:
        day = datetime.date(2026, 12, 1)
        last_update = LastUpdate(day, "https://example.org", "field", day, files)
    return {SOURCE_ID: dataclasses.replace(load_manifest()[SOURCE_ID], last_update=last_update)}


def skip_reason(
    *names: str, raw: dict[str, bytes], files: dict[str, str] | None, tmp_path: Path, lock=None
) -> str | None:
    for file_name, data in raw.items():
        (tmp_path / SOURCE_ID).mkdir(exist_ok=True)
        (tmp_path / SOURCE_ID / file_name).write_bytes(data)
    try:
        require_pinned(
            *names, raw_dir=tmp_path, manifest=source_with(files), lock=lock or Lockfile()
        )
    except pytest.skip.Exception as skipped:
        return str(skipped)
    return None


PIN = {"the key is not the file name": sha256_of(PINNED)}


def test_a_file_whose_sha256_is_one_of_last_update_files_does_not_skip(tmp_path: Path) -> None:
    reason = skip_reason(f"{SOURCE_ID}/a.csv", raw={"a.csv": PINNED}, files=PIN, tmp_path=tmp_path)
    assert reason is None


@pytest.mark.parametrize(
    ("raw", "files", "expected"),
    [
        pytest.param({}, PIN, "is not in the raw cache", id="missing file"),
        pytest.param({"a.csv": PINNED}, None, "has no last_update", id="no last_update"),
        pytest.param({"a.csv": CHANGED}, PIN, "changed upstream", id="changed file"),
    ],
)
def test_a_file_that_is_missing_unpinned_or_changed_skips_naming_source_and_file(
    tmp_path: Path, raw: dict[str, bytes], files: dict[str, str] | None, expected: str
) -> None:
    reason = skip_reason(f"{SOURCE_ID}/a.csv", raw=raw, files=files, tmp_path=tmp_path)
    assert reason is not None
    assert expected in reason
    assert f"{SOURCE_ID}: a.csv" in reason


def test_a_source_name_checks_each_file_of_the_folder(tmp_path: Path) -> None:
    reason = skip_reason(
        SOURCE_ID, raw={"a.csv": PINNED, "b.csv": CHANGED}, files=PIN, tmp_path=tmp_path
    )
    assert reason is not None
    assert f"{SOURCE_ID}: b.csv changed upstream" in reason


def test_a_source_name_skips_on_a_file_that_the_lockfile_lists_and_the_folder_lacks(
    tmp_path: Path,
) -> None:
    lock = Lockfile({SOURCE_ID: {"key": LockedFile("gone.csv", 1, "0" * 64, "2026-12-01")}})
    reason = skip_reason(SOURCE_ID, raw={"a.csv": PINNED}, files=PIN, tmp_path=tmp_path, lock=lock)
    assert reason == f"{SOURCE_ID}: gone.csv is not in the raw cache"


MANUAL_ID = "stability-programme-france-2016"


def manual_source(data: bytes) -> dict[str, Source]:
    real = load_manifest()[MANUAL_ID]
    return {MANUAL_ID: dataclasses.replace(real, access={**real.access, "sha256": sha256_of(data)})}


def test_manual_files_gives_the_file_that_the_manifest_names(tmp_path: Path) -> None:
    manifest = manual_source(PINNED)
    (tmp_path / "sub").mkdir()
    path = tmp_path / "sub" / manual_name(manifest[MANUAL_ID])
    path.write_bytes(PINNED)
    assert manual_files(MANUAL_ID, tmp_path, manifest) == [path]


def test_manual_files_skips_naming_the_source_when_the_file_is_not_there(tmp_path: Path) -> None:
    with pytest.raises(pytest.skip.Exception, match=MANUAL_ID):
        manual_files(MANUAL_ID, tmp_path, manual_source(PINNED))


def test_manual_files_fails_naming_the_file_when_its_sha256_is_not_the_manifest_one(
    tmp_path: Path,
) -> None:
    manifest = manual_source(PINNED)
    name = manual_name(manifest[MANUAL_ID])
    (tmp_path / name).write_bytes(CHANGED)
    with pytest.raises(ManualRowsError, match=name):
        manual_files(MANUAL_ID, tmp_path, manifest)
