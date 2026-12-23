import logging
import shutil
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from core.cli import PUBLISH_REFUSED, main
from core.publish import publisher
from core.tables.build import Builder
from tests.publish_support import AMECO, write_macro
from tests.test_publish_publisher import FakeApi, unused, write_commitments

pytestmark = pytest.mark.usefixtures("test_tables_text", "hub_check_accepts")

MACRO = Builder("macro_fr", "core", (AMECO,), unused)
FINANCE = Builder("mart_example", "finance", (AMECO,), unused)
REPEATED_KEY = "has 2 rows with a repeated key"


def put(tmp_path: Path, dataset: str, name: str, source: Path) -> Path:
    folder = tmp_path / "build" / dataset
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    shutil.copy(source, target)
    return target


def repeat_first_row(path: Path) -> None:
    table = pq.read_table(path)
    pq.write_table(table.take([0, 0, 1]), path)


def publish(tmp_path: Path, builders: list[Builder], *arguments: str) -> int:
    lock = Path(__file__).parent.parent / "sources.lock.json"
    options = ["--build-dir", str(tmp_path / "build"), "--lock", str(lock)]
    return main(["publish", *arguments, *options], builders)


def errors(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    fake = FakeApi(tmp_path, {})
    monkeypatch.setenv("HF_TOKEN", "test-value")
    monkeypatch.setattr(publisher, "HfApi", lambda: fake)
    return fake


def test_a_file_with_a_repeated_key_stops_a_real_publish_before_any_upload(
    tmp_path: Path, api: FakeApi, caplog: pytest.LogCaptureFixture
) -> None:
    bad = put(tmp_path, "core", "macro_fr.parquet", write_macro(tmp_path / "src.parquet"))
    repeat_first_row(bad)
    with caplog.at_level(logging.ERROR):
        assert publish(tmp_path, [MACRO], "core") == 2
    assert errors(caplog)[0] == PUBLISH_REFUSED % "core"
    assert [line for line in errors(caplog) if str(bad) in line and REPEATED_KEY in line]
    assert api.calls == []


def test_a_bad_file_in_the_second_dataset_stops_the_first_one_too(
    tmp_path: Path, api: FakeApi, caplog: pytest.LogCaptureFixture
) -> None:
    macro = write_macro(tmp_path / "src.parquet")
    put(tmp_path, "core", "macro_fr.parquet", macro)
    put(tmp_path, "finance", "macro_fr.parquet", macro)
    with caplog.at_level(logging.ERROR):
        assert publish(tmp_path, [MACRO, FINANCE], "core", "finance") == 2
    lines = errors(caplog)
    assert any(
        "finance/macro_fr.parquet" in line and "no registered builder" in line for line in lines
    )
    assert not any("core/macro_fr.parquet" in line for line in lines)
    assert api.calls == []


def test_a_dry_run_refuses_a_file_that_no_builder_of_its_dataset_makes_and_prints_no_card(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    macro = write_macro(tmp_path / "src.parquet")
    put(tmp_path, "core", "macro_fr.parquet", macro)
    old = put(tmp_path, "core", "old_table.parquet", write_commitments(tmp_path / "old.parquet"))
    with caplog.at_level(logging.ERROR):
        assert publish(tmp_path, [MACRO], "core", "--dry-run") == 2
    assert [line for line in errors(caplog) if str(old) in line and "has no registered" in line]
    assert capsys.readouterr().out == ""


def test_a_bad_file_in_a_dataset_with_no_builder_does_not_stop_the_others(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    macro = write_macro(tmp_path / "src.parquet")
    put(tmp_path, "core", "macro_fr.parquet", macro)
    (tmp_path / "build" / "security").mkdir()
    (tmp_path / "build" / "security" / "x.parquet").write_text("not parquet", encoding="utf-8")
    assert publish(tmp_path, [MACRO], "core", "security", "--dry-run") == 0
    out = capsys.readouterr().out
    assert "security: no builder registered, skipped" in out
    assert "data/macro_fr.parquet" in out
