from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.numbers import find_scientific_cells
from core.parse.pivot import PivotError, previous_year_columns, read_pivot, rows_off_vote
from core.sources.manifest import load_manifest
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_2016_2017 import parse_voted_file
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures"
BG_2016 = FIXTURES / "g2_pivot" / "LFI2016-BG-Action_Titre.csv"
CAS_2016 = FIXTURES / "voted_2016_2017" / "LFI2016-CAS-Action_Titre.csv"
CAS_2017 = FIXTURES / "voted_2016_2017" / "LFI2017-CAS-Action_Titre.csv"
RAW = Path("data/raw")


def parsed(path: Path, source_id: str):
    rows, labels = parse_voted_file(path, load_manifest()[source_id])
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return rows, labels


def amounts(rows, stage: str, credit: str) -> dict[tuple[str, str], float]:
    found = rows[(rows["stage"] == stage) & (rows["credit_type"] == credit)]
    return {(r.programme_code, r.title_group): r.amount_eur for r in found.itertuples()}


def edited(tmp_path: Path, source: Path, old: bytes, new: bytes) -> Path:
    path = tmp_path / source.name
    path.write_bytes(source.read_bytes().replace(old, new, 1))
    return path


def test_programme_105_gives_the_vote_of_2016_in_t2_and_no_row_of_the_year_before() -> None:
    rows, labels = parsed(BG_2016, "voted-2016")
    assert amounts(rows, "voted", "AE")[("105", "T2")] == 59992865 + 9666618
    assert amounts(rows, "bill", "CP")[("105", "other")] == 30206166 + 1929000
    assert amounts(rows, "amendments", "AE")[("105", "other")] == 10000
    assert len(rows) == 12
    assert set(zip(rows["year"], rows["budget_part"], strict=True)) == {(2016, "BG")}
    assert labels["mission_label"].tolist() == ["Action extérieure de l'État"]
    assert labels["programme_label"].isna().all() and labels["mission_code"].isna().all()


def test_cas_file_of_2017_gives_year_2017_and_part_cas() -> None:
    rows, _ = parsed(CAS_2017, "voted-2017")
    assert set(zip(rows["year"], rows["budget_part"], strict=True)) == {(2017, "CAS")}
    assert set(zip(rows["stage"], rows["credit_type"], strict=True)) == {
        (stage, credit) for stage in ("bill", "amendments", "voted") for credit in ("AE", "CP")
    }


def test_negative_amendment_is_kept_and_an_amendment_of_zero_gives_a_row() -> None:
    rows, _ = parsed(CAS_2016, "voted-2016")
    for credit in ("AE", "CP"):
        found = amounts(rows, "amendments", credit)
        assert found[("751", "other")] == 0 - 5250000 + 5000000
        assert found[("792", "other")] == 30000000
    zero, _ = parsed(BG_2016, "voted-2016")
    assert amounts(zero, "amendments", "AE")[("105", "T2")] == 0


def test_columns_of_the_year_before_are_found_by_their_year() -> None:
    assert previous_year_columns(read_pivot(BG_2016, 2016), 2016) == {
        "aelf 2015": ("voted", "AE"),
        "cplf 2015": ("voted", "CP"),
    }


@pytest.mark.parametrize(
    ("old", "new", "error", "match"),
    [
        (b";10 000;1 939 000", b";10 001;1 939 000", BudgetRowError, r"differs .* \[7\]"),
        (b"AELF 2015", b"AELF 2014", PivotError, "not the year before 2016"),
        (b"CPLF 2015", b"CPLF", PivotError, "expected one `cplf <year>`"),
        (b"Budget g\xe9n\xe9ral", b"Budgets annexes", BudgetRowError, "'BA'"),
        (b";105;1;Coord", b";705;1;Coord", BudgetRowError, "not of the part BG"),
        (b";6;3 265 000", b";9;3 265 000", BudgetRowError, "'9'"),
    ],
)
def test_a_file_that_breaks_a_rule_fails_and_names_the_value(
    tmp_path, old, new, error, match
) -> None:
    with pytest.raises(error, match=match):
        parsed(edited(tmp_path, BG_2016, old, new), "voted-2016")


def test_a_file_of_another_year_than_its_entry_fails() -> None:
    with pytest.raises(PivotError, match="2016, expected 2017"):
        parsed(BG_2016, "voted-2017")


LAW = {
    (2016, "BG"): ("417352017665", "409899972213"),
    (2016, "CAS"): ("71089347217", "71168125766"),
    (2016, "CCF"): ("125432696715", "125019196715"),
    (2017, "BG"): ("446253966949", "427369451539"),
    (2017, "CAS"): ("76095330205", "76142714205"),
    (2017, "CCF"): ("128195423339", "126893423339"),
}


@pytest.mark.skipif(
    not all((RAW / name).exists() for name in ("voted-2016", "voted-2017")),
    reason="raw files not downloaded",
)
@pytest.mark.parametrize(("year", "part"), list(LAW))
def test_full_file_matches_the_finance_law_and_bill_plus_amendments_is_the_vote(
    year: int, part: str
) -> None:
    path = RAW / f"voted-{year}" / f"LFI{year}-{part}-Action_Titre.csv"
    pivot = read_pivot(path, year)
    assert pivot.budget_part == part
    assert find_scientific_cells(path, header_line=pivot.header_line) == []
    assert rows_off_vote(pivot) == []
    rows, _ = parse_voted_file(path, load_manifest()[f"voted-{year}"])
    assert set(rows["year"]) == {year}
    law = LAW[(year, part)]
    for credit, figure in zip(("AE", "CP"), law, strict=True):
        by_stage = {
            stage: loaded_total(rows[(rows["stage"] == stage) & (rows["credit_type"] == credit)])
            for stage in ("bill", "amendments", "voted")
        }
        assert by_stage["voted"] == Decimal(figure)
        assert by_stage["bill"] + by_stage["amendments"] == by_stage["voted"]
