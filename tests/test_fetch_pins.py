import dataclasses
import json
from pathlib import Path

import pytest

from core.fetch.lockfile import LockedFile, Lockfile
from core.fetch.pins import main, pin_problems
from core.sources.manifest import MANIFEST_DIR, load_manifest
from tests.blocked_support import LOCK, X, changed_lock, mart_builder, run_pins

SOURCE_ID = "ameco-net-lending"


def lock(sha: str, retrieved_on: str = "2026-11-26") -> Lockfile:
    return Lockfile({SOURCE_ID: {"a.txt": LockedFile("a.txt", 1, sha, retrieved_on)}})


def test_unchanged_lockfile_passes_even_with_another_retrieval_date() -> None:
    assert (
        pin_problems(lock("a" * 64), lock("a" * 64, "2026-12-27"), load_manifest(MANIFEST_DIR))
        == []
    )


def test_changed_checksum_names_the_source_the_file_and_the_date_page() -> None:
    manifest = load_manifest(MANIFEST_DIR)
    problems = pin_problems(lock("a" * 64), lock("b" * 64), manifest)
    assert len(problems) == 1
    assert SOURCE_ID in problems[0]
    assert "a.txt" in problems[0]
    last_update = manifest[SOURCE_ID].last_update
    assert last_update is not None
    assert last_update.url in problems[0]


def test_source_without_committed_entry_is_a_problem() -> None:
    manifest = load_manifest(MANIFEST_DIR)
    problems = pin_problems(Lockfile(), lock("a" * 64), manifest)
    assert len(problems) == 1
    assert SOURCE_ID in problems[0]
    assert "no entry" in problems[0]
    last_update = manifest[SOURCE_ID].last_update
    assert last_update is not None
    assert last_update.url in problems[0]


@pytest.mark.parametrize(
    ("committed", "current"),
    [(Lockfile(), lock("a" * 64)), (lock("a" * 64), lock("b" * 64))],
    ids=["new file", "changed file"],
)
def test_source_without_last_update_says_to_fill_it(committed: Lockfile, current: Lockfile) -> None:
    source = dataclasses.replace(load_manifest(MANIFEST_DIR)[SOURCE_ID], last_update=None)
    problems = pin_problems(committed, current, {SOURCE_ID: source})
    assert len(problems) == 1
    assert SOURCE_ID in problems[0]
    assert "a.txt" in problems[0]
    assert "has no last_update" in problems[0]
    assert "at no last_update" not in problems[0]
    assert "pull request" in problems[0]


def test_main_exit_codes(tmp_path: Path) -> None:
    (tmp_path / "old.json").write_text(lock("a" * 64).dumps(), encoding="utf-8")
    (tmp_path / "new.json").write_text(lock("b" * 64).dumps(), encoding="utf-8")
    assert main([str(tmp_path / "old.json"), str(tmp_path / "old.json")]) == 0
    assert main([str(tmp_path / "old.json"), str(tmp_path / "new.json")]) == 1


def test_the_report_lists_a_changed_file_with_the_datasets_that_read_its_source(
    tmp_path: Path,
) -> None:
    code, report = run_pins(tmp_path, changed_lock(X))

    assert code == 1
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["blocked"] == ["finance"]
    [change] = data["changed"]
    assert change["source"] == X
    assert change["file"] == "AMECO16.TXT"
    assert change["datasets"] == ["finance"]
    assert change["new_sha256"] == "f" * 64
    assert change["old_sha256"] == LOCK.entries[X]["AMECO16.TXT"].sha256
    assert change["page"].startswith("https://")
    assert "changed upstream" in change["message"]


def test_a_changed_source_that_no_builder_reads_has_no_dataset_and_blocks_nothing(
    tmp_path: Path,
) -> None:
    code, report = run_pins(tmp_path, changed_lock("execution-2010-bg-cp"))

    assert code == 1
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["blocked"] == []
    assert [change["datasets"] for change in data["changed"]] == [[]]


def test_a_missing_committed_entry_exits_1_and_the_report_holds_the_changed_pin_only(
    tmp_path: Path,
) -> None:
    current = changed_lock(X)
    current.entries["new-source"] = {"a.txt": LockedFile("a.txt", 1, "a" * 64, "2026-12-01")}

    code, report = run_pins(tmp_path, current)

    assert code == 1
    data = json.loads(report.read_text(encoding="utf-8"))
    assert [change["source"] for change in data["changed"]] == [X]
    assert data["blocked"] == ["finance"]


def test_invalid_builders_exit_2_and_leave_no_old_report(tmp_path: Path) -> None:
    (tmp_path / "report.json").write_text('{"blocked": []}', encoding="utf-8")

    code, report = run_pins(tmp_path, changed_lock(X), builders=[mart_builder("t", "nowhere", X)])

    assert code == 2
    assert not report.exists()


@pytest.mark.parametrize("missing", ["old.json", "new.json"])
def test_a_missing_lockfile_exits_2_names_it_and_leaves_no_old_report(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, missing: str
) -> None:
    report = tmp_path / "report.json"
    report.write_text('{"blocked": []}', encoding="utf-8")
    for name in ("old.json", "new.json"):
        (tmp_path / name).write_text(LOCK.dumps(), encoding="utf-8")
    (tmp_path / missing).unlink()

    code = main(
        [str(tmp_path / "old.json"), str(tmp_path / "new.json"), "--report", str(report)], []
    )

    assert code == 2
    assert str(tmp_path / missing) in caplog.text
    assert not report.exists()
