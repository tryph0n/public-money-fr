"""Tests of the table `budget_growth_forecasts` (project 2, dataset `finance`)."""

import datetime
import re

import pandas as pd
import pytest

from core.tables.manual import DEFAULT_ROWS_DIR, rows_path
from projects.public_finance.growth_forecasts import (
    FRAME,
    SOURCE_IDS,
    forecast_errors,
    read_forecast,
    realised_growth,
)


def macro_row(
    year: int,
    value: float,
    *,
    indicator: str = "real_growth",
    sector: str | None = None,
    unit: str = "pct",
    is_forecast: bool = False,
) -> dict[str, object]:
    return {
        "year": year,
        "indicator": indicator,
        "sector": sector,
        "value": value,
        "unit": unit,
        "is_forecast": is_forecast,
    }


def forecasts(*pairs: tuple[int, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "year": [year for year, _ in pairs],
            "document": ["report"] * len(pairs),
            "document_date": [datetime.date(year - 1, 9, 28) for year, _ in pairs],
            "forecast_growth": [value for _, value in pairs],
            "reference": ["p. 1"] * len(pairs),
            "source_id": ["resf"] * len(pairs),
        }
    )


def test_error_is_realised_minus_forecast_and_a_year_with_no_realised_growth_has_no_row() -> None:
    macro = pd.DataFrame(
        [
            macro_row(2019, 2.0274),
            macro_row(2020, -7.4406),
            macro_row(2026, 1.0, is_forecast=True),
            macro_row(2019, 9.9, indicator="nominal_growth"),
            macro_row(2020, 9.9, sector="S13"),
            macro_row(2020, 9.9, unit="pct_gdp"),
        ]
    )
    result = forecast_errors(forecasts((2019, 1.7), (2020, 1.3), (2026, 1.1)), macro)
    assert result["year"].tolist() == [2019, 2020]
    assert result["realised_growth"].tolist() == [2.0274, -7.4406]
    assert result["growth_error"].tolist() == [0.3274, -8.7406]


def test_two_realised_growth_rows_for_one_year_stop_the_build() -> None:
    macro = pd.DataFrame([macro_row(2019, 2.0), macro_row(2019, 2.1), macro_row(2020, 1.0)])
    with pytest.raises(
        ValueError, match=re.escape("several real_growth rows for the years [2019]")
    ):
        realised_growth(macro)


@pytest.mark.parametrize(
    ("year", "growth", "page"),
    [
        (2010, 0.75, "p. 9"),
        (2014, 0.9, "p. 38"),
        (2021, 8.0, "p. 51"),
    ],
    ids=["a-decimal-of-two-places", "the-bill-not-the-programme", "the-bill-of-the-crisis"],
)
def test_committed_forecast_is_the_value_of_its_bill_with_its_page(
    year: int, growth: float, page: str
) -> None:
    source_id = f"resf-plf-{year}"
    frame = read_forecast(rows_path(DEFAULT_ROWS_DIR, source_id, FRAME))
    [row] = frame.to_dict("records")
    assert (row["year"], row["forecast_growth"], row["source_id"]) == (year, growth, source_id)
    assert row["reference"].startswith(page + ",")


def test_each_report_gives_the_forecast_of_its_own_year() -> None:
    years = [
        read_forecast(rows_path(DEFAULT_ROWS_DIR, source_id, FRAME))["year"].tolist()
        for source_id in SOURCE_IDS
    ]
    assert years == [[year] for year in range(2010, 2026)]
