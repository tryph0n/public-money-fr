import re
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.bill_2020 import non_empty_cells, parse_bill_file
from core.tables.bill_sources import load
from core.tables.build import BuildError
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.writer import validate_table

FIXTURES = Path(__file__).parent / "fixtures" / "bill_2020"
CREDITS = FIXTURES / "Credits.csv"
CREDITS_BA = FIXTURES / "CreditsBa.csv"
CREDITS_NAME = "PLF_2020_Credits.csv"
SOURCE = load_manifest()["plf-2020-bill"]


def amounts(rows: pd.DataFrame) -> dict[tuple[str, str, str, str], float]:
    return {
        (r.budget_part, r.programme_code, r.title_group, r.credit_type): r.amount_eur
        for r in rows.itertuples()
    }


def test_the_credits_file_gives_the_bill_by_title_group_and_ignores_the_last_lines() -> None:
    rows, labels = parse_bill_file(CREDITS, SOURCE)
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    assert set(rows["stage"]) == {"bill"}
    assert set(rows["year"]) == {2020}
    assert amounts(rows) == {
        ("BG", "185", "T2", "AE"): 12803766 + 748745 + 400,
        ("BG", "185", "T2", "CP"): 12803766 + 748745 + 300,
        ("BG", "185", "other", "AE"): 30891020,
        ("BG", "185", "other", "CP"): 30891020,
        ("CAS", "794", "other", "AE"): 3000000,
        ("CAS", "794", "other", "CP"): 3000000,
    }
    assert labels[["budget_part", "programme_code", "mission_code"]].values.tolist() == [
        ["BG", "185", "AA"],
        ["CAS", "794", "YK"],
    ]


def test_an_annex_budget_row_with_no_title_and_no_category_is_unsplit() -> None:
    rows, _ = parse_bill_file(CREDITS_BA, SOURCE)
    assert amounts(rows) == {
        ("BA", "613", "unsplit", "AE"): 1230816516 + 42022021,
        ("BA", "613", "unsplit", "CP"): 1230551516 + 42287021,
    }


def test_each_non_empty_cell_is_counted_with_its_part_and_credit_type() -> None:
    cells = non_empty_cells(CREDITS, SOURCE).value_counts().to_dict()
    assert cells == {("BG", "AE"): 4, ("BG", "CP"): 4, ("CAS", "AE"): 1, ("CAS", "CP"): 1}


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        pytest.param("programme", "program", r"no column \['programme'\]", id="missing-column"),
        pytest.param(
            ";185;185-06;;22;",
            ";18;185-06;;22;",
            r"line 2: programme '18' is not a three-digit",
            id="bad-programme",
        ),
        pytest.param(
            ";12 803 766;",
            ";12 803 766 EUR;",
            r"line 2, column 'aePlfNp1': Not an amount",
            id="bad-amount",
        ),
    ],
)
def test_a_wrong_file_stops_the_load_and_names_the_file_and_the_row(
    tmp_path: Path, old: str, new: str, message: str
) -> None:
    path = tmp_path / CREDITS_NAME
    path.write_bytes(CREDITS.read_bytes().replace(old.encode(), new.encode(), 1))
    with pytest.raises(BuildError, match=rf"^{re.escape(CREDITS_NAME)}: .*{message}"):
        load(SOURCE, {CREDITS_NAME: path})
