import dataclasses
import datetime
from pathlib import Path

import pytest

from core.fetch.lockfile import LockedFile, Lockfile
from core.publish import publisher
from core.publish.dataset_text import DATASET_TEXTS
from core.publish.freshness import StaleDateError, check_last_update
from core.sources.manifest import Source, load_manifest
from tests.publish_support import AMECO, LOCK, relocked, write_macro
from tests.test_publish_publisher import (
    CRPA,
    FakeApi,
    run_cli,
    write_commitments,
)

pytestmark = pytest.mark.usefixtures("test_tables_text", "hub_check_accepts")

OTHER = "f" * 64
TODAY = datetime.date(2026, 12, 1).isoformat()


@pytest.fixture
def manifest() -> dict[str, Source]:
    return load_manifest()


def run_with_fake_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, path: Path, lock: Lockfile, manifest: object
) -> tuple[FakeApi, int | None]:
    api = FakeApi(tmp_path, {})
    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", lambda: api)
    return api, publisher.run("core", [path], manifest, lock, dry_run=False)  # type: ignore[arg-type]


def test_changed_remote_file_stops_the_publish_and_the_dry_run(
    tmp_path: Path, manifest: dict[str, Source], monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_macro(tmp_path / "a.parquet")
    lock = relocked(LOCK, AMECO, sha256=OTHER, series_sha256=OTHER)
    url = manifest[AMECO].last_update.url  # type: ignore[union-attr]
    for dry_run in (True, False):
        with pytest.raises(StaleDateError) as raised:
            publisher.run("core", [path], manifest, lock, dry_run=dry_run)
        message = str(raised.value)
        assert AMECO in message
        assert "AMECO16.TXT" in message
        assert url in message
    api = FakeApi(tmp_path, {})
    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", lambda: api)
    with pytest.raises(StaleDateError):
        publisher.run("core", [path], manifest, lock, dry_run=False)
    assert api.commits == []


def test_changed_manual_file_stops_the_publish(
    tmp_path: Path, manifest: dict[str, Source], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = manifest[CRPA]
    changed = dataclasses.replace(source, access={**source.access, "sha256": OTHER})
    path = write_commitments(tmp_path / "b.parquet")
    api = FakeApi(tmp_path, {})
    core = dataclasses.replace(DATASET_TEXTS["core"], default_table="fiscal_commitments")
    monkeypatch.setitem(DATASET_TEXTS, "core", core)
    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", lambda: api)
    with pytest.raises(StaleDateError, match=rf"{CRPA}.*\.pdf.*{source.last_update.url[:30]}"):  # type: ignore[union-attr]
        publisher.run("core", [path], {**manifest, CRPA: changed}, LOCK, dry_run=False)
    assert api.commits == []


def test_first_fetch_and_an_old_date_do_not_stop_the_publish(
    tmp_path: Path, manifest: dict[str, Source], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = manifest[AMECO]
    assert source.last_update is not None
    old = dataclasses.replace(
        source, last_update=dataclasses.replace(source.last_update, date=datetime.date(2016, 4, 1))
    )
    lock = relocked(LOCK, AMECO, retrieved_on=TODAY)
    path = write_macro(tmp_path / "a.parquet")
    api, code = run_with_fake_client(monkeypatch, tmp_path, path, lock, {**manifest, AMECO: old})
    assert code == 0
    assert len(api.commits) == 1


def test_manifest_entries_on_main_pass_with_the_lockfile_on_main(
    manifest: dict[str, Source],
) -> None:
    check_last_update(manifest, manifest, LOCK)


def test_new_and_gone_files_stop_and_a_missing_entry_is_skipped(
    manifest: dict[str, Source], caplog: pytest.LogCaptureFixture
) -> None:
    entries = {key: dict(files) for key, files in LOCK.entries.items()}
    entries[AMECO]["EXTRA.TXT"] = LockedFile("EXTRA.TXT", 1, OTHER, TODAY)
    del entries["plrg-2024-execution"]["Annexe1-Etat_AE-2024.csv"]
    with pytest.raises(StaleDateError) as raised:
        check_last_update([AMECO, "plrg-2024-execution"], manifest, Lockfile(entries))
    assert "new: EXTRA.TXT" in str(raised.value)
    assert "gone: Annexe1-Etat_AE-2024.csv" in str(raised.value)
    check_last_update([AMECO], manifest, Lockfile())
    assert "not in the lockfile" in caplog.text


def test_cli_stops_with_code_2_and_needs_the_lockfile(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = write_macro(tmp_path / "a.parquet")
    stale = tmp_path / "stale.lock.json"
    stale.write_text(
        relocked(LOCK, AMECO, sha256=OTHER, series_sha256=OTHER).dumps(), encoding="utf-8"
    )
    assert run_cli(tmp_path, [path], "--dry-run", "--lock", str(stale)) == 2
    assert "Read the date again at" in caplog.text
    missing = tmp_path / "none.json"
    assert run_cli(tmp_path, [path], "--dry-run", "--lock", str(missing)) == 2
    assert "no lockfile" in caplog.text


def test_a_changed_file_with_the_same_series_checksum_passes(manifest: dict[str, Source]) -> None:
    check_last_update([AMECO], manifest, relocked(LOCK, AMECO, sha256=OTHER))


CAUSES = (
    "the file and its selected series",
    "the file matches last_update.files but its series checksum",
    "the lockfile has none for it",
    "nobody can tell if its selected series changed",
    "new: EXTRA.TXT",
)
FETCH_ADVICE = "Run `uv run python -m core fetch"
READ_ADVICE = "Read the date again at"


def with_extra_file(lock: Lockfile, source_id: str) -> Lockfile:
    entries = {key: dict(files) for key, files in lock.entries.items()}
    entries[source_id]["EXTRA.TXT"] = LockedFile("EXTRA.TXT", 1, OTHER, TODAY)
    return Lockfile(entries)


@pytest.mark.parametrize(
    ("changes", "causes", "fetch", "read"),
    [
        pytest.param({"sha256": OTHER, "series_sha256": OTHER}, {0}, False, True, id="both"),
        pytest.param({"series_sha256": OTHER}, {1}, False, True, id="series-only"),
        pytest.param({"series_sha256": None}, {2}, True, False, id="no-value-same-file"),
        pytest.param(
            {"sha256": OTHER, "series_sha256": None}, {3}, True, False, id="no-value-new-file"
        ),
    ],
)
def test_the_message_gives_the_cause_and_the_advice_of_a_series_change(
    manifest: dict[str, Source],
    changes: dict[str, str | None],
    causes: set[int],
    fetch: bool,
    read: bool,
) -> None:
    with pytest.raises(StaleDateError) as raised:
        check_last_update([AMECO], manifest, relocked(LOCK, AMECO, **changes))
    text = str(raised.value)
    assert {i for i, cause in enumerate(CAUSES) if cause in text} == causes
    assert (FETCH_ADVICE in text, READ_ADVICE in text) == (fetch, read)
    assert ("files, series_sha256)" in text) == read


def test_a_new_file_and_a_lockfile_with_no_series_checksum_give_both_advices(
    manifest: dict[str, Source],
) -> None:
    lock = with_extra_file(relocked(LOCK, AMECO, series_sha256=None), AMECO)
    with pytest.raises(StaleDateError) as raised:
        check_last_update([AMECO], manifest, lock)
    text = str(raised.value)
    assert CAUSES[2] in text
    assert CAUSES[4] in text
    assert FETCH_ADVICE in text
    assert READ_ADVICE in text


def test_a_source_with_no_series_checksum_in_its_date_gives_the_read_advice_only(
    manifest: dict[str, Source],
) -> None:
    with pytest.raises(StaleDateError) as raised:
        check_last_update(
            ["lfi-2019-voted"], manifest, relocked(LOCK, "lfi-2019-voted", sha256=OTHER)
        )
    text = str(raised.value)
    assert "changed: " in text
    assert READ_ADVICE in text
    assert FETCH_ADVICE not in text
    assert "series" not in text
