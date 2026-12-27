"""Tests of the table `debt_arithmetic` (project 2, dataset `finance`): rule B of test 3."""

import pandas as pd
import pytest

from projects.public_finance.debt_arithmetic import debt_arithmetic, pick, rows_of


def series(**values: float) -> pd.Series:
    """Return a series by year from `y2024=...` keywords."""
    return pd.Series({int(name[1:]): value for name, value in values.items()}, dtype="float64")


def test_the_hand_example_of_2025_gives_its_rate_growth_stable_balance_and_gap() -> None:
    # Method page of test 3, "Rule B", example 2025: figures in euros and points of GDP.
    result = debt_arithmetic(
        interest=series(y2025=65_720_900_000),
        debt=series(y2024=3_306_097_000_000),
        gdp=series(y2024=2_935_236_200_000, y2025=2_991_055_900_000),
        debt_ratio=series(y2024=112.6, y2025=115.7),
        primary_balance=series(y2025=-2.87093),
    )

    (row,) = result.to_dict("records")
    assert row["year"] == 2025
    assert row["interest_rate"] == pytest.approx(0.019879, abs=1e-6)
    assert row["gdp_growth"] == pytest.approx(0.019017, abs=1e-6)
    assert row["previous_debt_ratio"] == 112.6
    assert row["stable_primary_balance"] == pytest.approx(0.095, abs=1e-3)
    assert row["gap"] == pytest.approx(-2.966, abs=1e-3)
    # The method page: the ratio rose by 3.1 points and the gap explains all but 0.1.
    assert row["stock_flow_adjustment"] == pytest.approx(0.134, abs=1e-3)


def test_another_interest_leaves_the_gap_unchanged_when_the_balance_moves_with_it() -> None:
    debt, gdp = (
        series(y2024=3_300_000_000_000),
        series(y2024=2_900_000_000_000, y2025=2_990_000_000_000),
    )
    net_lending = -5.5

    def gap_with(interest: float) -> float:
        result = debt_arithmetic(
            interest=series(y2025=interest),
            debt=debt,
            gdp=gdp,
            debt_ratio=series(y2024=100 * debt[2024] / gdp[2024], y2025=115.0),
            primary_balance=series(y2025=net_lending + 100 * interest / gdp[2025]),
        )
        return float(result["gap"].iloc[0])

    assert gap_with(65_700_000_000) == pytest.approx(gap_with(64_700_000_000), abs=1e-9)


def test_the_first_year_of_a_series_has_no_row_because_the_year_before_is_missing() -> None:
    years = {y: 1.0 for y in (2023, 2024)}
    result = debt_arithmetic(
        interest=pd.Series(years),
        debt=pd.Series({2023: 1000.0, 2024: 1010.0}),
        gdp=pd.Series({2023: 2000.0, 2024: 2050.0}),
        debt_ratio=pd.Series({2023: 50.0, 2024: 49.3}),
        primary_balance=pd.Series(years),
    )

    assert result["year"].tolist() == [2024]


def macro_row(year: int, indicator: str, value: float, source_id: str, **fields: object) -> dict:
    row = {
        "year": year,
        "month": None,
        "indicator": indicator,
        "sector": "S13",
        "unit": "eur",
        "is_forecast": False,
        "value": value,
        "source_id": source_id,
    }
    return row | fields


def macro_fixture() -> pd.DataFrame:
    rows = []
    for year, gdp, debt, interest in ((2023, 2000.0, 1000.0, 20.0), (2024, 2100.0, 1050.0, 21.0)):
        rows += [
            macro_row(year, "gdp", gdp, "ameco-gdp", sector=None),
            macro_row(year, "gross_debt", debt, "insee-debt-sector"),
            macro_row(year, "gross_debt", debt / gdp * 100, "insee-debt-sector", unit="pct_gdp"),
            macro_row(year, "interest_expenditure", interest, "ameco-net-lending"),
            macro_row(year, "primary_balance", -1.0, "ameco-net-lending", unit="pct_gdp"),
            # AMECO debt differs from the Insee debt in each year: it must not be read.
            macro_row(year, "gross_debt", debt + 500, "ameco-gross-debt"),
            macro_row(year, "gross_debt", 99.0, "ameco-gross-debt", unit="pct_gdp"),
            # Another sector with the same indicator, and a monthly row.
            macro_row(year, "gdp", 1.0, "ameco-gdp", sector="state"),
            macro_row(year, "interest_expenditure", 999.0, "ameco-net-lending", month=3),
        ]
    rows.append(macro_row(2025, "gdp", 2200.0, "ameco-gdp", sector=None, is_forecast=True))
    rows.append(macro_row(2025, "primary_balance", -3.0, "ameco-net-lending", is_forecast=True))
    return pd.DataFrame(rows).astype({"month": "Int8"})


def test_the_mart_reads_the_insee_debt_and_never_the_ameco_debt() -> None:
    result = rows_of(macro_fixture())

    (row,) = result.to_dict("records")
    assert row["year"] == 2024
    assert row["previous_debt_ratio"] == 50.0
    assert row["interest_rate"] == pytest.approx(21.0 / 1000.0)
    assert row["gdp_growth"] == pytest.approx(0.05)


def test_the_mart_has_no_row_for_a_forecast_year() -> None:
    assert 2025 not in rows_of(macro_fixture())["year"].tolist()


def test_two_rows_for_one_year_of_a_series_stop_the_build() -> None:
    macro = macro_fixture()
    twice = pd.concat([macro, macro[macro["indicator"] == "gdp"].iloc[[0]]])

    with pytest.raises(ValueError, match=r"several gdp rows for the years \[2023\]"):
        pick(twice, "gdp")
