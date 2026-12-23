from decimal import Decimal
from pathlib import Path

import pytest

from core.parse.budget_rows import BudgetRowError, loaded_total
from core.parse.numbers import AmountError, find_scientific_cells
from core.parse.pivot import PivotError, read_pivot
from core.sources.manifest import load_manifest
from core.tables.annex import rows_off_annex_total
from core.tables.schemas import LABEL_FRAME, LABEL_FRAME_KEY
from core.tables.voted_annex_2016_2017 import parse_voted_annex_file
from core.tables.writer import validate_table
from tests.raw import RAW, require_pinned

FIXTURES = Path(__file__).parent / "fixtures"
FILES = {
    2016: FIXTURES / "g2_pivot" / "LFI2016-T2_HT2-BA-Programme.csv",
    2017: FIXTURES / "voted_annex_2016_2017" / "LFI2017-T2_HT2-BA-Programme.csv",
}
FILE_TOTALS = {
    2016: {"AE": Decimal("2463164320"), "CP": Decimal("2457181534")},
    2017: {"AE": Decimal("2322828315"), "CP": Decimal("2312473315")},
}
LAW_TOTALS = {
    2016: {"AE": Decimal("2303164320"), "CP": Decimal("2297181534")},
    2017: FILE_TOTALS[2017],
}


def parsed(path: Path, year: int):
    rows, labels = parse_voted_annex_file(path, load_manifest()[f"voted-{year}"])
    validate_table(rows, "state_budget_lines")
    validate_table(labels, "label_frame", schema=LABEL_FRAME, key=LABEL_FRAME_KEY)
    return rows, labels


def amount(rows, programme: str, title_group: str, credit: str) -> float:
    found = rows[
        (rows["programme_code"] == programme)
        & (rows["title_group"] == title_group)
        & (rows["credit_type"] == credit)
    ]
    assert len(found) == 1
    return found["amount_eur"].iloc[0]


def edited(tmp_path: Path, year: int, old: bytes, new: bytes) -> Path:
    path = tmp_path / FILES[year].name
    path.write_bytes(FILES[year].read_bytes().replace(old, new, 1))
    return path


@pytest.mark.parametrize("year", [2016, 2017])
def test_each_file_gives_20_voted_ba_rows_whose_totals_are_those_of_the_file(year: int) -> None:
    rows, labels = parsed(FILES[year], year)
    assert len(rows) == 20
    assert set(zip(rows["year"], rows["budget_part"], rows["stage"], strict=True)) == {
        (year, "BA", "voted")
    }
    assert set(zip(rows["title_group"], rows["credit_type"], strict=True)) == {
        (group, credit) for group in ("T2", "other") for credit in ("AE", "CP")
    }
    for credit, total in FILE_TOTALS[year].items():
        assert loaded_total(rows[rows["credit_type"] == credit]) == total
    assert sorted(labels["programme_code"]) == ["612", "613", "614", "623", "624"]
    assert labels["mission_code"].isna().all()


@pytest.mark.parametrize("year", [2016, 2017])
def test_title_columns_add_up_to_the_totals_and_the_file_holds_no_scientific_cell(
    year: int,
) -> None:
    pivot = read_pivot(FILES[year], year)
    assert rows_off_annex_total(pivot.rows) == []
    assert find_scientific_cells(FILES[year], header_line=pivot.header_line) == []


@pytest.mark.parametrize(("year", "expected"), [(2016, 1697046987), (2017, 1563493964)])
def test_programme_613_gives_other_titles_in_ae_and_the_staff_costs_are_not_in_title_2(
    year: int, expected: int
) -> None:
    rows, _ = parsed(FILES[year], year)
    assert amount(rows, "613", "other", "AE") == expected
    assert amount(rows, "613", "T2", "AE") == 0
    assert amount(rows, "624", "T2", "CP") == (631890 if year == 2016 else 0)


def test_an_empty_cell_gives_no_row_and_a_zero_gives_a_row(tmp_path) -> None:
    path = edited(tmp_path, 2016, b";612;0;528 930 269", b";612;;528 930 269")
    rows, _ = parsed(path, 2016)
    assert len(rows) == 19
    assert amount(rows, "612", "other", "AE") == 528930269
    assert amount(rows, "613", "T2", "AE") == 0


@pytest.mark.parametrize(
    ("old", "new", "error", "match"),
    [
        (
            b"528 930 269;528 930 269",
            b"528 930 269;528 930 270",
            BudgetRowError,
            r"differs .* \[5\]",
        ),
        (
            b";534 727 439;534 727 439",
            b";534 727 439;534 727 440",
            BudgetRowError,
            r"differs .* \[5\]",
        ),
        (
            b";612;0;528 930 269;528 930 269",
            b";612;0,001;528 930 268,999;528 930 269",
            AmountError,
            r"line 5, column 'ae titre 2': .* more than 2 decimals",
        ),
        (b"Budgets annexes", b"Budget g\xe9n\xe9ral", BudgetRowError, "'BG'"),
        (b";612;", b";712;", BudgetRowError, "not of the part BA"),
        (b"AE Autres titres", b"AE Autre titres", PivotError, "no column"),
    ],
)
def test_a_file_that_breaks_a_rule_fails_and_names_the_value(
    tmp_path, old, new, error, match
) -> None:
    with pytest.raises(error, match=match):
        parsed(edited(tmp_path, 2016, old, new), 2016)


def test_a_file_of_another_year_than_its_entry_fails() -> None:
    with pytest.raises(PivotError, match="2016, expected 2017"):
        parsed(FILES[2016], 2017)


@pytest.mark.parametrize("year", [2016, 2017])
def test_full_file_is_the_fixture_and_matches_the_finance_law_but_programme_613_of_2016(
    year: int,
) -> None:
    path = RAW / f"voted-{year}" / FILES[year].name
    require_pinned(f"voted-{year}/{path.name}")
    assert path.read_bytes() == FILES[year].read_bytes()
    rows, _ = parsed(path, year)
    for credit, law in LAW_TOTALS[year].items():
        difference = loaded_total(rows[rows["credit_type"] == credit]) - law
        assert difference == (160000000 if year == 2016 else 0)
    law_613 = {"AE": 1537046987, "CP": 1536626130}
    if year == 2016:
        for credit, figure in law_613.items():
            total = loaded_total(
                rows[(rows["programme_code"] == "613") & (rows["credit_type"] == credit)]
            )
            assert total - figure == 160000000
