import re
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.sources.manifest import load_manifest
from core.tables.bill_2015_2018 import non_empty_cells, parse_bill_file
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures" / "bill_2015_2018"
CS_2015 = FIXTURES / "PLF 2015 - Dotations des CS et CCF suivant la nomenclature par nature.csv"
BG_2018 = FIXTURES / "PLF2018-BG-Msn-Nat.csv"


def parsed(path: Path, source_id: str) -> pd.DataFrame:
    rows, labels = parse_bill_file(path, load_manifest()[source_id])
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return rows


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str, str, str], float]:
    return {
        (r.budget_part, r.programme_code, r.title_group, r.credit_type): r.amount_eur
        for r in rows.itertuples()
    }


def edited(tmp_path: Path, source: Path, old: str, new: str) -> Path:
    path = tmp_path / source.name
    path.write_bytes(source.read_bytes().replace(old.encode("cp1252"), new.encode("cp1252"), 1))
    return path


def test_the_special_accounts_file_of_2015_gives_the_part_of_each_programme_by_its_code() -> None:
    rows = parsed(CS_2015, "plf-2015-bill")
    assert set(rows["stage"]) == {"bill"}
    assert set(rows["year"]) == {2015}
    assert amounts(rows) == {
        ("CAS", "741", "T2", "AE"): 42582500000 + 10062400000,
        ("CAS", "741", "T2", "CP"): 42582500000 + 10062400000,
        ("CAS", "791", "other", "AE"): 214150000,
        ("CAS", "791", "other", "CP"): 214150000,
        ("CCF", "811", "other", "AE"): 0,
        ("CCF", "811", "other", "CP"): 0,
    }


def test_a_file_of_2018_gives_the_bill_columns_only_and_no_row_for_an_empty_cell() -> None:
    rows = parsed(BG_2018, "plf-2018-bill")
    assert set(rows["stage"]) == {"bill"}
    assert amounts(rows) == {
        ("BG", "105", "T2", "AE"): 42145433 + 21611586,
        ("BG", "105", "T2", "CP"): 42145433 + 21611586,
        ("BG", "105", "other", "AE"): 22213846,
        ("BG", "105", "other", "CP"): 22213846,
        ("BG", "169", "other", "CP"): 800000,
    }


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        pytest.param(
            "TYPE BUDGET;Budget général",
            "TYPE BUDGET;Budgets annexes",
            "PLF2018-BG-Msn-Nat.csv: budget part 'BA'",
            id="annex-budget-file",
        ),
        pytest.param(
            "l'État;185;",
            "l'État;741;",
            "plf-2018-bill: programmes ['741'] are not of the part BG (line 9)",
            id="programme-of-another-part",
        ),
    ],
)
def test_a_file_of_another_part_is_refused(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    path = edited(tmp_path, BG_2018, old, new)
    source = load_manifest()["plf-2018-bill"]
    with pytest.raises(BudgetRowError, match=re.escape(message)):
        parse_bill_file(path, source)


@pytest.mark.parametrize(
    ("path", "source_id", "expected"),
    [
        pytest.param(
            BG_2018,
            "plf-2018-bill",
            {("BG", "AE"): 3, ("BG", "CP"): 4},
            id="part-in-the-preamble",
        ),
        pytest.param(
            CS_2015,
            "plf-2015-bill",
            {("CAS", "AE"): 3, ("CAS", "CP"): 3, ("CCF", "AE"): 1, ("CCF", "CP"): 1},
            id="part-from-the-programme-code",
        ),
    ],
)
def test_each_non_empty_cell_is_counted_with_its_part_and_credit_type(
    path: Path, source_id: str, expected: dict[tuple[str, str], int]
) -> None:
    cells = non_empty_cells(path, load_manifest()[source_id])
    assert cells.value_counts().to_dict() == expected
