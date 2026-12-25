import dataclasses
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import Source, load_manifest
from core.tables.macro_fr import CHANGES, SOURCE_IDS, assemble, builders
from core.tables.macro_fr_ameco import (
    AMECO_IDS,
    GDP_ID,
    GROSS_DEBT_ID,
    NET_LENDING_ID,
    read_series,
    real_growth,
)
from core.tables.macro_fr_eurostat import RATE_FILE, RATE_ID
from core.tables.macro_fr_insee import NET_DEBT_FILE, NET_DEBT_ID, STATE_DEBT_FILE, STATE_DEBT_ID
from core.tables.macro_fr_insee_sectors import INSEE_SECTOR_IDS
from core.tables.macro_fr_rows import Row, frame_of
from core.tables.manual import DEFAULT_ROWS_DIR, rows_path
from core.tables.schemas import KEYS, SCHEMAS
from tests.eurostat_support import write_answer as write_rate
from tests.insee_support import write_answer
from tests.periods_support import with_through
from tests.raw import RAW, require_pinned

HEADER = "CODE;COUNTRY;SUB-CHAPTER;TITLE;UNIT;2024;2025;2026;2027;"
YEARS = [2024, 2025, 2026, 2027]


def write_file(path: Path, lines: dict[str, str]) -> Path:
    """Write an AMECO text file as the Commission does: ISO-8859-1, CRLF, trailing spaces."""
    text = "\r\n".join(
        [HEADER, *(f"{code};France;x;title ;unit;{cells};" for code, cells in lines.items())]
    )
    path.write_bytes(text.encode("iso-8859-1"))
    return path


def test_only_the_listed_lines_are_read_and_na_gives_no_year(tmp_path: Path) -> None:
    path = write_file(
        tmp_path / "a.txt",
        {"FRA.1": "1.5;NA;-3;4", "DEU.1": "x;y;z;w", "FRA.2": "7;8;9;10"},
    )
    assert read_series(path, ["FRA.1", "FRA.2"], "src") == {
        "FRA.1": {2024: Decimal("1.5"), 2026: Decimal("-3"), 2027: Decimal("4")},
        "FRA.2": {2024: Decimal(7), 2025: Decimal(8), 2026: Decimal(9), 2027: Decimal(10)},
    }


def test_a_byte_that_windows_1252_lacks_is_read(tmp_path: Path) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes(f"{HEADER}\r\nFRA.1;France;x;t\x81;unit;1;2;3;4;".encode("iso-8859-1"))
    assert read_series(path, ["FRA.1"], "src") == {
        "FRA.1": {2024: Decimal(1), 2025: Decimal(2), 2026: Decimal(3), 2027: Decimal(4)}
    }


def test_a_year_cell_of_na_padded_with_spaces_gives_no_year(tmp_path: Path) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes(f"{HEADER}\r\nFRA.1;France;x;title;unit;1;2;3;NA      ;".encode("iso-8859-1"))
    assert read_series(path, ["FRA.1"], "src") == {
        "FRA.1": {2024: Decimal(1), 2025: Decimal(2), 2026: Decimal(3)}
    }


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ({"FRA.1": "1;x;3;4"}, "src: FRA.1, 2025.*Not an amount"),
        ({"FRA.2": "1;2;3;4"}, "src: no line for the series FRA.1"),
    ],
    ids=["a cell that is not a number", "a listed series with no line"],
)
def test_a_bad_cell_or_a_missing_series_stops_with_the_source_and_the_place(
    tmp_path: Path, lines: dict[str, str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        read_series(write_file(tmp_path / "a.txt", lines), ["FRA.1"], "src")


def test_growth_is_the_level_over_the_level_of_the_year_before_in_per_cent() -> None:
    levels = {2020: Decimal(100), 2021: Decimal(105), 2022: Decimal("94.5"), 2024: Decimal(100)}
    assert real_growth(levels) == {2021: Decimal(5), 2022: Decimal(-10)}


#: The last period read of each source read by periods, fixed so that a routine pin changes no test.
PINNED_THROUGH = (
    (NET_DEBT_ID, NET_DEBT_FILE, "2026-Q3"),
    (STATE_DEBT_ID, STATE_DEBT_FILE, "2026-10"),
    (RATE_ID, RATE_FILE, "2026-11"),
)


def committed_sector_rows() -> dict[str, list[Path]]:
    return {s: [rows_path(DEFAULT_ROWS_DIR, s, "macro_fr")] for s in INSEE_SECTOR_IDS}


def synthetic_inputs(tmp_path: Path) -> tuple[dict[str, list[Path]], dict[str, Source]]:
    manifest = load_manifest()
    sources = {source_id: manifest[source_id] for source_id in SOURCE_IDS}
    files = {}
    for source_id in AMECO_IDS:
        source = sources[source_id]
        cells = {code: "2;4;6;8" for code in source.access["series"]}
        if source_id == GDP_ID:
            cells["FRA.1.1.0.0.OVGD"] = "100;110;99;99"
        files[source_id] = [write_file(tmp_path / f"{source_id}.txt", cells)]
    quarters = {"2024-Q4": "10.0", "2025-Q4": "20.0", "2026-Q3": "30.0"}
    files[NET_DEBT_ID] = [write_answer(tmp_path / NET_DEBT_FILE, quarters)]
    months = {"2026-09": "2.0", "2026-10": "3.0", "2026-11": "4.0"}
    files[STATE_DEBT_ID] = [
        write_answer(tmp_path / STATE_DEBT_FILE, months, idbank="001739081", unit_mult="6")
    ]
    files[RATE_ID] = [write_rate(tmp_path / RATE_FILE, {"2026-10": "4.89", "2026-11": "4.81"})]
    files.update(committed_sector_rows())
    for source_id, file_key, through in PINNED_THROUGH:
        sources.update(with_through(source_id, file_key, through))
    return files, sources


def test_rows_have_the_unit_sector_scale_and_forecast_flag_of_their_series(tmp_path: Path) -> None:
    files, sources = synthetic_inputs(tmp_path)
    frame = assemble(files, sources)
    got = {
        (row.indicator, row.unit, row.year): (row.sector, row.value, row.is_forecast)
        for row in frame.itertuples()
        if pd.isna(row.month) and row.source_id not in INSEE_SECTOR_IDS
    }
    monthly = {
        (row.indicator, row.year, row.month): (
            row.sector if isinstance(row.sector, str) else None,
            row.value,
            row.unit,
            row.is_forecast,
        )
        for row in frame.itertuples()
        if not pd.isna(row.month)
    }
    assert got[("net_lending", "eur", 2025)] == ("S13", 4e9, False)
    assert got[("net_lending", "pct_gdp", 2026)] == ("S13", 6.0, True)
    assert got[("gross_debt_linked", "eur", 2024)] == ("S13", 2e9, False)
    assert got[("net_debt", "eur", 2025)] == ("S13", 20e9, False)
    gdp_sector, gdp_value, gdp_forecast = got[("gdp", "eur", 2027)]
    assert pd.isna(gdp_sector)
    assert (gdp_value, gdp_forecast) == (8e9, True)
    assert got[("real_growth", "pct", 2025)][1] == pytest.approx(10.0)
    assert got[("real_growth", "pct", 2026)][1] == pytest.approx(-10.0)
    assert ("real_growth", "pct", 2024) not in got
    assert monthly == {
        ("state_debt", 2026, 9): ("state", 2e6, "eur", False),
        ("state_debt", 2026, 10): ("state", 3e6, "eur", False),
        ("long_term_rate", 2026, 10): (None, 4.89, "pct", False),
        ("long_term_rate", 2026, 11): (None, 4.81, "pct", False),
    }
    by_sector = frame.set_index(["source_id", "indicator", "sector", "unit", "year"])["value"]
    assert by_sector[("insee-debt-sector", "gross_debt", "S1311", "eur", 2025)] == 2891.7e9
    assert by_sector[("insee-deficit-sector", "net_lending", "state", "pct_gdp", 2025)] == -4.3
    SCHEMAS["macro_fr"].validate(frame)
    assert not frame.duplicated(list(KEYS["macro_fr"])).any()


def test_the_forecast_years_follow_the_date_of_last_update_of_each_entry(tmp_path: Path) -> None:
    files, sources = synthetic_inputs(tmp_path)
    older = dataclasses.replace(
        sources[GROSS_DEBT_ID].last_update,
        date=sources[GROSS_DEBT_ID].last_update.date.replace(year=2025),
    )
    sources[GROSS_DEBT_ID] = dataclasses.replace(sources[GROSS_DEBT_ID], last_update=older)
    frame = assemble(files, sources)
    first_forecast = frame[frame["is_forecast"]].groupby("source_id")["year"].min().to_dict()
    assert first_forecast == {GDP_ID: 2026, GROSS_DEBT_ID: 2025, NET_LENDING_ID: 2026}


def test_a_series_that_the_manifest_entry_does_not_list_stops_the_build(tmp_path: Path) -> None:
    files, sources = synthetic_inputs(tmp_path)
    access = dict(sources[GDP_ID].access, series=["FRA.1.0.0.0.UVGD"])
    sources[GDP_ID] = dataclasses.replace(sources[GDP_ID], access=access)
    with pytest.raises(ValueError, match="ameco-gdp: access.series does not list FRA.1.1.0.0.OVGD"):
        assemble(files, sources)


def test_the_one_builder_of_the_table_declares_a_note_for_each_source() -> None:
    (builder,) = builders()
    assert (builder.table, builder.dataset) == ("macro_fr", "core")
    assert set(builder.changes) == set(builder.source_ids) == set(CHANGES)


def test_the_pinned_files_give_the_series_of_the_ticket_from_their_first_year() -> None:
    require_pinned(*SOURCE_IDS)
    manifest = load_manifest()
    files = {
        source_id: [RAW / source_id / manifest[source_id].access["member"]]
        for source_id in AMECO_IDS
    }
    files[NET_DEBT_ID] = [RAW / NET_DEBT_ID / NET_DEBT_FILE]
    files[STATE_DEBT_ID] = [RAW / STATE_DEBT_ID / STATE_DEBT_FILE]
    files[RATE_ID] = [RAW / RATE_ID / RATE_FILE]
    files.update(committed_sector_rows())
    frame = assemble(files, manifest)
    SCHEMAS["macro_fr"].validate(frame)
    assert not frame.duplicated(list(KEYS["macro_fr"])).any()
    own = frame[~frame["source_id"].isin(INSEE_SECTOR_IDS)]
    firsts = own.groupby(["indicator", "unit"])["year"].min().to_dict()
    assert firsts == {
        ("net_lending", "eur"): 1960,
        ("net_lending", "pct_gdp"): 1960,
        ("primary_balance", "eur"): 1978,
        ("primary_balance", "pct_gdp"): 1978,
        ("interest_expenditure", "eur"): 1978,
        ("interest_expenditure", "pct_gdp"): 1978,
        ("gross_debt", "eur"): 1977,
        ("gross_debt", "pct_gdp"): 1995,
        ("gross_debt_linked", "eur"): 1977,
        ("gross_debt_linked", "pct_gdp"): 1977,
        ("gdp", "eur"): 1960,
        ("real_growth", "pct"): 1961,
        ("net_debt", "eur"): 1995,
        ("state_debt", "eur"): 2009,
        ("long_term_rate", "pct"): 1980,
    }
    growth = frame[frame["indicator"] == "real_growth"].set_index("year")["value"]
    assert growth[1961] == pytest.approx(4.946425, abs=1e-6)
    assert growth[1962] == pytest.approx(6.856265, abs=1e-6)
    assert sorted(frame[frame["is_forecast"]]["year"].unique()) == [2026, 2027, 2028]


def test_a_monthly_row_and_a_yearly_row_make_one_frame_of_the_schema() -> None:
    frame = frame_of(
        [
            Row(2020, None, "gdp", None, 1.0, "eur", False, "a"),
            Row(2020, 3, "x", "S13", 2.0, "pct", False, "b"),
        ]
    )
    assert frame["month"].tolist() == [pd.NA, 3]
    SCHEMAS["macro_fr"].validate(frame)
