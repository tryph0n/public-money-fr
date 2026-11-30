"""Parser of the voted 2019 records (generation G3) into `state_budget_lines` rows.

The source `lfi-2019-voted` holds the records of the finance law of 2019 by mission,
programme, action and category, for the budget général, the special accounts and the loan
accounts. No registered file gives the annex budgets of 2019.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import map_credit_rows
from core.parse.records import read_records

SOURCE_ID = "lfi-2019-voted"
YEAR = 2019
STAGE = "voted"
PART_FIELD = "type_de_budget_hors_budgets_annexes"
AMOUNTS = {"ae_lfi_2019": (STAGE, "AE"), "cp_lfi_2019": (STAGE, "CP")}
CODES = ("code_programme", "code_titre", "code_categorie", "code_mission")

CHANGES = (
    "The records give one row for each year, part, programme, title group and credit type: "
    "the actions and categories of a programme are summed and the title group comes from "
    "code_titre. A null amount gives no row and 0 is an amount. The dataset holds no annex "
    "budget, so 2019 has no BA row. Amounts are as published."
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
