from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pytest

from core.cli import main
from core.sources.manifest import Source
from core.tables.build import Builder
from core.tables.coverage import COVERAGE_TABLES, CoverageError, CoverageTable, load_frames


def stub_builders() -> list[Builder]:
    def build(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
        raise AssertionError("never run")

    return [Builder(item.table, item.dataset, ("a",), build) for item in COVERAGE_TABLES]


def frame(*rows: tuple[int, str, str, str]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["year", "budget_part", "stage", "source_id"])


def build_folder(root: Path, tables: tuple[str, ...]) -> Path:
    (root / "core").mkdir(parents=True)
    for name in tables:
        frame((2020, "BG", "voted", "a")).to_parquet(root / "core" / f"{name}.parquet")
    return root


def test_a_missing_table_file_stops_the_command_with_its_name_and_writes_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    build = build_folder(tmp_path / "build", ("state_budget_lines", "state_employment"))
    out = tmp_path / "out"

    for argv in (["coverage"], ["coverage", "--check"]):
        code = main([*argv, "--build-dir", str(build), "--coverage-dir", str(out)], stub_builders())

        assert code == 2
    assert str(build / "core" / "state_revenue_lines.parquet") in caplog.text
    assert not out.exists()
    with pytest.raises(CoverageError, match="state_revenue_lines.parquet: missing"):
        load_frames(build, COVERAGE_TABLES)


def test_the_command_writes_then_checks_then_reports_a_stale_summary(tmp_path: Path) -> None:
    build = build_folder(tmp_path / "build", tuple(item.table for item in COVERAGE_TABLES))
    args = ["--build-dir", str(build), "--coverage-dir", str(tmp_path / "out")]

    assert main(["coverage", *args], stub_builders()) == 0
    assert main(["coverage", "--check", *args], stub_builders()) == 0
    frame((2020, "BG", "voted", "a"), (2020, "BG", "voted", "a")).to_parquet(
        build / "core" / "state_employment.parquet"
    )
    assert main(["coverage", "--check", *args], stub_builders()) == 1


def test_a_table_file_that_is_not_parquet_stops_the_command_with_its_name(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    build = build_folder(tmp_path / "build", tuple(item.table for item in COVERAGE_TABLES))
    broken = build / "core" / "state_employment.parquet"
    broken.write_text("not parquet", encoding="utf-8")

    code = main(
        ["coverage", "--build-dir", str(build), "--coverage-dir", str(tmp_path / "out")],
        stub_builders(),
    )

    assert code == 2
    assert str(broken) in caplog.text
    assert not (tmp_path / "out").exists()


def test_a_table_with_no_registered_builder_stops_the_command(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    build = build_folder(tmp_path / "build", tuple(item.table for item in COVERAGE_TABLES))

    code = main(
        ["coverage", "--build-dir", str(build), "--coverage-dir", str(tmp_path / "out")],
        stub_builders()[:2],
    )

    assert code == 2
    assert "no registered builder for table 'state_employment' of core" in caplog.text
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("argv", [["coverage"], ["coverage", "--check"]], ids=["write", "check"])
def test_two_counted_tables_of_one_name_stop_the_command_before_any_file_is_written(
    argv: list[str],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = build_folder(tmp_path / "build", tuple(item.table for item in COVERAGE_TABLES))
    twin = CoverageTable("state_employment", "finance", ("voted",))
    monkeypatch.setattr("core.cli.COVERAGE_TABLES", (*COVERAGE_TABLES, twin))

    code = main(
        [*argv, "--build-dir", str(build), "--coverage-dir", str(tmp_path / "out")],
        stub_builders(),
    )

    assert code == 2
    assert [r.getMessage() for r in caplog.records if r.levelname == "ERROR"] == [
        "two counted tables are named 'state_employment', of core and of finance; "
        "the summaries key the tables by name, so each name needs one counted table"
    ]
    assert not (tmp_path / "out").exists()


def test_blocked_core_skips_the_check_and_the_write_is_refused_with_blocked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    report = tmp_path / "blocked.json"
    report.write_text('{"blocked": ["core"]}', encoding="utf-8")
    args = ["--build-dir", str(tmp_path / "none"), "--coverage-dir", str(tmp_path / "out")]

    assert main(["coverage", "--check", *args, "--blocked", str(report)], stub_builders()) == 0
    assert "core: skipped, the pin report blocks it" in capsys.readouterr().out
    assert main(["coverage", *args, "--blocked", str(report)], stub_builders()) == 2
    assert "--check" in caplog.text
    assert not (tmp_path / "out").exists()

    caplog.clear()
    report.write_text('{"blocked": []}', encoding="utf-8")
    assert main(["coverage", *args, "--blocked", str(report)], stub_builders()) == 2
    assert "--check" in caplog.text
    assert not (tmp_path / "out").exists()
