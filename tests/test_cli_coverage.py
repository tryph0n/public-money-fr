from pathlib import Path

import pandas as pd
import pytest

from core.cli import main
from core.tables.coverage import COVERAGE_TABLES, CoverageError, load_frames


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
        code = main([*argv, "--build-dir", str(build), "--coverage-dir", str(out)])

        assert code == 2
    assert str(build / "core" / "state_revenue_lines.parquet") in caplog.text
    assert not out.exists()
    with pytest.raises(CoverageError, match="state_revenue_lines.parquet: missing"):
        load_frames(build, COVERAGE_TABLES)


def test_the_command_writes_then_checks_then_reports_a_stale_summary(tmp_path: Path) -> None:
    build = build_folder(tmp_path / "build", tuple(item.table for item in COVERAGE_TABLES))
    args = ["--build-dir", str(build), "--coverage-dir", str(tmp_path / "out")]

    assert main(["coverage", *args]) == 0
    assert main(["coverage", "--check", *args]) == 0
    frame((2020, "BG", "voted", "a"), (2020, "BG", "voted", "a")).to_parquet(
        build / "core" / "state_employment.parquet"
    )
    assert main(["coverage", "--check", *args]) == 1
