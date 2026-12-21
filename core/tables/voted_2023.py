"""Parser of the voted 2023 credits records (generation G4) into `state_budget_lines` rows.

The source `voted-2023-credits` holds one record for each mission, programme, action, sub-action,
category and title, with the bill (`plf`) and the amendments of the finance law in title 2
(`t2`) and in the other titles (`hors_t2`), in AE and in CP. The vote fields of the dataset
(`*_lfi_2023`) and its check fields hold `4.0` in every record, so they are not read: the vote
is computed.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BudgetRowError,
    is_empty,
    loaded_total,
    map_title_credit_columns,
    programme_code_of_cell,
)
from core.parse.decoding import read_table
from core.parse.numbers import find_scientific_cells, is_scientific, parse_amount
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
    "code_titre. The plf fields give bill and the amendements fields give amendments. Source "
    "error (Direction du budget, dataset "
    "credits-ae-et-cp-votes-nomenclature-par-destination-et-nature-lfi-2023): the vote "
    "fields hold 4.0 in every record. Project choice: the vote is computed, as voted is the "
    "bill plus the amendments of each record, for each title group and credit type. A 0 is "
    "an amount and a negative amendment is kept. Amounts are as published."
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


@dataclass(frozen=True)
class ProgrammeDifference:
    """A programme whose computed vote differs from the `LFI` cells of the annex file."""

    programme: str
    voted: Decimal
    lfi: Decimal


@dataclass(frozen=True)
class UncomparableProgramme:
    """A programme with an `LFI` cell in scientific notation, which holds an approximate amount."""

    programme: str
    line: int
    cell: str


@dataclass(frozen=True)
class AnnexCheck:
    """The result of the comparison of voted 2023 with one annex file.

    A programme is counted when it has a row in the file or a vote that is not 0; a programme
    that has no row in the file and a vote of 0 compares 0 with 0 and is listed apart, not
    counted. The not comparable programmes are counted in `programmes`, not in `equal`.
    """

    programmes: int
    equal: int
    different: list[ProgrammeDifference]
    not_comparable: list[UncomparableProgramme]
    zero_on_both_sides: list[str]


def check_voted_against_annex(voted: pd.DataFrame, annex: Path) -> AnnexCheck:
    """Compare the computed vote of each programme with the `LFI` cells of an annex file.

    The `LFI` cells of the rows of a programme are summed and compared, exactly, with the sum of
    the rows `voted` of that programme. A programme with no row on one side counts as 0. A
    programme with an `LFI` cell in scientific notation is not comparable. The check reports;
    the vote is loaded as published.

    Args:
        voted: The rows of `state_budget_lines` of the parts that the file holds and of one
            credit type; rows of another stage are ignored.
        annex: The annex file (`Annexe1-Etat_AE-2023.csv` and the like).

    Returns:
        The counts, the programmes that differ and the programmes that are not comparable.

    Raises:
        BudgetRowError: If a `Programme` cell has no code, or an `LFI` cell is empty.
        AmountError: If an `LFI` cell is not an amount.
    """
    table = read_table(annex)
    codes = [programme_code_of_cell(cell) for cell in table["Programme"]]
    scientific = [cell for cell in find_scientific_cells(annex) if cell.column == "LFI"]
    lfi_cells = list(table["LFI"])
    off = [code for code, cell in zip(codes, lfi_cells, strict=True) if is_scientific(cell)]
    uncomparable = [
        UncomparableProgramme(code, cell.line, cell.text)
        for code, cell in zip(off, scientific, strict=True)
    ]
    lfi: dict[str, Decimal] = {}
    for code, cell in zip(codes, lfi_cells, strict=True):
        if is_scientific(cell):
            continue
        amount = parse_amount(cell)
        if amount is None:
            raise BudgetRowError(f"{annex.name}: empty LFI cell for the programme {code}")
        lfi[code] = lfi.get(code, Decimal(0)) + amount
    stage = voted[voted["stage"] == "voted"]
    vote: dict[str, Decimal] = {}
    for key, group in stage.groupby("programme_code"):
        vote[str(key)] = loaded_total(group)
    skipped = {item.programme for item in uncomparable}
    in_file = set(codes)
    compared = [
        code
        for code in sorted((set(vote) | in_file) - skipped)
        if code in in_file or vote[code] != 0
    ]
    different = [
        ProgrammeDifference(code, vote.get(code, Decimal(0)), lfi.get(code, Decimal(0)))
        for code in compared
        if vote.get(code, Decimal(0)) != lfi.get(code, Decimal(0))
    ]
    zero = sorted(code for code in set(vote) - in_file - skipped if vote[code] == 0)
    return AnnexCheck(
        programmes=len(compared) + len(skipped),
        equal=len(compared) - len(different),
        different=different,
        not_comparable=uncomparable,
        zero_on_both_sides=zero,
    )
