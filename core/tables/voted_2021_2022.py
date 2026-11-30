"""Parser of the voted 2021 and 2022 credits files (generation G4) into `state_budget_lines` rows.

The sources `voted-2021` and `voted-2022` each hold one credits file with the bill (`PLF`), the
amendments (`AMD`) and the vote (`LFI`) of the finance law, in title 2 (`T2`) and in the other
titles (`HT2`), in AE and in CP, for the four budget parts. The nomenclature and staff files of
the sources are not loaded here.
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import BudgetRowError, map_credit_rows, title_group_of
from core.parse.decoding import read_table
from core.parse.numbers import parse_amount
from core.sources.manifest import Source

logger = logging.getLogger(__name__)

PARTS = ("BG", "CAS", "CCF", "BA")
STAGES = {"plf": "bill", "amd": "amendments", "lfi": "voted"}
GROUPS = {"t2": "2", "ht2": "1"}
CREDITS = ("AE", "CP")

CHANGES = (
    "The credits file gives one row for each year, part, programme, title group, stage and "
    "credit type: the actions, sub-actions and categories of a programme are summed. The title "
    "group comes from the amount column (the T2 columns give T2, the HT2 columns give other), "
    "not from Code Titre. The PLF columns give bill, the AMD columns give amendments and the "
    "LFI columns give voted. A 0 is an amount and a negative amendment is kept. The total "
    "column of the vote is a check of each row and gives no row. Amounts are as published."
)


@dataclass(frozen=True)
class CellDifference:
    """A cell that breaks the row rule, with its place in the file."""

    line: int
    column: str
    expected: Decimal
    found: Decimal


def column_name(name: str) -> str:
    """Give a column name with the case ignored and the spaces collapsed."""
    return " ".join(name.lower().split())


def _amount_column(credit: str, group: str, stage: str) -> str:
    return f"{credit.lower()} {group} {stage}"


def _total_column(credit: str) -> str:
    return f"{credit.lower()} ( t2 + ht2) lfi"


def read_credits(path: Path) -> pd.DataFrame:
    """Read a credits file as text.

    The column names are lower case with the spaces collapsed, the empty lines at the end (only
    separators) are dropped, and the index of each row is its line in the file, counting the
    header as line 1.

    Args:
        path: The credits file (Windows-1252).

    Returns:
        The rows as text.
    """
    table = read_table(path)
    table.columns = [column_name(name) for name in table.columns]
    table.index = pd.RangeIndex(2, len(table) + 2)
    return table[(table != "").any(axis=1)]


def _require(table: pd.DataFrame, names: list[str], source_id: str) -> None:
    missing = [name for name in names if name not in table.columns]
    if missing:
        raise BudgetRowError(f"{source_id}: no column {missing} in the header")


def check_rows(table: pd.DataFrame) -> list[CellDifference]:
    """Check the row rule: the total column and the vote against the other columns.

    The total column must equal the T2 column plus the HT2 column of the vote. In each title
    group and credit type, the vote must equal the bill plus the amendments. The comparison is
    exact: the amounts are whole euros, so a difference of one euro is reported. A row with an
    empty cell is not compared on that credit type.

    Args:
        table: The rows read by `read_credits`.

    Returns:
        Each cell that differs, with its line, in the order of the file.

    Raises:
        BudgetRowError: If a column is missing.
        AmountError: If an amount cell is not an exact amount.
    """
    names = [
        _amount_column(credit, group, stage)
        for credit in CREDITS
        for group in GROUPS
        for stage in STAGES
    ] + [_total_column(credit) for credit in CREDITS]
    _require(table, names, "credits file")
    found = []
    for index, row in table.iterrows():
        line = int(str(index))
        for credit in CREDITS:
            cells = {
                (group, stage): parse_amount(row[_amount_column(credit, group, stage)])
                for group in GROUPS
                for stage in STAGES
            }
            total = parse_amount(row[_total_column(credit)])
            vote_t2, vote_other = cells["t2", "lfi"], cells["ht2", "lfi"]
            if total is not None and vote_t2 is not None and vote_other is not None:
                if total != vote_t2 + vote_other:
                    found.append(
                        CellDifference(line, _total_column(credit), vote_t2 + vote_other, total)
                    )
            for group in GROUPS:
                bill, amendments, voted = (cells[group, stage] for stage in STAGES)
                if bill is None or amendments is None or voted is None:
                    continue
                if bill + amendments != voted:
                    column = _amount_column(credit, group, "lfi")
                    found.append(CellDifference(line, column, bill + amendments, voted))
    return found


def rows_off_code_titre(table: pd.DataFrame) -> list[int]:
    """List the lines whose title group by the amount columns differs from `Code Titre`.

    A row whose `Code Titre` gives title 2 must hold no amount in the HT2 columns, and a row
    whose `Code Titre` gives another title must hold no amount in the T2 columns. A row with
    no `Code Titre` is not compared.

    Args:
        table: The rows read by `read_credits`.

    Returns:
        The lines of the rows that differ.

    Raises:
        BudgetRowError: If a column is missing or a title is not 1 to 7.
        AmountError: If an amount cell is not an exact amount.
    """
    _require(table, ["code titre"], "credits file")
    off = []
    for index, row in table.iterrows():
        group = title_group_of(row["code titre"])
        if group == "unsplit":
            continue
        other = "ht2" if group == "T2" else "t2"
        cells = (
            parse_amount(row[_amount_column(credit, other, stage)])
            for credit in CREDITS
            for stage in STAGES
        )
        if any(cell for cell in cells):
            off.append(int(str(index)))
    return off


def parse_credits(
    table: pd.DataFrame, source: Source
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Turn the credits file into rows, for each budget part and credit type.

    The part is read in `type mission` (`BG`, `CAS`, `CCF` or `BA`) and the title group comes
    from the amount column. Rows of one programme and title group are summed, `0` and a
    negative amount are kept. Each cell that breaks the row rule of `check_rows` is logged as a
    warning and the vote is loaded as published.

    Args:
        table: The rows read by `read_credits`.
        source: The manifest entry (`voted-2021` or `voted-2022`); its year is the year of the
            rows, because the file has no year column.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame.

    Raises:
        BudgetRowError: If a column is missing, a row has an unknown part, or a programme has
            two labels.
        AmountError: If an amount cell is not an exact amount.
    """
    names = [_amount_column(c, g, s) for c in CREDITS for g in GROUPS for s in STAGES]
    _require(table, names, source.id)
    for difference in check_rows(table):
        logger.warning(
            "%s: line %d, %s: expected %s, found %s",
            source.id,
            difference.line,
            difference.column,
            difference.expected,
            difference.found,
        )
    results: dict[tuple[str, str], list[tuple[pd.DataFrame, pd.DataFrame]]] = {}
    for group, title in GROUPS.items():
        frame = table.assign(year=str(source.last_year), title=title)
        for credit in CREDITS:
            for suffix, stage in STAGES.items():
                parsed = map_credit_rows(
                    frame,
                    parts=PARTS,
                    part_column="type mission",
                    amount_columns={_amount_column(credit, group, suffix): (stage, credit)},
                    year=source.last_year,
                    source_id=source.id,
                    year_column="year",
                    programme_column="programme",
                    title_column="title",
                    programme_label_column="libellé programme",
                    mission_code_column="code mission",
                    mission_label_column="mission",
                )
                for key, pair in parsed.items():
                    results.setdefault(key, []).append(pair)
    return {
        key: (
            pd.concat([rows for rows, _ in pairs], ignore_index=True),
            pd.concat([labels for _, labels in pairs], ignore_index=True).drop_duplicates(
                ignore_index=True
            ),
        )
        for key, pairs in results.items()
    }
