"""Parsers of the execution 2010 to 2012 records (generation G1) into `state_budget_lines` rows.

Each dataset of data.economie.gouv.fr holds one credit type (AE or CP). The 2010 and 2011 files
hold one budget part each (budget général, special accounts, loan accounts); the 2012 files hold
the three parts together. No file has a part column, so the part comes from the programme code
(rule 2 of the State budget model) and a code of a part that the file does not hold fails.
Two shapes exist: wide (one record for each programme and action, with the columns `t1` to `t7`)
and long (one record for each programme, action and title, with `t_categorie` and `valeur`).
The year is the year of the manifest entry, because the records hold no year field.
"""

from collections.abc import Collection, Sequence
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BudgetRowError,
    budget_part_of_programme,
    check_programme_codes,
    lines_of,
    map_credit_rows,
)
from core.parse.records import read_records
from core.parse.workbook import is_empty
from core.sources.manifest import Source

STAGE = "executed"
TITLE_COLUMNS = tuple(f"t{number}" for number in range(1, 8))
AMOUNT_FIELDS = (*TITLE_COLUMNS, "total_general", "valeur")
CODE_FIELDS = ("pgm", "programme")
_PROGRAMME_COLUMNS = ("pgm", "programme")
_PROGRAMME_LABEL_COLUMNS = ("libelle_pgm", "libelle_programme")

CHANGES = (
    "The datasets give one record for each programme and action, with a column for each title, "
    "or (the AE dataset of the budget général of 2011) one record for each programme, action "
    "and title. Rows are summed to year, part, programme, title group and credit type: title 2 "
    "gives T2 and the other titles give other. An empty title cell gives no row and a negative "
    "amount is kept. The part comes from the programme code. The column total_general is not "
    "loaded; each wide record that has it is checked against it and a difference fails (the "
    "payment dataset of 2012 has no such column). Source gap (Direction du budget, the datasets "
    "of this source): those of 2011 and 2012, except the AE dataset of the CAS of 2011 and the "
    "CP dataset of the CCF of 2011, give the mission as a label, with no code; the others give "
    "a ministry in place of the mission, so their mission label is empty. Amounts are as "
    "published."
)


def entry_year(source: Source) -> int:
    """Give the year of a manifest entry of the execution records.

    Args:
        source: The manifest entry.

    Returns:
        The year, which the records do not give.

    Raises:
        BudgetRowError: If the entry gives more than one year, because the parser cannot tell
            the years apart.
    """
    if source.first_year != source.last_year:
        raise BudgetRowError(
            f"{source.id}: years {source.first_year} to {source.last_year}, expected one year"
        )
    return source.first_year


def read_execution(path: Path, source_id: str) -> pd.DataFrame:
    """Read the records of an execution dataset (amounts exact, codes as text)."""
    return read_records(path, source_id, amount_fields=AMOUNT_FIELDS, code_fields=CODE_FIELDS)


def _column(table: pd.DataFrame, names: Sequence[str], source_id: str) -> str:
    found = [name for name in names if name in table.columns]
    if len(found) != 1:
        raise BudgetRowError(f"{source_id}: expected one column among {list(names)}, got {found}")
    return found[0]


def _flat(frame: pd.DataFrame, source_id: str) -> pd.DataFrame:
    """Keep the columns that the mapper reads, under the same names for both shapes."""
    return pd.DataFrame(
        {
            "title": frame["title"].to_numpy(),
            "amount": frame["amount"].to_numpy(),
            "programme": frame[_column(frame, _PROGRAMME_COLUMNS, source_id)].to_numpy(),
            "programme_label": frame[
                _column(frame, _PROGRAMME_LABEL_COLUMNS, source_id)
            ].to_numpy(),
            "mission_label": frame["mission"].to_numpy() if "mission" in frame.columns else None,
        },
        index=frame.index,
    )


def wide_to_long(table: pd.DataFrame, source_id: str) -> pd.DataFrame:
    """Turn the wide shape into one row for each programme, action and title cell.

    Args:
        table: The records read by `read_execution`, with the columns `t1` to `t7` that the
            dataset has (the special accounts have no `t4`).
        source_id: Manifest id of the dataset.

    Returns:
        The columns `programme`, `programme_label`, `mission_label`, `title` (`1` to `7`) and
        `amount`; an empty cell stays empty. The index is the record number of each row, so a
        record appears once for each title.
    """
    titles = [name for name in TITLE_COLUMNS if name in table.columns]
    long = table.melt(
        id_vars=[name for name in table.columns if name not in (*TITLE_COLUMNS, "total_general")],
        value_vars=titles,
        var_name="title",
        value_name="amount",
        ignore_index=False,
    )
    return _flat(long.assign(title=long["title"].str[1:]), source_id)


def long_to_long(table: pd.DataFrame, source_id: str) -> pd.DataFrame:
    """Turn the long shape (`t_categorie` and `valeur`) into the same columns as the wide shape.

    Raises:
        BudgetRowError: If a `t_categorie` is not `T` followed by a title.
    """
    flags = [not str(v).startswith("T") for v in table["t_categorie"]]
    if any(flags):
        bad = sorted({str(v) for v, flag in zip(table["t_categorie"], flags, strict=True) if flag})
        raise BudgetRowError(
            f"{source_id}: record {lines_of(table.index, flags)}: t_categorie {bad}, "
            "expected T1 to T7"
        )
    return _flat(
        table.assign(title=table["t_categorie"].astype(str).str[1:], amount=table["valeur"]),
        source_id,
    )


def parse_execution(
    table: pd.DataFrame,
    *,
    source_id: str,
    year: int,
    credit_type: str,
    parts: Collection[str],
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the records of one dataset into rows, for each budget part.

    The shape is read from the columns: `t_categorie` gives the long shape, any other table the
    wide shape. The part of a row comes from its programme code. Rows of one programme and
    title group are summed, an empty amount gives no row and a negative amount is kept. The
    mission label is empty where the dataset has no `mission` column (a ministry only).

    Args:
        table: The records read by `read_execution`.
        source_id: Manifest id of the dataset.
        year: The year of the manifest entry (`entry_year`).
        credit_type: `AE` or `CP`, as the dataset gives one.
        parts: The parts that the dataset holds. A programme code of another part fails.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a programme is null, missing or not three digits (the message names
            the record), a programme code belongs to a part outside `parts`, a title is
            unknown, or a wide record has a `total_general` that is not the sum of its titles.
    """
    if "t_categorie" in table.columns:
        flat = long_to_long(table, source_id)
    else:
        off = records_off_total(table)
        if off:
            raise BudgetRowError(
                f"{source_id}: total_general differs from the sum of the titles in "
                f"{len(off)} records, first records {off[:5]}"
            )
        flat = wide_to_long(table, source_id)
    check_programme_codes(flat, source_id, row_name="record")
    flat = flat.assign(year=year, budget_part=flat["programme"].map(budget_part_of_programme))
    return map_credit_rows(
        flat,
        parts=parts,
        part_column="budget_part",
        amount_columns={"amount": (STAGE, credit_type)},
        year=year,
        source_id=source_id,
        year_column="year",
        programme_column="programme",
        title_column="title",
        programme_label_column="programme_label",
        mission_label_column="mission_label",
        row_name="record",
    )


def records_off_total(table: pd.DataFrame) -> list[int]:
    """List the records whose `total_general` is not the sum of their title cells.

    Args:
        table: The records of a wide dataset read by `read_execution`.

    Returns:
        The record numbers (the index of `table`) that have a `total_general` and differ; none
        for a dataset with no such column.
    """
    if "total_general" not in table.columns:
        return []
    titles = [name for name in TITLE_COLUMNS if name in table.columns]
    return [
        number
        for number, row in zip(table.index.tolist(), table.to_dict("records"), strict=True)
        if not is_empty(row["total_general"])
        and sum((row[name] for name in titles if not is_empty(row[name])), Decimal(0))
        != row["total_general"]
    ]
