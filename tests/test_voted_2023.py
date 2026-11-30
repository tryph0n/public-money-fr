import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.sources.manifest import load_manifest
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2023 import parse_credits, read_credits
from core.tables.writer import validate_table

SOURCE = load_manifest()["voted-2023-credits"]
RAW = Path("data/raw/voted-2023-credits/records.json")
#: Bill, amendments, voted, voted T2, rows, programmes and mission codes of each part and
#: credit type of the full records (parent issue #25).
MEASURED = {
    ("BG", "AE"): (558318722175, 17521072610, 575839794785, 145973942806),
    ("BG", "CP"): (560220187786, 16817572610, 577037760396, 145973942806),
    ("CAS", "AE"): (84083858477, 0, 84083858477, 63033831806),
    ("CAS", "CP"): (83943858477, 0, 83943858477, 63033831806),
    ("CCF", "AE"): (140660514113, 78242995, 140738757108, 0),
    ("CCF", "CP"): (140777426382, 78242995, 140855669377, 0),
    ("BA", "AE"): (2256427854, 0, 2256427854, 1347316202),
    ("BA", "CP"): (2274412855, 0, 2274412855, 1347316202),
}
PROGRAMMES = {"BG": 130, "CAS": 14, "CCF": 21, "BA": 5}
PARTS_COUNT = {"BG": 2197, "CAS": 66, "CCF": 24, "BA": 35}


def record(year: int = 2023, **changes: Any) -> dict[str, Any]:
    """A record in the shape of the dataset: floats for the amounts, 4.0 in the vote fields."""
    base: dict[str, Any] = {
        "action": "01",
        "categorie": 62.0,
        "code_titre": 4.0,
        "code_mission": "OA",
        "libelle_programme": "Emploi outre-mer",
        "mission": "Outre-mer",
        "programme": 138.0,
        "sousaction": None,
        "type_mission": "BG",
    }
    for credit in ("ae", "cp"):
        for group in ("t2", "hors_t2"):
            base[f"{credit}_{group}_plf_{year}"] = 0.0
            base[f"{credit}_{group}_amendements_{year}"] = 0.0
            base[f"{credit}_{group}_lfi_{year}"] = 4.0
        base[f"{credit}_t2_hors_t2_lfi_{year}"] = 4.0
    base[f"check_ae_cp_en_t2_{year}"] = 4.0
    return {**base, **changes}


def read(tmp_path: Path, records: list[dict[str, Any]]) -> pd.DataFrame:
    path = tmp_path / "records.json"
    path.write_text(json.dumps(records), encoding="utf-8")
    return read_credits(path, SOURCE)


def amount(rows: pd.DataFrame, programme: str, group: str, stage: str) -> float:
    found = rows[
        (rows["programme_code"] == programme)
        & (rows["title_group"] == group)
        & (rows["stage"] == stage)
    ]
    assert len(found) == 1
    return found["amount_eur"].iloc[0]


@pytest.mark.parametrize(
    ("credit", "group", "title_group"),
    [
        ("ae", "t2", "T2"),
        ("ae", "hors_t2", "other"),
        ("cp", "t2", "T2"),
        ("cp", "hors_t2", "other"),
    ],
)
def test_voted_is_bill_plus_amendments_of_each_title_group_and_credit_type(
    tmp_path: Path, credit: str, group: str, title_group: str
) -> None:
    plf, amd = f"{credit}_{group}_plf_2023", f"{credit}_{group}_amendements_2023"
    records = [
        record(**{plf: 1000.0, amd: -30.0}),
        record(**{plf: 500.0, amd: 5.0}, action="02"),
        record(**{plf: 7.0, amd: 0.0}, programme=166.0, mission="Autre"),
    ]
    result = parse_credits(read(tmp_path, records), SOURCE)
    rows, _ = result[("BG", credit.upper())]
    assert amount(rows, "138", title_group, "bill") == 1500
    assert amount(rows, "138", title_group, "amendments") == -25
    assert amount(rows, "138", title_group, "voted") == 1475
    assert amount(rows, "166", title_group, "voted") == 7
    assert set(rows["programme_code"]) == {"138", "166"}
    assert (rows["amount_eur"] != 4).all()


def test_rows_validate_and_the_label_frame_comes_from_the_label_fields(tmp_path: Path) -> None:
    records = [
        record(),
        record(type_mission="BA", programme=612.0, code_mission="XC", libelle_programme="Nav"),
    ]
    result = parse_credits(read(tmp_path, records), SOURCE)
    assert {key for key, (rows, _) in result.items() if len(rows)} == {
        ("BG", "AE"),
        ("BG", "CP"),
        ("BA", "AE"),
        ("BA", "CP"),
    }
    for rows, labels in (pair for pair in result.values() if len(pair[0])):
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
        assert set(rows["year"]) == {2023}
        assert set(rows["stage"]) == {"bill", "amendments", "voted"}
        assert set(rows["title_group"]) == {"T2", "other"}
    labels = result[("BA", "AE")][1].iloc[0]
    assert labels["programme_code"] == "612"
    assert (labels["programme_label"], labels["mission_code"], labels["mission_label"]) == (
        "Nav",
        "XC",
        "Outre-mer",
    )


def test_an_empty_amendment_gives_a_bill_row_and_no_voted_row(tmp_path: Path) -> None:
    table = read(tmp_path, [record(ae_t2_plf_2023=9.0, ae_t2_amendements_2023=None)])
    rows, _ = parse_credits(table, SOURCE)[("BG", "AE")]
    assert amount(rows, "138", "T2", "bill") == 9
    assert not ((rows["title_group"] == "T2") & (rows["stage"] != "bill")).any()


@pytest.mark.parametrize("year", [2022, 2024])
def test_field_names_of_another_year_make_the_parser_fail(tmp_path: Path, year: int) -> None:
    table = read(tmp_path, [record(year=year)])
    with pytest.raises(BudgetRowError, match=f"the years \\[{year}\\], expected 2023"):
        parse_credits(table, SOURCE)


def test_an_unknown_part_makes_the_parser_fail(tmp_path: Path) -> None:
    with pytest.raises(BudgetRowError, match="Unknown budget part: 'XX'"):
        parse_credits(read(tmp_path, [record(type_mission="XX")]), SOURCE)


def test_the_reader_gives_the_programme_as_text_and_the_amounts_exact(tmp_path: Path) -> None:
    table = read(tmp_path, [record(programme=166.0, ae_t2_plf_2023=127055014673.0)])
    assert table["programme"].iloc[0] == "166"
    assert table["ae_t2_plf_2023"].iloc[0] == Decimal("127055014673.0")


@pytest.mark.skipif(not RAW.exists(), reason="raw files not downloaded")
def test_full_records_give_the_published_totals_and_counts() -> None:
    table = read_credits(RAW, SOURCE)
    assert table["type_mission"].value_counts().to_dict() == PARTS_COUNT
    result = parse_credits(table, SOURCE)
    assert set(result) == set(MEASURED)
    for (part, credit), (bill, amendments, voted, voted_t2) in MEASURED.items():
        rows, labels = result[(part, credit)]
        by_stage = {s: rows[rows["stage"] == s] for s in ("bill", "amendments", "voted")}
        assert loaded_total(by_stage["bill"]) == bill
        assert loaded_total(by_stage["amendments"]) == amendments
        assert loaded_total(by_stage["voted"]) == voted
        assert loaded_total(by_stage["voted"], "T2") == voted_t2
        assert len(labels) == PROGRAMMES[part]
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    codes = {code for _, labels in result.values() for code in labels["mission_code"]}
    assert len(codes) == 46
