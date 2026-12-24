import dataclasses
from pathlib import Path

import pytest

from core.sources.manifest import Source, load_manifest
from core.sources.periods import FORMS
from core.tables.build import BuildError
from core.tables.macro_fr_insee import (
    NET_DEBT_FILE,
    NET_DEBT_ID,
    STATE_DEBT_FILE,
    STATE_DEBT_ID,
    net_debt_rows,
    state_debt_rows,
)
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


def test_an_empty_fourth_quarter_stops_the_build_naming_the_source_and_the_period(
    tmp_path: Path,
) -> None:
    path = write_answer(tmp_path / NET_DEBT_FILE, {**QUARTERS, "1996-Q4": ""})
    with pytest.raises(BuildError, match="insee-net-debt: series 010777611, 1996-Q4: .*empty"):
        rows_of(path, "1997-Q4")


def test_the_pinned_answer_gives_one_row_for_each_year_from_1995_to_2025() -> None:
    require_pinned(f"{NET_DEBT_ID}/{NET_DEBT_FILE}")
    path = RAW / NET_DEBT_ID / NET_DEBT_FILE
    rows = rows_of(path, "2026-Q3")
    assert [year for year, _ in rows] == list(range(1995, 2026))
    assert dict(rows)[2025] == pytest.approx(3242.8e9)


MONTHS = {"2009-01": "1018094", "2009-02": "1030000", "2009-03": "1041000", "2009-04": "1050000"}


def state_rows_of(path: Path, through: str) -> list[tuple[int, int | None, float]]:
    source = load_manifest()[STATE_DEBT_ID]
    assert source.last_update is not None
    last_update = dataclasses.replace(source.last_update, through={STATE_DEBT_FILE: through})
    sources = {STATE_DEBT_ID: dataclasses.replace(source, last_update=last_update)}
    rows = state_debt_rows({STATE_DEBT_ID: [path]}, sources)
    assert {(r.indicator, r.sector, r.unit, r.is_forecast, r.source_id) for r in rows} == {
        ("state_debt", "state", "eur", False, STATE_DEBT_ID)
    }
    return [(row.year, row.month, row.value) for row in rows]


def test_a_month_of_the_state_debt_is_in_euros_from_millions_and_a_later_month_is_left_out(
    tmp_path: Path,
) -> None:
    path = write_answer(tmp_path / STATE_DEBT_FILE, MONTHS, idbank="001711531", unit_mult="6")
    assert state_rows_of(path, "2009-03") == [
        (2009, 1, 1018094e6),
        (2009, 2, 1030000e6),
        (2009, 3, 1041000e6),
    ]


def test_one_more_month_of_the_state_debt_changes_the_file_but_not_the_period_checksum_nor_rows(
    tmp_path: Path,
) -> None:
    form = FORMS["insee_sdmx_periods"]
    options = {"idbank": "001711531", "unit_mult": "6"}
    before = write_answer(tmp_path / "a.xml", MONTHS, **options)
    after = write_answer(
        tmp_path / "b.xml",
        {**MONTHS, "2009-05": "1.0"},
        request_time="2026-12-25T01:00:00",
        **options,
    )
    assert before.read_bytes() != after.read_bytes()
    assert form.checksum(before.read_bytes(), "2009-04") == form.checksum(
        after.read_bytes(), "2009-04"
    )
    assert state_rows_of(before, "2009-04") == state_rows_of(after, "2009-04")


def test_the_state_debt_in_billions_stops_the_build_naming_the_source(tmp_path: Path) -> None:
    path = write_answer(tmp_path / STATE_DEBT_FILE, MONTHS, idbank="001711531", unit_mult="9")
    with pytest.raises(BuildError, match="insee-state-debt: series 001711531 has .*UNIT_MULT '9'"):
        state_rows_of(path, "2009-04")


def test_the_pinned_state_debt_runs_from_january_2009_to_october_2026() -> None:
    require_pinned(f"{STATE_DEBT_ID}/{STATE_DEBT_FILE}")
    rows = state_rows_of(RAW / STATE_DEBT_ID / STATE_DEBT_FILE, "2026-10")
    assert (rows[0], rows[-1]) == ((2009, 1, 1018094e6), (2026, 10, 2921147e6))
    assert len(rows) == 214
