import dataclasses
from pathlib import Path

import pytest

from core.sources.manifest import Source, load_manifest
from core.sources.periods import FORMS
from core.tables.build import BuildError
from core.tables.macro_fr_insee import NET_DEBT_FILE, NET_DEBT_ID, net_debt_rows
from tests.insee_support import answer, write_answer
from tests.raw import RAW, require_pinned

QUARTERS = {
    "1995-Q3": "1.0",
    "1995-Q4": "2.5",
    "1996-Q1": "3.0",
    "1996-Q4": "4.0",
    "1997-Q1": "5.0",
    "1997-Q4": "6.0",
}


def source_through(through: str) -> dict[str, Source]:
    source = load_manifest()[NET_DEBT_ID]
    assert source.last_update is not None
    last_update = dataclasses.replace(source.last_update, through={NET_DEBT_FILE: through})
    return {NET_DEBT_ID: dataclasses.replace(source, last_update=last_update)}


def rows_of(path: Path, through: str) -> list[tuple[int, float]]:
    rows = net_debt_rows({NET_DEBT_ID: [path]}, source_through(through))
    assert {(r.month, r.indicator, r.sector, r.unit, r.is_forecast, r.source_id) for r in rows} == {
        (None, "net_debt", "S13", "eur", False, NET_DEBT_ID)
    }
    return [(row.year, row.value) for row in rows]


def test_a_year_takes_its_fourth_quarter_in_euros_and_a_later_year_is_left_out(
    tmp_path: Path,
) -> None:
    path = write_answer(tmp_path / NET_DEBT_FILE, QUARTERS)
    assert rows_of(path, "1997-Q1") == [(1995, 2.5e9), (1996, 4.0e9)]
    assert rows_of(path, "1997-Q4") == [(1995, 2.5e9), (1996, 4.0e9), (1997, 6.0e9)]


def test_one_more_quarter_changes_the_file_but_not_the_period_checksum_nor_the_rows(
    tmp_path: Path,
) -> None:
    form = FORMS["insee_sdmx_periods"]
    before = write_answer(tmp_path / "a.xml", QUARTERS)
    after = write_answer(
        tmp_path / "b.xml", {**QUARTERS, "1998-Q1": "7.0"}, request_time="2026-12-25T01:00:00"
    )
    assert before.read_bytes() != after.read_bytes()
    assert form.checksum(before.read_bytes(), "1997-Q4") == form.checksum(
        after.read_bytes(), "1997-Q4"
    )
    assert rows_of(before, "1997-Q4") == rows_of(after, "1997-Q4")


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"idbank": "010777612"}, "insee-net-debt: the answer has no series 010777611"),
        ({"unit_mult": "6"}, "insee-net-debt: series 010777611 has .*UNIT_MULT '6'"),
        ({"unit_measure": "POURCENT"}, "insee-net-debt: series 010777611 has .*'POURCENT'"),
    ],
    ids=["no series of the idbank", "other power of ten", "other unit"],
)
def test_an_answer_without_the_series_or_with_another_unit_stops_the_build_naming_the_source(
    tmp_path: Path, options: dict[str, str], message: str
) -> None:
    path = tmp_path / NET_DEBT_FILE
    path.write_bytes(answer(QUARTERS, **options))
    with pytest.raises(BuildError, match=message):
        rows_of(path, "1997-Q4")


def test_the_pinned_answer_gives_one_row_for_each_year_from_1995_to_2025() -> None:
    require_pinned(f"{NET_DEBT_ID}/{NET_DEBT_FILE}")
    path = RAW / NET_DEBT_ID / NET_DEBT_FILE
    rows = rows_of(path, "2026-Q3")
    assert [year for year, _ in rows] == list(range(1995, 2026))
    assert dict(rows)[2025] == pytest.approx(3242.8e9)
