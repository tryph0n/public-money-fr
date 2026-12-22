"""Parser of the bill (PLF) files of 2019 by mission and spending category.

The dataset of the bill of 2019 gives one file for each budget part (BG, CAS, CCF). A file is a
flat table with its header on line 1 and one row for each programme, action, sub-action and
spending category, with the bill in `AE PLF 2019` and `CP PLF 2019`, the budget part in
`Type de Budget`, and the codes of the mission, the title and the category. The title code gives
the title group (rule 3), and the file gives the programme label and the mission code and label,
so it adds the programmes that no other file of 2019 gives to `nomenclature`.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import budget_part_of_value, map_budget_rows
from core.parse.decoding import read_table
from core.parse.pivot import expected_year
from core.sources.manifest import Source

#: Number of the first data line in a file (the header is line 1).
FIRST_DATA_LINE = 2
YEAR_COLUMN = "Année PLF"
PART_COLUMN = "Type de Budget"
PROGRAMME_COLUMN = "Code Programme"
TITLE_COLUMN = "Code Titre"
CHANGES = {
    "plf-2019-bill": (
        "The files give one row for each programme, action, sub-action and spending category. "
        "AE PLF 2019 and CP PLF 2019 give the stage bill, in AE and in CP; rows are summed to "
        "year, part, programme, title group and credit type, and Code Titre gives the title "
        "group: 2 gives T2, the other titles give other. Project choice: an empty cell gives no "
        "row, because it is not a zero. Project choice: the stage amendments stays empty, "
        "because no file gives it and a difference between the vote and the bill is not a "
        "figure of the producer. Source limit (Direction du budget, files PLF 2019 budget "
        "général par mission sur l’axe nature.csv, PLF 2019 comptes d'affectation spéciale par "
        "mission sur l’axe nature.csv and PLF 2019 comptes de concours financiers par mission "
        "sur l’axe nature.csv): they have no row for the programmes 352, 797 and 798, which "
        "have a vote in 2019, so these programmes have no bill; no row of 0 is added from "
        "another file, because each year and part has one source. Amounts are as published; "
        "their sums equal the totals of the bill (articles 39 and 41)."
    )
}


def _amount_columns(source: Source) -> dict[str, tuple[str, str]]:
    year = expected_year(source)
    return {f"AE PLF {year}": ("bill", "AE"), f"CP PLF {year}": ("bill", "CP")}


def _read(path: Path) -> pd.DataFrame:
    """Read a file as text, with the line of each row in the index."""
    table = read_table(path, na_values=("",))
    table.index = pd.RangeIndex(FIRST_DATA_LINE, FIRST_DATA_LINE + len(table))
    return table


def parse_bill_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse one bill file of 2019.

    Args:
        path: The file of the budget général, the special accounts or the loan accounts.
        source: The manifest entry of the file; its year is the year that each row must have.

    Returns:
        The rows of `state_budget_lines`, of the stage `bill` only, and the label frame, which
        has the programme label and the mission code and label of each programme.

    Raises:
        BudgetRowError: If a column is missing (the message names it), or a row has another
            year, a programme code that is not three digits, an unknown budget part or title, or
            a title code that is not 1 to 7 (the message names the line).
        AmountError: If a bill cell is not an exact amount (the message names the line and the
            column).
    """
    return map_budget_rows(
        _read(path),
        year=expected_year(source),
        source_id=source.id,
        year_column=YEAR_COLUMN,
        programme_column=PROGRAMME_COLUMN,
        amount_columns=_amount_columns(source),
        part_column=PART_COLUMN,
        title_column=TITLE_COLUMN,
        programme_label_column="Programme",
        mission_code_column="Code Mission",
        mission_label_column="Mission",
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
    table = _read(path)
    parts = table[PART_COLUMN].map(budget_part_of_value)
    found = []
    for column, (_, credit) in _amount_columns(source).items():
        present = table[column].fillna("").str.strip().ne("")
        found.append(pd.DataFrame({"budget_part": parts[present], "credit_type": credit}))
    return pd.concat(found, ignore_index=True)
