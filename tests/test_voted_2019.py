from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2019 import (
    STAFF_OTHER,
    STAFF_T2,
    annex_records_off_total,
    parse_credits,
    parse_staff_annex,
    read_credits,
    read_staff,
)
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned

FIXTURE = Path(__file__).parent / "fixtures" / "records" / "lfi-2019-voted.json"
CREDITS_FILE = RAW / "lfi-2019-voted" / "records.json"
LAW = {
    ("BG", "AE"): 483101544950,
    ("BG", "CP"): 468550115469,
    ("CAS", "AE"): 80929292629,
    ("CAS", "CP"): 81028706042,
    ("CCF", "AE"): 127109443377,
    ("CCF", "CP"): 127253393377,
}


def check_frames(rows: pd.DataFrame, labels: pd.DataFrame) -> None:
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}


def test_records_give_the_three_parts_and_a_null_amount_gives_no_row() -> None:
    parsed = parse_credits(read_credits(FIXTURE))
    assert set(parsed) == {(p, c) for p in ("BG", "CAS", "CCF") for c in ("AE", "CP")}
    for rows, labels in parsed.values():
        check_frames(rows, labels)
        assert set(rows["year"]) == {2019}
        assert set(rows["stage"]) == {"voted"}
    assert amounts(parsed[("BG", "AE")][0]) == {
        ("104", "other"): 238505207 + 985975,
        ("218", "T2"): 2200975,
    }
    assert amounts(parsed[("BG", "CP")][0])[("423", "other")] == 200000000
    assert amounts(parsed[("CAS", "AE")][0]) == {("731", "other"): 0}
    assert amounts(parsed[("CCF", "CP")][0]) == {("842", "other"): 283330563}


def test_a_record_of_another_year_makes_the_parser_fail() -> None:
    table = read_credits(FIXTURE)
    table.loc[2, "annee_lfi"] = "2020"
    with pytest.raises(BudgetRowError, match="record 2: year '2020'"):
        parse_credits(table)


def test_an_annex_budget_record_is_refused() -> None:
    table = read_credits(FIXTURE)
    table.loc[1, "type_de_budget_hors_budgets_annexes"] = "Budgets annexes"
    with pytest.raises(BudgetRowError, match=r"\['BA'\]"):
        parse_credits(table)


def test_full_records_match_the_law() -> None:
    require_pinned("lfi-2019-voted/records.json")
    table = read_credits(CREDITS_FILE)
    parsed = parse_credits(table)
    cells = {
        (part, credit): int(table.loc[part_rows, field].notna().sum())
        for part, part_rows in (
            ("BG", table["type_de_budget_hors_budgets_annexes"] == "Budget général"),
            ("CAS", table["type_de_budget_hors_budgets_annexes"].str.startswith("Comptes d'aff")),
            (
                "CCF",
                table["type_de_budget_hors_budgets_annexes"] == "Comptes de concours financiers",
            ),
        )
        for credit, field in (("AE", "ae_lfi_2019"), ("CP", "cp_lfi_2019"))
    }
    for key, figure in LAW.items():
        found = loaded_total(parsed[key][0])
        assert abs(found - Decimal(figure)) <= Decimal("0.5") * cells[key], key


STAFF_FIXTURE = Path(__file__).parent / "fixtures" / "records" / "voted-2019-staff.json"
STAFF_FILE = RAW / "voted-2019-staff" / "records.json"
ANNEX_LAW = {("BA", "AE"): 2298043671, ("BA", "CP"): 2288038671}


def test_staff_records_give_the_annex_rows_and_no_row_for_a_null_or_another_part() -> None:
    rows, labels = parse_staff_annex(read_staff(STAFF_FIXTURE))
    check_frames(rows, labels)
    assert set(rows["budget_part"]) == {"BA"}
    assert set(rows["year"]) == {2019}
    assert set(rows["stage"]) == {"voted"}
    got = {
        (r.programme_code, r.title_group, r.credit_type): r.amount_eur for r in rows.itertuples()
    }
    assert got == {
        ("613", "T2", "AE"): 1212396147,
        ("613", "T2", "CP"): 1212396147,
        ("624", "T2", "AE"): 65912746,
        ("624", "T2", "CP"): 65912746,
        ("612", "other", "AE"): 572223059,
        ("612", "other", "CP"): 572223059,
        ("613", "other", "AE"): 295041750,
        ("613", "other", "CP"): 295041750,
        ("614", "other", "AE"): 42370969,
        ("614", "other", "CP"): 42370969,
        ("623", "other", "AE"): 62240000,
        ("623", "other", "CP"): 52535000,
        ("624", "other", "AE"): 47859000,
        ("624", "other", "CP"): 47559000,
    }


@pytest.mark.parametrize(("part", "rows"), [("Budgets annexes ", 14), ("Budget général", 12)])
def test_staff_part_is_mapped_for_every_record_and_only_ba_gives_rows(part: str, rows: int) -> None:
    table = read_staff(STAFF_FIXTURE)
    table.loc[table["code_programme"] == "612", "type_de_budget"] = part
    assert len(parse_staff_annex(table)[0]) == rows


def test_staff_record_of_an_unknown_part_makes_the_parser_fail() -> None:
    table = read_staff(STAFF_FIXTURE)
    table.loc[table["code_programme"] == "551", "type_de_budget"] = "Foo"
    with pytest.raises(BudgetRowError, match="record 6: .*'Foo'"):
        parse_staff_annex(table)


def test_staff_record_of_another_year_makes_the_parser_fail() -> None:
    table = read_staff(STAFF_FIXTURE)
    table.loc[2, "annee_lfi"] = "2020"
    with pytest.raises(BudgetRowError, match="record 2: year '2020'"):
        parse_staff_annex(table)


def test_annex_records_off_total_names_the_programme_and_the_credit_type() -> None:
    table = read_staff(STAFF_FIXTURE)
    assert annex_records_off_total(table) == []
    table.loc[table["code_programme"] == "623", "cp_t2_hors_t2_lfi_2019"] += 1
    assert annex_records_off_total(table) == ["623 CP"]


def test_full_staff_records_match_the_law_and_the_total_fields() -> None:
    require_pinned("voted-2019-staff/records.json")
    table = read_staff(STAFF_FILE)
    annex = parse_staff_annex(table)[0]
    assert annex_records_off_total(table) == []
    annex_records = table[table["type_de_budget"] == "Budgets annexes"]
    for (part, credit), figure in ANNEX_LAW.items():
        cells = int(annex_records[STAFF_T2].notna().sum()) + int(
            annex_records[STAFF_OTHER[credit]].notna().sum()
        )
        found = loaded_total(annex[annex["credit_type"] == credit])
        assert abs(found - Decimal(figure)) <= Decimal("0.5") * cells, (part, credit)
