"""Parsers of the execution 2017 files (generation G3) into `state_budget_lines` rows.

The source `execution-2017` holds 13 files of the settlement bill of 2017. Twelve are loaded
or checked by part and credit type; the staff file is the only source of the annex budgets.
The load rules of each file are in the docstring of its parser, and the rules shared with the
other years are in the page "State budget model" of the docs.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import map_budget_rows
from core.parse.decoding import read_table
from core.parse.numbers import parse_amount

SOURCE_ID = "execution-2017"
YEAR = 2017
STAGE = "executed"
MISSION_FILE = "PLR2017-Exec-Msn_{credit}-{part}.csv"
MINISTRY_FILE = "PLR2017-Exec-Min_{credit}-{part}.csv"
STAFF_FILE = "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv"

MISSION_PART_COLUMN = "Type de Budget (Hors Budgets annexes)"
STAFF_PART_COLUMN = "Type de Budget"
ANNEX_PART_LABEL = "Budgets annexes"
NO_VALUE = "#N/A"

CHANGES = (
    "The files by mission give one row for each year, part, programme, title group and credit "
    "type: the actions, sub-actions and categories of a programme are summed, a negative "
    "amount is kept, and the 7 rows of the budget général whose Code Titre is #N/A "
    "(programmes 501 to 541, category 10) are title 1, so other. The annex budgets come from "
    "the staff file: EXEC T2 (AE=CP) gives T2 in AE and in CP, and the columns Hors T2 give "
    "other. An empty title 2 cell gives no row. Amounts are as published."
)

_COLUMN = {"year": "Année RAP", "programme": "Code Programme"}
_LABELS = {
    "programme_label_column": "Programme",
    "mission_code_column": "Code Mission",
    "mission_label_column": "Mission",
}


def _column_starting_with(table: pd.DataFrame, start: str) -> str:
    """Find the one column whose name starts with `start` (the names hold line breaks)."""
    found = [name for name in table.columns if name.startswith(start)]
    if len(found) != 1:
        raise ValueError(f"Expected one column that starts with {start!r}, found {found}")
    return found[0]


def parse_mission_file(
    table: pd.DataFrame, part: str, credit_type: str, source_id: str = SOURCE_ID
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Turn a file `PLR2017-Exec-Msn_<AE or CP>-<BG, CAS or CCF>.csv` into rows.

    The amount column is the one whose name starts with `EXEC AE` or `EXEC CP`; its name holds
    a line break (`EXEC AE 2017` then `RAP 2017`). The part is read in `Type de Budget (Hors
    Budgets annexes)` and must be `part`. The title group comes from `Code Titre`; where it
    is `#N/A`, from the first digit of `Code Catégorie` (category 10 is title 1, so `other`).
    Rows of one programme and title group are summed and the stage is `executed`.

    Args:
        table: The file read as text (`core.parse.decoding.read_table`).
        part: `BG`, `CAS` or `CCF`, the part that the file holds.
        credit_type: `AE` or `CP`.
        source_id: Manifest id of the file.

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a row has another part, year or an unknown title.
        AmountError: If an amount cell is not an exact amount.
    """
    amount = _column_starting_with(table, f"EXEC {credit_type}")
    return map_budget_rows(
        table,
        year=YEAR,
        source_id=source_id,
        year_column=_COLUMN["year"],
        programme_column=_COLUMN["programme"],
        amount_columns={amount: (STAGE, credit_type)},
        part_column=MISSION_PART_COLUMN,
        allowed_parts={part},
        title_column="Code Titre",
        category_column="Code Catégorie",
        **_LABELS,
    )


def parse_staff_annex(
    table: pd.DataFrame, source_id: str = SOURCE_ID
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the annex budget rows of `PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv`.

    Only the rows `Budgets annexes` are loaded (5 programmes: 612, 613, 614, 623, 624); the
    rows `Budget général` are a check (`staff_general_totals`). The column that starts with
    `EXEC T2 (AE=CP)` gives `T2` in AE and in CP, `EXEC AE Hors T2` gives `other` in AE and
    `EXEC CP Hors T2` gives `other` in CP. An empty cell gives no row. The ETPT column is not
    loaded.

    Args:
        table: The file read as text.
        source_id: Manifest id of the file.

    Returns:
        The rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a row has another year.
        AmountError: If an amount cell is not an exact amount.
    """
    annex = table[table[STAFF_PART_COLUMN].str.strip() == ANNEX_PART_LABEL]
    t2 = _column_starting_with(table, "EXEC T2 (AE=CP)")
    other_ae = _column_starting_with(table, "EXEC AE Hors T2")
    other_cp = _column_starting_with(table, "EXEC CP Hors T2")
    options = {
        "year": YEAR,
        "source_id": source_id,
        "year_column": _COLUMN["year"],
        "programme_column": _COLUMN["programme"],
        "part_column": STAFF_PART_COLUMN,
        "allowed_parts": {"BA"},
        "title_column": "title",
        **_LABELS,
    }
    rows, labels = [], []
    for title, columns in (
        ("2", {t2: [(STAGE, "AE"), (STAGE, "CP")]}),
        ("1", {other_ae: [(STAGE, "AE")], other_cp: [(STAGE, "CP")]}),
    ):
        for column, targets in columns.items():
            for stage, credit_type in targets:
                got = map_budget_rows(
                    annex.assign(title=title),
                    amount_columns={column: (stage, credit_type)},
                    **options,
                )
                rows.append(got[0])
                labels.append(got[1])
    return (
        pd.concat(rows, ignore_index=True),
        pd.concat(labels, ignore_index=True).drop_duplicates(ignore_index=True),
    )


def _sum(values: Iterable[str]) -> Decimal:
    return sum((parse_amount(value) or Decimal(0) for value in values), Decimal(0))


def ministry_totals(table: pd.DataFrame) -> dict[str, Decimal]:
    """Sum a file by ministry, a check of the files by mission.

    Returns:
        The totals `T1`, `T2` and `other` (titles 1 and 3 to 7).
    """
    totals = {"T1": Decimal(0), "T2": Decimal(0), "other": Decimal(0)}
    for name in table.columns:
        if name[:1] == "T" and name[1:2].isdigit():
            amount = _sum(table[name])
            totals["T2" if name[1] == "2" else "other"] += amount
            if name[1] == "1":
                totals["T1"] += amount
    return totals


def na_title_total(table: pd.DataFrame) -> Decimal:
    """Sum the amounts of the rows of a file by mission whose `Code Titre` is `#N/A`."""
    amount = _column_starting_with(table, "EXEC")
    return _sum(table.loc[table["Code Titre"] == NO_VALUE, amount])


def staff_general_totals(table: pd.DataFrame) -> dict[str, Decimal]:
    """Sum the rows `Budget général` of the staff file: `T2`, `other_AE` and `other_CP`."""
    general = table[table[STAFF_PART_COLUMN].str.strip() == "Budget général"]
    return {
        "T2": _sum(general[_column_starting_with(table, "EXEC T2 (AE=CP)")]),
        "other_AE": _sum(general[_column_starting_with(table, "EXEC AE Hors T2")]),
        "other_CP": _sum(general[_column_starting_with(table, "EXEC CP Hors T2")]),
    }


def staff_rows_off_total(table: pd.DataFrame) -> list[str]:
    """List the rows whose total column is not T2 plus Hors T2, as `<programme> <credit>`."""
    t2 = table[_column_starting_with(table, "EXEC T2 (AE=CP)")]
    off = []
    for credit in ("AE", "CP"):
        other = table[_column_starting_with(table, f"EXEC {credit} Hors T2")]
        total = table[_column_starting_with(table, f"EXEC {credit}\n")]
        for index in table.index:
            if _sum([t2[index], other[index]]) != _sum([total[index]]):
                off.append(f"{table.loc[index, 'Code Programme']} {credit}")
    return off


def loaded_total(rows: pd.DataFrame, title_group: str | None = None) -> Decimal:
    """Sum the `amount_eur` of rows, optionally of one title group, as an exact `Decimal`."""
    if title_group is not None:
        rows = rows[rows["title_group"] == title_group]
    return sum((Decimal(repr(value)) for value in rows["amount_eur"]), Decimal(0))


def check_totals(
    raw_dir: Path, loaded: Mapping[tuple[str, str], pd.DataFrame]
) -> list[tuple[str, Decimal, Decimal]]:
    """Compare the loaded rows with the files that are checks.

    Args:
        raw_dir: The folder of the 13 files of the source.
        loaded: The rows of `state_budget_lines` of each `(part, credit type)`, for BG, CAS
            and CCF (files by mission) and BA (staff file).

    Returns:
        One tuple `(check, expected, found)` for each comparison; it passes when the two
        amounts are equal. The checks are: each file by ministry against the loaded rows, in
        T2 and in other titles; the budget général rows of the staff file against the loaded
        rows; the total columns of the staff file, row by row (expected 0, found the number
        of rows that differ); the `#N/A` rows of the budget général against the T1 total of
        the file by ministry.
    """
    out = []
    for (part, credit), rows in loaded.items():
        if part == "BA":
            continue
        name = MINISTRY_FILE.format(credit=credit, part=part)
        expected = ministry_totals(read_table(raw_dir / name))
        for group in ("T2", "other"):
            out.append((f"{name} {group}", expected[group], loaded_total(rows, group)))
        if part == "BG":
            mission = read_table(raw_dir / MISSION_FILE.format(credit=credit, part=part))
            out.append((f"{name} T1 against #N/A rows", expected["T1"], na_title_total(mission)))
    staff = read_table(raw_dir / STAFF_FILE)
    general = staff_general_totals(staff)
    for credit in ("AE", "CP"):
        bg = loaded[("BG", credit)]
        out.append((f"staff file BG T2 {credit}", general["T2"], loaded_total(bg, "T2")))
        out.append(
            (f"staff file BG other {credit}", general[f"other_{credit}"], loaded_total(bg, "other"))
        )
    out.append(("staff file total columns", Decimal(0), Decimal(len(staff_rows_off_total(staff)))))
    return out
