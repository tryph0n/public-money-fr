"""Corrections of the voted staff records of 2013 and the totals that check them.

The portal records of 2013 hold two errors (the field `etplf` of the general budget is ten
times the voted total, and the annex budgets read the dot between thousands as a decimal
point). A correction is a function from the records read as a table to the corrected table, so
the rows step of `core.tables.voted_staff_records` stays the same for every year. After the
rows are built, the sums of the table must equal the totals that the Direction du budget
publishes by ministry, to the unit: a new version of the records could need other rules, and
then the build stops.
"""

from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any, NamedTuple

import pandas as pd

from core.tables.staff_rows import StaffFileError

#: Gets the records as a table and the field of each stage; returns the corrected table.
Correction = Callable[[pd.DataFrame, Mapping[str, str]], pd.DataFrame]


class StageTotals(NamedTuple):
    """The totals of a budget part that a producer's file gives, one for each stage."""

    bill: int
    amendments: int
    voted: int


#: Direction du budget, file by ministry of the general budget of 2013, read on 21 December 2026:
#: https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/lfi-2013-dotation-bg-en-etp-par-ministere/attachments/lfi_2013_dotation_bg_en_etp_par_ministere_csv
#: (ISO-8859 text, SHA-256 ae7782b1d9b7c81f9254957f8da08ab7be364d9ef378ef13df61da510bbf62a6).
#: Last line of `LFI 2013 Dotation BG en ETP par Ministère .csv`, columns `ETPLF 2012`,
#: `ETPPLF`, `ETPAMT`, `ETPLF`: `Total général ;;;;1.899.207;1.903.453;-392;1.903.061`.
GENERAL_BUDGET_2013 = StageTotals(1_903_453, -392, 1_903_061)

#: Direction du budget, records by ministry of the annex budgets of 2013, read on 21 December
#: 2026: https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/lfi-2013-dotation-ba-en-etp-par-ministere/exports/json
#: Record `Total général`, same columns: `11.985`, `11.860`, `0`, `11.860`.
ANNEX_BUDGETS_2013 = StageTotals(11_860, 0, 11_860)


def voted_from_bill_and_amendments(table: pd.DataFrame, fields: Mapping[str, str]) -> pd.DataFrame:
    """Set the voted field to the bill plus the amendments, where both have a value.

    Args:
        table: The records.
        fields: The field of each stage (`bill`, `amendments`, `voted`).

    Returns:
        A copy of the table. A record with one or two of the three values empty keeps its voted
        value, which the rows step then refuses as an empty value; a record with the three
        values empty gives no row.
    """
    bill, amendments = table[fields["bill"]], table[fields["amendments"]]
    both = bill.notna() & amendments.notna()
    fixed = table.copy()
    fixed.loc[both, fields["voted"]] = bill[both] + amendments[both]
    return fixed


def _thousands(value: Any) -> Any:
    """Multiply a value with a fractional part by 1,000; leave an empty or whole value."""
    if pd.isna(value) or value == value.to_integral_value():
        return value
    scaled = value * 1000
    return scaled.quantize(Decimal(1)) if scaled == scaled.to_integral_value() else scaled


def thousands_read_as_decimals(table: pd.DataFrame, fields: Mapping[str, str]) -> pd.DataFrame:
    """Multiply each stage value that has a fractional part by 1,000.

    The portal read the dot between thousands as a decimal point, so `3.016` stands for 3,016.
    A whole value (`2.000` would reach the portal as `2.0`) is not changed; the totals check
    stops the build if such a value exists.

    Args:
        table: The records, with `Decimal` amounts.
        fields: The field of each stage.

    Returns:
        A copy of the table.
    """
    fixed = table.copy()
    for field in fields.values():
        fixed[field] = fixed[field].map(_thousands)
    return fixed


def check_totals(rows: pd.DataFrame, source_id: str, totals: StageTotals) -> None:
    """Stop when the sum of a stage differs from the total of the producer.

    Args:
        rows: The rows of the parser, with the columns `stage` and `fte`.
        source_id: The manifest id, named in the error.
        totals: The totals of the producer's file.

    Raises:
        StaffFileError: If a sum differs from its total; the message gives both numbers.
    """
    sums = rows.groupby("stage")["fte"].sum()
    problems = [
        f"{stage}: sum {sums.get(stage, Decimal(0)).normalize():f}, producer's total {total}"
        for stage, total in totals._asdict().items()
        if sums.get(stage, Decimal(0)) != total
    ]
    if problems:
        raise StaffFileError(
            f"{source_id}: the corrected sums differ from the totals of the producer's file by "
            f"ministry ({'; '.join(problems)})"
        )
