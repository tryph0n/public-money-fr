from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pytest

from core.cli import main
from core.publish import publisher
from core.publish.dataset_text import DATASET_TEXTS, DatasetText
from core.sources.manifest import Source
from core.tables.blocked import REPORT_REASON, with_readers
from core.tables.build import Builder, TableRef
from tests.blocked_support import LOCK, NO_BUILDER, X, Y, changed_lock, mart_builder, run_pins
from tests.test_project_tables import KEY, mart_frame, mart_schema

BASE_X = TableRef("core", "base_x")
READ_BY_FINANCE = TableRef("finance", "mart_r")


def reader(table: str, dataset: str, reads: tuple[TableRef, ...]) -> Builder:
    def build(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
        /,
    ) -> pd.DataFrame:
        return mart_frame().assign(source_id=X)

    return Builder(
        table,
        dataset,
        (),
        build,
        schema=mart_schema(),
        key=KEY,
        reads=reads,
        changes={X: "kept the rows"},
    )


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
def hub(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse() -> object:
        raise AssertionError("a Hub client was built")

    for dataset, table in (
        ("core", "base_x"),
        ("finance", "mart_r"),
        ("election", "mart_rr"),
        ("security", "mart_s"),
    ):
        text = DatasetText("A summary of the tables.", display_name=dataset, default_table=table)
        monkeypatch.setitem(DATASET_TEXTS, dataset, text)
    monkeypatch.setattr(publisher, "check_card", lambda repo_id, content: None)
    monkeypatch.setattr(publisher, "HfApi", refuse)
    monkeypatch.setenv("HF_TOKEN", "test")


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


def test_a_reader_of_a_table_that_no_pin_blocks_is_not_blocked(
    tmp_path: Path, raw_dir: Path
) -> None:
    _, report = run_pins(tmp_path, changed_lock(NO_BUILDER), builders=BUILDERS)
    folders = ["--raw-dir", str(raw_dir), "--build-dir", str(tmp_path / "build")]

    assert main(["build", *folders, "--blocked", str(report)], BUILDERS) == 0
    assert built(tmp_path) == [
        "core/base_x.parquet",
        "core/base_y.parquet",
        "election/mart_rr.parquet",
        "finance/mart_r.parquet",
    ]


def test_a_reader_is_blocked_by_the_dataset_of_the_table_it_reads_not_by_a_table_name() -> None:
    builders = [
        reader("base_x", "security", ()),
        reader("mart_a", "finance", (TableRef("security", "base_x"),)),
        reader("mart_b", "election", (TableRef("core", "base_x"),)),
    ]

    reasons = with_readers(builders, {"core"})

    assert reasons == {
        "core": REPORT_REASON,
        "election": "it reads the table core/base_x of the blocked dataset core",
    }
