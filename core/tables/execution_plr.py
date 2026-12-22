"""Parser of the execution 2019 and 2020 workbooks (generation G3) into `state_budget_lines` rows.

Each year has two `.xls` workbooks of the settlement law (PLR): the sheet `Credits` gives codes
and amounts by programme, action, sub-action and category for the four budget parts, and the
nomenclature workbook gives the programme and mission labels. The engine returns a code as text
(`'105'`), a number (`348`, `348.0`) or an empty cell, so every code goes through
`normalise_code`. An amount is read from the shortest text of its number, never from the binary
value.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.budget_rows import (
    TOLERANCE_PER_CELL,
    BudgetRowError,
    budget_part_of_value,
    exact_euro_cell_amount,
    is_empty,
    label_credit_rows,
    map_credit_rows,
)
from core.parse.numbers import normalise_code

STAGE = "executed"
SHEET = "Credits"
PARTS = ("BG", "CAS", "CCF", "BA")
# The row of the sheet (counted from 1) is the index of the table plus 2: the header is row 1.
SHEET_ROW_OFFSET = 2
AMOUNTS = {"AE EXEC": (STAGE, "AE"), "CP EXEC": (STAGE, "CP")}

CHANGES = (
    "The sheet Credits gives one row for each year, part, programme, title group and credit "
    "type: the actions, sub-actions and categories of a programme are summed and the title "
    "group comes from titre. Source limit (Direction du budget, file "
    "PLR2020-Credits_Destination_Nature.xls): the sheet ends with footer rows (no exercice, "
    "no typeBudget). Project choice: they give no row, and their two totals are a check. "
    "Source gap (Direction du budget, files PLR2019-Credits_Destination_Nature.xls and "
    "PLR2020-Credits_Destination_Nature.xls): 12 annex budget rows of each file have no title "
    "and no category, so they give unsplit. Labels come from the nomenclature workbook of the "
    "year. Amounts are as published."
)


def _place(source_id: str, position: Any, column: str) -> str:
    return f"{source_id}: row {int(position) + SHEET_ROW_OFFSET}, column {column!r}"


def read_credits(path: Path, source_id: str) -> tuple[pd.DataFrame, list[tuple[Decimal, Decimal]]]:
    """Read the sheet `Credits` of a credits workbook; see `clean_credits`."""
    sheet = pd.read_excel(path, sheet_name=SHEET, dtype=object, engine="calamine")
    return clean_credits(sheet, source_id)


def clean_credits(
    sheet: pd.DataFrame, source_id: str
) -> tuple[pd.DataFrame, list[tuple[Decimal, Decimal]]]:
    """Split the cells of the sheet `Credits` into data rows and footer totals.

    Args:
        sheet: The cells as the engine returns them.
        source_id: The manifest id, named in the errors.

    Returns:
        The data rows, indexed by their row in the sheet (the header is row 1), with the codes
        as they are and the amounts exact (`Decimal`, or `None` for an empty cell), and the
        footer totals: the `(AE, CP)` of each row that has an amount and no `exercice` and no
        `typeBudget`. Rows with no amount there (empty rows, the texts `Expr1` and `Expr2`) are
        dropped.

    Raises:
        BudgetRowError: If a data row or a footer has an amount with an exponent.
        AmountError: If a data row has a text amount that is not exact.
            Both messages name the source, the row of the sheet and the column.
    """
    data = sheet[~(sheet["exercice"].map(is_empty) & sheet["typeBudget"].map(is_empty))].copy()
    footers = sheet.drop(data.index)
    for column in AMOUNTS:
        data[column] = pd.Series(
            [
                exact_euro_cell_amount(value, _place(source_id, position, column))
                for position, value in data[column].items()
            ],
            index=data.index,
            dtype=object,
        )
    totals = []
    for position, row in footers.iterrows():
        if not any(isinstance(row[c], str) for c in AMOUNTS):
            ae, cp = (
                exact_euro_cell_amount(row[c], _place(source_id, position, c)) for c in AMOUNTS
            )
            if ae is not None and cp is not None:
                totals.append((ae, cp))
    return data.set_axis(data.index + SHEET_ROW_OFFSET), totals


def read_nomenclature(path: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Read the programme labels and the mission labels of the nomenclature workbook.

    Args:
        path: The nomenclature workbook (one sheet; the name of its first column ends with a
            space, so the names are stripped).

    Returns:
        The label of each programme code (`PGM` lines) and of each mission code (`MSN` lines).
    """
    sheet = pd.read_excel(path, dtype=object, engine="calamine")
    sheet.columns = [str(name).strip() for name in sheet.columns]
    kind = sheet["Type ligne"].str.strip()
    out = []
    for line in ("PGM", "MSN"):
        lines = sheet[kind == line]
        out.append(
            {
                normalise_code(str(c)): str(t).strip()
                for c, t in zip(lines["code"], lines["Libelle"], strict=True)
            }
        )
    return out[0], out[1]


def parse_credits(
    table: pd.DataFrame,
    programmes: dict[str, str],
    missions: dict[str, str],
    *,
    year: int,
    source_id: str,
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the rows of the sheet `Credits` into rows, for each budget part and credit type.

    The part is read in `typeBudget` (`BG`, `CAS`, `CCF` or `BA`) and the title group in
    `titre`, else in `categorie`; a row with neither gives `unsplit`. The amounts come from
    `AE EXEC` and `CP EXEC`. Rows of one programme and title group are summed, an empty
    amount gives no row and a negative amount is kept.

    Args:
        table: The rows read by `read_credits`.
        programmes: The programme labels of `read_nomenclature`.
        missions: The mission labels of `read_nomenclature`.
        year: The year of the manifest entry; `exercice` must equal it.
        source_id: The manifest id of the credits file.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a row has another year, an unknown part or title, or a programme
            or mission code with no label.
    """
    labelled = label_credit_rows(
        table,
        programmes,
        missions,
        part_column="typeBudget",
        programme_column="programme",
        mission_column="mission",
        source_id=source_id,
        row_name="row",
    )
    return map_credit_rows(
        labelled,
        parts=PARTS,
        part_column="typeBudget",
        amount_columns=AMOUNTS,
        year=year,
        source_id=source_id,
        year_column="exercice",
        programme_column="programme",
        title_column="titre",
        category_column="categorie",
        programme_label_column="programme_label",
        mission_code_column="mission",
        mission_label_column="mission_label",
        row_name="row",
    )


def check_footer_totals(
    table: pd.DataFrame, footers: list[tuple[Decimal, Decimal]]
) -> list[tuple[str, Decimal, Decimal, Decimal]]:
    """Compare the footer totals of the sheet with the sum of its rows.

    The first footer total is the sum of the budget général, the special accounts and the loan
    accounts, and the second is the sum of the annex budgets. The tolerance is 0.50 euro for
    each non-empty amount cell summed.

    Args:
        table: The rows read by `read_credits`.
        footers: The footer totals read by `read_credits`; none is a valid case (2019).

    Returns:
        For each footer total and credit type, `(check, expected, found, tolerance)`; it passes
        when `abs(expected - found) <= tolerance`.

    Raises:
        BudgetRowError: If the number of footer totals is neither 0 nor 2.
    """
    if not footers:
        return []
    if len(footers) != 2:
        raise BudgetRowError(f"{len(footers)} footer totals, expected 0 or 2")
    parts = table["typeBudget"].map(budget_part_of_value)
    out = []
    for (name, selected), totals in zip(
        (("non-annex", parts != "BA"), ("annex", parts == "BA")), footers, strict=True
    ):
        for credit, expected, column in zip(("AE", "CP"), totals, AMOUNTS, strict=True):
            cells = [v for v in table.loc[selected, column] if v is not None]
            out.append(
                (
                    f"footer {name} {credit}",
                    expected,
                    sum(cells, Decimal(0)),
                    TOLERANCE_PER_CELL * len(cells),
                )
            )
    return out
