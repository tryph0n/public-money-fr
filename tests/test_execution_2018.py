import json
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.records import read_records
from core.tables.execution_2018 import (
    MINISTRY_AMOUNTS,
    check_totals,
    ministry_totals,
    parse_mission,
    parse_staff_annex,
    read_mission,
    read_staff,
    staff_rows_off_total,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "execution_2018"
MSN = "execution-2018-msn"
STAFF = "execution-2018-staff"
MIN = "execution-2018-min"


def check_frames(rows: pd.DataFrame, labels: pd.DataFrame) -> None:
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)


def test_mission_records_give_the_three_parts_title_2_and_keep_a_negative_amount() -> None:
    parsed = parse_mission(read_mission(FIXTURES / "msn.json", MSN), MSN)
    for rows, labels in parsed.values():
        check_frames(rows, labels)

    def amounts(part: str, credit: str) -> dict[tuple[str, str], float]:
        rows = parsed[(part, credit)][0]
        return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}

    assert amounts("BG", "AE") == {
        ("423", "other"): -25000000,
        ("105", "T2"): 3286708,
        ("105", "other"): 10036,
    }
    assert amounts("BG", "CP")[("423", "other")] == 10000000
    assert amounts("CAS", "CP") == {("731", "other"): 467625119}
    assert amounts("CCF", "AE") == {("842", "other"): 285372563}
    labels = parsed[("BG", "AE")][1].set_index("programme_code")
    assert labels.loc["105", "mission_code"] == "AA"


def test_a_record_of_another_year_makes_the_parser_fail() -> None:
    table = read_mission(FIXTURES / "msn.json", MSN)
    table.loc[2, "annee_rap"] = "2019"
    with pytest.raises(BudgetRowError, match="record 2: year '2019'"):
        parse_mission(table, MSN)


def test_an_annex_budget_in_the_dataset_by_mission_is_refused() -> None:
    table = read_mission(FIXTURES / "msn.json", MSN)
    table.loc[1, "type_de_budget_hors_budgets_annexes"] = "Budgets annexes"
    with pytest.raises(ValueError, match=r"\['BA'\]"):
        parse_mission(table, MSN)


def test_staff_records_give_the_five_annex_programmes_and_no_row_for_other_parts() -> None:
    rows, labels = parse_staff_annex(read_staff(FIXTURES / "staff.json", STAFF), STAFF)
    check_frames(rows, labels)
    assert set(rows["programme_code"]) == {"612", "613", "614", "623", "624"}
    assert set(rows["budget_part"]) == {"BA"}
    assert "105" not in set(labels["programme_code"])
    by_key = {
        (r.credit_type, r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()
    }
    assert {code for _, code, group in by_key if group == "T2"} == {"613", "624"}
    assert by_key[("AE", "613", "T2")] == by_key[("CP", "613", "T2")] == 1182879759
    assert by_key[("AE", "612", "other")] == 607638010
    assert by_key[("CP", "612", "other")] == 606826190
    assert len(rows) == 14


def test_the_total_and_the_empty_records_are_skipped_by_the_ministry_check() -> None:
    table = pd.DataFrame(json.loads((FIXTURES / "min.json").read_text(encoding="utf-8")))
    totals = ministry_totals(table, MIN)
    assert totals[("CCF", "AE", "other")] == 285372563
    assert totals[("BG", "CP", "other")] == 481546 + 57292166
    assert totals[("BG", "AE", "T2")] == 0
    assert set(totals) == {
        (p, c, g) for p in ("BG", "CCF") for c in ("AE", "CP") for g in ("T2", "other")
    }


def test_an_unknown_part_in_the_ministry_dataset_names_the_source_and_the_record() -> None:
    table = read_records(
        FIXTURES / "min.json",
        MIN,
        amount_fields=MINISTRY_AMOUNTS,
        code_fields=("code_programme",),
    )
    table.loc[3, "type_de_budget_hors_budgets_annexes"] = "Foo"
    with pytest.raises(BudgetRowError, match=r"^execution-2018-min: record 3: .*'Foo'"):
        ministry_totals(table, MIN)


def test_total_fields_of_the_staff_dataset_are_checked_record_by_record() -> None:
    table = read_staff(FIXTURES / "staff.json", STAFF)
    assert staff_rows_off_total(table) == []
    table.loc[2, "exec_cp_t2_hors_t2_2018_rap_2018"] = Decimal(1)
    assert staff_rows_off_total(table) == ["623 CP"]


def test_full_records_match_the_checks_and_the_measured_totals() -> None:
    require_pinned(MSN, STAFF, MIN)
    parsed = parse_mission(read_mission(RAW / MSN / "records.json", MSN), MSN)
    loaded = {key: rows for key, (rows, _) in parsed.items()}
    annex = parse_staff_annex(read_staff(RAW / STAFF / "records.json", STAFF), STAFF)[0]
    for credit in ("AE", "CP"):
        loaded[("BA", credit)] = annex[annex["credit_type"] == credit]
    for check, expected, found in check_totals(RAW, loaded):
        assert expected == found, check
    sums = {key: sum(rows["amount_eur"], Decimal(0)) for key, rows in loaded.items()}
    assert sums[("BG", "AE")] == 456833846146
    assert sums[("BG", "CP")] == 455449033211
    assert sums[("CAS", "AE")] == 74421701390
    assert sums[("CAS", "CP")] == 74444667331
    assert sums[("CCF", "AE")] == 124311506401
    assert sums[("CCF", "CP")] == 124104453572
    assert sums[("BA", "AE")] == 2327968346
    assert sums[("BA", "CP")] == 2320772222
