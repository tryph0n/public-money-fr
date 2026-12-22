"""Parser of the bill (PLF) credit files of 2020.

The dataset of the bill of 2020 gives two long files of codes only, with the header on line 1:
`PLF_2020_Credits.csv` holds the budget général and the special accounts and
`PLF_2020_CreditsBa.csv` the annex budgets. A row is one action, sub-action and spending
category of a programme, with the bill in `aePlfNp1` and `cpPlfNp1`, the budget part in
`typeBudget`, and the codes of the mission, the title and the category. The title code gives
the title group, else the first digit of the category (rule 3).
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import budget_part_of_value, map_budget_rows, non_empty_amount_cells
from core.parse.decoding import read_table_by_line
from core.parse.pivot import expected_year
from core.sources.manifest import Source

YEAR_COLUMN = "Exercice"
PART_COLUMN = "typeBudget"
PROGRAMME_COLUMN = "programme"
AMOUNTS = {"aePlfNp1": ("bill", "AE"), "cpPlfNp1": ("bill", "CP")}
CHANGES = {
    "plf-2020-bill": (
        "The files give one row for each programme, action, sub-action and spending category. "
        "aePlfNp1 and cpPlfNp1 give the stage bill, in AE and in CP; rows are summed to year, "
        "part, programme, title group and credit type. typeBudget gives the budget part, titre "
        "gives the title group (2 gives T2, the other titles give other), and categorie gives "
        "it where titre is empty (its first digit is the title). Project choice: an empty cell "
        "gives no row, because it is not a zero. Project choice: the stage amendments stays "
        "empty, because no file gives it and a difference between the vote and the bill is not "
        "a figure of the producer. Source limit (Direction du budget, file "
        "PLF_2020_CreditsBa.csv): the 14 annex budget rows have no title and no category, so "
        "they give unsplit; the vote of 2020 has title 2 rows for the annex budgets, so the "
        "two stages compare on the total only for the annex budgets. Source limit (Direction "
        "du budget, files PLF_2020_Credits.csv and PLF_2020_CreditsBa.csv): they have no row "
        "for programme 876, which has a vote in 2020, so this programme has no bill; no row "
        "of 0 is added from another file, because each year and part has one source. Amounts "
        "are as published; their sums equal the totals of the bill (articles 38, 39 and 40)."
    )
}


def parse_bill_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse one bill file of 2020.

    Args:
        path: The credits file or the annex budgets file.
        source: The manifest entry of the file; its year is the year that each row must have.

    Returns:
        The rows of `state_budget_lines`, of the stage `bill` only, and the label frame, which
        has the mission code of each programme (the files give no label).

    Raises:
        BudgetRowError: If a column is missing (the message names it), or a row has another
            year, a programme code that is not three digits, an unknown budget part or title,
            or a title code that is not 1 to 7 (the message names the line).
        AmountError: If a bill cell is not an exact amount (the message names the line and the
            column).
    """
    return map_budget_rows(
        read_table_by_line(path, na_values=("",)),
        year=expected_year(source),
        source_id=source.id,
        year_column=YEAR_COLUMN,
        programme_column=PROGRAMME_COLUMN,
        amount_columns=AMOUNTS,
        part_column=PART_COLUMN,
        title_column="titre",
        category_column="categorie",
        mission_code_column="mission",
        row_name="line",
    )


def non_empty_cells(path: Path, source: Source) -> pd.DataFrame:
    """List the non-empty bill cells of a file, one row for each, with the part and the credit.

    Args:
        path: The file.
        source: The manifest entry of the file.

    Returns:
        A frame with the columns `budget_part` and `credit_type`.
    """
    table = read_table_by_line(path, na_values=("",))
    parts = table[PART_COLUMN].map(budget_part_of_value)
    return non_empty_amount_cells(
        table, parts, [(column, credit) for column, (_, credit) in AMOUNTS.items()]
    )
