"""The fixture mart of rule C: the years 1999 to 2025, with a forecast, a growth and an error."""

import datetime
from pathlib import Path

import pandas as pd

from projects.public_finance import growth_forecasts as gf
from tests.marts_support import write_marts

YEARS = list(range(1999, 2026))


def error_of(year: int) -> float:
    """The error of a year: from -1.30 in 1999 up to 1.30 in 2025, except 2025 (-0.30)."""
    return -0.3 if year == 2025 else round((year - 2012) / 10, 2)


def frame(missing: tuple[int, ...] = ()) -> pd.DataFrame:
    years = [year for year in YEARS if year not in missing]
    forecast = [round(1 + (year - 1999) / 10, 2) for year in years]
    error = [error_of(year) for year in years]
    return pd.DataFrame(
        {
            "year": pd.Series(years, dtype="int16"),
            "document": pd.Series([f"Rapport pour {year}" for year in years], dtype="string"),
            "document_date": [
                datetime.date(1998, 10, 8) if year == 1999 else datetime.date(year - 1, 9, 28)
                for year in years
            ],
            "reference": pd.Series(["p. 4"] * len(years), dtype="string"),
            "forecast_growth": forecast,
            "realised_growth": [round(f + e, 6) for f, e in zip(forecast, error, strict=True)],
            "growth_error": error,
            "source_id": pd.Series(
                ["plf-2000-bill" if year == 2000 else f"resf-plf-{year}" for year in years],
                dtype="string",
            ),
        }
    )


def publish(folder: Path, missing: tuple[int, ...] = ()) -> None:
    """Write the fixture mart into `<folder>/finance/`, without the years in `missing`."""
    rows = frame(missing)
    write_marts(
        folder,
        gf.builders(),
        {gf.TABLE: rows},
        {gf.TABLE: sorted(set(rows["source_id"]))},
    )
