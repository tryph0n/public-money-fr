"""Parser of the voted 2019 records (generation G3) into `state_budget_lines` rows.

The source `lfi-2019-voted` holds the records of the finance law of 2019 by mission,
programme, action and category, for the budget général, the special accounts and the loan
accounts. The source `voted-2019-staff` holds one record for each programme with the title 2
and other-title credits; its 5 records of `Budgets annexes` give the annex budgets.
"""

from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import budget_part_of_value, map_annex_rows, map_credit_rows
from core.parse.records import read_records

SOURCE_ID = "lfi-2019-voted"
YEAR = 2019
STAGE = "voted"
PART_FIELD = "type_de_budget_hors_budgets_annexes"
AMOUNTS = {"ae_lfi_2019": (STAGE, "AE"), "cp_lfi_2019": (STAGE, "CP")}
CODES = ("code_programme", "code_titre", "code_categorie", "code_mission")

STAFF_SOURCE_ID = "voted-2019-staff"
STAFF_PART_FIELD = "type_de_budget"
STAFF_T2 = "t2_ae_cp_lfi_2019"
STAFF_OTHER = {"AE": "ae_hors_t2_lfi_2019", "CP": "cp_hors_t2_lfi_2019"}
STAFF_TOTAL = {"AE": "ae_t2_hors_t2_lfi2019", "CP": "cp_t2_hors_t2_lfi_2019"}
STAFF_AMOUNTS = {STAFF_T2: (STAGE, "AE"), **{f: (STAGE, c) for c, f in STAFF_OTHER.items()}}
STAFF_CODES = ("code_programme", "code_mission")

CHANGES = (
    "The records give one row for each year, part, programme, title group and credit type: "
    "the actions and categories of a programme are summed and the title group comes from "
    "code_titre. A null amount gives no row and 0 is an amount. The annex budgets come from the "
    "voted staff records: t2_ae_cp_lfi_2019 gives T2 in AE and in CP, and the fields hors_t2 "
    "give other. A null title 2 gives no row. Amounts are as published."
)


def read_credits(path: Path, source_id: str = SOURCE_ID) -> pd.DataFrame:
    """Read the records (amounts exact, codes as text)."""
    return read_records(path, source_id, amount_fields=AMOUNTS, code_fields=CODES)


def parse_credits(
    table: pd.DataFrame, source_id: str = SOURCE_ID
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the records into rows, for each budget part and credit type.

    The part is read in `type_de_budget_hors_budgets_annexes` (`BG`, `CAS` or `CCF`); a
    record of another part fails. The title group comes from `code_titre`, and the amounts
    from `ae_lfi_2019` and `cp_lfi_2019`. Records of one programme and title group are
    summed, and a null amount gives no row.

    Args:
        table: The records read by `read_credits`.
        source_id: Manifest id of the dataset.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a record has another year, an unknown part or an annex budget.
    """
    return map_credit_rows(
        table,
        parts=("BG", "CAS", "CCF"),
        part_column=PART_FIELD,
        amount_columns=AMOUNTS,
        year=YEAR,
        source_id=source_id,
        year_column="annee_lfi",
        programme_column="code_programme",
        title_column="code_titre",
        programme_label_column="programme",
        mission_code_column="code_mission",
        mission_label_column="mission",
    )


def read_staff(path: Path, source_id: str = STAFF_SOURCE_ID) -> pd.DataFrame:
    """Read the voted staff records (amounts exact, codes as text)."""
    amounts = [*STAFF_AMOUNTS, *STAFF_TOTAL.values()]
    return read_records(path, source_id, amount_fields=amounts, code_fields=STAFF_CODES)


def _annex_records(table: pd.DataFrame) -> pd.DataFrame:
    """Keep the records of the part `BA`; the part of every record is mapped first."""
    return table[table[STAFF_PART_FIELD].map(budget_part_of_value) == "BA"]


def parse_staff_annex(
    table: pd.DataFrame, source_id: str = STAFF_SOURCE_ID
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the annex budget rows of the voted staff records.

    Only the records `Budgets annexes` are loaded (5 programmes: 612, 613, 614, 623, 624);
    the other records give no credit row, because `lfi-2019-voted` gives their credits.
    `t2_ae_cp_lfi_2019` gives `T2` in AE and in CP, `ae_hors_t2_lfi_2019` gives `other` in AE
    and `cp_hors_t2_lfi_2019` gives `other` in CP. A null value gives no row, so programmes
    612, 614 and 623 have no `T2` row. The ETPT field is not loaded.

    Args:
        table: The records read by `read_staff`.
        source_id: Manifest id of the dataset.

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a record has another year or a part that is not in the list.
    """
    return map_annex_rows(
        _annex_records(table),
        year=YEAR,
        stage=STAGE,
        source_id=source_id,
        year_column="annee_lfi",
        programme_column="code_programme",
        part_column=STAFF_PART_FIELD,
        t2_column=STAFF_T2,
        other_ae_column=STAFF_OTHER["AE"],
        other_cp_column=STAFF_OTHER["CP"],
        programme_label_column="programme",
        mission_code_column="code_mission",
        mission_label_column="mission",
    )


def annex_records_off_total(table: pd.DataFrame) -> list[str]:
    """List the annex records whose total field is not T2 plus other, as `<programme> <credit>`.

    A null value counts as 0, because the total fields are given in full.
    """
    annex = _annex_records(table)
    off = []
    for credit, other in STAFF_OTHER.items():
        for _, record in annex.iterrows():
            parts = (record[STAFF_T2], record[other])
            if sum((v or Decimal(0) for v in parts), Decimal(0)) != record[STAFF_TOTAL[credit]]:
                off.append(f"{record['code_programme']} {credit}")
    return off
