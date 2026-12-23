"""Parser of the RAP synthesis workbooks of 2021 to 2025: budget rows, programme labels, staff.

The Direction du budget publishes, for each year, a workbook that gives the executed credits by
mission, programme and action in the sheet `Crédits`: three header rows, then one row for each
item, with the kind of row, the budget part, the code, the label and three blocks of six amount
columns (executed in the previous year, voted, executed in the year of the file). Each block
holds AE title 2, AE other titles, AE total, CP title 2, CP other titles and CP total. Only the
last block is read. The blocks have the same column names, so the block is found by the second
header row, not by a name.

The files come from a site that does not serve them to scripts, so a manual source holds them:
the rows of this parser are extracted on the machine of the owner and committed
(`core.tables.manual`).

The sheet `Emplois` gives the executed staff by programme: three header rows (titles, the names
of the columns, the year of each column), then rows of the kinds `Budget`, `Mission`, `Programme`
and `Catégorie d'emploi`. Only the rows of kind `Programme` give a row, from the column
`Réalisation (5)` (the executed staff of the year of the file); the other kinds are totals or
parts of a programme. The column `Réalisation (2)` restates the previous year. The workbooks of
2023 to 2025 are read for this sheet only. The text cells of the sheet Emplois of 2025 read with a
NUL character after each character, so the NUL characters are removed before any rule applies.
"""

import logging
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.budget_rows import BASIS, BudgetRowError, budget_part_at, is_empty
from core.parse.numbers import normalise_code, to_euros
from core.tables.manual import RowParser
from core.tables.schemas import LABEL_FRAME
from core.tables.staff_rows import StaffFileError, staff_cell_amount, staff_frame, staff_row

logger = logging.getLogger(__name__)

STAGE = "executed"
SHEET = "Crédits"
EMPLOYMENT_SHEET = "Emplois"
#: The column of the executed staff of the year, found by its full name because
#: `Réalisation (2)` has the same name without the number.
EXECUTED_STAFF_COLUMN = "Réalisation (5)"
_STAFF_KINDS = {"Budget", "Mission", "Programme", "Catégorie d'emploi"}
FIRST_DATA_ROW = 3
BLOCK_WIDTH = 6
#: A sum or a total that differs by more than this is a break of the file, in euros.
TOLERANCE = Decimal(1)
_CENT = Decimal("0.01")
_NOISE = Decimal("0.001")
_HEADER_PREFIXES = ("AE Titre 2", "AE Hors", "AE", "CP Titre 2", "CP Hors", "CP")
#: For each credit type, the columns of the block: title 2, other titles, total.
_CREDITS = {"AE": (0, 1, 2), "CP": (3, 4, 5)}
_KINDS = {"Budget", "Mission", "Programme", "Action", "Sous action"}

_COMMON = (
    "Project choice: only the executed block of the year in the sheet Crédits is read, because "
    "voted credits are read from the voted files and the block of the previous year restates "
    "that year in the structure of the next one. Source limit (Direction du budget, "
    "budget.gouv.fr): the site does not serve {file} to scripts, so the owner downloaded it by "
    "hand and the rows and the labels of the programmes are extracted from it and committed; a "
    "new version of the file reaches the table only when the owner downloads it again. Source "
    "limit (Direction du budget, file {file}): the file gives title 2 and other titles only, so "
    "no finer split is possible."
)
_REBUILT_2021 = (
    "Source error (Direction du budget, file RAP_synthese_2021.xls): on 20 rows of budget part "
    "BA, in AE and in CP, title 2 plus other titles differs from the total: the programmes "
    "612, 613, 614, 623 and 624; the actions 612-01, 612-02, 613-01, 613-02, 613-03, 614-01, "
    "614-02, 614-04, 623-01, 623-02, 624-01 and 624-04; the missions XC and XJ; and the total "
    "of the budget part BA. Project choice: the other titles of these rows are rebuilt as the "
    "total less title 2, because the total is right, as the file of 2022 shows (its block of "
    "2021 gives the same totals and the same other titles); programme 613 holds, in AE, "
    "400,144,021.00 euros of other titles in the table, not the 30,312,402,100.00 of the cell."
)
_STAFF_COMMON = (
    "Project choices: the column '{column}' of the sheet Emplois gives executed, for the rows of "
    "kind Programme only, because the rows of kind Budget and Mission are totals and the rows "
    "of kind Catégorie d'emploi sum to their programme. The columns (1) and (4), the transfers "
    "in management, (2), the executed staff of the previous year, and (3), the voted law plus "
    "the amending laws, and the columns after (5) are not loaded, because the table has no "
    "stage for them. Source limit (Direction du budget, file "
    "{file}): the sheet says 'Emplois rémunérés par le programme' and does not state its unit; "
    "it is loaded as ETPT because {unit_proof}{empty} Source limit (Direction du budget, "
    "budget.gouv.fr): the site does not serve {file} to scripts, so the owner downloaded it by "
    "hand and the rows are extracted from it and committed; a new version of the file reaches "
    "the table only when the owner downloads it again."
)


def _empty_note(file: str, programmes: str) -> str:
    return (
        f" Source gap (Direction du budget, file {file}): the cell of column (5) is empty for "
        f"{programmes}; the columns 'Ecart à LFI + LFR après transferts de gestion (5- (3+4)' "
        "and 'Impact des schémas d'emploi (5-4)-(2-1)-(6+7+8)' of the same row, where they hold "
        "a value, give 0 for column (5). Project choice: no row is loaded, because the project "
        "never reads an empty cell as a zero."
    )


def _programmes(codes: tuple[str, ...]) -> str:
    if len(codes) == 1:
        return f"programme {codes[0]}"
    return f"the programmes {', '.join(codes[:-1])} and {codes[-1]}"


@dataclass(frozen=True)
class RapSource:
    """The facts of one RAP synthesis workbook; a new source is one more record in `SOURCES`."""

    year: int
    file: str
    #: Why the sheet `Emplois` is loaded as ETPT, for the staff note.
    unit_proof: str
    #: The programmes of kind `Programme` whose cell of column (5) is empty.
    empty_programmes: tuple[str, ...] = ()
    #: Whether the sheet `Crédits` is read too (2021 and 2022); the later files give staff only.
    credits: bool = False

    @property
    def staff_note(self) -> str:
        """The change note of the staff rows of the source."""
        empty = ""
        if self.empty_programmes:
            empty = _empty_note(self.file, _programmes(self.empty_programmes))
        return _STAFF_COMMON.format(
            column=EXECUTED_STAFF_COLUMN, file=self.file, unit_proof=self.unit_proof, empty=empty
        )

    @property
    def credits_note(self) -> str:
        """The change note of the credit rows of the source."""
        return _COMMON.format(file=self.file)


SOURCES = {
    "rap-synthese-2021": RapSource(
        2021,
        "RAP_synthese_2021.xls",
        (
            "column (2), the executed staff of 2020, equals the ETPT EXEC of "
            "PLR2020-emplois.xls for each of the 50 programmes that both files give with a "
            "value; PLR2020-emplois.xls also lists programmes 112 (0 ETPT) and 192 (899.49 "
            "ETPT), which the sheet does not list."
        ),
        ("352",),
        credits=True,
    ),
    "rap-synthese-2022": RapSource(
        2022,
        "RAP2022_synthese_chiffres.xls",
        (
            "column (2), the executed staff of 2021, equals column (5) of RAP_synthese_2021.xls, "
            "itself loaded as ETPT, for 49 of the 50 programmes that both files give with a "
            "value (programme 214: 26,063.9 against 26,064.9)."
        ),
        credits=True,
    ),
    "rap-synthese-2023": RapSource(
        2023,
        "Copie de RAP_synthese chiffree_2023.xls",
        (
            "column (2), the executed staff of 2022, equals column (5) of "
            "RAP2022_synthese_chiffres.xls, itself loaded as ETPT, for 49 of the 50 programmes "
            "that both files give with a value "
            "(programme 214: 26,589 against 26,590); the annex budgets sum to 10,770.09 in both."
        ),
        ("147",),
    ),
    "rap-synthese-2024": RapSource(
        2024,
        "Synthese chiffree des rapports annuels de performance (RAP) 2024.xls",
        (
            "column (2), the executed staff of 2023, equals column (5) of the file of 2023, itself "
            "loaded as ETPT, for each of the 49 programmes that both files give with a value; the "
            "general budget sums to 1,913,776.25 and the annex budgets to 10,693.72 in both."
        ),
    ),
    "rap-synthese-2025": RapSource(
        2025,
        "RAP_synthese_2025.xls",
        (
            "column (2), the executed staff of 2024, equals column (5) of the file of 2024, itself "
            "loaded as ETPT, for 48 of the 50 programmes that both files give with a value "
            "(programme 206: 5,139 against 5,141; programme 215: 6,413.15 against 6,468)."
        ),
        ("147", "149", "151", "181", "185", "209"),
    ),
}
#: The year of the file of each source whose sheets `Crédits` and `Emplois` are read.
YEARS = {source_id: source.year for source_id, source in SOURCES.items() if source.credits}
#: The year of the file of each source whose sheet `Emplois` is read: the sources of `YEARS`, whose
#: sheet `Crédits` is read too, and the sources of 2023 to 2025, which give staff only.
STAFF_YEARS = {source_id: source.year for source_id, source in SOURCES.items()}
CHANGES = {
    source_id: source.credits_note for source_id, source in SOURCES.items() if source.credits
}
CHANGES["rap-synthese-2021"] = f"{_REBUILT_2021} {CHANGES['rap-synthese-2021']}"
EMPLOYMENT_CHANGES = {source_id: source.staff_note for source_id, source in SOURCES.items()}


def _read_sheet(path: Path, sheet: str) -> pd.DataFrame:
    """Read a sheet of a workbook as the cells that the engine gives, with no header.

    The raw file has no `.xls` extension in the cache, so the engine is named.

    Args:
        path: The workbook.
        sheet: The name of the sheet.

    Returns:
        The cells, header rows included, as objects.
    """
    return pd.read_excel(path, sheet_name=sheet, header=None, dtype=object, engine="calamine")


@dataclass
class Line:
    """One row of the sheet: kind, budget part, code and the six executed amounts."""

    kind: str
    part: str
    code: str
    label: str
    amounts: list[Decimal | None]

    @property
    def name(self) -> str:
        """The code of the row, or its budget part for a `Budget` row."""
        return self.code or self.part


def executed_block(sheet: pd.DataFrame, year: int) -> int:
    """Find the first column of the block executed in the year of the file.

    Args:
        sheet: The cells of the sheet `Crédits`.
        year: The year of the file.

    Returns:
        The column index of the first of the six columns.

    Raises:
        BudgetRowError: If the second header row does not show the three blocks (executed,
            voted, executed), or the third header row does not name the six columns of the
            year.
    """
    labels = [
        (index, str(value).strip())
        for index, value in enumerate(sheet.iloc[1])
        if index >= 4 and not is_empty(value)
    ]
    if (
        len(labels) != 3
        or labels[0][1] != "Consommation"
        or not labels[1][1].startswith("Prévision")
        or labels[2][1] != "Consommation"
    ):
        raise BudgetRowError(
            f"second header row: expected Consommation, Prévision, Consommation, found {labels}"
        )
    start = labels[2][0]
    names = [str(sheet.iat[2, start + i]).strip() for i in range(BLOCK_WIDTH)]
    for name, prefix in zip(names, _HEADER_PREFIXES, strict=True):
        if not (name.startswith(prefix) and name.endswith(str(year))):
            raise BudgetRowError(
                f"third header row: executed block of {year} expected, found {names}"
            )
    return start


def _amount(value: Any, where: str) -> Decimal | None:
    """Read an amount cell as euros and cents.

    The workbook was computed with floats: a cell shows noise after the cents (for example
    `608373092930.0499`), so a float is rounded to the cent, and refused if it is more than a
    thousandth of a euro from a cent.
    """
    if is_empty(value):
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise BudgetRowError(f"{where}: {value!r} is not a number")
    exact = Decimal(repr(value))
    cents = exact.quantize(_CENT)
    if abs(exact - cents) > _NOISE:
        raise BudgetRowError(f"{where}: {value!r} is not an amount in euros and cents")
    return cents


def read_lines(sheet: pd.DataFrame, year: int, source_id: str) -> list[Line]:
    """Read the rows of the sheet with the executed amounts, exact.

    Args:
        sheet: The cells of the sheet `Crédits`.
        year: The year of the file.
        source_id: The manifest id, named in the errors.

    Returns:
        One line for each row after the header rows.

    Raises:
        BudgetRowError: As `executed_block`, or if a row has a kind or a budget part that is not
            known; the message names the source and the row of the sheet.
    """
    start = executed_block(sheet, year)
    lines = []
    for position in range(FIRST_DATA_ROW, len(sheet)):
        row = sheet.iloc[position]
        kind = "" if is_empty(row[0]) else str(row[0]).strip()
        if kind not in _KINDS:
            raise BudgetRowError(f"{source_id}: row {position + 1}: unknown kind {kind!r}")
        lines.append(
            Line(
                kind,
                budget_part_at(row[1], f"{source_id}: row {position + 1}"),
                "" if is_empty(row[2]) else normalise_code(str(row[2])),
                "" if is_empty(row[3]) else str(row[3]).strip(),
                [
                    _amount(row[start + i], f"{source_id}: row {position + 1}")
                    for i in range(BLOCK_WIDTH)
                ],
            )
        )
    return lines


def _zero(value: Decimal | None) -> Decimal:
    return Decimal(0) if value is None else value


def rebuild_other_titles(lines: Sequence[Line]) -> list[str]:
    """Rebuild the other titles of a row that does not add up.

    Where title 2 plus other titles is not the total, the other titles become total less title 2.

    The check is on each row and each credit type, an empty cell counting as 0, with the
    tolerance of 1 euro.

    Args:
        lines: The rows; changed in place.

    Returns:
        A text for each rebuilt row, naming its kind, its code (or budget part) and its credit
        types, in file order.

    Raises:
        BudgetRowError: If a row does not add up and has no total to rebuild from.
    """
    rebuilt = []
    for line in lines:
        credits_fixed = []
        for credit, (t2, other, total) in _CREDITS.items():
            amounts = line.amounts
            if abs(_zero(amounts[t2]) + _zero(amounts[other]) - _zero(amounts[total])) <= TOLERANCE:
                continue
            total_amount = amounts[total]
            if total_amount is None:
                raise BudgetRowError(
                    f"{line.kind} {line.name} {credit}: titles do not add up and the total is empty"
                )
            amounts[other] = total_amount - _zero(amounts[t2])
            credits_fixed.append(credit)
        if credits_fixed:
            rebuilt.append(f"{line.kind} {line.name} ({', '.join(credits_fixed)})")
    return rebuilt


def _sums(children: Sequence[Line]) -> list[Decimal]:
    return [sum((_zero(c.amounts[i]) for c in children), Decimal(0)) for i in range(BLOCK_WIDTH)]


def check_sums(lines: Sequence[Line], source_id: str) -> None:
    """Check the sums of a file: programmes, actions, sub-actions and budget parts.

    Each programme is the sum of its actions, each action that has sub-actions the sum of
    them, each budget part the sum of its programmes.

    The tolerance is 1 euro on each of the six columns; an action with no sub-action is not
    checked.

    Args:
        lines: The rows, after `rebuild_other_titles`.
        source_id: The manifest id, named in the error.

    Raises:
        BudgetRowError: If a sum differs by more than the tolerance; the message names the
            first rows.
    """
    children: dict[tuple[str, str], list[Line]] = defaultdict(list)
    for line in lines:
        if line.kind == "Action":
            children["Programme", line.code.split("-")[0]].append(line)
        elif line.kind == "Sous action":
            children["Action", "-".join(line.code.split("-")[:2])].append(line)
        elif line.kind == "Programme":
            children["Budget", line.part].append(line)
    problems = []
    for line in lines:
        key = (line.kind, line.part if line.kind == "Budget" else line.code)
        if key not in children:
            continue
        for index, total in enumerate(_sums(children[key])):
            if abs(total - _zero(line.amounts[index])) > TOLERANCE:
                problems.append(f"{line.kind} {line.name}, column {index + 1}")
    if problems:
        raise BudgetRowError(
            f"{source_id}: {len(problems)} sums differ by more than 1 euro: "
            f"{', '.join(problems[:5])}"
        )


def rows_of(lines: Sequence[Line], year: int, source_id: str) -> pd.DataFrame:
    """Make the rows of `state_budget_lines` from the `Programme` rows.

    An empty cell gives no row; a negative amount is kept.

    Args:
        lines: The rows, after `rebuild_other_titles`.
        year: The year of the file.
        source_id: The manifest id.

    Returns:
        The rows in the column order of the table.
    """
    records: list[tuple[Any, ...]] = []
    for line in lines:
        if line.kind != "Programme":
            continue
        for credit, columns in _CREDITS.items():
            for group, column in zip(("T2", "other"), columns[:2], strict=True):
                amount = line.amounts[column]
                if amount is not None:
                    records.append(
                        (year, line.part, line.code, group, STAGE, credit, BASIS, amount, source_id)
                    )
    frame = pd.DataFrame(
        records,
        columns=[
            "year",
            "budget_part",
            "programme_code",
            "title_group",
            "stage",
            "credit_type",
            "basis",
            "amount_eur",
            "source_id",
        ],
    )
    frame = frame.astype(
        {"year": "int16", **{c: "string" for c in frame.columns[1:7]}, "source_id": "string"}
    )
    frame["amount_eur"] = pd.Series(
        to_euros(frame["amount_eur"], source_id), index=frame.index, dtype=object
    )
    return frame


def labels_of(lines: Sequence[Line], rows: pd.DataFrame, year: int, source_id: str) -> pd.DataFrame:
    """Make the label frame: the programme label and the mission of each programme of the rows.

    The mission of a `Programme` row is the last `Mission` row above it. A programme with no
    amount, so with no row, gives no label: the nomenclature has one row for each programme of
    the budget rows.

    Args:
        lines: The rows of the sheet.
        rows: The rows of `state_budget_lines` made from them.
        year: The year of the file.
        source_id: The manifest id.

    Returns:
        The label frame, one row for each part and programme of `rows`.

    Raises:
        BudgetRowError: If a programme of `rows` has no `Mission` row above it.
    """
    with_rows = set(zip(rows["budget_part"], rows["programme_code"], strict=True))
    mission: Line | None = None
    records = []
    for line in lines:
        if line.kind == "Mission":
            mission = line
        elif line.kind == "Programme" and (line.part, line.code) in with_rows:
            if mission is None or mission.part != line.part:
                raise BudgetRowError(f"{source_id}: programme {line.code} has no mission above it")
            records.append(
                (year, line.part, line.code, line.label, mission.code, mission.label, source_id)
            )
    frame = pd.DataFrame(records, columns=list(LABEL_FRAME.columns))
    return frame.astype({"year": "int16", **dict.fromkeys(frame.columns[1:], "string")})


def parse_sheet(
    sheet: pd.DataFrame, year: int, source_id: str
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Turn the sheet `Crédits` into the rows of `state_budget_lines` and the label frame.

    Args:
        sheet: The cells of the sheet.
        year: The year of the file.
        source_id: The manifest id.

    Returns:
        The rows, the label frame and the text of each row whose other titles were rebuilt.

    Raises:
        BudgetRowError: As `read_lines`, `rebuild_other_titles`, `check_sums` and `labels_of` (a
            programme with a row and no mission above it).
    """
    lines = read_lines(sheet, year, source_id)
    rebuilt = rebuild_other_titles(lines)
    for row in rebuilt:
        logger.warning("%s: other titles rebuilt as total less title 2: %s", source_id, row)
    check_sums(lines, source_id)
    rows = rows_of(lines, year, source_id)
    return rows, labels_of(lines, rows, year, source_id), rebuilt


def parser(source_id: str) -> RowParser:
    """Return the parser of the rows of one source, for a `ManualFrame`.

    Args:
        source_id: `rap-synthese-2021` or `rap-synthese-2022`.

    Returns:
        A function from the raw file of the source to its rows of `state_budget_lines`.
    """

    def parse(files: list[Path]) -> pd.DataFrame:
        [path] = files
        return parse_sheet(_read_sheet(path, SHEET), YEARS[source_id], source_id)[0]

    return parse


def label_parser(source_id: str) -> RowParser:
    """Return the parser of the label frame of one source, for a `ManualFrame`.

    Args:
        source_id: `rap-synthese-2021` or `rap-synthese-2022`.

    Returns:
        A function from the raw file of the source to its label frame.
    """

    def parse(files: list[Path]) -> pd.DataFrame:
        [path] = files
        return parse_sheet(_read_sheet(path, SHEET), YEARS[source_id], source_id)[1]

    return parse


def _without_nul(value: Any) -> Any:
    """Remove the NUL characters that the reader puts after each character of some text cells."""
    return value.replace("\x00", "") if isinstance(value, str) else value


def parse_employment_sheet(sheet: pd.DataFrame, year: int, source_id: str) -> pd.DataFrame:
    """Turn the sheet `Emplois` into the rows of `state_employment`.

    Args:
        sheet: The cells of the sheet, with no header (`header=None`, `dtype=object`).
        year: The year of the file.
        source_id: The manifest id, named in the errors and written to `source_id`.

    Returns:
        One row for each `Programme` row with a value in `Réalisation (5)`, with the columns
        of `state_employment`.

    Raises:
        StaffFileError: If the column `Réalisation (5)` is not in the second header row exactly
            once, does not hold the year of the file in the third one, or a `Programme` row
            has no code.
        BudgetRowError: If a row has a kind that is not known, a budget part that is not
            known, or a value with an exponent.
    """
    sheet = sheet.map(_without_nul)
    names = [" ".join(str(value).split()) for value in sheet.iloc[1]]
    found = names.count(EXECUTED_STAFF_COLUMN)
    if found != 1:
        raise StaffFileError(
            f"{source_id}: the column {EXECUTED_STAFF_COLUMN!r} is not found once, found {found}"
        )
    column = names.index(EXECUTED_STAFF_COLUMN)
    if str(sheet.iat[2, column]).strip() != str(year):
        raise StaffFileError(
            f"{source_id}: the column {EXECUTED_STAFF_COLUMN!r} is for {sheet.iat[2, column]!r}, "
            f"expected {year}"
        )
    rows = []
    for position in range(FIRST_DATA_ROW, len(sheet)):
        row = sheet.iloc[position]
        kind = "" if is_empty(row[0]) else str(row[0]).strip()
        where = f"{source_id}: row {position + 1}"
        if kind not in _STAFF_KINDS:
            raise BudgetRowError(f"{where}: unknown kind {kind!r}")
        if kind != "Programme":
            continue
        if is_empty(row[2]):
            raise StaffFileError(f"{where}: a Programme row has no code")
        rows.append(
            staff_row(
                where, year, STAGE, year, row[1], row[2], staff_cell_amount(row[column], where)
            )
        )
    frame = staff_frame(rows)
    frame["fte"] = frame["fte"].astype("float64")
    frame = frame.astype(
        {"year": "int16", "budget_part": "string", "programme_code": "string", "stage": "string"}
    )
    frame["source_id"] = pd.Series(source_id, index=frame.index, dtype="string")
    return frame


def employment_parser(source_id: str) -> RowParser:
    """Return the parser of the staff rows of one source, for a `ManualFrame`.

    Args:
        source_id: A key of `STAFF_YEARS`.

    Returns:
        A function from the raw file of the source to its rows of `state_employment`.
    """

    def parse(files: list[Path]) -> pd.DataFrame:
        [path] = files
        sheet = _read_sheet(path, EMPLOYMENT_SHEET)
        return parse_employment_sheet(sheet, STAFF_YEARS[source_id], source_id)

    return parse
