"""Builder of `budget_growth_forecasts`: the growth that each budget relied on, and what happened.

For each budget year t from 2010 to 2025, the table gives the growth of the GDP in volume for
year t that the budget bill of year t printed in its economic, social and financial report
(RESF), as it was filed, and the realised growth of year t from `macro_fr` (`real_growth`,
AMECO, not a forecast). The error is realised minus forecast, in points. A year with no forecast
or no realised growth has no row: a row with a gap would read as an error of zero.

The forecasts are typed by hand from the 16 reports, one typed file for each
(`core/sources/typed/resf-plf-<year>/plf_growth_forecast.csv`, the page in `reference`; see
the page "Type the rows of a pinned document", `docs/typed_rows.md`). The realised growth comes
from the table `macro_fr` of the same build (`Builder.reads`), not from the AMECO file again.
"""

import logging
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.manual import ManualFrame, read_rows, rows_file_name, typed_frame

logger = logging.getLogger(__name__)

TABLE = "budget_growth_forecasts"
DATASET = "finance"
#: The frame that each report declares: its forecast, typed by hand.
FRAME = "plf_growth_forecast"
PLACE_COLUMN = "reference"
FIRST_YEAR = 2010
LAST_YEAR = 2025
SOURCE_IDS = tuple(f"resf-plf-{year}" for year in range(FIRST_YEAR, LAST_YEAR + 1))
MACRO = TableRef("core", "macro_fr")
#: Decimals of the AMECO values (six): the rounding removes only the float noise of the subtraction.
ERROR_DECIMALS = 6

_YEAR = pa.Column("int16", description="Budget year t: the year of the bill and of the growth.")
_DOCUMENT = pa.Column("string", description="Title of the report of the bill, as in its manifest.")
_DATE = pa.Column(pa.Date, description="Date on which the government filed the bill.")
_FORECAST = pa.Column(
    "float64", description="Growth of the GDP in volume for year t in the bill of year t, in %."
)
_REFERENCE = pa.Column(
    "string",
    description="Page of the PDF file (counted from 1, not the printed number) of the forecast.",
)
_SOURCE_ID = pa.Column("string", description="Manifest id of the report of the bill.")

FORECAST_SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "document": _DOCUMENT,
        "document_date": _DATE,
        "forecast_growth": _FORECAST,
        "reference": _REFERENCE,
        "source_id": _SOURCE_ID,
    },
    strict=True,
    name=FRAME,
)
FORECAST_KEY = ("year",)

SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "document": _DOCUMENT,
        "document_date": _DATE,
        "reference": _REFERENCE,
        "forecast_growth": _FORECAST,
        "realised_growth": pa.Column(
            "float64",
            description="Realised growth of the GDP in volume of year t, in %: `real_growth` of "
            "`macro_fr` (AMECO), latest release.",
        ),
        "growth_error": pa.Column(
            "float64",
            description="Realised growth minus forecast growth, in points of growth.",
        ),
        "source_id": _SOURCE_ID,
    },
    strict=True,
    name=TABLE,
)
KEY = ("year",)


def typed_frames() -> tuple[ManualFrame, ...]:
    """Declare the typed file of each report (`Builder.manual_frames`)."""
    return tuple(
        typed_frame(source_id, FRAME, PLACE_COLUMN, schema=FORECAST_SCHEMA, key=FORECAST_KEY)
        for source_id in SOURCE_IDS
    )


def read_forecast(path: Path) -> pd.DataFrame:
    """Read the committed forecast of one report and check it against `FORECAST_SCHEMA`."""
    return read_rows(path, FRAME, schema=FORECAST_SCHEMA, key=FORECAST_KEY)


def realised_growth(macro: pd.DataFrame) -> pd.Series:
    """Return the realised growth of each closed year, from `macro_fr`.

    Args:
        macro: The frame of `macro_fr`.

    Returns:
        `real_growth` in per cent for the rows with no sector and `is_forecast` false, by year.

    Raises:
        ValueError: If two rows give the growth of one year, because the error would then depend
            on the row that comes first.
    """
    rows = macro[
        (macro["indicator"] == "real_growth")
        & (macro["unit"] == "pct")
        & macro["sector"].isna()
        & ~macro["is_forecast"]
    ]
    repeated = sorted(int(year) for year in rows.loc[rows["year"].duplicated(), "year"].unique())
    if repeated:
        raise ValueError(f"macro_fr gives several real_growth rows for the years {repeated}")
    return rows.set_index("year")["value"].astype("float64")


def forecast_errors(forecasts: pd.DataFrame, macro: pd.DataFrame) -> pd.DataFrame:
    """Join the forecasts with the realised growth and give the error.

    Args:
        forecasts: The typed forecasts, with the columns of `FORECAST_SCHEMA`.
        macro: The frame of `macro_fr`.

    Returns:
        The rows of `budget_growth_forecasts`, sorted by year; a year of `forecasts` with no
        realised growth has no row (the build logs it).
    """
    realised = realised_growth(macro)
    frame = forecasts.assign(realised_growth=forecasts["year"].map(realised).astype("float64"))
    missing = frame.loc[frame["realised_growth"].isna(), "year"].tolist()
    if missing:
        logger.warning("no realised growth in macro_fr for the budget years %s: no row", missing)
    frame = frame.dropna(subset=["realised_growth"])
    frame["growth_error"] = (frame["realised_growth"] - frame["forecast_growth"]).round(
        ERROR_DECIMALS
    )
    return frame[list(SCHEMA.columns)].sort_values("year").reset_index(drop=True)


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Read the committed forecasts of the 16 reports and join them with `macro_fr`.

    Args:
        files: The committed rows of each report, by source id.
        sources: The sources by id.
        tables: The tables that the builder reads, by reference.

    Returns:
        The rows of `budget_growth_forecasts`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
        ValueError: If `macro_fr` gives several growth rows for a year.
    """
    forecasts = [
        read_forecast(path)
        for source_id in SOURCE_IDS
        for path in files[source_id]
        if path.name == rows_file_name(FRAME)
    ]
    return forecast_errors(pd.concat(forecasts, ignore_index=True), tables[MACRO])


def builders() -> list[Builder]:
    """Return the builder of `budget_growth_forecasts` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            SOURCE_IDS,
            assemble,
            schema=SCHEMA,
            key=KEY,
            manual_frames=typed_frames(),
            reads=(MACRO,),
        )
    ]
