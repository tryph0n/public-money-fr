from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2019 import parse_credits, read_credits
from core.tables.writer import validate_table

FIXTURE = Path(__file__).parent / "fixtures" / "records" / "lfi-2019-voted.json"
RAW = Path("data/raw/lfi-2019-voted/records.json")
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
    table.loc[0, "annee_lfi"] = "2020"
    with pytest.raises(BudgetRowError, match="year '2020'"):
        parse_credits(table)


def test_an_annex_budget_record_is_refused() -> None:
    table = read_credits(FIXTURE)
    table.loc[0, "type_de_budget_hors_budgets_annexes"] = "Budgets annexes"
    with pytest.raises(BudgetRowError, match=r"\['BA'\]"):
        parse_credits(table)


@pytest.mark.skipif(not RAW.exists(), reason="raw files not downloaded")
def test_full_records_match_the_law() -> None:
    table = read_credits(RAW)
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
