"""Parser of the credit annex files of the settlement law, 2023 to 2025 (generation G5).

Each year has `Annexe1` files (budget général) and `Annexe2` files (CAS and CCF), one for AE and
one for CP, with a row for each programme and title group and a column for each stage. The files
have no year column, so the year is the one of the manifest entry, and no file gives a mission
code, only the mission label. The `Annexe1-Etat_AE_CP` file gives the credits of each mission,
which `check_missions` compares with the programmes.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import (
    TOLERANCE_PER_CELL,
    BudgetRowError,
    budget_part_of_programme,
    budget_part_of_value,
    map_budget_rows,
    programme_code_of_cell,
)
from core.parse.decoding import read_table_by_line
from core.parse.numbers import is_scientific, parse_amount, scientific_value
from core.sources.manifest import Source

PARTS = {1: ("BG",), 2: ("CAS", "CCF")}
VOTED_FROM = 2024
STAGES = {
    "LFI": "voted",
    "LFR": "amending_laws",
    "Report_N-1": "carried_over",
    "Mvts_reglementaires": "regulatory_moves",
    "FDC_et_ADP": "funds_attached",
    "Fongibilite_asymetrique": "asymmetric_fungibility",
}
OPENED = {"AE": "Total_AE_Ouvertes", "CP": "Total_CP_Ouverts"}
EXECUTED = {"AE": "AE_Consommees", "CP": "Depenses_constatees"}
TITLES = {"Titre 2 - Dépenses de personnel": "2", "Autres titres - Autres dépenses": "1"}
MISSION_COLUMNS = {
    "AE_Ouvertes": ("AE", OPENED["AE"]),
    "AE_Consommees": ("AE", EXECUTED["AE"]),
    "CP_Ouverts": ("CP", OPENED["CP"]),
    "CP_Consommes": ("CP", EXECUTED["CP"]),
}
_YEAR_IN_NAME = re.compile(r"-(\d{4})\.csv$")
_CODE_TAIL = re.compile(r"\s*-\s*\d{3}\s*$")

CHANGES = (
    "The Annexe1 and Annexe2 files give one row for each year, part, programme, title group, "
    "stage and credit type: Titre gives the title group (title 2 gives T2, the other titles "
    "give other) and each column gives a stage. voted comes from LFI for 2024 and 2025 only; "
    "the LFI of 2023 is a check, because voted 2023 comes from the voted 2023 records. The "
    "columns Modif_Ouvertures, Modif_Annulations and Report_N+1 give no stage. Amounts are "
    "as published."
)


@dataclass(frozen=True)
class Parsed:
    """The rows of one annex file and the totals that hold an approximate amount."""

    rows: dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]
    #: The `(part, credit type, stage)` of each total that holds a cell in scientific notation,
    #: the `voted` stage of 2023 included although it is not loaded.
    not_comparable: frozenset[tuple[str, str, str]]


@dataclass(frozen=True)
class RowDifference:
    """A row or a mission whose sum differs from the published total by more than the tolerance."""

    where: str
    difference: Decimal


@dataclass(frozen=True)
class Check:
    """The result of a check of sums: what it compared, what differs, what it could not compare."""

    compared: int
    largest: Decimal
    different: list[RowDifference]
    not_comparable: list[str]


def read_annex(path: Path, source: Source) -> pd.DataFrame:
    """Read an annex file as a table of text, after a check of the year in its name.

    Args:
        path: The file, for example `Annexe1-Etat_CP-2024.csv`.
        source: The manifest entry; its year is the year of the rows.

    Returns:
        The cells as text, indexed by the line in the file where each row starts (see
        `core.parse.decoding.read_table_by_line`).

    Raises:
        BudgetRowError: If the name does not end with the year of the entry.
    """
    found = _YEAR_IN_NAME.search(path.name)
    if found is None or int(found.group(1)) != source.last_year:
        raise BudgetRowError(f"{source.id}: the name {path.name!r} does not end with the year")
    return read_table_by_line(path)


def _programme_cells(table: pd.DataFrame, reference: pd.DataFrame | None) -> list[str]:
    """Give each `Programme` cell with its code, completing a cell cut before its code.

    A cell with no code takes the one cell of `reference` that has the same mission, ends with
    a code and starts with the same text. A guess would put the amount on another programme, so
    no cell or two cells make it fail.
    """
    cells = []
    for line, mission, cell in zip(table.index, table["Mission"], table["Programme"], strict=True):
        try:
            programme_code_of_cell(cell)
        except BudgetRowError:
            found = set()
            if reference is not None:
                found = {
                    other
                    for name, other in zip(
                        reference["Mission"], reference["Programme"], strict=True
                    )
                    if name == mission
                    and other.startswith(cell.rstrip())
                    and _CODE_TAIL.search(other)
                }
            if len(found) != 1:
                raise BudgetRowError(
                    f"line {line}: {len(found)} cells give the code of {cell!r}, expected one"
                ) from None
            cell = found.pop()
        cells.append(cell)
    return cells


def _lines(table: pd.DataFrame, flags: list[bool]) -> str:
    """Name the lines of the rows that `flags` marks, as `3, 8`."""
    return ", ".join(str(line) for line, flag in zip(table.index, flags, strict=True) if flag)


def _published(text: str) -> str | Decimal:
    """Read a cell in scientific notation as the number that it writes (`1,37322E+11`)."""
    return scientific_value(text) if is_scientific(text) else text


def parse_annex(
    table: pd.DataFrame,
    *,
    annex: int,
    credit: str,
    year: int,
    source_id: str,
    reference: pd.DataFrame | None = None,
) -> Parsed:
    """Turn the rows of an annex file into rows, for each budget part.

    The part of an `Annexe1` row is the code rule (rule 2), and the file holds the budget
    général only. An `Annexe2` row has the part of `Categorie` where the file has the column,
    else the code rule; the two must agree. An empty amount gives no row, `0` and a negative
    amount do.

    Args:
        table: The rows read by `read_annex`, so that an error names the line of the row.
        annex: 1 for the budget général, 2 for the CAS and the CCF.
        credit: `AE` or `CP`; it gives the names of the opened and executed columns.
        year: The year of the manifest entry.
        source_id: The manifest id, named in the errors.
        reference: The CP table of the same annex, which gives the code of a `Programme` cell
            cut before its code in the AE table.

    Returns:
        For each `(part, credit type)`, the rows of `state_budget_lines` and the label frame
        (`mission_code` null), and the totals that are not comparable.

    Raises:
        BudgetRowError: If a column is missing, a code is missing or ambiguous (the message names
            the lines), a part is not
            one that the annex holds, `Categorie` disagrees with the code rule, or a title is
            unknown.
        AmountError: If an amount is not exact and not in scientific notation.
    """
    stages = {c: s for c, s in STAGES.items() if s != "voted" or year >= VOTED_FROM}
    amounts = {**stages, OPENED[credit]: "opened", EXECUTED[credit]: "executed"}
    needed = {"Mission", "Programme", "Titre", *STAGES, *amounts}
    if missing := sorted(needed - set(table.columns)):
        raise BudgetRowError(f"{source_id}: no column {missing}")
    cells = _programme_cells(table, reference)
    codes = [programme_code_of_cell(cell) for cell in cells]
    by_code = [budget_part_of_programme(code) for code in codes]
    parts = by_code
    if "Categorie" in table.columns:
        parts = [budget_part_of_value(value) for value in table["Categorie"]]
        if parts != by_code:
            lines = _lines(table, [p != c for p, c in zip(parts, by_code, strict=True)])
            raise BudgetRowError(
                f"{source_id}: line {lines}: Categorie disagrees with the programme code"
            )
    if unknown := sorted(set(parts) - set(PARTS[annex])):
        lines = _lines(table, [part in unknown for part in parts])
        raise BudgetRowError(f"{source_id}: line {lines}: Annexe{annex} holds the parts {unknown}")
    if unknown := sorted(set(table["Titre"]) - set(TITLES)):
        lines = _lines(table, [title in unknown for title in table["Titre"]])
        raise BudgetRowError(f"{source_id}: line {lines}: unknown Titre {unknown}")
    frame = table.assign(
        year=str(year),
        part=parts,
        programme=codes,
        title=table["Titre"].map(TITLES),
        programme_label=[_CODE_TAIL.sub("", cell).strip() for cell in cells],
        **{column: table[column].map(_published) for column in {*STAGES, *amounts}},
    )
    not_comparable = frozenset(
        (part, credit, stage)
        for column in {*STAGES, *amounts}
        for part, value in zip(parts, table[column], strict=True)
        if is_scientific(value)
        for stage in [{**STAGES, **amounts}[column]]
    )
    rows = {
        (part, credit): map_budget_rows(
            frame[frame["part"] == part],
            year=year,
            source_id=source_id,
            year_column="year",
            programme_column="programme",
            amount_columns={column: (stage, credit) for column, stage in amounts.items()},
            part_column="part",
            allowed_parts={part},
            title_column="title",
            programme_label_column="programme_label",
            mission_label_column="Mission",
            row_name="line",
        )
        for part in PARTS[annex]
    }
    return Parsed(rows, not_comparable)


def _amount(text: str, where: str) -> Decimal:
    amount = parse_amount(text)
    if amount is None:
        raise BudgetRowError(f"{where}: empty amount cell")
    return amount


def check_opened(table: pd.DataFrame, credit: str) -> Check:
    """Check that the opened credits of each row equal the sum of the five stages and the vote.

    The tolerance is 0.50 euro for each cell summed. A row with a cell in scientific notation is
    not comparable and is listed by its line in the file.

    Args:
        table: The rows read by `read_annex`, indexed by the line in the file.
        credit: `AE` or `CP`.

    Returns:
        The number of rows compared, the largest difference, the rows above the tolerance and
        the lines that are not comparable.

    Raises:
        BudgetRowError: If a cell of the check is empty.
        AmountError: If a cell is not an exact amount and not in scientific notation.
    """
    columns = [*STAGES, OPENED[credit]]
    different, off, largest = [], [], Decimal(0)
    for line, cells in zip(
        table.index, zip(*(table[column] for column in columns), strict=True), strict=True
    ):
        where = f"line {line}, {table['Programme'][line].strip()}"
        if any(is_scientific(cell) for cell in cells):
            off.append(where)
            continue
        *stage_cells, total = (_amount(cell, where) for cell in cells)
        gap = total - sum(stage_cells, Decimal(0))
        largest = max(largest, abs(gap))
        if abs(gap) > TOLERANCE_PER_CELL * len(stage_cells):
            different.append(RowDifference(where, gap))
    return Check(len(table) - len(off), largest, different, off)


def check_missions(missions: pd.DataFrame, annex: Mapping[str, pd.DataFrame]) -> Check:
    """Check each mission of `Annexe1-Etat_AE_CP` against the sum of its programme rows.

    Each of the four columns of the mission file is compared with the sum of the matching column
    of the `Annexe1` file of that credit type, over the rows of the mission (found by its
    label). The tolerance is 0.50 euro for each cell summed.

    Args:
        missions: The mission file read by `read_table`.
        annex: The `Annexe1` tables read by `read_annex`, by credit type (`AE`, `CP`).

    Returns:
        The number of mission columns compared, the largest difference, the differences above
        the tolerance, and the missions that are not comparable (a cell in scientific notation)
        or that no row of an `Annexe1` file names.

    Raises:
        AmountError: If a cell is not an exact amount and not in scientific notation.
    """
    different, off, largest, compared = [], [], Decimal(0), 0
    for _, row in missions.iterrows():
        name = row["Mission"]
        for column, (credit, source_column) in MISSION_COLUMNS.items():
            table = annex[credit]
            cells = list(table.loc[table["Mission"] == name, source_column])
            where = f"{name}, {column}"
            if not cells or any(is_scientific(cell) for cell in [*cells, row[column]]):
                off.append(where if cells else f"{where}, no row")
                continue
            gap = sum((_amount(cell, where) for cell in cells), Decimal(0)) - _amount(
                row[column], where
            )
            compared += 1
            largest = max(largest, abs(gap))
            if abs(gap) > TOLERANCE_PER_CELL * len(cells):
                different.append(RowDifference(where, gap))
    return Check(compared, largest, different, off)
