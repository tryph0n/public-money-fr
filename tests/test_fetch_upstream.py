import json
from pathlib import Path

import pytest

from core.fetch.fetcher import UnavailableSource, write_unavailable
from core.fetch.force_pin import FORCED_SOURCE, NO_SUCH_SHA256, force_change
from core.fetch.force_pin import main as force_main
from core.fetch.lockfile import Lockfile
from core.fetch.upstream import main
from core.sources.manifest import load_manifest
from core.tables.blocked import datasets_reading
from core.tables.build import load_builders
from tests.blocked_support import LOCK, NO_BUILDER, X, Y, changed_lock, run_pins

RUN_URL = "https://example.test/run/1"


def report_of(tmp_path: Path, current: Lockfile) -> Path:
    _, report = run_pins(tmp_path, current)
    return report


def run_upstream(report: Path, out: Path, *extra: str) -> int:
    return main([str(report), str(out), "--run-url", RUN_URL, *extra])


def test_a_report_with_no_changed_file_writes_nothing(tmp_path: Path) -> None:
    out = tmp_path / "out"

    assert run_upstream(report_of(tmp_path, LOCK), out) == 0

    assert not out.exists()


def test_a_changed_file_gives_a_message_a_summary_row_and_a_body_with_the_values_of_the_report(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    page = load_manifest()[X].last_update
    assert page is not None

    assert run_upstream(report_of(tmp_path, changed_lock(X)), out) == 0

    assert (out / "message").read_text(encoding="utf-8") == (
        "1 pinned file changed upstream; blocked datasets: finance\n"
    )
    rows = (out / "summary.md").read_text(encoding="utf-8").splitlines()
    assert f"| `{X}` | `AMECO16.TXT` | finance | {page.url} |" in rows
    body = (out / "body.md").read_text(encoding="utf-8")
    assert f"Source `{X}`, file `AMECO16.TXT`" in body
    assert f"`{LOCK.entries[X]['AMECO16.TXT'].sha256}` became `{'f' * 64}`" in body
    assert "Datasets that this run did not publish: finance" in body
    assert f"read the date of last update at {page.url}" in body
    assert f"Run: {RUN_URL}" in body
    assert "forced" not in body


def test_a_changed_source_that_no_builder_reads_says_none_and_the_message_counts_each_file(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    current = changed_lock(NO_BUILDER)
    other = changed_lock(X)
    current.entries[X] = other.entries[X]

    assert run_upstream(report_of(tmp_path, current), out) == 0

    message = (out / "message").read_text(encoding="utf-8")
    assert message == "2 pinned files changed upstream; blocked datasets: finance\n"
    body = (out / "body.md").read_text(encoding="utf-8")
    assert "Datasets that this run did not publish: none: no registered builder" in body


def test_a_dataset_that_an_unavailable_source_blocks_is_not_in_the_message_of_the_changed_pins(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    listing = tmp_path / "unavailable.json"
    write_unavailable(listing, [UnavailableSource("host.test", Y, "https://host.test/y.csv")])
    _, report = run_pins(tmp_path, changed_lock(X), unavailable=listing)
    assert json.loads(report.read_text(encoding="utf-8"))["blocked"] == ["finance", "security"]

    assert run_upstream(report, out) == 0

    assert (out / "message").read_text(encoding="utf-8") == (
        "1 pinned file changed upstream; blocked datasets: finance\n"
    )


def test_a_changed_file_of_a_source_with_no_last_update_gives_the_step_to_fill_it(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    report = report_of(tmp_path, changed_lock(X))
    data = json.loads(report.read_text(encoding="utf-8"))
    data["changed"][0]["page"] = None
    report.write_text(json.dumps(data), encoding="utf-8")

    assert run_upstream(report, out) == 0

    assert "has no `last_update`: fill it" in (out / "body.md").read_text(encoding="utf-8")
    assert "fill `last_update` in the manifest" in (out / "summary.md").read_text(encoding="utf-8")


def test_a_forced_run_names_the_forced_source_and_does_not_say_that_nothing_changed(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"

    assert run_upstream(report_of(tmp_path, changed_lock(X)), out, "--forced") == 0

    body = (out / "body.md").read_text(encoding="utf-8")
    assert f"forced the change of the source `{FORCED_SOURCE}`" in body
    assert f"`{NO_SUCH_SHA256}`" in body
    assert "does not show whether this source changed upstream" in body
    assert "this source did not change upstream" not in body
    assert "Any other source in the list really changed." in body
    assert "Nothing changed upstream." not in body


@pytest.mark.parametrize(
    "text",
    [
        None,
        "not json",
        '{"changed": []}',
        '{"blocked": []}',
        '{"blocked": [], "changed": [{"source": "a"}]}',
        '{"blocked": [], "changed": [{"source": 1, "file": "f", "old_sha256": "a", '
        '"new_sha256": "b", "datasets": [], "page": null}]}',
        '{"blocked": [], "changed": [{"source": "s", "file": "f", "old_sha256": "a", '
        '"new_sha256": "b", "datasets": "core", "page": null}]}',
    ],
    ids=[
        "missing file",
        "not JSON",
        "no key blocked",
        "no key changed",
        "entry without fields",
        "field that is no text",
        "datasets that is no list",
    ],
)
def test_a_missing_or_invalid_report_exits_2_and_writes_nothing(
    tmp_path: Path, text: str | None
) -> None:
    report = tmp_path / "report.json"
    if text is not None:
        report.write_text(text, encoding="utf-8")
    out = tmp_path / "out"

    assert run_upstream(report, out) == 2

    assert not out.exists()


def test_the_forced_source_is_in_the_manifest_and_a_registered_builder_reads_it() -> None:
    assert FORCED_SOURCE in load_manifest()
    assert "core" in datasets_reading(load_builders(), FORCED_SOURCE)


def test_forcing_the_source_makes_the_pin_check_block_its_dataset_with_the_real_builders(
    tmp_path: Path,
) -> None:
    forced = force_change(LOCK)

    code, report = run_pins(tmp_path, LOCK, committed=forced, builders=load_builders())

    assert code == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert "core" in data["blocked"]
    assert {change["source"] for change in data["changed"]} == {FORCED_SOURCE}
    assert {change["old_sha256"] for change in data["changed"]} == {NO_SUCH_SHA256}


def test_the_forced_change_touches_only_the_forced_source(tmp_path: Path) -> None:
    path = tmp_path / "committed.json"
    path.write_text(LOCK.dumps(), encoding="utf-8")

    assert force_main([str(path)]) == 0

    forced = Lockfile.load(path)
    assert {item.sha256 for item in forced.entries[FORCED_SOURCE].values()} == {NO_SUCH_SHA256}
    assert {key: files for key, files in forced.entries.items() if key != FORCED_SOURCE} == {
        key: files for key, files in LOCK.entries.items() if key != FORCED_SOURCE
    }


@pytest.mark.parametrize("content", [None, Lockfile().dumps()], ids=["no file", "no entry"])
def test_forcing_a_lockfile_without_the_source_exits_2(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "committed.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")

    assert force_main([str(path)]) == 2


def test_forcing_a_source_that_has_a_series_checksum_still_makes_its_pin_changed(
    tmp_path: Path,
) -> None:
    forced = force_change(LOCK, "ameco-net-lending")

    code, report = run_pins(tmp_path, LOCK, committed=forced)

    assert code == 0
    assert json.loads(report.read_text(encoding="utf-8"))["blocked"] == ["finance"]
