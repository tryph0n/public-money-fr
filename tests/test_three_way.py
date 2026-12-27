"""Tests of the mart `state_budget_three_way` (had, decided, done)."""

from decimal import Decimal

import pandas as pd
import pytest

from core.tables.build import check_builders, load_builders
from projects.public_finance import revenue_balance as rb
from projects.public_finance import three_way as tw
from projects.public_finance.totals_check import PSR_LINES, SPENDING_LINES, SPENDING_TOTAL


def row(year: int, text: str, label: str, amount: str, source: str = "file") -> dict[str, object]:
    return {
        "year": year,
        "legislative_text": text,
        "line_label": label,
        "amount_eur": Decimal(amount),
        "source_id": source,
    }


def spending(year: int, text: str, total: str, lines: tuple[str, ...]) -> list[dict[str, object]]:
    """Return the total of the net spending and its seven lines."""
    return [
        row(year, text, SPENDING_TOTAL, total),
        *(
            row(year, text, label, amount)
            for label, amount in zip(SPENDING_LINES, lines, strict=True)
        ),
    ]


EVEN = ("10", "10", "10", "10", "10", "10", "10")


def mart(texts: list[dict[str, object]]) -> pd.DataFrame:
    result = tw.three_way_rows(pd.DataFrame(texts))
    tw.SCHEMA.validate(result)
    return result.set_index(["year", "series"])


def test_each_series_is_computed_from_its_own_lines_and_text() -> None:
    texts = [
        # Execution: had = 400 - 60 + 7 = 347, done = 440.
        row(2023, "Exécution", rb.NET_REVENUE_TOTAL, "400.00"),
        row(2023, "Exécution", tw.PSR_TOTAL, "60.00"),
        row(2023, "Exécution", rb.FONDS_LABEL, "7.00"),
        *spending(2023, "Exécution", "440.00", ("63",) * 6 + ("62",)),
        # The voted text gives other amounts for the same lines: only its spending is read.
        row(2023, "LFI", rb.NET_REVENUE_TOTAL, "999.00"),
        row(2023, "LFI", tw.PSR_TOTAL, "1.00"),
        row(2023, "LFI", rb.FONDS_LABEL, "5.00"),
        *spending(2023, "LFI", "450.00", ("65",) * 6 + ("60",)),
        row(2023, "Dernière LFR/LFG", SPENDING_TOTAL, "888.00"),
    ]

    result = mart(texts)

    assert result["amount_eur"].to_dict() == {
        (2023, "had"): Decimal("347.00"),
        (2023, "decided"): Decimal("450.00"),
        (2023, "done"): Decimal("440.00"),
    }
    assert not result["is_marked"].any()


def test_a_total_that_differs_from_its_lines_is_marked_with_the_sum_of_its_lines() -> None:
    texts = [
        # 2020: done is published as 100 but its lines add up to 70; decided is right.
        row(2020, "Exécution", rb.NET_REVENUE_TOTAL, "300.00"),
        row(2020, "Exécution", tw.PSR_TOTAL, "60.00"),
        row(2020, "Exécution", PSR_LINES[0], "40.00"),
        row(2020, "Exécution", PSR_LINES[1], "20.00"),
        row(2020, "Exécution", rb.FONDS_LABEL, "10.00"),
        *spending(2020, "Exécution", "100.00", EVEN),
        *spending(2020, "LFI", "70.00", EVEN),
        # 2021: the levies are published as 70 and their lines add up to 60, so `had` is doubtful.
        row(2021, "Exécution", rb.NET_REVENUE_TOTAL, "300.00"),
        row(2021, "Exécution", tw.PSR_TOTAL, "70.00"),
        row(2021, "Exécution", PSR_LINES[0], "40.00"),
        row(2021, "Exécution", PSR_LINES[1], "20.00"),
        row(2021, "Exécution", rb.FONDS_LABEL, "10.00"),
    ]

    result = mart(texts)

    done = result.loc[(2020, "done")]
    assert done["is_marked"]
    assert (done["amount_eur"], done["lines_sum_eur"], done["gap_eur"]) == (
        Decimal("100.00"),
        Decimal("70.00"),
        Decimal("30.00"),
    )
    assert not result.loc[(2020, "decided"), "is_marked"]
    assert not result.loc[(2020, "had"), "is_marked"]
    had = result.loc[(2021, "had")]
    assert had["is_marked"]
    assert (had["amount_eur"], had["lines_sum_eur"], had["gap_eur"]) == (
        Decimal("240.00"),
        Decimal("250.00"),
        Decimal("-10.00"),
    )


def test_a_series_that_the_source_lacks_is_missing_not_zero_and_not_marked() -> None:
    texts = [
        # 2024: a voted year only. 2025: no fonds de concours, and a total with no lines.
        *spending(2024, "LFI", "70.00", EVEN),
        row(2025, "Exécution", rb.NET_REVENUE_TOTAL, "300.00"),
        row(2025, "Exécution", tw.PSR_TOTAL, "60.00"),
        row(2025, "Exécution", SPENDING_TOTAL, "90.00"),
    ]

    result = mart(texts)

    assert result.loc[(2024, "decided"), "amount_eur"] == Decimal("70.00")
    for key in ((2024, "had"), (2024, "done"), (2025, "had"), (2025, "decided")):
        assert pd.isna(result.loc[key, "amount_eur"])
        assert not result.loc[key, "is_marked"]
    done = result.loc[(2025, "done")]
    assert done["amount_eur"] == Decimal("90.00")
    assert pd.isna(done["lines_sum_eur"]) and not done["is_marked"]


def test_the_lines_of_one_year_from_two_files_stop_the_build() -> None:
    texts = [
        row(2023, "Exécution", rb.NET_REVENUE_TOTAL, "400.00", "one"),
        row(2023, "Exécution", tw.PSR_TOTAL, "60.00", "two"),
    ]

    with pytest.raises(ValueError, match="several files"):
        tw.three_way_rows(pd.DataFrame(texts))


def test_the_builder_is_registered_valid_and_reads_legislative_texts() -> None:
    registered = {b.table: b for b in load_builders()}

    check_builders(load_builders())

    assert registered[tw.TABLE].reads == (rb.TEXTS,)
