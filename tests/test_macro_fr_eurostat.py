import dataclasses
from pathlib import Path

import pytest

from core.sources.manifest import Source, load_manifest
from core.sources.periods import FORMS
from core.tables.macro_fr_eurostat import RATE_FILE, RATE_ID, long_term_rate_rows
from tests.eurostat_support import answer, write_answer
from tests.raw import RAW, require_pinned

MONTHS = {"1980-01": "11.68000", "1980-02": "13.40000", "1980-03": "-0.50000", "1980-04": "9.0"}


def source_through(through: str) -> dict[str, Source]:
    source = load_manifest()[RATE_ID]
    assert source.last_update is not None
    last_update = dataclasses.replace(source.last_update, through={RATE_FILE: through})
    return {RATE_ID: dataclasses.replace(source, last_update=last_update)}


def rows_of(path: Path, through: str) -> list[tuple[int, int | None, float]]:
    rows = long_term_rate_rows({RATE_ID: [path]}, source_through(through))
    assert {(r.indicator, r.sector, r.unit, r.is_forecast, r.source_id) for r in rows} == {
        ("long_term_rate", None, "pct", False, RATE_ID)
    }
    return [(row.year, row.month, row.value) for row in rows]


def test_a_month_gives_its_rate_in_per_cent_and_a_later_month_is_left_out(tmp_path: Path) -> None:
    path = write_answer(tmp_path / RATE_FILE, MONTHS)
    assert rows_of(path, "1980-03") == [(1980, 1, 11.68), (1980, 2, 13.4), (1980, 3, -0.5)]


def test_one_more_month_changes_the_file_but_not_the_period_checksum_nor_the_rows(
    tmp_path: Path,
) -> None:
    form = FORMS["eurostat_sdmx_csv_periods"]
    before = write_answer(tmp_path / "a.csv", MONTHS)
    after = write_answer(
        tmp_path / "b.csv", {**MONTHS, "1980-05": "8.0"}, last_update="12/01/27 11:00:00"
    )
    assert before.read_bytes() != after.read_bytes()
    assert form.checksum(before.read_bytes(), "1980-04") == form.checksum(
        after.read_bytes(), "1980-04"
    )
    assert rows_of(before, "1980-04") == rows_of(after, "1980-04")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (answer(MONTHS, geo="DE"), "eurostat-long-term-rate: the answer has 0 series"),
        (answer({**MONTHS, "1980-02": "n/a"}), "eurostat-long-term-rate: 1980-02.*Not an amount"),
        (answer({**MONTHS, "1980-02": ""}), "eurostat-long-term-rate: 1980-02: the value is empty"),
    ],
    ids=["no series of France", "a value that is not a number", "an empty value"],
)
def test_an_answer_that_breaks_the_series_or_a_value_stops_the_build_naming_the_source(
    tmp_path: Path, content: bytes, message: str
) -> None:
    path = tmp_path / RATE_FILE
    path.write_bytes(content)
    with pytest.raises(ValueError, match=message):
        rows_of(path, "1980-04")


def test_the_pinned_answer_gives_one_row_for_each_month_from_january_1980_to_november_2026() -> (
    None
):
    require_pinned(f"{RATE_ID}/{RATE_FILE}")
    rows = rows_of(RAW / RATE_ID / RATE_FILE, "2026-11")
    assert (rows[0], rows[-1]) == ((1980, 1, 11.68), (2026, 11, 4.81))
    assert len(rows) == 47 * 12 - 1
