"""Tests of the four marts of the page "Patrimoine et dettes de l'État" (dataset `finance`)."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.parse.numbers import AmountError
from core.tables.writer import TableError, write_table
from projects.public_finance import assets_and_debt as marts


def macro(*rows: tuple[str, int, int | None, float, str | None, str]) -> pd.DataFrame:
    """Rows of `macro_fr`: (indicator, year, month, value, sector, unit)."""
    frame = pd.DataFrame(
        rows, columns=["indicator", "year", "month", "value", "sector", "unit"]
    ).astype({"month": "Int8"})
    frame["is_forecast"] = False
    frame["source_id"] = frame["indicator"].map({"state_debt": "insee-state-debt"}).fillna("other")
    return frame


def sheet(*rows: tuple[int, str, str | None, str, str]) -> pd.DataFrame:
    """Rows of `state_balance_sheet`: (year, statement, section, label, amount)."""
    frame = pd.DataFrame(rows, columns=["year", "statement", "section", "line_label", "amount_eur"])
    frame["amount_eur"] = frame["amount_eur"].map(Decimal)
    frame["source_id"] = "state-balance-sheet"
    return frame.astype({"year": "int16"})


def year_sheet(year: int, assets: str, liabilities: str, net: str) -> list[tuple]:
    return [
        (year, "balance_sheet", "assets", "TOTAL ACTIF (I)", assets),
        (
            year,
            "balance_sheet",
            "liabilities",
            "TOTAL PASSIF (hors situation nette) (II)",
            liabilities,
        ),
        (year, "balance_sheet", "net_position", "SITUATION NETTE (III = I - II)", net),
    ]


def test_the_rate_mart_starts_in_january_2006_and_keeps_only_the_rate() -> None:
    frame = macro(
        ("long_term_rate", 2005, 11, 3.2, None, "pct"),
        ("long_term_rate", 2005, 12, 3.3, None, "pct"),
        ("long_term_rate", 2006, 1, 3.34, None, "pct"),
        ("long_term_rate", 2006, 2, 3.51, None, "pct"),
        ("state_debt", 2006, 1, 9.0, "state", "eur"),
    )
    rows = marts.long_term_rate(frame)
    assert rows[["year", "month", "rate_pct"]].values.tolist() == [[2006, 1, 3.34], [2006, 2, 3.51]]


def test_the_debt_mart_selects_the_indicator_not_the_sector_and_unit() -> None:
    frame = macro(
        ("state_debt", 2024, 11, 2.6e12, "state", "eur"),
        ("state_debt", 2024, 12, 2.6016e12, "state", "eur"),
        ("gross_debt", 2024, None, 3.3e12, "state", "eur"),
        ("net_lending", 2024, None, -1.2e11, "state", "eur"),
        ("state_debt", 2024, 12, 5.0, "S13", "pct"),
    )
    rows = marts.negotiable_debt(frame)
    assert rows[["year", "month", "amount_eur"]].values.tolist() == [
        [2024, 11, Decimal("2600000000000.00")],
        [2024, 12, Decimal("2601600000000.00")],
    ]


@pytest.mark.parametrize("value", [2600000000000.004, 1e16], ids=["third decimal", "17 digits"])
def test_a_debt_that_the_exact_type_cannot_hold_stops_the_mart(value: float) -> None:
    frame = macro(("state_debt", 2024, 12, value, "state", "eur"))
    with pytest.raises(AmountError, match="insee-state-debt"):
        marts.negotiable_debt(frame)


def test_a_month_given_twice_stops_the_debt_mart() -> None:
    frame = macro(
        ("state_debt", 2024, 12, 1.0, "state", "eur"), ("state_debt", 2024, 12, 2.0, "state", "eur")
    )
    with pytest.raises(ValueError, match="several state_debt rows"):
        marts.negotiable_debt(frame)


def test_balance_totals_are_chosen_by_section_and_label() -> None:
    rows = [
        *year_sheet(2024, "30", "100", "-70"),
        (2024, "balance_sheet", "assets", "Total trésorerie", "5"),
        (2024, "balance_sheet", "liabilities", "Total trésorerie", "6"),
        (2024, "balance_sheet", "assets", "Total actif immobilisé", "20"),
        (2024, "income_statement", "assets", "TOTAL ACTIF (I)", "999"),
    ]
    totals = marts.balance_totals(sheet(*rows))
    assert totals[["section", "amount_eur"]].values.tolist() == [
        ["assets", Decimal("30")],
        ["liabilities", Decimal("100")],
        ["net_position", Decimal("-70")],
    ]


@pytest.mark.parametrize(
    "drop_or_add",
    [
        pytest.param(("drop", "SITUATION NETTE (III = I - II)"), id="a-total-is-missing"),
        pytest.param(("add", "TOTAL ACTIF (I)"), id="a-total-is-given-twice"),
    ],
)
def test_a_year_without_exactly_one_total_for_each_section_stops_the_balance_mart(
    drop_or_add: tuple[str, str],
) -> None:
    action, label = drop_or_add
    rows = year_sheet(2024, "30", "100", "-70")
    rows = (
        [row for row in rows if row[3] != label]
        if action == "drop"
        else [*rows, (2024, "balance_sheet", "assets", label, "30")]
    )
    with pytest.raises(ValueError, match="one total for each section"):
        marts.balance_totals(sheet(*rows))


def lines(*rows: tuple[int, str, str, str, str, str, str]) -> pd.DataFrame:
    """Rows of `state_budget_lines`: (year, part, programme, group, stage, credit, amount)."""
    frame = pd.DataFrame(
        rows,
        columns=[
            "year",
            "budget_part",
            "programme_code",
            "title_group",
            "stage",
            "credit_type",
            "amount_eur",
        ],
    )
    frame["amount_eur"] = frame["amount_eur"].map(Decimal)
    frame["source_id"] = frame["year"].map(lambda year: f"execution-{year}")
    return frame


def test_interest_is_the_executed_payment_credits_of_programme_117_summed_over_title_groups() -> (
    None
):
    frame = lines(
        (2023, "BG", "117", "other", "executed", "CP", "40"),
        (2023, "BG", "117", "T2", "executed", "CP", "2"),
        (2023, "BG", "117", "other", "executed", "AE", "999"),
        (2023, "BG", "117", "other", "voted", "CP", "998"),
        (2023, "BG", "118", "other", "executed", "CP", "997"),
        (2023, "BA", "117", "other", "executed", "CP", "996"),
        (2025, "BG", "117", "other", "executed", "CP", "50"),
    )
    rows = marts.interest_charge(frame)
    assert rows.values.tolist() == [
        [2023, Decimal("42"), "execution-2023"],
        [2025, Decimal("50"), "execution-2025"],
    ]


def test_a_year_with_two_sources_stops_the_interest_mart() -> None:
    frame = lines(
        (2023, "BG", "117", "other", "executed", "CP", "40"),
        (2023, "BG", "117", "T2", "executed", "CP", "2"),
    )
    frame.loc[1, "source_id"] = "another"
    with pytest.raises(ValueError, match="several source ids for the years \\[2023\\]"):
        marts.interest_charge(frame)


def test_a_balance_sheet_whose_net_position_is_not_assets_minus_liabilities_is_refused(
    tmp_path: Path,
) -> None:
    good = marts.balance_totals(sheet(*year_sheet(2024, "30", "100", "-70")))
    path = tmp_path / "state_balance_totals.parquet"
    write_table(
        good,
        "state_balance_totals",
        path,
        ["state-balance-sheet"],
        schema=marts.BALANCE_TOTALS_SCHEMA,
        key=marts.BALANCE_TOTALS_KEY,
    )
    bad = marts.balance_totals(sheet(*year_sheet(2024, "30", "100", "-71")))
    with pytest.raises(TableError, match="net_position_is_assets_minus_liabilities"):
        write_table(
            bad,
            "state_balance_totals",
            tmp_path / "bad.parquet",
            ["state-balance-sheet"],
            schema=marts.BALANCE_TOTALS_SCHEMA,
            key=marts.BALANCE_TOTALS_KEY,
        )
