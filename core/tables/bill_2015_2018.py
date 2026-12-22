"""Parser of the bill (PLF) files of 2015 and 2018 by action and spending category (G2 layout).

The datasets of the bills of 2015 and 2018 give, for each budget part, a pivot export with a
preamble (`Gestion;<year>`, `Type budget;<label>`) and one row for each programme, action and
category, with the bill (`AEPLF`, `CPPLF`) and the vote of the year before (`AELF 2014` and
`CPLF 2014`, or `AELF 2017` and `CPLF 2017`). Only the bill columns are loaded: the vote of the
year before has its own source. The file of 2015 for the special accounts holds the CAS and the
CCF together, so the part of each row comes from its programme code (rule 2). The files give no
title code, so the first digit of the category gives the title group (rule 3).
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError, budget_part_of_programme
from core.parse.pivot import PARTS, VOTED_COLUMNS, expected_year, pivot_rows, read_pivot
from core.sources.manifest import Source
from core.tables.voted_2010_2014 import check_programmes

#: The amount columns of the bill (lower case), with their `(stage, credit_type)`.
BILL_COLUMNS = {name: pair for name, pair in VOTED_COLUMNS.items() if pair[0] == "bill"}
#: The parts of a file whose preamble names the special accounts and the loan accounts together.
SPECIAL_ACCOUNTS = ("CAS", "CCF")

_COLUMNS_NOTE = (
    "The files give one row for each programme, action and spending category. AEPLF and CPPLF "
    "give the stage bill, in AE and in CP; rows are summed to year, part, programme, title "
    "group and credit type, and the first digit of the category gives the title group: 2 gives "
    "T2, the other digits give other. Project choice: an empty cell gives no row, because it "
    "is not a zero. Project choice: the columns of the vote of the year before ({vote}) are not "
    "loaded, because the vote of that year has its own source, and the stage amendments stays "
    "empty, because no file gives it and a difference between the vote and the bill is not a "
    "figure of the producer. Source gap (Direction du budget, the files of this source): they "
    "give the mission as a label, with no code and no programme label. Amounts are as "
    "published; their sums equal the totals of the bill (article {articles})."
)
#: The change note of each source.
CHANGES = {
    "plf-2015-bill": " ".join(
        (
            _COLUMNS_NOTE.format(vote="AELF 2014 and CPLF 2014", articles="32 and 34"),
            "The file of the special accounts holds the CAS and the CCF together, so the part "
            "of each row comes from its programme code.",
            "Source gap (Direction du budget, files PLF 2015 - Dotations du budget général (BG) "
            "suivant la nomenclature par nature.csv and PLF 2015 - Dotations des CS et CCF "
            "suivant la nomenclature par nature.csv): they have no row for the programmes 345, "
            "532 and 542, which have a vote in 2015, so these programmes have no bill.",
        )
    ),
    "plf-2018-bill": " ".join(
        (
            _COLUMNS_NOTE.format(vote="AELF 2017 and CPLF 2017", articles="29 and 31"),
            "Source gap (Direction du budget, files PLF2018-BG-Msn-Nat.csv, "
            "PLF2018-CS-Msn-Nat.csv and PLF2018-CF-Msn-Nat.csv): they have no row for the "
            "programmes 336, 338, 350, 532, 542, 796, 811 to 813, 854, 868 and 869, which have "
            "a vote in 2018, so these programmes have no bill; no row of 0 is added from "
            "another file, because each year and part has one source. 113 rows have the two "
            "bill cells empty, because they hold the vote of 2017 only, and 14 rows have one of "
            "the two empty; programme 863 has only empty bill cells, so it has no row.",
        )
    ),
}


def parse_bill_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse one bill file by action and category of 2015 or 2018.

    Args:
        path: The file (the budget général, the special accounts, or the loan accounts).
        source: The manifest entry of the file; its year is the year that the preamble must give.

    Returns:
        The rows of `state_budget_lines`, of the stage `bill` only, and the label frame.

    Raises:
        PivotError: As `read_pivot` (wrong year, unknown part, amount in scientific notation,
            no column `Programme`, a programme code that is not three digits).
        BudgetRowError: If the file holds no budget part among BG, CAS and CCF, a programme
            code is of another part, a bill or category column is missing, or a category is
            not a title (the message names the row).
        AmountError: If a bill cell is not an exact amount (the message names the row and the
            column).
    """
    pivot = read_pivot(path, expected_year(source))
    if pivot.budget_part is None:
        allowed: tuple[str, ...] = SPECIAL_ACCOUNTS
    elif pivot.budget_part in PARTS:
        allowed = (pivot.budget_part,)
        check_programmes(pivot.rows, pivot.budget_part, source.id)
    else:
        raise BudgetRowError(f"{path.name}: budget part {pivot.budget_part!r}, expected {PARTS}")
    return pivot_rows(
        pivot,
        source_id=source.id,
        amount_columns=BILL_COLUMNS,
        category_column="catégorie",
        allowed_parts=allowed,
    )


def non_empty_cells(path: Path, source: Source) -> pd.DataFrame:
    """List the non-empty bill cells of a file, one row for each, with the part and the credit.

    Args:
        path: The file.
        source: The manifest entry of the file.

    Returns:
        A frame with the columns `budget_part` and `credit_type`.
    """
    pivot = read_pivot(path, expected_year(source))
    rows = pivot.rows
    if pivot.budget_part is None:
        parts = rows["programme"].map(budget_part_of_programme)
    else:
        parts = pd.Series(pivot.budget_part, index=rows.index)
    found = []
    for column, (_, credit) in BILL_COLUMNS.items():
        present = rows[column].fillna("").str.strip().ne("")
        found.append(pd.DataFrame({"budget_part": parts[present], "credit_type": credit}))
    return pd.concat(found, ignore_index=True)
