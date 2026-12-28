"""Tests of the check of a total of `legislative_texts` against the sum of its lines."""

from decimal import Decimal

import pandas as pd
import pytest

from projects.public_finance.totals_check import check_totals

PSR = "Total prélèvements sur recettes"
LINES = ("PSR au profit des collectivités territoriales", "PSR au profit de l'Union européenne")


def texts(*rows: tuple[int, str, str, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "year": year,
                "legislative_text": text,
                "line_label": label,
                "amount_eur": Decimal(amount),
                "source_id": "file",
            }
            for year, text, label, amount in rows
        ]
    )


def levies(total: str, *lines: str) -> pd.DataFrame:
    """The total of the levies of `LFI` 2022, with the first of its two lines for each amount."""
    return texts(
        (2022, "LFI", PSR, total),
        *((2022, "LFI", label, amount) for label, amount in zip(LINES, lines, strict=False)),
    )


@pytest.mark.parametrize(
    ("total", "marked", "gap"),
    [
        ("71.01", True, "1.01"),
        ("68.99", True, "-1.01"),
        ("71.00", False, "1.00"),
        ("69.00", False, "-1.00"),
    ],
    ids=["above one euro", "below one euro", "exactly one euro above", "exactly one euro below"],
)
def test_a_total_is_marked_only_when_it_differs_from_its_lines_by_more_than_one_euro(
    total: str, marked: bool, gap: str
) -> None:
    result = check_totals(levies(total, "40.00", "30.00"))

    row = result.iloc[0]
    assert row["lines_sum_eur"] == Decimal("70.00")
    assert row["gap_eur"] == Decimal(gap)
    assert row["is_marked"] == marked


@pytest.mark.parametrize(
    "lines", [(), ("40.00",)], ids=["no row for the lines", "one of the two lines only"]
)
def test_a_total_whose_lines_the_text_does_not_give_has_no_sum_and_no_mark(
    lines: tuple[str, ...],
) -> None:
    result = check_totals(levies("70.00", *lines))

    row = result.iloc[0]
    assert row["total_eur"] == Decimal("70.00")
    assert pd.isna(row["lines_sum_eur"]) and pd.isna(row["gap_eur"])
    assert not row["is_marked"]


def test_the_lines_of_one_text_and_year_are_not_mixed_with_those_of_another() -> None:
    rows = texts(
        (2022, "LFI", PSR, "70.00"),
        (2022, "LFI", LINES[0], "40.00"),
        (2022, "LFI", LINES[1], "30.00"),
        (2022, "Exécution", PSR, "70.00"),
        (2022, "Exécution", LINES[0], "10.00"),
        (2023, "LFI", LINES[1], "99.00"),
    )

    result = check_totals(rows).set_index("legislative_text")

    assert result.loc["LFI", "lines_sum_eur"] == Decimal("70.00")
    assert pd.isna(result.loc["Exécution", "lines_sum_eur"])


def test_two_rows_for_one_label_text_and_year_stop_the_check() -> None:
    rows = texts((2022, "LFI", PSR, "70.00"), (2022, "LFI", PSR, "71.00"))

    with pytest.raises(ValueError, match="several rows"):
        check_totals(rows)
