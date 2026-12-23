"""Parser of the voted 2020 files (generation G3) into `state_budget_lines` rows.

The source `voted-2020` holds the finance law of 2020 as a long credits file of codes only, for
the four budget parts, and a nomenclature file that gives the labels. The staff file of the
source is not loaded here.
"""

from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    BudgetRowError,
    label_credit_rows,
    map_credit_rows,
    parts_of_rows,
)
from core.parse.decoding import read_table_by_line
from core.parse.numbers import normalise_code

SOURCE_ID = "voted-2020"
YEAR = 2020
STAGE = "voted"
CREDITS_FILE = "LFI2020-crédits.csv"
NOMENCLATURE_FILE = "LFI2020-Nomenclature.csv"
PARTS = ("BG", "CAS", "CCF", "BA")
AMOUNTS = {"AE LFI 2020": (STAGE, "AE"), "CP LFI 2020": (STAGE, "CP")}

CHANGES = (
    "The credits file gives one row for each year, part, programme, title group and credit "
    "type: the actions, sub-actions and categories of a programme are summed and the title "
    "group comes from titre. Source gap (Direction du budget, file LFI2020-crédits.csv): 12 "
    "annex budget rows have no title and no category, so they give unsplit. "
    "Labels come from the nomenclature file, joined on the budget part and the code. "
    "Amounts are as published."
)


def read_nomenclature(
    path: Path, source_id: str = SOURCE_ID
) -> tuple[dict[tuple[str, str], str], dict[tuple[str, str], str]]:
    """Read the programme labels and the mission labels of the nomenclature file.

    Args:
        path: The nomenclature file (Windows-1252).
        source_id: Manifest id of the file, named in the errors.

    Returns:
        The label of each programme (`PGM` lines) and of each mission (`Mission` lines), by
        `(budget part, code)`, because a code is unique only within a part. The labels are
        stripped: the label of a category ends with a line break inside quotes.

    Raises:
        BudgetRowError: If a part is unknown, or a part and code has two labels; the message
            names the lines.
    """
    table = read_table_by_line(path)
    out = []
    for kind in ("PGM", "Mission"):
        found = table[table["Type ligne"] == kind]
        parts = parts_of_rows(found, "Type Budget", source_id, "line")
        labels: dict[tuple[str, str], str] = {}
        first_lines: dict[tuple[str, str], int] = {}
        for line, part, code, label in zip(
            found.index, parts, found["code"], found["Libelle"], strict=True
        ):
            key = (part, normalise_code(code))
            if labels.setdefault(key, label.strip()) != label.strip():
                raise BudgetRowError(
                    f"{source_id}: two {kind} labels for {key} (lines {first_lines[key]}, {line})"
                )
            first_lines.setdefault(key, line)
        out.append(labels)
    return out[0], out[1]


def parse_credits(
    table: pd.DataFrame,
    programmes: dict[tuple[str, str], str],
    missions: dict[tuple[str, str], str],
    source_id: str = SOURCE_ID,
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the credits file into rows, for each budget part and credit type.

    The part is read in `typeBudget` (`BG`, `CAS`, `CCF` or `BA`) and the title group in
    `titre`, else in `categorie`; a row with neither gives `unsplit`. The amounts come from
    `AE LFI 2020` and `CP LFI 2020`. Rows of one programme and title group are summed (the
    action and the sub-action are not kept), an empty amount gives no row and a negative
    amount is kept.

    Args:
        table: The file read with `core.parse.decoding.read_table_by_line`, so that the index
            is the line in the file.
        programmes: The programme labels of `read_nomenclature`.
        missions: The mission labels of `read_nomenclature`.
        source_id: Manifest id of the file.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a row has another year, an unknown part or title, or a programme or
            mission with no label.
        AmountError: If an amount cell is not an exact amount.
    """
    labelled = label_credit_rows(
        table,
        programmes,
        missions,
        part_column="typeBudget",
        programme_column="programme",
        mission_column="mission",
        source_id=source_id,
        label_key=lambda part, code: (part, code),
        row_name="line",
    )
    return map_credit_rows(
        labelled,
        parts=PARTS,
        part_column="typeBudget",
        amount_columns=AMOUNTS,
        year=YEAR,
        source_id=source_id,
        year_column="Exercice",
        programme_column="programme",
        title_column="titre",
        category_column="categorie",
        programme_label_column="programme_label",
        mission_code_column="mission",
        mission_label_column="mission_label",
        row_name="line",
    )
