from pathlib import Path

import pytest

from core.tables.macro_fr_rows import Row, frame_of
from core.tables.writer import TableError, write_table


@pytest.mark.parametrize("sector", ["S13", "S1311", "S1313", "S1314", "state", None])
def test_a_listed_sector_or_no_sector_is_written(tmp_path: Path, sector: str | None) -> None:
    frame = frame_of([Row(2020, None, "x", sector, 1.0, "eur", False, "a")])
    write_table(frame, "macro_fr", tmp_path / "t.parquet", ["a"])
    assert (tmp_path / "t.parquet").exists()


@pytest.mark.parametrize("sector", ["S1312", "S13111", "central", ""])
def test_a_sector_outside_the_list_makes_the_write_raise(tmp_path: Path, sector: str) -> None:
    frame = frame_of([Row(2020, None, "x", sector, 1.0, "eur", False, "a")])
    with pytest.raises(TableError, match="sector"):
        write_table(frame, "macro_fr", tmp_path / "t.parquet", ["a"])
    assert not (tmp_path / "t.parquet").exists()
