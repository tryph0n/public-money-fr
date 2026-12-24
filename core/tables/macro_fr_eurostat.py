"""Eurostat series of `macro_fr`: the long-term interest rate of France.

The manifest entry `eurostat-long-term-rate` is the monthly long-term government bond yield of
the Maastricht criterion (dataset `irt_lt_mcby_m`) for France, in per cent, from the SDMX-CSV
answer of the dissemination API of Eurostat. It is read through the form
`eurostat_sdmx_csv_periods` of `core.sources.periods` up to `last_update.through` of the entry, so
a month that Eurostat adds after `through` changes no row.
"""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

from core.sources.manifest import Source
from core.sources.periods import PeriodRow, PeriodsRead
from core.tables.build import BuildError, read_through
from core.tables.macro_fr_rows import Row, monthly_rows

RATE_ID = "eurostat-long-term-rate"
EUROSTAT_IDS = (RATE_ID,)
RATE_FILE = "eurostat-long-term-rate.csv"
#: The labels of the series of France, monthly, of the Maastricht criterion.
RATE_SERIES = ("freq=M", "int_rt=MCBY", "geo=FR")

CHANGES: dict[str, str] = {
    RATE_ID: (
        "One series is selected from the Eurostat dataset irt_lt_mcby_m: the monthly long-term "
        "government bond yield of the Maastricht criterion for France, in per cent. The values "
        "are kept as published. One row is written for each month from January 1980 up to the "
        "last month that a person read (last_update.through of the entry)."
    ),
}


def eurostat_series(read: PeriodsRead, labels: tuple[str, ...], where: str) -> PeriodRow:
    """Find the one series of a Eurostat SDMX-CSV answer that has the given labels.

    Args:
        read: What `eurostat_sdmx_csv_periods` read of the answer.
        labels: The `NAME=value` labels that the series must have.
        where: The source id, which starts the message of an error.

    Returns:
        The line of the series.

    Raises:
        BuildError: If no series or more than one has all the labels; the message starts with
            `where`.
    """
    found = [row for row in read.rows if set(labels) <= set(row.labels)]
    if len(found) != 1:
        raise BuildError(
            f"{where}: the answer has {len(found)} series with the labels {', '.join(labels)}, "
            "not one"
        )
    return found[0]


def long_term_rate_rows(
    files: Mapping[str, list[Path]], sources: Mapping[str, Source]
) -> list[Row]:
    """Make the long-term rate rows of `macro_fr`: no sector, one row for each month.

    Args:
        files: The local files of each source, by source id.
        sources: The manifest entry of each source, by source id.

    Returns:
        One row for each month up to `last_update.through`, in per cent.

    Raises:
        BuildError: If the entry names no form or no `through` for the file, the answer breaks
            its form or has not one series of France, or a month is empty or not a number; the
            message names the source.
    """
    source = sources[RATE_ID]
    (path,) = files[RATE_ID]
    read = read_through(source, RATE_FILE, path)
    line = eurostat_series(read, RATE_SERIES, RATE_ID)
    return monthly_rows(
        read,
        line,
        indicator="long_term_rate",
        sector=None,
        unit="pct",
        factor=Decimal(1),
        source_id=RATE_ID,
    )
