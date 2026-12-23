from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError, budget_part_of_value, loaded_total
from core.parse.decoding import read_table, read_table_by_line
from core.parse.numbers import AmountError
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2018 import (
    CREDITS_FILE,
    STAFF_FILE,
    check_totals,
    parse_credits,
    parse_staff_annex,
    staff_rows_off_total,
    staff_totals,
)
from core.tables.writer import validate_table
from tests.bad_cell import copy_with_bad_cell
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "voted_2018"
FOLDER = RAW / "voted-2018"
LAW = {
    ("BG", "AE"): 450240243724,
    ("BG", "CP"): 446247731771,
    ("CAS", "AE"): 75505069056,
    ("CAS", "CP"): 75581438415,
    ("CCF", "AE"): 131051289643,
    ("CCF", "CP"): 129392389643,
    ("BA", "AE"): 2314842531,
    ("BA", "CP"): 2304837531,
}


def check_frames(rows: pd.DataFrame, labels: pd.DataFrame) -> None:
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}


def test_credits_give_the_three_parts_title_2_and_no_row_for_an_empty_cell() -> None:
    parsed = parse_credits(read_table(FIXTURES / CREDITS_FILE))
    for rows, labels in parsed.values():
        check_frames(rows, labels)
        assert set(rows["year"]) <= {2018}
        assert set(rows["stage"]) <= {"voted"}
    assert amounts(parsed[("BG", "AE")][0]) == {
        ("105", "T2"): 42355399 + 21483744 + 1249791,
        ("105", "other"): 21982846,
        ("343", "other"): 208000000,
    }
    assert set(amounts(parsed[("BG", "CP")][0])) == {("105", "T2"), ("105", "other")}
    assert amounts(parsed[("CAS", "CP")][0]) == {("731", "other"): 3900000000}
    assert amounts(parsed[("CCF", "AE")][0]) == {("869", "other"): 1700000000}
    assert parsed[("CCF", "CP")][0].empty
    labels = parsed[("BG", "AE")][1].set_index("programme_code")
    assert labels.loc["105", "mission_code"] == "AA"


def test_a_row_of_another_year_makes_the_parser_fail() -> None:
    table = read_table_by_line(FIXTURES / CREDITS_FILE)
    table.loc[2, "Année LFI"] = "2019"
    with pytest.raises(BudgetRowError, match="voted-2018: line 2: year '2019'"):
        parse_credits(table)


def test_an_annex_budget_in_the_credits_file_is_refused() -> None:
    table = read_table_by_line(FIXTURES / CREDITS_FILE)
    table.loc[2, "Type de Budget (Hors Budgets annexes)"] = "Budgets annexes"
    with pytest.raises(BudgetRowError, match=r"\['BA'\] .*line 2"):
        parse_credits(table)


def test_staff_file_gives_the_five_annex_programmes_and_no_row_for_other_parts() -> None:
    rows, labels = parse_staff_annex(read_table(FIXTURES / STAFF_FILE))
    check_frames(rows, labels)
    assert set(rows["programme_code"]) == {"612", "613", "614", "623", "624"}
    assert set(rows["budget_part"]) == {"BA"}
    assert set(labels["programme_code"]) == {"612", "613", "614", "623", "624"}
    by_key = {
        (r.credit_type, r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()
    }
    assert {code for _, code, group in by_key if group == "T2"} == {"613", "624"}
    assert by_key[("AE", "613", "T2")] == by_key[("CP", "613", "T2")] == 1203529910
    assert by_key[("AE", "623", "other")] == 62540000
    assert by_key[("CP", "623", "other")] == 52835000
    assert len(rows) == 14


def test_staff_totals_leave_an_empty_title_2_cell_out_and_name_the_rows_off_total() -> None:
    table = read_table(FIXTURES / STAFF_FILE)
    totals = staff_totals(table)
    assert totals[("BG", "AE", "T2")] == 622163978
    assert totals[("BG", "CP", "other")] == 1279536717 + 1953693863
    assert staff_rows_off_total(table) == []
    table.loc[table["Code Programme"] == "614", "CP (T2 + HORS T2)  LFI 2018"] = "1"
    assert staff_rows_off_total(table) == ["614 CP"]


def test_full_files_match_the_law_and_the_checks() -> None:
    require_pinned("voted-2018")
    parsed = parse_credits(read_table(FOLDER / CREDITS_FILE))
    loaded = {key: rows for key, (rows, _) in parsed.items()}
    annex = parse_staff_annex(read_table(FOLDER / STAFF_FILE))[0]
    for credit in ("AE", "CP"):
        loaded[("BA", credit)] = annex[annex["credit_type"] == credit]
    for check, expected, found in check_totals(FOLDER, loaded):
        assert expected == found, check
    credits = read_table(FOLDER / CREDITS_FILE)
    staff = read_table(FOLDER / STAFF_FILE)
    ba = staff[staff["Type de Budget"] == "Budgets annexes"]
    t2 = ba["T2 AE=CP  LFI 2018"].str.strip().ne("").sum()
    for (part, credit), figure in LAW.items():
        if part == "BA":
            name = f" {credit} HORS T2 LFI 2018"
            cells = t2 + ba[name].str.strip().ne("").sum()
        else:
            rows = credits[
                credits["Type de Budget (Hors Budgets annexes)"].map(budget_part_of_value) == part
            ]
            cells = rows[f"{credit} LFI 2018"].str.strip().ne("").sum()
        found = loaded_total(loaded[(part, credit)])
        assert abs(found - Decimal(figure)) <= Decimal("0.5") * int(cells), (part, credit)


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
@pytest.mark.parametrize(
    ("name", "parse", "amount", "only"),
    [
        pytest.param(CREDITS_FILE, parse_credits, "AE LFI 2018", None, id="credits-file"),
        pytest.param(
            STAFF_FILE,
            parse_staff_annex,
            "T2 AE=CP",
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
    line = copy_with_bad_cell(
        FIXTURES / name,
        tmp_path / name,
        amount_column=amount,
        label_column="Mission",
        shift=shift,
        only=only,
    )
    with pytest.raises(AmountError, match=rf"voted-2018: line {line}, column .(AE|T2) "):
        parse(read_table_by_line(tmp_path / name), "voted-2018")
