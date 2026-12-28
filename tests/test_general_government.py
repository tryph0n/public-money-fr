"""Tests of the table `general_government` (project 2, dataset `finance`)."""

import pandas as pd
import pytest

from projects.public_finance.general_government import KEY, SCHEMA, general_government


def row(
    year: int,
    indicator: str,
    sector: str | None,
    value: float,
    source_id: str,
    *,
    unit: str = "eur",
    month: int | None = None,
    is_forecast: bool = False,
) -> dict[str, object]:
    return {
        "year": year,
        "month": month,
        "indicator": indicator,
        "sector": sector,
        "value": value,
        "unit": unit,
        "is_forecast": is_forecast,
        "source_id": source_id,
    }


AMECO_DEFICIT = "ameco-net-lending"
AMECO_DEBT = "ameco-gross-debt"
INSEE_DEFICIT = "insee-deficit-sector"
INSEE_DEBT = "insee-debt-sector"


@pytest.fixture
def macro() -> pd.DataFrame:
    """One AMECO row and one Insee row for the same year, indicator and sector S13."""
    return pd.DataFrame(
        [
            row(1977, "net_lending", "S13", -1.0, AMECO_DEFICIT),
            row(1977, "gross_debt", "S13", -9.0, AMECO_DEBT),
            row(1990, "net_lending", "S13", -10.0, AMECO_DEFICIT),
            row(1990, "net_lending", "S13", -10.5, INSEE_DEFICIT),
            row(1990, "gross_debt", "S13", 500.0, AMECO_DEBT),
            row(1990, "gross_debt", "S13", 490.0, INSEE_DEBT),
            row(1990, "gross_debt_linked", "S13", 480.0, AMECO_DEBT),
            row(1990, "gross_debt", "S1311", 300.0, INSEE_DEBT),
            row(1990, "net_lending", "state", -7.0, INSEE_DEFICIT),
            row(1990, "net_lending", "odac", -1.0, INSEE_DEFICIT),
            row(1990, "net_lending", "S1311", -8.0, INSEE_DEFICIT),
            row(2025, "gross_debt", "S13", 3001.0, AMECO_DEBT),
            row(2025, "gross_debt", "S13", 3000.0, INSEE_DEBT),
            row(2026, "gross_debt", "S13", 3100.0, AMECO_DEBT, is_forecast=True),
            row(2026, "gross_debt", "S13", 105.0, AMECO_DEBT, unit="pct_gdp", is_forecast=True),
            row(2026, "net_lending", "S13", -150.0, AMECO_DEFICIT, is_forecast=True),
            row(2025, "net_debt", "S13", 2900.0, "insee-net-debt"),
            row(2025, "state_debt", "state", 2800.0, "insee-state-debt", month=12),
            row(2025, "real_growth", None, 1.0, AMECO_DEBT),
        ]
    )


def pick(frame: pd.DataFrame, **where: object) -> list[tuple[int, float, str]]:
    kept = frame
    for column, value in where.items():
        kept = kept[kept[column] == value]
    return list(
        zip(kept["year"].astype(int), kept["value"].astype(float), kept["source_id"], strict=True)
    )


def test_each_value_has_one_producer_and_no_year_before_1978(macro: pd.DataFrame) -> None:
    result = general_government(macro)

    deficit = pick(result, indicator="net_lending", sector="S13", unit="eur")
    assert deficit == [(1990, -10.0, AMECO_DEFICIT), (2026, -150.0, AMECO_DEFICIT)]
    debt = pick(result, indicator="gross_debt", sector="S13", unit="eur")
    assert debt == [
        (1990, 490.0, INSEE_DEBT),
        (2025, 3000.0, INSEE_DEBT),
        (2026, 3100.0, AMECO_DEBT),
    ]
    assert pick(result, year=1977) == []
    assert pick(result, indicator="net_debt") == [(2025, 2900.0, "insee-net-debt")]
    sub_sectors = pick(result, year=1990, sector="state") + pick(result, year=1990, sector="odac")
    assert [source for _, _, source in sub_sectors] == [INSEE_DEFICIT, INSEE_DEFICIT]
    assert set(result["indicator"]) == {"net_lending", "gross_debt", "net_debt"}
    assert result["is_forecast"].sum() == 3


def test_the_debt_in_points_of_gdp_of_a_later_year_comes_from_ameco_alone(
    macro: pd.DataFrame,
) -> None:
    result = general_government(macro)

    assert pick(result, indicator="gross_debt", sector="S13", unit="pct_gdp") == [
        (2026, 105.0, AMECO_DEBT)
    ]


def test_the_rows_follow_the_schema_and_the_key(macro: pd.DataFrame) -> None:
    result = general_government(macro)

    SCHEMA.validate(result)
    assert not result.duplicated(list(KEY)).any()
