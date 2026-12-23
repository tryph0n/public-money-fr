from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.decoding import read_table, read_table_by_line
from core.parse.numbers import AmountError
from core.tables.execution_2017 import (
    MISSION_FILE,
    STAFF_FILE,
    check_totals,
    parse_mission_file,
    parse_staff_annex,
    staff_rows_off_total,
)
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table
from tests.bad_cell import copy_with_bad_cell
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "execution_2017"
FOLDER = RAW / "execution-2017"


def load(name: str, part: str, credit_type: str = "CP") -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, labels = parse_mission_file(read_table(FIXTURES / name), part, credit_type)
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return rows, labels


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}


def test_a_row_of_another_year_names_the_line_in_the_file() -> None:
    table = read_table_by_line(FIXTURES / "PLR2017-Exec-Msn_CP-BG.csv")
    table.loc[2, "Année RAP"] = "2016"
    with pytest.raises(BudgetRowError, match="execution-2017: line 2: year '2016'"):
        parse_mission_file(table, "BG", "CP", "execution-2017")


def test_na_title_rows_are_other_and_a_negative_amount_is_kept() -> None:
    rows, labels = load("PLR2017-Exec-Msn_CP-BG.csv", "BG")
    assert amounts(rows) == {
        ("105", "T2"): 44553801,
        ("232", "other"): -55000,
        ("501", "other"): 100000000,
        ("511", "other"): 517890000,
        ("521", "other"): 323584600,
        ("541", "other"): 16641162 + 18246000,
    }
    assert set(rows["budget_part"]) == {"BG"}
    assert set(rows["stage"]) == {"executed"}
    assert set(rows["credit_type"]) == {"CP"}
    assert len(labels) == 6
    assert labels.set_index("programme_code").loc["105", "mission_code"] == "AA"


@pytest.mark.parametrize(
    ("name", "part"),
    [("PLR2017-Exec-Msn_CP-CAS.csv", "CAS"), ("PLR2017-Exec-Msn_CP-CCF.csv", "CCF")],
)
def test_cas_and_ccf_files_give_their_part(name: str, part: str) -> None:
    rows, _ = load(name, part)
    assert set(rows["budget_part"]) == {part}
    assert len(rows) > 0


def test_a_file_of_another_part_is_refused() -> None:
    with pytest.raises(ValueError, match="not one of"):
        load("PLR2017-Exec-Msn_CP-CAS.csv", "BG")


def test_staff_file_gives_the_five_annex_programmes_and_no_budget_general_row() -> None:
    rows, labels = parse_staff_annex(
        read_table(FIXTURES / "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv")
    )
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert set(rows["programme_code"]) == {"612", "613", "614", "623", "624"}
    assert set(rows["budget_part"]) == {"BA"}
    assert "344" not in set(labels["programme_code"])
    by_key = {
        (r.credit_type, r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()
    }
    assert {code for _, code, group in by_key if group == "T2"} == {"613", "624"}
    assert by_key[("AE", "613", "T2")] == by_key[("CP", "613", "T2")] == 1163896769
    assert by_key[("AE", "613", "other")] == 387580765
    assert by_key[("CP", "613", "other")] == 387240987
    assert len(rows) == 14


def test_total_columns_of_the_staff_file_are_checked_row_by_row() -> None:
    table = read_table(FIXTURES / "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv")
    assert staff_rows_off_total(table) == []
    table.iloc[2, 11] = "1"
    assert staff_rows_off_total(table) == ["613 AE"]


def test_full_files_match_the_checks_and_the_measured_totals() -> None:
    require_pinned("execution-2017")
    loaded = {}
    for part in ("BG", "CAS", "CCF"):
        for credit in ("AE", "CP"):
            table = read_table(FOLDER / MISSION_FILE.format(credit=credit, part=part))
            loaded[(part, credit)] = parse_mission_file(table, part, credit)[0]
    annex = parse_staff_annex(read_table(FOLDER / STAFF_FILE))[0]
    for credit in ("AE", "CP"):
        loaded[("BA", credit)] = annex[annex["credit_type"] == credit]
    for check, expected, found in check_totals(FOLDER, loaded):
        assert expected == found, check
    sums = {key: sum(rows["amount_eur"], Decimal(0)) for key, rows in loaded.items()}
    assert sums[("BG", "AE")] == 448833067979
    assert sums[("BG", "CP")] == 439347605884
    assert sums[("CAS", "AE")] == 77570167287
    assert sums[("CAS", "CP")] == 77441458511
    assert sums[("CCF", "AE")] == 122813644567
    assert sums[("CCF", "CP")] == 120671695334
    assert sums[("BA", "AE")] == 2334484630
    assert sums[("BA", "CP")] == 2321075454


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
@pytest.mark.parametrize(
    ("name", "parse", "amount", "only"),
    [
        pytest.param(
            "PLR2017-Exec-Msn_CP-BG.csv",
            lambda table, source_id: parse_mission_file(table, "BG", "CP", source_id),
            "EXEC CP",
            None,
            id="mission-file",
        ),
        pytest.param(
            STAFF_FILE,
            parse_staff_annex,
            "EXEC T2 (AE=CP)",
            ("Type de Budget", "Budgets annexes"),
            id="staff-file",
        ),
    ],
)
def test_a_bad_amount_names_the_line_and_the_column_after_a_blank_line_or_a_quoted_break(
    tmp_path: Path,
    shift: str,
    name: str,
    parse: Callable[..., object],
    amount: str,
    only: tuple[str, str] | None,
) -> None:
    copy = tmp_path / name
    line = copy_with_bad_cell(
        FIXTURES / name, copy, amount_column=amount, label_column="Mission", shift=shift, only=only
    )
    with pytest.raises(AmountError, match=rf"execution-2017: line {line}, column 'EXEC .*'"):
        parse(read_table_by_line(copy), source_id="execution-2017")
