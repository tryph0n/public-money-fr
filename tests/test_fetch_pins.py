import dataclasses
import json
import logging
from collections.abc import Mapping
from pathlib import Path

import pytest

from core.fetch.fetcher import UnavailableSource, write_unavailable
from core.fetch.host_limit import HostLimit
from core.fetch.lockfile import LockedFile, Lockfile
from core.fetch.pins import main, pin_findings
from core.sources.manifest import MANIFEST_DIR, Source, load_manifest
from core.tables.build import TableRef
from tests.blocked_support import (
    LOCK,
    NO_BUILDER,
    X,
    Y,
    changed_lock,
    mart_builder,
    reader,
    run_pins,
)
from tests.publish_support import relocked

SOURCE_ID = "ameco-net-lending"


def lock(sha: str, retrieved_on: str = "2026-11-26") -> Lockfile:
    return Lockfile({SOURCE_ID: {"a.txt": LockedFile("a.txt", 1, sha, retrieved_on)}})


def messages(committed: Lockfile, current: Lockfile, manifest: Mapping[str, Source]) -> list[str]:
    return [finding.message for finding in pin_findings(committed, current, manifest)]


def test_unchanged_lockfile_passes_even_with_another_retrieval_date() -> None:
    assert messages(lock("a" * 64), lock("a" * 64, "2026-12-27"), load_manifest(MANIFEST_DIR)) == []


def test_changed_checksum_names_the_source_the_file_and_the_date_page() -> None:
    manifest = load_manifest(MANIFEST_DIR)
    problems = messages(lock("a" * 64), lock("b" * 64), manifest)
    assert len(problems) == 1
    assert SOURCE_ID in problems[0]
    assert "a.txt" in problems[0]
    last_update = manifest[SOURCE_ID].last_update
    assert last_update is not None
    assert last_update.url in problems[0]


def test_source_without_committed_entry_is_a_problem() -> None:
    manifest = load_manifest(MANIFEST_DIR)
    problems = messages(Lockfile(), lock("a" * 64), manifest)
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
    problems = messages(committed, current, {SOURCE_ID: source})
    assert len(problems) == 1
    assert SOURCE_ID in problems[0]
    assert "a.txt" in problems[0]
    assert "has no last_update" in problems[0]
    assert "at no last_update" not in problems[0]
    assert "pull request" in problems[0]


def levels_of_pin_lines(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, current: Lockfile
) -> tuple[int, list[tuple[str, str]]]:
    caplog.set_level(logging.INFO)
    code, _ = run_pins(tmp_path, current)
    return code, [(r.levelname, r.getMessage()) for r in caplog.records if r.name.endswith("pins")]


def test_changed_pins_only_exit_0_and_log_one_warning_line_for_each(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    current = changed_lock(X)
    current.entries[Y] = changed_lock(Y).entries[Y]

    code, lines = levels_of_pin_lines(tmp_path, caplog, current)

    assert code == 0
    assert [level for level, _ in lines] == ["WARNING", "WARNING"]
    assert X in lines[0][1] and "changed upstream" in lines[0][1]
    assert Y in lines[1][1] and "changed upstream" in lines[1][1]


def test_a_changed_pin_of_a_source_with_no_last_update_exits_0_and_keeps_the_step_to_fill_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = load_manifest(MANIFEST_DIR)
    manifest[X] = dataclasses.replace(manifest[X], last_update=None)
    monkeypatch.setattr("core.fetch.pins.load_manifest", lambda _: manifest)

    code, lines = levels_of_pin_lines(tmp_path, caplog, changed_lock(X))

    assert code == 0
    assert [level for level, _ in lines] == ["WARNING"]
    assert "has no last_update" in lines[0][1]


def test_a_missing_committed_entry_exits_1_alone_or_with_changed_pins(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    added = {"new-source": {"a.txt": LockedFile("a.txt", 1, "a" * 64, "2026-12-01")}}
    alone = Lockfile({**LOCK.entries, **added})
    (tmp_path / "alone").mkdir()
    (tmp_path / "both").mkdir()
    code, lines = levels_of_pin_lines(tmp_path / "alone", caplog, alone)
    assert code == 1
    assert [level for level, _ in lines] == ["ERROR"]
    assert "new-source" in lines[0][1] and "no entry in the committed lockfile" in lines[0][1]

    caplog.clear()
    both = changed_lock(X)
    both.entries.update(added)
    code, lines = levels_of_pin_lines(tmp_path / "both", caplog, both)
    assert code == 1
    assert sorted(level for level, _ in lines) == ["ERROR", "WARNING"]


def test_the_report_lists_a_changed_file_with_the_datasets_that_read_its_source(
    tmp_path: Path,
) -> None:
    code, report = run_pins(tmp_path, changed_lock(X))

    assert code == 0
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


@pytest.mark.parametrize("unavailable", [False, True], ids=["changed", "unavailable"])
def test_an_entry_lists_the_datasets_that_read_a_table_of_the_blocked_dataset_and_blocked_does_not(
    tmp_path: Path, unavailable: bool
) -> None:
    builders = [
        mart_builder("base_x", "core", X),
        reader("mart_r", "finance", (TableRef("core", "base_x"),)),
        reader("mart_rr", "election", (TableRef("finance", "mart_r"),)),
        mart_builder("mart_y", "security", Y),
    ]
    if unavailable:
        listing = tmp_path / "unavailable.json"
        write_unavailable(listing, [UnavailableSource("host", X, "https://host/x", None)])
        _, report = run_pins(tmp_path, LOCK, builders=builders, unavailable=listing)
    else:
        _, report = run_pins(tmp_path, changed_lock(X), builders=builders)

    data = json.loads(report.read_text(encoding="utf-8"))
    [entry] = data["unavailable" if unavailable else "changed"]
    assert entry["datasets"] == ["core", "election", "finance"]
    assert data["blocked"] == ["core"]


def test_a_changed_source_that_no_builder_reads_has_no_dataset_and_blocks_nothing(
    tmp_path: Path,
) -> None:
    code, report = run_pins(tmp_path, changed_lock(NO_BUILDER))

    assert code == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["blocked"] == []
    assert [change["datasets"] for change in data["changed"]] == [[]]


def test_a_report_made_with_a_missing_committed_entry_holds_the_changed_pin_only(
    tmp_path: Path,
) -> None:
    current = changed_lock(X)
    current.entries["new-source"] = {"a.txt": LockedFile("a.txt", 1, "a" * 64, "2026-12-01")}

    _, report = run_pins(tmp_path, current)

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


def test_a_changed_file_with_the_same_series_checksum_blocks_nothing_and_logs_one_info_line(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert LOCK.entries[X]["AMECO16.TXT"].series_sha256 is not None
    current = relocked(LOCK, X, sha256="f" * 64)

    code, lines = levels_of_pin_lines(tmp_path, caplog, current)

    assert code == 0
    assert [level for level, _ in lines] == ["INFO"]
    assert X in lines[0][1] and "AMECO16.TXT" in lines[0][1]
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report == {"blocked": [], "changed": [], "later_periods": []}


def test_a_changed_series_checksum_is_in_the_report(tmp_path: Path) -> None:
    current = relocked(LOCK, X, sha256="f" * 64, series_sha256="e" * 64)

    code, report = run_pins(tmp_path, current)

    assert code == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["blocked"] == ["finance"]
    assert [change["file"] for change in data["changed"]] == ["AMECO16.TXT"]


def test_a_committed_entry_with_no_series_checksum_compares_the_checksums_of_the_file(
    tmp_path: Path,
) -> None:
    committed = relocked(LOCK, X, series_sha256=None)
    current = relocked(LOCK, X, sha256="f" * 64)

    code, report = run_pins(tmp_path, current, committed=committed)

    assert code == 0
    assert json.loads(report.read_text(encoding="utf-8"))["blocked"] == ["finance"]


DOWN = [
    UnavailableSource("www.data.gouv.fr", NO_BUILDER, "https://www.data.gouv.fr/r/cp", None),
    UnavailableSource("ec.europa.eu", X, "https://ec.europa.eu/ameco.zip", HostLimit(429, "3600")),
]
DOWN_ROWS = [
    {
        "datasets": ["finance"],
        "host": "ec.europa.eu",
        "source": X,
        "url": "https://ec.europa.eu/ameco.zip",
        "limit": {"status": 429, "retry_after": "3600"},
    },
    {
        "datasets": [],
        "host": "www.data.gouv.fr",
        "source": NO_BUILDER,
        "url": "https://www.data.gouv.fr/r/cp",
        "limit": None,
    },
]


@pytest.mark.parametrize(
    ("listed", "current", "blocked", "rows"),
    [
        (DOWN, LOCK, ["finance"], DOWN_ROWS),
        (DOWN, changed_lock(Y), ["finance", "security"], DOWN_ROWS),
        ([], changed_lock(Y), ["security"], []),
    ],
    ids=["unavailable only", "with a changed pin", "empty list"],
)
def test_unavailable_sources_block_the_datasets_that_read_them_with_those_of_the_changed_pins(
    tmp_path: Path,
    listed: list[UnavailableSource],
    current: Lockfile,
    blocked: list[str],
    rows: list[dict[str, object]],
) -> None:
    listing = tmp_path / "unavailable.json"
    write_unavailable(listing, listed)

    code, report = run_pins(tmp_path, current, unavailable=listing)

    assert code == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["blocked"] == blocked
    assert data["unavailable"] == rows


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("absent.json", '{"unavailable": []}'),
        ("unavailable.json", "{not json"),
        ("unavailable.json", '{"unavailable": {"host": "h"}}'),
        ("unavailable.json", '{"unavailable": [{"host": "h"}]}'),
        ("unavailable.json", '{"unavailable": [{"host": "h", "source": "s", "url": "u"}]}'),
    ],
    ids=["missing", "not JSON", "not a list", "a row with no source", "a row with no limit"],
)
def test_an_unusable_list_of_unavailable_sources_exits_2_names_it_and_leaves_no_old_report(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str, content: str
) -> None:
    (tmp_path / "report.json").write_text('{"blocked": []}', encoding="utf-8")
    (tmp_path / "unavailable.json").write_text(content, encoding="utf-8")
    listing = tmp_path / name

    code, report = run_pins(tmp_path, LOCK, unavailable=listing)

    assert code == 2
    assert str(listing) in caplog.text
    assert not report.exists()
