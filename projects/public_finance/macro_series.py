"""The choice of one series of `macro_fr`, shared by the builders that read it."""

import pandas as pd


def closed_series(
    macro: pd.DataFrame,
    name: str,
    indicator: str,
    unit: str,
    *,
    sector: str | None = None,
    source_id: str | None = None,
    annual: bool = False,
) -> pd.Series:
    """Return one series of `macro_fr` by year, for the closed years.

    Args:
        macro: The frame of `macro_fr`.
        name: What the error message calls the series.
        indicator: The `indicator` of the rows.
        unit: The `unit` of the rows.
        sector: The `sector` of the rows; `None` selects the rows with no sector.
        source_id: The `source_id` of the rows; `None` takes each source. A table that holds the
            same `indicator` from two sources needs it.
        annual: Keep only the rows with no month (needs the `month` column).

    Returns:
        The `value` of each row with `is_forecast` false, as `float64`, indexed by year.

    Raises:
        ValueError: If two rows give one year, because the result would depend on the row that
            comes first.
    """
    selected = (
        (macro["indicator"] == indicator)
        & (macro["unit"] == unit)
        & (macro["sector"] == sector if sector else macro["sector"].isna())
        & ~macro["is_forecast"]
    )
    if source_id is not None:
        selected &= macro["source_id"] == source_id
    if annual:
        selected &= macro["month"].isna()
    rows = macro[selected]
    repeated = sorted(int(year) for year in rows.loc[rows["year"].duplicated(), "year"].unique())
    if repeated:
        raise ValueError(f"macro_fr gives several {name} rows for the years {repeated}")
    return rows.set_index(rows["year"].astype("int64"))["value"].astype("float64")
