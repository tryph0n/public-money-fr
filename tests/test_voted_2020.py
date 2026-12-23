from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.decoding import read_table, read_table_by_line
from core.parse.numbers import AmountError
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2020 import (
    CREDITS_FILE,
    NOMENCLATURE_FILE,
    parse_credits,
    read_nomenclature,
)
from core.tables.writer import validate_table
from tests.bad_cell import copy_with_bad_cell
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures" / "voted_2020"
FOLDER = RAW / "voted-2020"
LAW = {
    ("BG", "AE"): 501835226137,
    ("BG", "CP"): 478534751828,
    ("CAS", "AE"): 81392839886,
    ("CAS", "CP"): 81194989886,
    ("CCF", "AE"): 128694968433,
    ("CCF", "CP"): 128836341763,
    ("BA", "AE"): 2302598067,
    ("BA", "CP"): 2297593067,
}
MEASURED = {
    ("BG", "AE"): ("501835226138", "133672509455", "0"),
    ("BG", "CP"): ("478534751829", "133672509455", "0"),
    ("CAS", "AE"): ("81392839886", "57999196367", "0"),
    ("CAS", "CP"): ("81194989886", "57999196367", "0"),
    ("CCF", "AE"): ("128694968433", "0", "0"),
    ("CCF", "CP"): ("128836341763", "0", "0"),
    ("BA", "AE"): ("2302598067", "1282075370", "925472697"),
    ("BA", "CP"): ("2297593067", "1282075370", "920467697"),
}


def fixture_parsed(table: pd.DataFrame | None = None):
    programmes, missions = read_nomenclature(FIXTURES / "nomenclature.csv")
    table = read_table(FIXTURES / "credits.csv") if table is None else table
    return parse_credits(table, programmes, missions)


def by_programme(rows: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}


def test_fixture_gives_voted_2020_rows_and_labels_of_the_same_budget_part() -> None:
    parsed = fixture_parsed()
    assert set(parsed) == {(p, c) for p in ("BG", "CAS", "CCF", "BA") for c in ("AE", "CP")}
    for rows, labels in parsed.values():
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
        assert set(rows["year"]) == {2020}
        assert set(rows["stage"]) == {"voted"}
        assert labels["programme_label"].notna().all()
        assert labels["mission_label"].notna().all()
    labels = parsed[("BA", "AE")][1].set_index("programme_code")
    assert labels.loc["612", "programme_label"] == "Navigation aérienne"
    assert labels.loc["613", "mission_label"] == "Contrôle et exploitation aériens"


def test_a_code_in_two_budget_parts_takes_the_label_of_its_own_part() -> None:
    programmes, missions = read_nomenclature(FIXTURES / "nomenclature.csv")
    programmes[("BG", "612")] = "Other part"
    missions[("BG", "XC")] = "Other part"
    table = read_table(FIXTURES / "credits.csv")
    labels = parse_credits(table, programmes, missions)[("BA", "AE")][1]
    assert set(labels["programme_label"]) == {
        "Navigation aérienne",
        "Soutien aux prestations de l'aviation civile",
    }
    assert "Other part" not in set(labels["mission_label"])


def test_nomenclature_labels_are_stripped_and_keyed_by_part_and_code() -> None:
    programmes, missions = read_nomenclature(FIXTURES / "nomenclature.csv")
    assert programmes[("BG", "102")] == "Accès et retour à l'emploi"
    assert missions[("CAS", "YB")] == "Gestion du patrimoine immobilier de l'État"
    assert all(label == label.strip() for label in [*programmes.values(), *missions.values()])


def test_rows_with_an_empty_action_are_summed_to_their_programme() -> None:
    rows, _ = fixture_parsed()[("BG", "AE")]
    assert by_programme(rows) == {
        ("102", "other"): 2302926798 + 1235903153 + 5000000,
        ("105", "other"): -4763863,
    }


def test_annex_rows_with_no_title_and_no_category_are_unsplit_and_a_negative_amount_is_kept() -> (
    None
):
    parsed = fixture_parsed()
    assert by_programme(parsed[("BA", "CP")][0]) == {
        ("612", "unsplit"): 255976800 + 339445000,
        ("613", "T2"): 834933300 + 372041827,
    }
    assert by_programme(parsed[("BG", "CP")][0])[("105", "other")] == -4763863


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("Exercice", "2019", "year '2019'"),
        ("typeBudget", "XX", "Unknown budget part: 'XX'"),
        ("programme", "999", "no programme label for"),
        ("mission", "ZZ", "no mission label for"),
        ("titre", "9", "Unknown title code"),
    ],
)
def test_a_row_that_breaks_a_rule_makes_the_parser_fail(
    column: str, value: str, message: str
) -> None:
    table = read_table_by_line(FIXTURES / "credits.csv")
    table.loc[2, column] = value
    with pytest.raises(BudgetRowError, match=message) as error:
        fixture_parsed(table)
    assert "line 2" in str(error.value)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param(("BG;AA;", "ZZ;AA;"), "voted-2020: line 2: .*'ZZ'", id="unknown-part"),
        pytest.param(
            ("Mission;BA;XC;Contr", "Mission;BG;AA;Contr"),
            r"two Mission labels for \('BG', 'AA'\) \(lines 2, 3\)",
            id="two-labels",
        ),
    ],
)
def test_a_nomenclature_line_that_breaks_a_rule_names_the_line(
    tmp_path: Path, change: tuple[str, str], message: str
) -> None:
    text = (FIXTURES / "nomenclature.csv").read_bytes().decode("cp1252")
    assert change[0] in text
    path = tmp_path / "nomenclature.csv"
    path.write_text(text.replace(*change, 1), encoding="utf-8")
    with pytest.raises(BudgetRowError, match=message):
        read_nomenclature(path, "voted-2020")


def test_full_files_give_the_measured_totals_and_stay_within_the_tolerance_of_the_law() -> None:
    require_pinned(f"voted-2020/{CREDITS_FILE}", f"voted-2020/{NOMENCLATURE_FILE}")
    programmes, missions = read_nomenclature(FOLDER / NOMENCLATURE_FILE)
    table = read_table(FOLDER / CREDITS_FILE)
    parsed = parse_credits(table, programmes, missions)
    for key, (total, t2, unsplit) in MEASURED.items():
        rows, labels = parsed[key]
        assert loaded_total(rows) == Decimal(total)
        assert loaded_total(rows, "T2") == Decimal(t2)
        assert loaded_total(rows, "unsplit") == Decimal(unsplit)
        validate_table(rows, "state_budget_lines")
        validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
        assert labels["programme_label"].notna().all()
        cells = table.loc[table["typeBudget"] == key[0], f"{key[1]} LFI 2020"].ne("").sum()
        assert abs(loaded_total(rows) - LAW[key]) <= Decimal("0.5") * cells, key


@pytest.mark.parametrize("shift", ["blank-line", "quoted-break"])
def test_a_bad_amount_names_the_line_and_the_column_after_a_blank_line_or_a_quoted_break(
    tmp_path: Path, shift: str
) -> None:
    line = copy_with_bad_cell(
        FIXTURES / "credits.csv",
        tmp_path / "credits.csv",
        amount_column="AE LFI 2020",
        label_column="loi",
        shift=shift,
    )
    table = read_table_by_line(tmp_path / "credits.csv")
    with pytest.raises(AmountError, match=rf"voted-2020: line {line}, column 'AE LFI 2020'"):
        parse_credits(table, *read_nomenclature(FIXTURES / "nomenclature.csv"), "voted-2020")
