"""Parsers of the voted 2018 files (generation G3) into `state_budget_lines` rows.

The source `voted-2018` holds two attachments of the finance law of 2018. The credits file
gives the budget général, the special accounts and the loan accounts; the staff file gives
the five annex budgets, and its other rows are a check of the totals.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.markdown import join_spaces
from core.parse.budget_rows import (
    annex_records,
    budget_part_of_value,
    loaded_total,
    map_annex_rows,
    map_credit_rows,
)
from core.parse.decoding import read_table
from core.parse.numbers import parse_amount

SOURCE_ID = "voted-2018"
YEAR = 2018
STAGE = "voted"
CREDITS_FILE = "LFI_2018_ACT_CAT_TIT_BG_CAS_CCF.csv"
STAFF_FILE = "LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv"

CREDITS_PART_COLUMN = "Type de Budget (Hors Budgets annexes)"
CREDIT_AMOUNTS = {"AE LFI 2018": (STAGE, "AE"), "CP LFI 2018": (STAGE, "CP")}
STAFF_PART_COLUMN = "Type de Budget"
STAFF_T2 = "T2 AE=CP LFI 2018"
STAFF_OTHER = {"AE": "AE HORS T2 LFI 2018", "CP": "CP HORS T2 LFI 2018"}
STAFF_TOTAL = {"AE": "AE (T2 + HORS T2) LFI2018", "CP": "CP (T2 + HORS T2) LFI 2018"}

CHANGES = (
    "The credits file gives one row for each year, part, programme, title group and credit "
    "type: the actions, sub-actions and categories of a programme are summed and the title "
    "group comes from Code Titre. The annex budgets come from the staff file: the column of "
    "title 2 (AE=CP) gives T2 in AE and in CP, and the columns HORS T2 give other. An empty "
    "title 2 cell gives no row, and an empty credit cell gives no row. Amounts are as "
    "published."
)

_COLUMN = {"year": "Année LFI", "programme": "Code Programme"}
_LABELS = {
    "programme_label_column": "Programme",
    "mission_code_column": "Code Mission",
    "mission_label_column": "Mission",
}


def _column(table: pd.DataFrame, name: str) -> str:
    """Find a column by its name with the spaces collapsed and trimmed (some names hold two)."""
    found = [column for column in table.columns if join_spaces(column) == name]
    if len(found) != 1:
        raise ValueError(f"Expected one column named {name!r}, found {found}")
    return found[0]


def parse_credits(
    table: pd.DataFrame, source_id: str = SOURCE_ID
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the credits file into rows, for each budget part and credit type.

    The part is read in `Type de Budget (Hors Budgets annexes)` (`BG`, `CAS` or `CCF`); a
    row of another part fails. The title group comes from `Code Titre` and the amounts from
    `AE LFI 2018` and `CP LFI 2018`. Rows of one programme and title group are summed, and an
    empty amount gives no row.

    Args:
        table: The file read with `core.parse.decoding.read_table_by_line`, so that the index
            is the line in the file.
        source_id: Manifest id of the file.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a row has another year, an unknown part or an annex budget.
        AmountError: If an amount cell is not an exact amount.
    """
    return map_credit_rows(
        table,
        parts=("BG", "CAS", "CCF"),
        part_column=CREDITS_PART_COLUMN,
        amount_columns=CREDIT_AMOUNTS,
        year=YEAR,
        source_id=source_id,
        year_column=_COLUMN["year"],
        programme_column=_COLUMN["programme"],
        title_column="Code Titre",
        row_name="line",
        **_LABELS,
    )


def parse_staff_annex(
    table: pd.DataFrame, source_id: str = SOURCE_ID
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the annex budget rows of the staff file.

    Only the rows `Budgets annexes` are loaded (5 programmes: 612, 613, 614, 623, 624); the
    other rows are a check (`staff_totals`). `T2 AE=CP LFI 2018` gives `T2` in AE and in CP,
    `AE HORS T2 LFI 2018` gives `other` in AE and `CP HORS T2 LFI 2018` gives `other` in CP.
    The names are compared with the spaces collapsed and trimmed. An empty cell gives no row,
    so programmes 612, 614 and 623 have no `T2` row. The ETPT column is not loaded.

    Args:
        table: The file read with `core.parse.decoding.read_table_by_line`.
        source_id: Manifest id of the file.

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a row has another year or an unknown part.
        AmountError: If an amount cell is not an exact amount.
    """
    annex = annex_records(table, STAFF_PART_COLUMN, source_id, row_name="line")
    return map_annex_rows(
        annex,
        year=YEAR,
        stage=STAGE,
        source_id=source_id,
        year_column=_COLUMN["year"],
        programme_column=_COLUMN["programme"],
        part_column=STAFF_PART_COLUMN,
        t2_column=_column(table, STAFF_T2),
        other_ae_column=_column(table, STAFF_OTHER["AE"]),
        other_cp_column=_column(table, STAFF_OTHER["CP"]),
        row_name="line",
        **_LABELS,
    )


def _sum(values: Iterable[str]) -> Decimal:
    return sum((parse_amount(value) or Decimal(0) for value in values), Decimal(0))


def staff_totals(table: pd.DataFrame) -> dict[tuple[str, str, str], Decimal]:
    """Sum the staff file by part, credit type and title group (`T2` or `other`).

    Returns:
        The totals for each `(part, credit type, group)`; the annex budgets are included.
    """
    parts = table[STAFF_PART_COLUMN].map(budget_part_of_value)
    out = {}
    for part in sorted(set(parts)):
        rows = table[parts == part]
        for credit, name in STAFF_OTHER.items():
            out[(part, credit, "T2")] = _sum(rows[_column(table, STAFF_T2)])
            out[(part, credit, "other")] = _sum(rows[_column(table, name)])
    return out


def staff_rows_off_total(table: pd.DataFrame) -> list[str]:
    """List the rows whose total column is not T2 plus HORS T2, as `<programme> <credit>`."""
    t2 = table[_column(table, STAFF_T2)]
    off = []
    for credit in ("AE", "CP"):
        other = table[_column(table, STAFF_OTHER[credit])]
        total = table[_column(table, STAFF_TOTAL[credit])]
        for index in table.index:
            if _sum([t2[index], other[index]]) != _sum([total[index]]):
                off.append(f"{table.loc[index, _COLUMN['programme']]} {credit}")
    return off


def check_totals(
    raw_dir: Path, loaded: Mapping[tuple[str, str], pd.DataFrame]
) -> list[tuple[str, Decimal, Decimal]]:
    """Compare the loaded rows with the staff file, which is a check.

    Args:
        raw_dir: The folder that holds the two files of the source.
        loaded: The rows of `state_budget_lines` of each `(part, credit type)`, for BG, CAS
            and CCF (credits file) and BA (staff file).

    Returns:
        One tuple `(check, expected, found)` for each comparison; it passes when the two
        amounts are equal. The rows of the staff file that are not annex budgets give the
        expected T2 and other totals of each part and credit type; the total columns are
        checked row by row (expected 0, found the number of rows that differ).
    """
    staff_table = read_table(raw_dir / STAFF_FILE)
    staff = staff_totals(staff_table)
    out = []
    for (part, credit), rows in loaded.items():
        if part != "BA":
            for group in ("T2", "other"):
                out.append(
                    (
                        f"staff {part} {credit} {group}",
                        staff[part, credit, group],
                        loaded_total(rows, group),
                    )
                )
    out.append(("staff total columns", Decimal(0), Decimal(len(staff_rows_off_total(staff_table)))))
    return out
