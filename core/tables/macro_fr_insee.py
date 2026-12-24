"""Insee series of `macro_fr`: the net debt of general government, from the Insee SDMX service.

The manifest entry `insee-net-debt` is one quarterly series of the dataflow `DETTE-TRIM-APU-2020`
(base 2020), `IDBANK` 010777611, in billions of euros. `insee_series` reads one series of an Insee
SDMX answer by its `IDBANK` and checks its unit, so another Insee series (M3-06) calls it too. The
answer is read through the form `insee_sdmx_periods` of `core.sources.periods` up to
`last_update.through` of the entry, so a quarter that Insee adds after `through` changes no row.

The value of a year is the value of its fourth quarter, because a stock is read at 31 December. A
year whose fourth quarter is after `through` gives no row.
"""

from collections.abc import Mapping
from pathlib import Path

from core.parse.numbers import parse_amount
from core.sources.manifest import Source, file_periods
from core.sources.periods import PeriodRow, PeriodsRead
from core.tables.build import BuildError, naming_file
from core.tables.macro_fr_rows import BILLION, GENERAL_GOVERNMENT, Row

NET_DEBT_ID = "insee-net-debt"
INSEE_IDS = (NET_DEBT_ID,)
NET_DEBT_FILE = "insee-net-debt.xml"
NET_DEBT_IDBANK = "010777611"

#: The unit of the amounts of the series, and the power of ten (billions) that `UNIT_MULT` gives.
UNIT_MEASURE = "EUROS"
UNIT_MULT = "9"
_LAST_QUARTER = "-Q4"

CHANGES: dict[str, str] = {
    NET_DEBT_ID: (
        "One series is selected from the quarterly series of Insee (dataflow DETTE-TRIM-APU-2020, "
        "base 2020): the net debt of general government (series 010777611), published in billions "
        "of euros. Each amount is multiplied by one billion to give euros. The value of a year is "
        "the value of its fourth quarter, the debt at 31 December, so a year whose fourth quarter "
        "is after the last quarter that a person read (last_update.through of the entry) gives no "
        "row; the other quarters are not kept. One row is written for each year from 1995."
    ),
}


def insee_series(read: PeriodsRead, idbank: str, where: str) -> PeriodRow:
    """Find one series of an Insee SDMX answer by its `IDBANK` and check its unit.

    Args:
        read: What `insee_sdmx_periods` read of the answer.
        idbank: The `IDBANK` of the series.
        where: The source id, which starts the message of an error.

    Returns:
        The line of the series.

    Raises:
        BuildError: If the answer has no series of that `IDBANK`, or its `UNIT_MEASURE` is not
            `EUROS` or its `UNIT_MULT` is not 9; the message starts with `where`.
    """
    for row in read.rows:
        labels = dict(label.split("=", 1) for label in row.labels)
        if labels.get("IDBANK") == idbank:
            found = (labels.get("UNIT_MEASURE"), labels.get("UNIT_MULT"))
            if found != (UNIT_MEASURE, UNIT_MULT):
                raise BuildError(
                    f"{where}: series {idbank} has UNIT_MEASURE {found[0]!r} and UNIT_MULT "
                    f"{found[1]!r}, not {UNIT_MEASURE!r} and {UNIT_MULT!r} (billions of euros)"
                )
            return row
    raise BuildError(f"{where}: the answer has no series {idbank}")


def net_debt_rows(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> list[Row]:
    """Make the net debt rows of `macro_fr`: general government, one row for each year.

    Args:
        files: The local files of each source, by source id.
        sources: The manifest entry of each source, by source id.

    Returns:
        One row for each year with a fourth quarter up to `last_update.through`, in euros.

    Raises:
        BuildError: If the entry names no form or no `through` for the file, the answer breaks
            its form, has no series 010777611 or another unit, or a fourth quarter is empty or
            not a number; the message names the source.
    """
    source = sources[NET_DEBT_ID]
    (path,) = files[NET_DEBT_ID]
    periods = file_periods(source, NET_DEBT_FILE)
    if periods is None or periods.through is None:
        raise BuildError(f"{NET_DEBT_ID}: the manifest gives no form and no last_update.through")
    with naming_file(path):
        read = periods.form.read(path.read_bytes(), periods.through)
    line = insee_series(read, NET_DEBT_IDBANK, NET_DEBT_ID)
    rows = []
    for period, cell in zip(read.periods, line.values, strict=True):
        if not period.endswith(_LAST_QUARTER) or cell is None:
            continue
        where = f"{NET_DEBT_ID}: series {NET_DEBT_IDBANK}, {period}"
        amount = parse_amount(cell, where)
        if amount is None:
            raise BuildError(f"{where}: the value is empty")
        rows.append(
            Row(
                int(period[:4]),
                None,
                "net_debt",
                GENERAL_GOVERNMENT,
                float(amount * BILLION),
                "eur",
                False,
                NET_DEBT_ID,
            )
        )
    return rows
