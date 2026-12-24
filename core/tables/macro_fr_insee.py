"""Insee series of `macro_fr`: the net debt of general government and the State debt.

The manifest entry `insee-net-debt` is one quarterly series of the dataflow `DETTE-TRIM-APU-2020`
(base 2020), `IDBANK` 010777611, in billions of euros. The entry `insee-state-debt` is one monthly
series of the dataflow `DETTE-NEGOCIABLE-ETAT`, `IDBANK` 001711531, in millions of euros.
`insee_series` reads one series of an Insee SDMX answer by its `IDBANK` and checks its unit. Each
answer is read through the form `insee_sdmx_periods` of `core.sources.periods` up to
`last_update.through` of its entry, so a period that Insee adds after `through` changes no row.

The value of a year of the net debt is the value of its fourth quarter, because a stock is read at
31 December. A year whose fourth quarter is after `through` gives no row. The State debt has one
row for each month.
"""

from collections.abc import Mapping
from pathlib import Path

from core.parse.numbers import parse_amount
from core.sources.manifest import Source
from core.sources.periods import PeriodRow, PeriodsRead
from core.tables.build import BuildError, read_through
from core.tables.macro_fr_rows import BILLION, GENERAL_GOVERNMENT, MILLION, Row, monthly_rows

NET_DEBT_ID = "insee-net-debt"
STATE_DEBT_ID = "insee-state-debt"
INSEE_IDS = (NET_DEBT_ID, STATE_DEBT_ID)
NET_DEBT_FILE = "insee-net-debt.xml"
STATE_DEBT_FILE = "insee-state-debt.xml"
NET_DEBT_IDBANK = "010777611"
#: The total outstanding negotiable debt of the State in euros (`INDICATEUR` DNTE_E). The series
#: 001739081 (`DNTE`) holds the same 214 months and values, and the series in foreign currencies
#: is 0 in every month.
STATE_DEBT_IDBANK = "001711531"

#: The unit of the amounts of the series, and the power of ten of each series (billions, millions).
UNIT_MEASURE = "EUROS"
UNIT_MULT = "9"
STATE_DEBT_UNIT_MULT = "6"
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
    STATE_DEBT_ID: (
        "One series is selected from the monthly series of the Agence France Trésor that Insee "
        "redistributes (dataflow DETTE-NEGOCIABLE-ETAT): the outstanding negotiable debt of the "
        "State, total, in euros (series 001711531), published in millions of euros. Each amount "
        "is multiplied by one million to give euros. One row is written for each month from "
        "January 2009 up to the last month that a person read (last_update.through of the "
        "entry)."
    ),
}


def insee_series(read: PeriodsRead, idbank: str, unit_mult: str, where: str) -> PeriodRow:
    """Find one series of an Insee SDMX answer by its `IDBANK` and check its unit.

    Args:
        read: What `insee_sdmx_periods` read of the answer.
        idbank: The `IDBANK` of the series.
        unit_mult: The `UNIT_MULT` that the series must have (`"9"` for billions, `"6"` for
            millions); the unit of the amounts is euros.
        where: The source id, which starts the message of an error.

    Returns:
        The line of the series.

    Raises:
        BuildError: If the answer has no series of that `IDBANK`, or its `UNIT_MEASURE` is not
            `EUROS` or its `UNIT_MULT` is not `unit_mult`; the message starts with `where`.
    """
    for row in read.rows:
        labels = dict(label.split("=", 1) for label in row.labels)
        if labels.get("IDBANK") == idbank:
            found = (labels.get("UNIT_MEASURE"), labels.get("UNIT_MULT"))
            if found != (UNIT_MEASURE, unit_mult):
                raise BuildError(
                    f"{where}: series {idbank} has UNIT_MEASURE {found[0]!r} and UNIT_MULT "
                    f"{found[1]!r}, not {UNIT_MEASURE!r} and {unit_mult!r}"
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
    read = read_through(source, NET_DEBT_FILE, path)
    line = insee_series(read, NET_DEBT_IDBANK, UNIT_MULT, NET_DEBT_ID)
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


def state_debt_rows(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> list[Row]:
    """Make the State debt rows of `macro_fr`: the sector `state`, one row for each month.

    Args:
        files: The local files of each source, by source id.
        sources: The manifest entry of each source, by source id.

    Returns:
        One row for each month up to `last_update.through`, in euros.

    Raises:
        BuildError: If the entry names no form or no `through` for the file, the answer breaks
            its form, has no series 001711531 or another unit, or a month is empty or not a
            number; the message names the source.
    """
    source = sources[STATE_DEBT_ID]
    (path,) = files[STATE_DEBT_ID]
    read = read_through(source, STATE_DEBT_FILE, path)
    line = insee_series(read, STATE_DEBT_IDBANK, STATE_DEBT_UNIT_MULT, STATE_DEBT_ID)
    return monthly_rows(
        read,
        line,
        indicator="state_debt",
        sector="state",
        unit="eur",
        factor=MILLION,
        source_id=STATE_DEBT_ID,
    )
