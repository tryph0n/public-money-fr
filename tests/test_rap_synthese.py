from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.tables.rap_synthese import (
    SHEET,
    parse_sheet,
    read_sheet,
)

NAN = float("nan")
SOURCE = "rap-synthese-2021"
MANUAL = Path("data/manual/rap-synthese")
HEADER = [
    [NAN] * 22,
    ["Nature de la", "Budget", "Code", "Libellé", "Consommation"]
    + [NAN] * 5
    + [" Prévision (Loi de finances initiale)"]
    + [NAN] * 5
    + [" Consommation"]
    + [NAN] * 5,
    ["ligne", NAN, NAN, "Libellé"]
    + [f"{c} {t} 2020" for c, t in (("AE", "Titre 2"), ("AE", "Hors ttre 2"), ("AE", ""))]
    + [f"{c} {t} 2020" for c, t in (("CP", "Titre 2"), ("CP", "Hors titre 2"), ("CP", ""))]
    + [f"{c} {t} 2021" for c, t in (("AE", "Titre 2"), ("AE", "Hors titre 2"), ("AE", ""))]
    + [f"{c} {t} 2021" for c, t in (("CP", "Titre 2"), ("CP", "Hors titre 2"), ("CP", ""))]
    + [f"{c} {t} 2021" for c, t in (("AE", "Titre 2"), ("AE", "Hors titre 2"), ("AE", ""))]
    + [f"{c} {t} 2021" for c, t in (("CP", "Titre 2"), ("CP", "Hors titre 2"), ("CP", ""))],
]
OTHER = [NAN] * 6
VOTED = [111, 222, 333, 444, 555, 666]


def sheet(*items: tuple) -> pd.DataFrame:
    """Header rows, then one row per `(kind, part, code, executed amounts)`."""
    rows = [list(h) for h in HEADER]
    for kind, part, code, amounts in items:
        rows.append([f" {kind}", part, code, "label", *OTHER, *VOTED, *amounts])
    return pd.DataFrame(rows, dtype=object)


# Programme 613 of the file of 2021: other titles 100 times too high.
P613 = (
    "Programme",
    "BA",
    613,
    [1184729678.21, 30312402100, 1584873699.21, 1184729678.21, 29561816900, 1577367847.21],
)


def rows_of(*items: tuple) -> pd.DataFrame:
    return parse_sheet(sheet(*items), 2021, SOURCE)[0]


def test_programme_row_gives_the_executed_block_not_the_voted_or_previous_year():
    rows = rows_of(("Programme", "BG", 105, [10, 20, 30, 40, 50, 90]))

    assert rows[["title_group", "credit_type", "amount_eur"]].values.tolist() == [
        ["T2", "AE", Decimal("10")],
        ["other", "AE", Decimal("20")],
        ["T2", "CP", Decimal("40")],
        ["other", "CP", Decimal("50")],
    ]
    assert rows[["year", "budget_part", "programme_code", "stage", "basis", "source_id"]].iloc[
        0
    ].tolist() == [2021, "BG", "105", "executed", "budget", SOURCE]


def test_other_titles_are_rebuilt_as_total_less_title_2_on_programme_613():
    rows, rebuilt = parse_sheet(sheet(P613), 2021, SOURCE)

    other = rows[rows["title_group"] == "other"].set_index("credit_type")["amount_eur"]
    assert other.to_dict() == {"AE": Decimal("400144021.00"), "CP": Decimal("392638169.00")}
    assert rebuilt == ["Programme 613 (AE, CP)"]


def test_empty_cell_gives_no_row_negative_is_kept_and_float_noise_is_rounded_to_the_cent():
    rows = rows_of(
        ("Programme", "BG", 200, [NAN, -5.5, -5.5, NAN, 608373092930.0499, 608373092930.0499])
    )

    assert rows[["title_group", "credit_type", "amount_eur"]].values.tolist() == [
        ["other", "AE", Decimal("-5.50")],
        ["other", "CP", Decimal("608373092930.05")],
    ]


def test_cell_that_is_not_in_euros_and_cents_is_refused():
    with pytest.raises(BudgetRowError, match="euros and cents"):
        rows_of(("Programme", "BG", 200, [1.234, NAN, 1.234, NAN, NAN, NAN]))


def test_row_with_no_total_to_rebuild_from_is_refused():
    with pytest.raises(BudgetRowError, match="total is empty"):
        rows_of(("Programme", "BG", 200, [10, 20, NAN, NAN, NAN, NAN]))


def test_header_of_another_year_is_refused():
    with pytest.raises(BudgetRowError, match="executed block of 2022"):
        parse_sheet(sheet(P613), 2022, "rap-synthese-2022")


ACTIONS = [
    ("Programme", "BG", 105, [10, 20, 30, 40, 50, 90]),
    ("Action", "BG", "105-01", [4, 8, 12, 16, 20, 36]),
    ("Action", "BG", "105-02", [6, 12, 18, 24, 30, 54]),
]


def test_sums_that_hold_within_one_euro_pass():
    parse_sheet(sheet(*ACTIONS, ("Budget", "BG", NAN, [10.9, 20, 30.9, 40, 50, 90])), 2021, SOURCE)


@pytest.mark.parametrize(
    ("items", "named"),
    [
        pytest.param(
            [ACTIONS[0], ACTIONS[1], ("Action", "BG", "105-02", [6, 12, 18, 24, 30, 52])],
            "Programme 105",
            id="programme-differs-from-its-actions",
        ),
        pytest.param(
            [
                *ACTIONS,
                ("Sous action", "BG", "105-01-10", [1, 1, 2, 2, 2, 4]),
            ],
            "Action 105-01",
            id="action-differs-from-its-sub-actions",
        ),
        pytest.param(
            [*ACTIONS, ("Budget", "BG", NAN, [10, 20, 30, 40, 50, 92])],
            "Budget BG",
            id="budget-part-differs-from-its-programmes",
        ),
    ],
)
def test_sum_that_differs_by_more_than_one_euro_is_refused(items, named):
    with pytest.raises(BudgetRowError, match=named):
        parse_sheet(sheet(*items), 2021, SOURCE)


REBUILT_2021 = [
    "Budget BA",
    "Mission XC",
    "Programme 613",
    "Action 613-01",
    "Action 613-02",
    "Action 613-03",
    "Programme 612",
    "Action 612-01",
    "Action 612-02",
    "Programme 614",
    "Action 614-01",
    "Action 614-02",
    "Action 614-04",
    "Mission XJ",
    "Programme 623",
    "Action 623-01",
    "Action 623-02",
    "Programme 624",
    "Action 624-01",
    "Action 624-04",
]


@pytest.mark.parametrize("source_id", [SOURCE, "rap-synthese-2022"])
def test_full_file_gives_the_rows_of_the_sums_checked_file(source_id):
    """Runs on the machine that has the raw file; the equality test of the committed rows
    (`test_manual_rows.py`) compares these rows with the committed ones."""
    path = MANUAL / ("16267" if source_id == SOURCE else "20847")
    if not path.is_file():
        pytest.skip(f"the raw file of {source_id} is not in data/manual/")
    year = int(source_id[-4:])

    rows, rebuilt = parse_sheet(read_sheet(path, SHEET), year, source_id)

    assert len(rows) == {2021: 449, 2022: 454}[year]
    assert [r.removesuffix(" (AE, CP)") for r in rebuilt] == (REBUILT_2021 if year == 2021 else [])
