import logging
import re
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.numbers import AmountError
from core.sources.manifest import load_manifest
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2021_2022 import (
    CellDifference,
    check_rows,
    parse_credits,
    read_credits,
    rows_off_code_titre,
)
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "voted_2021_2022"
FULL_FILES = {
    "voted-2021": RAW / "voted-2021" / "LFI2021_crédits-AE_CP.csv",
    "voted-2022": RAW / "voted-2022" / "LFI2022_detaillee.csv",
}
#: Bill, amendments, voted and voted T2 of each year, part and credit type (parent issue #25).
MEASURED = {
    ("voted-2021", "BG", "AE"): (553057900544, 9779490287, 562837390831, 135466031205),
    ("voted-2021", "BG", "CP"): (504804184190, 9465433391, 514269617581, 135466031205),
    ("voted-2021", "CAS", "AE"): (75932239359, 1196000000, 77128239359, 58687399703),
    ("voted-2021", "CAS", "CP"): (76040189359, 1196000000, 77236189359, 58687399703),
    ("voted-2021", "CCF", "AE"): (128597748780, 871000000, 129468748780, 0),
    ("voted-2021", "CCF", "CP"): (128759306930, 854000000, 129613306930, 0),
    ("voted-2021", "BA", "AE"): (2499366288, -6090474, 2493275814, 1276603689),
    ("voted-2021", "BA", "CP"): (2424573288, -6090474, 2418482814, 1276603689),
    ("voted-2022", "BG", "AE"): (677062955621, 40596889425, 717659845047, 138102333042),
    ("voted-2022", "BG", "CP"): (515620716714, 6893997112, 522514713827, 138102333042),
    ("voted-2022", "CAS", "AE"): (72299178576, 784076062, 73083254638, 59629600191),
    ("voted-2022", "CAS", "CP"): (72448078576, 784076062, 73232154638, 59629600191),
    ("voted-2022", "CCF", "AE"): (131137279884, 1409000000, 132546279884, 0),
    ("voted-2022", "CCF", "CP"): (131070582456, 265000000, 131335582456, 0),
    ("voted-2022", "BA", "AE"): (2528512157, -157279, 2528354878, 1276960810),
    ("voted-2022", "BA", "CP"): (2530947206, -157279, 2530789927, 1276960810),
}


def fixture(year: int) -> pd.DataFrame:
    return read_credits(FIXTURES / f"credits-{year}.csv")


def parsed(year: int, table: pd.DataFrame | None = None):
    table = fixture(year) if table is None else table
    return parse_credits(table, load_manifest()[f"voted-{year}"])


def amounts(rows: pd.DataFrame, programme: str, group: str, stage: str) -> float:
    found = rows[
        (rows["programme_code"] == programme)
        & (rows["title_group"] == group)
        & (rows["stage"] == stage)
    ]
    assert len(found) == 1
    return found["amount_eur"].iloc[0]


def test_fixtures_give_validated_rows_and_labels_of_each_part_and_credit_type() -> None:
    for year in (2021, 2022):
        result = parsed(year)
        assert {key[0] for key in result} == {"BG", "CAS", "CCF", "BA"}
        for rows, labels in result.values():
            validate_table(rows, "state_budget_lines")
            validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
            assert set(rows["year"]) == {year}
            assert set(rows["stage"]) == {"bill", "amendments", "voted"}
    labels = parsed(2021)[("BA", "AE")][1].set_index("programme_code")
    assert labels.loc["612", "mission_code"] == "XC"
    assert labels.loc["612", "programme_label"] == "Navigation aérienne"


def test_t2_columns_give_t2_and_ht2_columns_give_other_in_each_stage() -> None:
    rows, _ = parsed(2021)[("BG", "AE")]
    assert amounts(rows, "124", "T2", "bill") == 151091513 + 86187811
    assert amounts(rows, "124", "T2", "voted") == 151091513 + 86187811
    for stage in ("bill", "voted"):
        assert amounts(rows, "101", "other", stage) == 45000 + 533092043 + 865000
    assert amounts(rows, "102", "other", "bill") == 2337019078
    cp, _ = parsed(2022)[("BG", "CP")]
    assert amounts(cp, "124", "other", "voted") == 14388622 + 55897047


def test_a_programme_with_no_staff_cost_gives_t2_rows_of_zero() -> None:
    rows, _ = parsed(2021)[("BG", "CP")]
    assert amounts(rows, "101", "T2", "voted") == 0
    assert amounts(rows, "101", "T2", "bill") == 0


def test_annex_rows_with_no_code_titre_and_no_category_give_other_and_t2_zero() -> None:
    table = fixture(2021)
    annex = table[table["type mission"] == "BA"]
    assert set(annex["code titre"]) == {""}
    assert set(annex["catégorie"]) == {""}
    rows, _ = parsed(2021)[("BA", "AE")]
    assert set(rows["title_group"]) == {"T2", "other"}
    assert amounts(rows, "612", "other", "voted") == 245478210 + 405276146 - 3342020
    assert amounts(rows, "612", "T2", "voted") == 0


def test_empty_lines_at_the_end_of_the_file_give_no_row() -> None:
    table = fixture(2021)
    raw_lines = (FIXTURES / "credits-2021.csv").read_bytes().count(b"\n")
    assert raw_lines - 1 - len(table) == 6
    assert table.index[-1] == 13


def test_negative_amendments_are_kept_and_voted_is_published() -> None:
    rows, _ = parsed(2021)[("BG", "AE")]
    assert amounts(rows, "217", "T2", "amendments") == -946653
    assert amounts(rows, "217", "T2", "voted") == 361779518
    assert amounts(rows, "102", "other", "amendments") == -29934392
    cas, _ = parsed(2022)[("CAS", "AE")]
    assert amounts(cas, "723", "other", "amendments") == -4393173


def test_the_year_is_the_year_of_the_manifest_entry_because_the_file_has_no_year() -> None:
    rows, labels = parse_credits(fixture(2021), load_manifest()["voted-2022"])[("BG", "AE")]
    assert set(rows["year"]) == {2022}
    assert set(rows["source_id"]) == {"voted-2022"}
    assert set(labels["year"]) == {2022}


def test_an_unknown_budget_part_makes_the_parser_fail() -> None:
    table = fixture(2021)
    table.loc[2, "type mission"] = "XX"
    with pytest.raises(BudgetRowError, match="voted-2021: line 2: Unknown budget part: 'XX'"):
        parsed(2021, table)


def test_a_missing_amount_column_makes_the_parser_fail() -> None:
    with pytest.raises(BudgetRowError, match="no column .*ae ht2 amd"):
        parsed(2021, fixture(2021).drop(columns=["ae ht2 amd"]))


def test_the_header_is_read_with_the_case_ignored_and_the_spaces_collapsed() -> None:
    header = (FIXTURES / "credits-2022.csv").read_bytes().split(b"\r\n")[0].decode("cp1252")
    assert "AE HT2 amd" in header and "CP HT2 AMD" in header
    assert {"ae ht2 amd", "cp ht2 amd", "ae ( t2 + ht2) lfi"} <= set(fixture(2022).columns)


def test_fixture_2021_follows_the_row_rule_and_fixture_2022_shows_programme_124() -> None:
    assert check_rows(fixture(2021), "x") == []
    assert check_rows(fixture(2022), "x") == [
        CellDifference(5, "ae ht2 lfi", Decimal(55926368), Decimal(55926369)),
        CellDifference(5, "cp ht2 lfi", Decimal(55897046), Decimal(55897047)),
    ]


@pytest.mark.parametrize(
    ("column", "value", "reported"),
    [
        ("ae ( t2 + ht2) lfi", "45 001", ["ae ( t2 + ht2) lfi"]),
        ("ae ht2 lfi", "45 001", ["ae ( t2 + ht2) lfi", "ae ht2 lfi"]),
        ("ae ht2 amd", "1", ["ae ht2 lfi"]),
        ("ae ht2 amd", "", []),
    ],
)
def test_the_row_check_reports_a_total_or_a_vote_that_differs(
    column: str, value: str, reported: list[str]
) -> None:
    table = fixture(2021)
    table.loc[2, column] = value
    assert [(d.line, d.column) for d in check_rows(table, "x")] == [(2, name) for name in reported]


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("ae ht2 lfi", "4x5", "Not an amount: '4x5'"),
        ("ae ( t2 + ht2) lfi", "4x5", "Not an amount: '4x5'"),
        ("ae ht2 lfi", "45,123", "amount 45.123 has more than 2 decimals"),
    ],
)
def test_a_bad_amount_of_the_row_check_names_the_source_the_line_and_the_column(
    column: str, value: str, message: str
) -> None:
    table = fixture(2021)
    table.loc[3, column] = value
    place = f"voted-2021: line 3, column '{re.escape(column)}': {message}"
    with pytest.raises(AmountError, match=place):
        parsed(2021, table)


def test_a_difference_of_the_row_check_is_logged_and_the_vote_is_loaded_as_published(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        rows, _ = parsed(2022)[("BG", "AE")]
    assert [record.getMessage() for record in caplog.records] == [
        "voted-2022: line 5, ae ht2 lfi: expected 55926368, found 55926369",
        "voted-2022: line 5, cp ht2 lfi: expected 55897046, found 55897047",
    ]
    assert amounts(rows, "124", "other", "voted") == 14189298 + 55926369


@pytest.mark.parametrize(
    ("code_titre", "column", "value", "off"),
    [
        ("2", "ae ht2 plf", "45 000", True),
        ("3", "cp t2 lfi", "1 000", True),
        ("3", "cp t2 lfi", "0", False),
        ("", "cp t2 lfi", "1 000", False),
    ],
)
def test_the_title_group_check_compares_the_amount_columns_with_code_titre(
    code_titre: str, column: str, value: str, off: bool
) -> None:
    table = fixture(2021)
    table.loc[2, ["code titre", column]] = [code_titre, value]
    assert (2 in rows_off_code_titre(table)) == off


@pytest.mark.parametrize("source_id", sorted(FULL_FILES))
def test_full_files_give_the_published_totals_and_the_two_cells_of_programme_124(
    source_id: str,
) -> None:
    require_pinned(f"{source_id}/{FULL_FILES[source_id].name}")
    table = read_credits(FULL_FILES[source_id])
    off = check_rows(table, "x")
    expected = [] if source_id == "voted-2021" else ["ae ht2 lfi", "cp ht2 lfi"]
    assert [d.column for d in off] == expected
    assert all(table.loc[d.line, "programme"] == "124" for d in off)
    assert rows_off_code_titre(table) == []
    result = parse_credits(table, load_manifest()[source_id])
    for (source, part, credit), (bill, amendments, voted, voted_t2) in MEASURED.items():
        if source != source_id:
            continue
        rows, labels = result[(part, credit)]
        by_stage = {s: rows[rows["stage"] == s] for s in ("bill", "amendments", "voted")}
        assert loaded_total(by_stage["bill"]) == bill
        assert loaded_total(by_stage["amendments"]) == amendments
        assert loaded_total(by_stage["voted"]) == voted
        assert loaded_total(by_stage["voted"], "T2") == voted_t2
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
