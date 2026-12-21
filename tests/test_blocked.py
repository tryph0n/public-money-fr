import json
import logging
from pathlib import Path

import pytest

from core.cli import main
from core.publish import publisher
from core.publish.dataset_text import DATASET_TEXTS, DatasetText
from tests.blocked_support import BUILDERS, LOCK, X, Y, changed_lock, run_pins


@pytest.fixture(autouse=True)
def hub(monkeypatch: pytest.MonkeyPatch) -> None:
    """Texts for the two datasets, and a Hub client that fails when a test builds one."""

    def refuse() -> object:
        raise AssertionError("a Hub client was built")

    for dataset, table in (("finance", "mart_x"), ("security", "mart_y")):
        text = DatasetText("A summary of the tables.", display_name=dataset, default_table=table)
        monkeypatch.setitem(DATASET_TEXTS, dataset, text)
    monkeypatch.setattr(publisher, "check_card", lambda repo_id, content: None)
    monkeypatch.setattr(publisher, "HfApi", refuse)
    monkeypatch.setenv("HF_TOKEN", "test")


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    """A raw cache that holds the files that the committed lockfile lists for X and Y."""
    for source_id in (X, Y):
        for entry in LOCK.entries[source_id].values():
            path = tmp_path / "raw" / source_id / entry.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
    return tmp_path / "raw"


def options(tmp_path: Path, raw_dir: Path, command: str = "build") -> list[str]:
    """The folders of a command; only `build` reads the raw cache."""
    folders = ["--build-dir", str(tmp_path / "build")]
    return ["--raw-dir", str(raw_dir), *folders] if command == "build" else folders


def tables(tmp_path: Path) -> list[str]:
    return sorted(path.name for path in (tmp_path / "build").rglob("*.parquet"))


def write_report(tmp_path: Path, blocked: list[str]) -> list[str]:
    path = tmp_path / "blocked.json"
    path.write_text(json.dumps({"blocked": blocked}), encoding="utf-8")
    return ["--blocked", str(path)]


def test_the_commands_work_on_the_dataset_that_the_pin_report_does_not_block(
    tmp_path: Path, raw_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = run_pins(tmp_path, changed_lock(X))
    blocked = ["--blocked", str(report)]
    folder = ["--build-dir", str(tmp_path / "build")]

    assert main(["build", *options(tmp_path, raw_dir), *blocked], BUILDERS) == 0
    assert tables(tmp_path) == ["mart_y.parquet"]
    assert "finance: skipped, a changed pin blocked it" in capsys.readouterr().out
    assert main(["validate", *folder, *blocked], BUILDERS) == 0
    assert "finance: skipped, a changed pin blocked it" in capsys.readouterr().out
    assert main(["validate", *folder], BUILDERS) == 2
    capsys.readouterr()
    assert main(["publish", "--dry-run", *folder, *blocked], BUILDERS) == 0
    out = capsys.readouterr().out
    assert "finance: skipped, a changed pin blocked it" in out
    assert "mart_y.parquet" in out
    assert "mart_x.parquet" not in out


def test_a_changed_source_that_no_builder_reads_leaves_every_dataset_to_the_commands(
    tmp_path: Path, raw_dir: Path
) -> None:
    _, report = run_pins(tmp_path, changed_lock("execution-2010-bg-cp"))

    assert main(["build", *options(tmp_path, raw_dir), "--blocked", str(report)], BUILDERS) == 0
    assert tables(tmp_path) == ["mart_x.parquet", "mart_y.parquet"]


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["build"], id="build"),
        pytest.param(["build", "mart_x"], id="build names the table"),
        pytest.param(["build", "finance", "security"], id="build names the datasets"),
        pytest.param(["validate"], id="validate"),
        pytest.param(["validate", "finance"], id="validate names the dataset"),
        pytest.param(["publish"], id="publish"),
        pytest.param(["publish", "finance"], id="publish names the dataset"),
    ],
)
def test_when_every_dataset_is_blocked_each_command_does_nothing_and_exits_0(
    tmp_path: Path, raw_dir: Path, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    blocked = write_report(tmp_path, ["finance", "security"])

    code = main([*argv, *options(tmp_path, raw_dir, argv[0]), *blocked], BUILDERS)

    assert code == 0
    assert tables(tmp_path) == []
    assert "finance: skipped, a changed pin blocked it" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["build", "mart_x"], id="build names the blocked table"),
        pytest.param(["build", "finance"], id="build names the blocked dataset"),
        pytest.param(["validate", "finance"], id="validate names the blocked dataset"),
        pytest.param(["publish", "finance"], id="publish names the blocked dataset"),
    ],
)
def test_a_blocked_dataset_named_on_the_command_line_is_skipped(
    tmp_path: Path, raw_dir: Path, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    blocked = write_report(tmp_path, ["finance"])

    assert main([*argv, *options(tmp_path, raw_dir, argv[0]), *blocked], BUILDERS) == 0
    assert tables(tmp_path) == []
    assert "finance: skipped, a changed pin blocked it" in capsys.readouterr().out


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(None, id="missing"),
        pytest.param("not json", id="not JSON"),
        pytest.param("{}", id="no key blocked"),
        pytest.param("[]", id="not an object"),
        pytest.param('{"blocked": "finance"}', id="a string"),
        pytest.param('{"blocked": ["finance", 3]}', id="a list with a number"),
        pytest.param('{"blocked": ["nowhere"]}', id="unknown dataset"),
    ],
)
@pytest.mark.parametrize("command", ["build", "validate", "publish", "coverage"])
def test_a_bad_blocked_file_exits_2_naming_the_file_before_any_work(
    tmp_path: Path,
    raw_dir: Path,
    caplog: pytest.LogCaptureFixture,
    command: str,
    content: str | None,
) -> None:
    path = tmp_path / "blocked.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    argv = [command, *options(tmp_path, raw_dir, command), "--blocked", str(path)]
    with caplog.at_level(logging.ERROR):
        code = main(argv, BUILDERS)

    assert code == 2
    assert str(path) in caplog.text
    assert tables(tmp_path) == []
