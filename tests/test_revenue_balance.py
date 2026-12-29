"""Tests of the marts of the page "Recettes et solde budgétaire" (project 2, dataset `finance`)."""

from decimal import Decimal

import pandas as pd
import pytest

from core.tables.build import check_builders, load_builders, table_sources
from projects.public_finance import revenue_balance as rb

NET = "Total recettes nettes du budget général"
FISCAL = "Total recettes fiscales"
PSR = "Total prélèvements sur recettes"
LINES = ("PSR au profit des collectivités territoriales", "PSR au profit de l'Union européenne")


def text_row(year: int, text: str, label: str, amount: str) -> dict[str, object]:
    return {
        "year": year,
        "legislative_text": text,
        "line_label": label,
        "amount_eur": Decimal(amount),
        "source_id": "file",
    }


def test_the_revenue_of_a_year_gives_the_gap_and_a_missing_amount_stays_missing() -> None:
    texts = pd.DataFrame(
        [
            text_row(2023, "LFI", NET, "200.00"),
            text_row(2023, "Exécution", NET, "150.00"),
            text_row(2023, "Dernière LFR/LFG", NET, "999.00"),
            text_row(2024, "Exécution", NET, "80.00"),
            text_row(2022, "LFI", rb.FONDS_LABEL, "0.00"),
            text_row(2022, "Exécution", rb.FONDS_LABEL, "7.00"),
            text_row(2024, "LFI", rb.FONDS_LABEL, "6.00"),
            text_row(2024, "Exécution", rb.FONDS_LABEL, "8.00"),
            text_row(2025, "LFI", "Impôt sur le revenu", "0.00"),
            text_row(2025, "Exécution", "Impôt sur le revenu", "3.00"),
            text_row(2025, "LFI", "Solde budgétaire", "-5.00"),
        ]
    )

    result = rb.revenue_rows(texts)
    rb.REVENUE_SCHEMA.validate(result)

    rows = result.set_index(["year", "line_label"])
    both = rows.loc[(2023, NET)]
    assert (both["voted_eur"], both["executed_eur"], both["gap_eur"]) == (
        Decimal("200.00"),
        Decimal("150.00"),
        Decimal("-50.00"),
    )
    assert both["gap_pct"] == -25.0
    only_executed = rows.loc[(2024, NET)]
    assert pd.isna(only_executed["voted_eur"]) and pd.isna(only_executed["gap_eur"])
    no_forecast = rows.loc[(2022, rb.FONDS_LABEL)]
    assert no_forecast["voted_eur"] == Decimal("0.00")
    assert no_forecast["executed_eur"] == Decimal("7.00")
    assert pd.isna(no_forecast["gap_eur"]) and pd.isna(no_forecast["gap_pct"])
    assert no_forecast["no_gap_reason"] == rb.REASON_NO_FORECAST
    forecast = rows.loc[(2024, rb.FONDS_LABEL)]
    assert (forecast["gap_eur"], forecast["gap_pct"]) == (
        Decimal("2.00"),
        pytest.approx(33.33, abs=0.01),
    )
    assert pd.isna(forecast["no_gap_reason"])
    other_zero = rows.loc[(2025, "Impôt sur le revenu")]
    assert other_zero["gap_eur"] == Decimal("3.00") and pd.isna(other_zero["gap_pct"])
    assert pd.isna(other_zero["no_gap_reason"])
    assert pd.isna(both["no_gap_reason"])
    assert len(rows) == 5


def test_the_lines_of_a_marked_total_have_no_gap_and_the_total_keeps_its_own() -> None:
    texts = pd.DataFrame(
        [
            text_row(2022, "LFI", PSR, "70.00"),
            text_row(2022, "LFI", LINES[0], "4.00"),
            text_row(2022, "LFI", LINES[1], "70.00"),
            text_row(2022, "Exécution", PSR, "67.00"),
            text_row(2022, "Exécution", LINES[0], "43.00"),
            text_row(2022, "Exécution", LINES[1], "24.00"),
            text_row(2023, "LFI", PSR, "60.00"),
            text_row(2023, "LFI", LINES[0], "40.00"),
            text_row(2023, "LFI", LINES[1], "20.00"),
            text_row(2023, "Exécution", PSR, "62.00"),
            text_row(2023, "Exécution", LINES[0], "41.00"),
            text_row(2023, "Exécution", LINES[1], "21.00"),
        ]
    )

    result = rb.revenue_rows(texts)
    rb.REVENUE_SCHEMA.validate(result)
    rows = result.set_index(["year", "line_label"])

    for line in LINES:
        marked = rows.loc[(2022, line)]
        assert pd.isna(marked["gap_eur"]) and pd.isna(marked["gap_pct"])
        assert marked["no_gap_reason"] == rb.REASON_LINES_DIFFER
        assert pd.notna(marked["voted_eur"]) and pd.notna(marked["executed_eur"])
    assert rows.loc[(2022, PSR), "gap_eur"] == Decimal("-3.00")
    assert pd.isna(rows.loc[(2022, PSR), "no_gap_reason"])
    for line in LINES:
        assert pd.notna(rows.loc[(2023, line), "gap_eur"])
        assert pd.isna(rows.loc[(2023, line), "no_gap_reason"])


def test_the_check_mart_gives_sum_and_mark_with_lines_and_none_for_totals_only() -> None:
    texts = pd.DataFrame(
        [
            text_row(2022, "LFI", PSR, "70.00"),
            text_row(2022, "LFI", LINES[0], "40.00"),
            text_row(2022, "LFI", LINES[1], "70.00"),
            text_row(2022, "Dernière LFR/LFG", PSR, "68.00"),
        ]
    )

    result = rb.check_rows(texts)
    rb.CHECK_SCHEMA.validate(result)

    rows = result.set_index("legislative_text")
    assert rows.loc["LFI", "lines_sum_eur"] == Decimal("110.00")
    assert rows.loc["LFI", "gap_eur"] == Decimal("-40.00")
    assert rows.loc["LFI", "is_marked"]
    assert pd.isna(rows.loc["Dernière LFR/LFG", "lines_sum_eur"])
    assert not rows.loc["Dernière LFR/LFG", "is_marked"]


SECTION_17 = "17 - Enregistrement, timbre, autres contributions et taxes indirectes (total)"


def revenue_line(
    year: int, stage: str, level: int, category: str, label: str, amount: str, code: str | None
) -> dict[str, object]:
    return {
        "year": year,
        "hierarchy_level": level,
        "category": category,
        "line_label": label,
        "line_code": code,
        "stage": stage,
        "amount_eur": Decimal(amount),
        "source_id": f"{stage}-file",
    }


def test_the_sections_compare_voted_with_collected_for_a_year_with_both_stages_only() -> None:
    tax = "Recettes fiscales"
    fonds = rb.FONDS_CATEGORY
    levies = "Prélèvements sur les recettes de l'État"
    lines = pd.DataFrame(
        [
            revenue_line(2023, "voted", 3, tax, "11 - Impôt sur le revenu (total)", "50.00", "11"),
            revenue_line(2024, "voted", 3, tax, "11 - Impôt sur le revenu (total)", "100.00", "11"),
            revenue_line(
                2024, "collected", 3, tax, "11 - Impôt sur le revenu (total)", "90.00", "11"
            ),
            revenue_line(2024, "voted", 2, tax, "Below a section", "30.00", "1101"),
            revenue_line(2024, "collected", 2, tax, "Below a section", "0.00", "1101"),
            revenue_line(2024, "voted", 3, tax, rb.LINE_18_LABEL, "0.00", "17"),
            revenue_line(2024, "collected", 3, tax, rb.LINE_18_LABEL, "-8.00", "17"),
            revenue_line(2024, "voted", 3, tax, SECTION_17, "30.00", "17"),
            revenue_line(2024, "collected", 3, tax, SECTION_17, "41.00", "17"),
            revenue_line(
                2024, "voted", 4, tax + " (total)", "Recettes fiscales (total)", "9.00", None
            ),
            revenue_line(
                2024, "collected", 4, tax + " (total)", "Recettes fiscales (total)", "8.00", None
            ),
            revenue_line(2024, "voted", 3, fonds, "Prélèvements (total)", "7.00", None),
            revenue_line(2024, "collected", 3, fonds, "Prélèvements (total)", "0.00", None),
            revenue_line(2024, "voted", 4, fonds + " (total)", fonds + " (total)", "7.00", None),
            revenue_line(
                2024, "collected", 4, fonds + " (total)", fonds + " (total)", "8.00", None
            ),
            revenue_line(2024, "collected", 3, tax, "Only collected", "4.00", "99"),
            revenue_line(2024, "voted", 3, levies, "31 - Levies (total)", "-100.00", "31"),
            revenue_line(2024, "collected", 3, levies, "31 - Levies (total)", "-110.00", "31"),
        ]
    )

    result = rb.section_rows(lines)
    rb.SECTIONS_SCHEMA.validate(result)

    rows = result.set_index("line_label")
    assert set(result["year"]) == {2024}
    assert "Below a section" not in rows.index
    normal = rows.loc["11 - Impôt sur le revenu (total)"]
    assert (normal["gap_eur"], normal["gap_pct"], normal["line_code"]) == (
        Decimal("-10.00"),
        -10.0,
        "11",
    )
    assert (
        normal["voted_source_id"] == "voted-file"
        and normal["collected_source_id"] == "collected-file"
    )
    levy = rows.loc["31 - Levies (total)"]
    assert (levy["gap_eur"], levy["gap_pct"]) == (Decimal("-10.00"), -10.0)
    for label in (rb.LINE_18_LABEL, "Recettes fiscales (total)"):
        row = rows.loc[label]
        assert pd.isna(row["gap_eur"]) and row["no_gap_reason"] == rb.REASON_LINE_18
    section_17 = rows.loc[SECTION_17]
    assert section_17["gap_eur"] == Decimal("11.00") and pd.isna(section_17["no_gap_reason"])
    split = rows.loc["Prélèvements (total)"]
    assert pd.isna(split["gap_eur"]) and split["no_gap_reason"] == rb.REASON_FONDS
    total = rows.loc[fonds + " (total)"]
    assert total["gap_eur"] == Decimal("1.00") and total["hierarchy_level"] == 4
    assert pd.isna(total["line_code"]) and pd.isna(total["no_gap_reason"])
    only = rows.loc["Only collected"]
    assert pd.isna(only["voted_eur"]) and pd.isna(only["gap_eur"])


def monthly_row(year: int, month: int, amount: str, label: str = rb.BALANCE) -> dict[str, object]:
    return {
        "year": year,
        "month": month,
        "line_label": label,
        "amount_eur": Decimal(amount),
        "source_id": "file",
    }


def test_the_flow_of_a_month_is_the_difference_with_the_month_before_and_a_year_starts_afresh() -> (
    None
):
    monthly = pd.DataFrame(
        [
            monthly_row(2024, 3, "-60.00"),
            monthly_row(2024, 1, "-10.00"),
            monthly_row(2024, 2, "-25.50"),
            monthly_row(2024, 1, "999.00", label="Other line"),
            monthly_row(2025, 1, "-7.00"),
        ]
    )

    result = rb.balance_month_rows(monthly)
    rb.BALANCE_MONTHS_SCHEMA.validate(result)

    assert result[["year", "month"]].values.tolist() == [[2024, 1], [2024, 2], [2024, 3], [2025, 1]]
    assert result["balance_from_january_eur"].tolist() == [
        Decimal("-10.00"),
        Decimal("-25.50"),
        Decimal("-60.00"),
        Decimal("-7.00"),
    ]
    assert result["balance_of_month_eur"].tolist() == [
        Decimal("-10.00"),
        Decimal("-15.50"),
        Decimal("-34.50"),
        Decimal("-7.00"),
    ]


def test_a_year_of_months_that_does_not_start_in_january_or_has_a_hole_stops_the_build() -> None:
    monthly = pd.DataFrame([monthly_row(2024, 1, "-1.00"), monthly_row(2024, 3, "-3.00")])

    with pytest.raises(ValueError, match="not January on"):
        rb.balance_month_rows(monthly)


def test_the_balance_of_a_year_gives_voted_against_executed() -> None:
    texts = pd.DataFrame(
        [
            text_row(2024, "LFI", rb.BALANCE, "-146.00"),
            text_row(2024, "Exécution", rb.BALANCE, "-155.00"),
            text_row(2025, "Exécution", rb.BALANCE, "-1.00"),
        ]
    )

    result = rb.balance_year_rows(texts)
    rb.BALANCE_YEARS_SCHEMA.validate(result)

    rows = result.set_index("year")
    assert rows.loc[2024, "gap_eur"] == Decimal("-9.00")
    assert pd.isna(rows.loc[2025, "voted_eur"]) and pd.isna(rows.loc[2025, "gap_eur"])


def test_the_description_of_each_monthly_amount_says_total_from_january_or_flow_of_the_month() -> (
    None
):
    columns = rb.BALANCE_MONTHS_SCHEMA.columns

    assert columns["balance_from_january_eur"].description.startswith("TOTAL FROM JANUARY")
    assert columns["balance_of_month_eur"].description.startswith("FLOW OF THE MONTH")


def test_the_builders_read_tables_that_the_shared_builders_make() -> None:
    ours = rb.builders()
    others = [b for b in load_builders() if b.ref not in {o.ref for o in ours}]

    check_builders([*others, *ours])


def test_the_sections_mart_credits_the_execution_report_only_and_the_vote_mart_its_one_source() -> (
    None
):
    builders = load_builders()
    credited = {b.table: table_sources(b, builders).source_ids for b in rb.builders()}

    assert credited["revenue_sections_vote_execution"] == ("plrg-2024-execution",)
    assert credited["revenue_vote_execution"] == (
        "situations-mensuelles-budgetaires-series-longues",
    )
