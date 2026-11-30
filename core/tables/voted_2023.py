"""Parser of the voted 2023 credits records (generation G4) into `state_budget_lines` rows.

The source `voted-2023-credits` holds one record for each mission, programme, action, sub-action,
category and title, with the bill (`plf`) and the amendments of the finance law in title 2
(`t2`) and in the other titles (`hors_t2`), in AE and in CP. The vote fields of the dataset
(`*_lfi_2023`) and its check fields hold `4.0` in every record, so they are not read: the vote
is computed (decision D36).
"""

import re
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError, is_empty, map_title_credit_columns
from core.parse.records import read_records
from core.sources.manifest import Source

PARTS = ("BG", "CAS", "CCF", "BA")
CREDITS = ("ae", "cp")
GROUPS = {"t2": "2", "hors_t2": "1"}
SOURCED_STAGES = {"plf": "bill", "amendements": "amendments"}
CODE_FIELDS = ("programme",)
_YEAR_IN_FIELD = re.compile(r"_(\d{4})$")

CHANGES = (
    "The records give one row for each programme, title group, stage and credit type: the "
    "actions, sub-actions and categories of a programme are summed. The title group comes "
    "from the amount field (the t2 fields give T2, the hors_t2 fields give other), not from "
    "code_titre. The plf fields give bill and the amendements fields give amendments. The "
    "vote is computed: voted is the bill plus the amendments of each record, for each title "
    "group and credit type, because the vote fields of the dataset hold 4.0 in every record. "
    "A 0 is an amount and a negative amendment is kept. Amounts are as published."
)


def _field(credit: str, group: str, stage: str, year: int) -> str:
    return f"{credit}_{group}_{stage}_{year}"


def _voted_field(credit: str, group: str) -> str:
    return f"{credit}_{group}_voted"


def read_credits(path: Path, source: Source) -> pd.DataFrame:
    """Read the records of the voted 2023 dataset (JSON numbers exact, programme as text).

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry; its year gives the names of the amount fields.

    Returns:
        One row for each record, with the fields as published.

    Raises:
        RecordsError: If a number has an exponent, because its digits are lost.
    """
    amounts = [
        _field(credit, group, stage, source.last_year)
        for credit in CREDITS
        for group in GROUPS
        for stage in SOURCED_STAGES
    ]
    return read_records(path, source.id, amount_fields=amounts, code_fields=CODE_FIELDS)


def check_year(table: pd.DataFrame, source: Source) -> None:
    """Check that the field names give the year of the manifest entry.

    Args:
        table: The records read by `read_credits`.
        source: The manifest entry; its year is the year of the rows.

    Raises:
        BudgetRowError: If a field name ends in another year than the entry's.
    """
    years = {
        int(found.group(1)) for name in table.columns if (found := _YEAR_IN_FIELD.search(name))
    }
    if years != {source.last_year}:
        raise BudgetRowError(
            f"{source.id}: the field names give the years {sorted(years)}, "
            f"expected {source.last_year}"
        )


def with_voted(table: pd.DataFrame, year: int, source_id: str) -> pd.DataFrame:
    """Add the computed vote: bill plus amendments, for each credit type and title group.

    Args:
        table: The records read by `read_credits`.
        year: The year of the manifest entry.
        source_id: The manifest id, named in the errors.

    Returns:
        A copy of `table` with the fields `<credit>_<group>_voted`. A record with an empty bill
        or an empty amendment gets an empty vote, which gives no row.

    Raises:
        BudgetRowError: If a field of the bill or the amendments is missing.
    """
    names = [
        _field(credit, group, stage, year)
        for credit in CREDITS
        for group in GROUPS
        for stage in SOURCED_STAGES
    ]
    missing = [name for name in names if name not in table.columns]
    if missing:
        raise BudgetRowError(f"{source_id}: no field {missing} in the records")
    voted = {}
    for credit in CREDITS:
        for group in GROUPS:
            bill, amendments = (
                table[_field(credit, group, stage, year)] for stage in SOURCED_STAGES
            )
            voted[_voted_field(credit, group)] = pd.Series(
                [
                    None if is_empty(b) or is_empty(a) else Decimal(b) + Decimal(a)
                    for b, a in zip(bill, amendments, strict=True)
                ],
                index=table.index,
                dtype=object,
            )
    return table.assign(**voted)


def parse_credits(
    table: pd.DataFrame, source: Source
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the records into rows, for each budget part and credit type.

    The part is read in `type_mission` (`BG`, `CAS`, `CCF` or `BA`) and the title group comes
    from the amount field. Rows of one programme and title group are summed, `0` and a
    negative amount are kept. The vote is the bill plus the amendments of each record.

    Args:
        table: The records read by `read_credits`.
        source: The manifest entry (`voted-2023-credits`); its year must be the year in the
            field names, because the records have no year field.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If the field names give another year, a field is missing, a record has
            an unknown part, or a programme has two labels.
        AmountError: If an amount is not exact.
    """
    check_year(table, source)
    year = source.last_year
    table = with_voted(table, year, source.id)
    columns = {}
    for group, title in GROUPS.items():
        for credit in CREDITS:
            for suffix, stage in SOURCED_STAGES.items():
                columns[_field(credit, group, suffix, year)] = (stage, credit.upper(), title)
            columns[_voted_field(credit, group)] = ("voted", credit.upper(), title)
    return map_title_credit_columns(
        table,
        columns=columns,
        year=year,
        source_id=source.id,
        parts=PARTS,
        part_column="type_mission",
        programme_column="programme",
        programme_label_column="libelle_programme",
        mission_code_column="code_mission",
        mission_label_column="mission",
    )
