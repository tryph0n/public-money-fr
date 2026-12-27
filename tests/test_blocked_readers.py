import dataclasses
from pathlib import Path

import pytest

from core.cli import main
from core.tables.blocked import REPORT_REASON, with_readers
from core.tables.build import TableRef, check_builders
from tests.blocked_support import (
    LOCK,
    NO_BUILDER,
    X,
    Y,
    changed_lock,
    give_texts,
    mart_builder,
    reader,
    run_pins,
)

BASE_X = TableRef("core", "base_x")
READ_BY_FINANCE = TableRef("finance", "mart_r")


#: `core` holds two tables, `finance` reads the first, `election` reads that reader, and
#: `security` reads nothing from them.
BUILDERS = [
    reader("mart_r", "finance", (BASE_X,)),
    reader("mart_rr", "election", (READ_BY_FINANCE,)),
    mart_builder("base_x", "core", X),
    mart_builder("base_y", "core", Y),
    mart_builder("mart_s", "security", NO_BUILDER),
]


@pytest.fixture(autouse=True)
def hub(monkeypatch: pytest.MonkeyPatch, no_hub_client: None) -> None:
    give_texts(
        monkeypatch,
        {"core": "base_x", "finance": "mart_r", "election": "mart_rr", "security": "mart_s"},
    )


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    for source_id in (X, Y, NO_BUILDER):
        for entry in LOCK.entries[source_id].values():
            path = tmp_path / "raw" / source_id / entry.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
    return tmp_path / "raw"


def built(tmp_path: Path) -> list[str]:
    return sorted(
        f"{path.parent.name}/{path.name}" for path in (tmp_path / "build").rglob("*.parquet")
    )


def blocking_report(tmp_path: Path) -> list[str]:
    """The pin report when the source of `base_y` changed: `base_x` and its readers did not."""
    _, report = run_pins(tmp_path, changed_lock(Y), builders=BUILDERS)
    return ["--blocked", str(report)]


def test_the_data_refresh_build_with_no_table_named_skips_the_readers_of_a_blocked_dataset(
    tmp_path: Path, raw_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folders = ["--raw-dir", str(raw_dir), "--build-dir", str(tmp_path / "build")]

    assert main(["build", *folders, *blocking_report(tmp_path)], BUILDERS) == 0

    assert built(tmp_path) == ["security/mart_s.parquet"]
    out = capsys.readouterr().out
    assert "core: skipped, the pin report blocks it" in out
    assert "finance: skipped, it reads the table core/base_x of the blocked dataset core" in out
    assert (
        "election: skipped, it reads the table finance/mart_r of the blocked dataset finance" in out
    )


def test_build_of_the_reader_alone_builds_no_table_of_the_blocked_dataset(
    tmp_path: Path, raw_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folders = ["--raw-dir", str(raw_dir), "--build-dir", str(tmp_path / "build")]

    code = main(["build", "mart_r", *folders, *blocking_report(tmp_path)], BUILDERS)

    assert code == 0
    assert built(tmp_path) == []
    assert "finance: skipped, it reads the table core/base_x" in capsys.readouterr().out


def test_validate_and_publish_skip_the_reader_and_work_on_the_others(
    tmp_path: Path, raw_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folders = ["--build-dir", str(tmp_path / "build")]
    assert main(["build", "--raw-dir", str(raw_dir), *folders], BUILDERS) == 0
    capsys.readouterr()
    blocked = blocking_report(tmp_path)

    assert main(["validate", *folders, *blocked], BUILDERS) == 0
    out = capsys.readouterr().out
    assert "finance: skipped, it reads the table core/base_x" in out
    assert "election: skipped" in out

    assert main(["publish", "--dry-run", *folders, *blocked], BUILDERS) == 0
    out = capsys.readouterr().out
    assert "finance: skipped, it reads the table core/base_x" in out
    assert "mart_s.parquet" in out
    assert "mart_r.parquet" not in out
    assert "mart_rr.parquet" not in out


def test_coverage_check_skips_a_dataset_that_reads_a_table_of_a_blocked_dataset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    builders = [
        reader("state_budget_lines", "core", (TableRef("security", "mart_s"),)),
        mart_builder("mart_s", "security", Y),
    ]
    _, report = run_pins(tmp_path, changed_lock(Y), builders=builders)
    folders = ["--build-dir", str(tmp_path / "build")]

    code = main(["coverage", "--check", *folders, "--blocked", str(report)], builders)

    assert code == 0
    assert "core: skipped, it reads the table security/mart_s" in capsys.readouterr().out


def test_a_reader_is_blocked_by_the_dataset_of_the_table_it_reads_not_by_a_table_name() -> None:
    builders = [
        mart_builder("base_x", "core", X),
        reader("base_x", "security", ()),
        reader("mart_a", "finance", (TableRef("security", "base_x"),)),
        reader("mart_b", "election", (TableRef("core", "base_x"),)),
    ]
    check_builders(builders)

    reasons = with_readers(builders, {"core"})

    assert reasons == {
        "core": REPORT_REASON,
        "election": "it reads the table core/base_x of the blocked dataset core",
    }


def test_a_changed_source_of_core_blocks_a_reader_that_does_not_declare_it() -> None:
    declared = dataclasses.replace(BUILDERS[0], uses_sources={BASE_X: (X,)})
    builders = [declared, *BUILDERS[1:]]
    check_builders(builders)

    reasons = with_readers(builders, {"core"})

    assert reasons["finance"] == "it reads the table core/base_x of the blocked dataset core"
