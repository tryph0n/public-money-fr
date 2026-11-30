from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.numbers import find_scientific_cells
from core.parse.pivot import PivotError, read_pivot, rows_off_total
from core.sources.manifest import load_manifest
from core.tables.execution_2015_2016 import parse_execution_file
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures"
CCF_2015 = FIXTURES / "g2_pivot" / "PLR2015-Exec-Msn_AE-CCF.csv"
BG_2015_AE = FIXTURES / "execution_2015_2016" / "PLR2015-Exec-Msn_AE-BG.csv"
BG_2016_CP = FIXTURES / "execution_2015_2016" / "PLR2016-Exec-Msn_CP-BG.csv"
RAW = Path("data/raw")
SOURCES = {2015: "plr-2015-execution", 2016: "execution-2016"}


def parsed(path: Path, source_id: str):
    rows, labels = parse_execution_file(path, load_manifest()[source_id])
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return rows, labels


def amounts(rows) -> dict[tuple[str, str], float]:
    return {(r.programme_code, r.title_group): r.amount_eur for r in rows.itertuples()}


def edited(tmp_path: Path, source: Path, old: bytes, new: bytes) -> Path:
    path = tmp_path / source.name
    path.write_bytes(source.read_bytes().replace(old, new, 1))
    return path


def test_ccf_file_with_columns_t4_and_t7_gives_other_rows_of_the_part_and_credit_type() -> None:
    rows, labels = parsed(CCF_2015, "plr-2015-execution")
    assert amounts(rows) == {("811", "other"): 0, ("812", "other"): 0, ("813", "other"): 0}
    assert set(rows["budget_part"]) == {"CCF"}
    assert set(zip(rows["stage"], rows["credit_type"], rows["year"], strict=True)) == {
        ("executed", "AE", 2015)
    }
    assert labels["mission_label"].tolist() == ["Accords monétaires internationaux"] * 3
    assert labels["mission_code"].isna().all()


def test_programme_105_sums_its_actions_in_t2_and_other_and_an_empty_cell_gives_no_row() -> None:
    rows, _ = parsed(BG_2016_CP, "execution-2016")
    assert amounts(rows) == {
        ("105", "T2"): 63099621 + 6284540 + 62364532,
        ("105", "other"): (
            18834127 + 3296430 + 46917 + 40096166 + 992628530 + 4541007 + 100612 + 13541597
        ),
    }


def test_negative_cell_is_kept_in_the_sum_of_other() -> None:
    rows, _ = parsed(BG_2015_AE, "plr-2015-execution")
    assert amounts(rows) == {
        ("307", "T2"): 435451835,
        ("307", "other"): 19583811 - 963 + 3828573 + 1995982,
    }


@pytest.mark.parametrize(
    ("source", "old", "new", "error", "match"),
    [
        (BG_2015_AE, b"460 859 238", b"460 859 239", BudgetRowError, r"Total général .*\[6\]"),
        (BG_2015_AE, b";T7;", b";T8;", BudgetRowError, "'8'"),
        (BG_2015_AE, b"GESTION;2015", b"GESTION;2014", PivotError, "2014, expected 2015"),
        (BG_2015_AE, b"Budget g\xe9n\xe9ral", b"Budgets annexes", BudgetRowError, "'BA'"),
        (BG_2015_AE, b"\r\nAE;", b"\r\nXX;", BudgetRowError, "no credit type"),
    ],
)
def test_a_file_that_breaks_a_rule_fails_and_names_the_value(
    tmp_path, source, old, new, error, match
) -> None:
    with pytest.raises(error, match=match):
        parsed(edited(tmp_path, source, old, new), "plr-2015-execution")


MEASURED = {
    (2015, "BG", "AE"): ("410370072375", "410370088432.96"),
    (2015, "BG", "CP"): ("404759799647", "404759799624.15"),
    (2015, "CAS", "AE"): ("64616907130", "64616907131.63"),
    (2015, "CAS", "CP"): ("64543311457", "64543311458.20"),
    (2015, "CCF", "AE"): ("108603278730", "108603278729.41"),
    (2015, "CCF", "CP"): ("108570440422", "108570440421.29"),
    (2016, "BG", "AE"): ("424160555523", "424160555529.50"),
    (2016, "BG", "CP"): ("417686982630", "417686982631.67"),
    (2016, "CAS", "AE"): ("68643847997", "68643847995.63"),
    (2016, "CAS", "CP"): ("69042721082", "69042721080.92"),
    (2016, "CCF", "AE"): ("119214618143", "119214618142.20"),
    (2016, "CCF", "CP"): ("118079396087", "118079396086.26"),
}


@pytest.mark.skipif(not (RAW / "execution-2016").exists(), reason="raw files not downloaded")
@pytest.mark.parametrize(("year", "part", "credit"), list(MEASURED))
def test_full_file_matches_the_measured_total_the_law_and_total_general(
    year: int, part: str, credit: str
) -> None:
    source_id = SOURCES[year]
    path = RAW / source_id / f"PLR{year}-Exec-Msn_{credit}-{part}.csv"
    pivot = read_pivot(path, year)
    assert (pivot.budget_part, pivot.credit_type) == (part, credit)
    assert find_scientific_cells(path, header_line=pivot.header_line) == []
    assert rows_off_total(pivot) == []
    rows, _ = parse_execution_file(path, load_manifest()[source_id])
    measured, law = MEASURED[(year, part, credit)]
    assert loaded_total(rows) == Decimal(measured)
    cells = pivot.rows.filter(regex=r"^t\d$").notna().sum().sum()
    difference = abs(Decimal(measured) - Decimal(law))
    if (year, part, credit) == (2015, "BG", "AE"):
        assert difference > Decimal("0.5") * int(cells)
    else:
        assert difference <= Decimal("0.5") * int(cells)
