"""Parsers of the execution 2018 records (generation G3) into `state_budget_lines` rows.

The portal ids of the three datasets say 2019 but the data is the execution of 2018, so the
year is read in `annee_rap` and must be 2018. The dataset by mission gives the budget général,
the special accounts and the loan accounts; the staff dataset gives the annex budgets; the
dataset by ministry and the other rows of the staff dataset are checks of the totals.
"""

from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.budget_rows import (
    budget_part_of_value,
    loaded_total,
    map_annex_rows,
    map_budget_rows,
)
from core.parse.records import read_records

YEAR = 2018
STAGE = "executed"
ANNEX_PART_LABEL = "Budgets annexes"
NOT_A_PROGRAMME = {"Total général", "(vide)"}

MISSION_AMOUNTS = {"exec_ae_2018_rap_2018": "AE", "exec_cp_2018_rap_2018": "CP"}
MISSION_CODES = ("code_programme", "code_titre", "code_categorie", "code_mission")
STAFF_T2 = "exec_t2_ae_cp_2018_rap_2018"
STAFF_OTHER = {"AE": "exec_ae_hors_t2_2018_rap_2018", "CP": "exec_cp_hors_t2_2018_rap_2018"}
STAFF_TOTAL = {"AE": "exec_ae_t2_hors_t2_2018_rap_2018", "CP": "exec_cp_t2_hors_t2_2018_rap_2018"}
STAFF_AMOUNTS = (STAFF_T2, *STAFF_OTHER.values(), *STAFF_TOTAL.values())
STAFF_CODES = ("code_programme", "code_mission")
MINISTRY_AMOUNTS = tuple(
    f"t{title}_exec_{credit.lower()}_2018" for title in range(1, 8) for credit in ("AE", "CP")
)

CHANGES = (
    "The dataset by mission gives one row for each year, part, programme, title group and "
    "credit type: the actions, sub-actions and categories of a programme are summed and a "
    "negative amount is kept. The annex budgets come from the staff dataset: the field of "
    "title 2 (AE=CP) gives T2 in AE and in CP, and the fields Hors T2 give other. An empty "
    "title 2 field gives no row. Amounts are as published."
)

_LABELS = {
    "programme_label_column": "programme",
    "mission_code_column": "code_mission",
    "mission_label_column": "mission",
}


def read_mission(path: Path, source_id: str) -> pd.DataFrame:
    """Read the records of the dataset by mission (amounts exact, codes as text)."""
    return read_records(path, source_id, amount_fields=MISSION_AMOUNTS, code_fields=MISSION_CODES)


def read_staff(path: Path, source_id: str) -> pd.DataFrame:
    """Read the records of the staff dataset (amounts exact, codes as text)."""
    return read_records(path, source_id, amount_fields=STAFF_AMOUNTS, code_fields=STAFF_CODES)


def parse_mission(
    table: pd.DataFrame, source_id: str
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the records by mission into rows, for each budget part and credit type.

    The part is read in `type_de_budget_hors_budgets_annexes` (`BG`, `CAS` or `CCF`); a value
    of another part, such as an annex budget, fails. The title group comes from `code_titre`
    and the amounts from `exec_ae_2018_rap_2018` and `exec_cp_2018_rap_2018`. Rows of one
    programme and title group are summed, an empty amount gives no row and a negative amount
    is kept.

    Args:
        table: The records read by `read_mission`.
        source_id: Manifest id of the dataset.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a record has another year or an unknown part.
        ValueError: If a record is of the part BA, which this dataset does not hold.
    """
    parts = table["type_de_budget_hors_budgets_annexes"].map(budget_part_of_value)
    unknown = set(parts) - {"BG", "CAS", "CCF"}
    if unknown:
        raise ValueError(f"{source_id}: the dataset by mission holds the parts {sorted(unknown)}")
    out = {}
    for part in ("BG", "CAS", "CCF"):
        for column, credit_type in MISSION_AMOUNTS.items():
            out[(part, credit_type)] = map_budget_rows(
                table[parts == part],
                year=YEAR,
                source_id=source_id,
                year_column="annee_rap",
                programme_column="code_programme",
                amount_columns={column: (STAGE, credit_type)},
                part_column="type_de_budget_hors_budgets_annexes",
                allowed_parts={part},
                title_column="code_titre",
                **_LABELS,
            )
    return out


def parse_staff_annex(table: pd.DataFrame, source_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the annex budget rows of the staff dataset.

    Only the records whose `type_de_budget` is `Budgets annexes` are loaded (5 programmes:
    612, 613, 614, 623, 624); the other records are a check (`staff_totals`). The field
    `exec_t2_ae_cp_2018_rap_2018` gives `T2` in AE and in CP, `exec_ae_hors_t2_2018_rap_2018`
    gives `other` in AE and `exec_cp_hors_t2_2018_rap_2018` gives `other` in CP. An empty field
    gives no row. The staff field is not loaded.

    Args:
        table: The records read by `read_staff`.
        source_id: Manifest id of the dataset.

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a record has another year.
    """
    annex = table[table["type_de_budget"].str.strip() == ANNEX_PART_LABEL]
    return map_annex_rows(
        annex,
        year=YEAR,
        stage=STAGE,
        source_id=source_id,
        year_column="annee_rap",
        programme_column="code_programme",
        part_column="type_de_budget",
        t2_column=STAFF_T2,
        other_ae_column=STAFF_OTHER["AE"],
        other_cp_column=STAFF_OTHER["CP"],
        **_LABELS,
    )


def _sum(values: Iterable[Any]) -> Decimal:
    return sum((Decimal(v) for v in values if v is not None and not pd.isna(v)), Decimal(0))


def staff_totals(table: pd.DataFrame) -> dict[tuple[str, str, str], Decimal]:
    """Sum the staff dataset by part, credit type and title group (`T2` or `other`).

    Returns:
        The totals for each `(part, credit type, group)`; the annex budgets are included.
    """
    parts = table["type_de_budget"].map(budget_part_of_value)
    out = {}
    for part in sorted(set(parts)):
        rows = table[parts == part]
        for credit, column in STAFF_OTHER.items():
            out[(part, credit, "T2")] = _sum(rows[STAFF_T2])
            out[(part, credit, "other")] = _sum(rows[column])
    return out


def staff_rows_off_total(table: pd.DataFrame) -> list[str]:
    """List the records whose total field is not title 2 plus Hors T2, as `<programme> <credit>`."""
    off = []
    for credit in ("AE", "CP"):
        for _, row in table.iterrows():
            parts = _sum([row[STAFF_T2], row[STAFF_OTHER[credit]]])
            if parts != _sum([row[STAFF_TOTAL[credit]]]):
                off.append(f"{row['code_programme']} {credit}")
    return off


def ministry_totals(table: pd.DataFrame) -> dict[tuple[str, str, str], Decimal]:
    """Sum the dataset by ministry by part, credit type and title group.

    The total record (`annee_rap` is `Total général`) and the empty record (`(vide)`) are
    skipped. The fields of title 2 give `T2` and the other titles give `other`.

    Returns:
        The totals for each `(part, credit type, group)`.
    """
    records = table[~table["annee_rap"].isin(NOT_A_PROGRAMME)]
    parts = records["type_de_budget_hors_budgets_annexes"].map(budget_part_of_value)
    out: dict[tuple[str, str, str], Decimal] = {}
    for part in sorted(set(parts)):
        rows = records[parts == part]
        for credit in ("AE", "CP"):
            for group, titles in (("T2", "2"), ("other", "134567")):
                out[(part, credit, group)] = _sum(
                    value
                    for title in titles
                    for value in rows[f"t{title}_exec_{credit.lower()}_2018"]
                )
    return out


def check_totals(
    raw_dir: Path, loaded: dict[tuple[str, str], pd.DataFrame]
) -> list[tuple[str, Decimal, Decimal]]:
    """Compare the loaded rows with the two datasets that are checks.

    Args:
        raw_dir: The folder that holds a folder of each of the three sources.
        loaded: The rows of `state_budget_lines` of each `(part, credit type)`, for BG, CAS,
            CCF (dataset by mission) and BA (staff dataset).

    Returns:
        One tuple `(check, expected, found)` for each comparison; it passes when the two
        amounts are equal. The dataset by ministry (no annex budget) and the staff dataset (not
        for BA, which is loaded from it) give the expected T2 and other totals of each part
        and credit type; the total fields of the staff dataset are checked record by record
        (expected 0, found the number of records that differ).
    """
    ministry = ministry_totals(
        read_records(
            raw_dir / "execution-2018-min" / "records.json",
            "execution-2018-min",
            amount_fields=MINISTRY_AMOUNTS,
            code_fields=("code_programme",),
        )
    )
    staff_table = read_staff(raw_dir / "execution-2018-staff" / "records.json", "staff")
    staff = staff_totals(staff_table)
    out = []
    for (part, credit), rows in loaded.items():
        for group in ("T2", "other"):
            found = loaded_total(rows, group)
            if (part, credit, group) in ministry:
                out.append(
                    (f"ministry {part} {credit} {group}", ministry[part, credit, group], found)
                )
            if part != "BA":
                out.append((f"staff {part} {credit} {group}", staff[part, credit, group], found))
    out.append(("staff total fields", Decimal(0), Decimal(len(staff_rows_off_total(staff_table)))))
    return out
