from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.numbers import AmountError
from core.tables.execution_plr import (
    check_footer_totals,
    clean_credits,
    parse_credits,
    read_credits,
    read_nomenclature,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned
from tests.workbook import write_workbook

NAN = float("nan")
COLUMNS = [
    "exercice",
    "loi",
    "typeBudget",
    "ministere",
    "mission",
    "programme",
    "action",
    "sous_action",
    "categorie",
    "titre",
    "AE EXEC",
    "CP EXEC",
]
PROGRAMMES = {
    "348": "Rénovation des cités administratives",
    "105": "Action de la France",
    "624": "Pilotage",
}
MISSIONS = {
    "TR": "Action et transformation publiques",
    "AA": "Action extérieure",
    "XJ": "Contrôle aérien",
}


def sheet(*rows: list) -> pd.DataFrame:
    return pd.DataFrame(list(rows), columns=COLUMNS, dtype=object)


ROW_2020 = [2020, "PLR", "BG", 7, "TR", 348, "348-11", NAN, 31, 3, 2824855.8, 3967514.59]
ANNEX_NO_TITLE = [2020, "PLR", "BA", 12, "XJ", 624, "624-04", NAN, NAN, NAN, 24616144, 29634884]
FOOTERS = [
    [NAN] * 10 + ["Expr1", "Expr2"],
    [NAN] * 10 + [752653277855, 745988032259],
    [NAN] * 12,
]


def parse(rows: pd.DataFrame, year: int = 2020):
    table, _ = clean_credits(rows, "execution-2020")
    return parse_credits(table, PROGRAMMES, MISSIONS, year=year, source_id="execution-2020")


def test_a_2020_row_gives_programme_text_title_and_year_and_the_footers_give_no_row() -> None:
    parsed = parse(sheet(ROW_2020, *FOOTERS))
    assert set(parsed) == {(p, c) for p in ("BG", "CAS", "CCF", "BA") for c in ("AE", "CP")}
    rows, labels = parsed[("BG", "AE")]
    assert rows.to_dict("records") == [
        {
            "year": 2020,
            "budget_part": "BG",
            "programme_code": "348",
            "title_group": "other",
            "stage": "executed",
            "credit_type": "AE",
            "basis": "budget",
            "amount_eur": Decimal("2824855.80"),
            "source_id": "execution-2020",
        }
    ]
    assert labels.iloc[0]["programme_label"] == PROGRAMMES["348"]
    assert labels.iloc[0]["mission_label"] == MISSIONS["TR"]
    assert sum(len(rows) for rows, _ in parsed.values()) == 2
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)


def test_a_float_amount_is_read_from_its_shortest_text() -> None:
    table, _ = clean_credits(sheet(ROW_2020), "execution-2020")
    assert table.loc[2, "AE EXEC"] == Decimal("2824855.80")


@pytest.mark.parametrize("empty", [None, NAN])
@pytest.mark.parametrize(("empty_column", "kept"), [("AE EXEC", "CP"), ("CP EXEC", "AE")])
def test_an_empty_amount_cell_gives_no_row_and_the_other_cell_of_the_row_still_does(
    empty: object, empty_column: str, kept: str
) -> None:
    row = [*ROW_2020[:10], 2824855.8, 3967514.59]
    row[COLUMNS.index(empty_column)] = empty
    parsed = parse(sheet(row))
    empty_rows, _ = parsed[("BG", "AE" if kept == "CP" else "CP")]
    assert empty_rows.empty
    rows, _ = parsed[("BG", kept)]
    assert rows["amount_eur"].tolist() == [
        Decimal("2824855.80") if kept == "AE" else Decimal("3967514.59")
    ]


def test_an_amount_with_an_exponent_fails() -> None:
    row = [*ROW_2020[:10], 1e16, 1]
    with pytest.raises(BudgetRowError, match="exponent"):
        clean_credits(sheet(row), "execution-2020")


def test_annex_rows_with_no_title_and_no_category_are_unsplit() -> None:
    rows, _ = parse(sheet(ANNEX_NO_TITLE))[("BA", "CP")]
    assert rows["title_group"].tolist() == ["unsplit"]
    assert rows["amount_eur"].tolist() == [29634884]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"exercice": 2019}, "year '2019'"),
        ({"typeBudget": "XX"}, "Unknown budget part: 'XX'"),
        ({"programme": 999}, "no programme label for \\['999'\\]"),
        ({"mission": "ZZ"}, "no mission label for \\['ZZ'\\]"),
    ],
)
def test_a_row_that_breaks_a_rule_makes_the_parser_fail(change: dict, message: str) -> None:
    rows = sheet(ROW_2020)
    for column, value in change.items():
        rows.loc[0, column] = value
    with pytest.raises(BudgetRowError, match=message):
        parse(rows)


def test_footer_totals_are_checked_against_the_rows_with_a_tolerance_per_cell() -> None:
    table, footers = clean_credits(sheet(ROW_2020, ANNEX_NO_TITLE, *FOOTERS), "x")
    assert footers == [(Decimal(752653277855), Decimal(745988032259))]
    name, expected, found, tolerance = check_footer_totals(table, footers * 2)[0]
    assert (name, found, tolerance) == (
        "footer non-annex AE",
        Decimal("2824855.80"),
        Decimal("0.5"),
    )
    assert expected - found > tolerance
    with pytest.raises(BudgetRowError, match="expected 0 or 2"):
        check_footer_totals(table, footers)
    assert check_footer_totals(table, []) == []


@pytest.mark.parametrize(
    ("year", "sums"),
    [
        pytest.param(
            2019,
            {
                ("BG", "AE"): "485690302059.31",
                ("BG", "CP"): "476132554914.24",
                ("CAS", "AE"): "71953772896.37",
                ("CAS", "CP"): "71719047735.69",
                ("CCF", "AE"): "117766397678.14",
                ("CCF", "CP"): "119498625214.40",
                ("BA", "AE"): "2313160685",
                ("BA", "CP"): "2265497740",
            },
        ),
        pytest.param(
            2020,
            {
                ("BG", "AE"): "547708374995.21",
                ("BG", "CP"): "540699170051.32",
                ("CAS", "AE"): "80979740409.88",
                ("CAS", "CP"): "80688634663.68",
                ("CCF", "AE"): "123965163503.15",
                ("CCF", "CP"): "124600228685.04",
                ("BA", "AE"): "2227802466",
                ("BA", "CP"): "2223846998",
            },
        ),
    ],
)
def test_full_workbooks_give_the_measured_totals_and_pass_the_footer_check(
    year: int, sums: dict
) -> None:
    require_pinned(
        f"execution-{year}/PLR{year}-Credits_Destination_Nature.xls",
        f"execution-{year}/PLR{year}-Nomenclature.xls",
    )
    folder = RAW / f"execution-{year}"
    table, footers = read_credits(folder / f"PLR{year}-Credits_Destination_Nature.xls", "x")
    programmes, missions = read_nomenclature(folder / f"PLR{year}-Nomenclature.xls")
    parsed = parse_credits(table, programmes, missions, year=year, source_id=f"execution-{year}")
    for key, expected in sums.items():
        rows, labels = parsed[key]
        assert sum(rows["amount_eur"], Decimal(0)) == Decimal(expected)
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert len(footers) == (2 if year == 2020 else 0)
    for check, expected, found, tolerance in check_footer_totals(table, footers):
        assert abs(expected - found) <= tolerance, check


def test_a_bad_amount_names_the_source_the_row_of_the_sheet_and_the_column() -> None:
    bad = [*ROW_2020[:10], "12x", 1]
    with pytest.raises(AmountError, match=r"execution-2020: row 4, column 'AE EXEC': .*'12x'"):
        clean_credits(sheet(ROW_2020, ROW_2020, bad), "execution-2020")


def test_a_blank_row_of_a_workbook_keeps_its_place_in_the_row_that_a_bad_amount_names(
    tmp_path: Path,
) -> None:
    path = tmp_path / "PLR.xlsx"
    good = ["2020", "PLR", "BG", "7", "TR", "348", "348-11", "", "31", "3", "5", "6"]
    bad = [*good[:10], "12x", "1"]
    write_workbook(path, {1: COLUMNS, 2: good, 4: bad}, sheet_name="Credits")
    with pytest.raises(AmountError, match=r"^execution-2020: row 4, column 'AE EXEC': .*'12x'"):
        read_credits(path, "execution-2020")


@pytest.mark.parametrize("amount", [2824855.801, "2824855,801"], ids=["float", "text"])
def test_an_amount_with_3_decimals_names_the_source_the_row_of_the_sheet_and_the_column(
    amount: object,
) -> None:
    bad = [*ROW_2020[:10], amount, 1]
    with pytest.raises(AmountError, match=r"execution-2020: row 4, column 'AE EXEC': amount 2824"):
        clean_credits(sheet(ROW_2020, ROW_2020, bad), "execution-2020")


def test_a_footer_total_with_an_exponent_names_the_row_of_the_sheet_and_the_column() -> None:
    footer = [NAN] * 10 + [752653277855, 1e16]
    with pytest.raises(BudgetRowError, match=r"execution-2020: row 3, column 'CP EXEC'"):
        clean_credits(sheet(ROW_2020, footer), "execution-2020")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"exercice": 2019}, "row 4: year '2019'"),
        ({"typeBudget": "XX"}, "row 4: Unknown budget part: 'XX'"),
        ({"programme": 999}, r"no programme label for \['999'\] \(row 4\)"),
        ({"mission": "ZZ"}, r"no mission label for \['ZZ'\] \(row 4\)"),
    ],
)
def test_a_row_that_breaks_a_rule_names_its_row_of_the_sheet(change: dict, message: str) -> None:
    rows = sheet(ROW_2020, ROW_2020, ROW_2020)
    for column, value in change.items():
        rows.loc[2, column] = value
    with pytest.raises(BudgetRowError, match=message):
        parse(rows)
