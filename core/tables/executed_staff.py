"""Parsers of the executed staff of 2017 to 2020, one value in ETPT for each programme.

The settlement law (PLR) data of these years gives the executed staff in three shapes: a CSV
file of 2017 (`PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv`, which also holds the credits), the
records export of 2018 (its credit fields are read by the credit tables, not here) and the
workbooks `PLR2019-emplois.xls` and `PLR2020-emplois.xls`. The CSV file and the records reuse
`staff_file.parse_staff_file` with their stage set to `executed`. Every shape
returns the rows with the columns `year`, `budget_part`, `programme_code`, `stage`
(`executed`), and `fte` (a `Decimal`); an empty cell gives no row.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.markdown import join_spaces
from core.parse.workbook import read_sheet
from core.sources.manifest import Source
from core.tables.build import naming_file
from core.tables.execution_2017 import STAFF_FILE
from core.tables.staff_file import StaffFile, parse_staff_file
from core.tables.staff_rows import (
    StaffFileError,
    empty_value_sentence,
    not_loaded_note,
    one_row_sentence,
    source_kind,
    staff_cell_amount,
    staff_frame,
    staff_row,
)

STAGE = "executed"
CSV_2017 = StaffFile(
    STAFF_FILE,
    "Année RAP",
    "Type de Budget",
    "Code Programme",
    "EXEC ETPT 2017 RAP 2017",
    "the credit columns (T2 AE=CP, AE and CP outside title 2, AE and CP in total, which the "
    "credit tables read), the mission and ministry codes and the labels",
    stage=STAGE,
)
RECORDS_2018 = StaffFile(
    RECORDS_FILE,
    "annee_rap",
    "type_de_budget",
    "code_programme",
    "exec_etpt_2018_rap_2018",
    "the credit fields (T2 AE=CP, AE and CP outside title 2, AE and CP in total), the "
    "ministry and mission codes and the labels",
    stage=STAGE,
)
WORKBOOK_FILES = {2019: "PLR2019-emplois.xls", 2020: "PLR2020-emplois.xls"}
WORKBOOK_COLUMNS = {
    "year": "exercice",
    "budget": "typeBudget",
    "programme": "programme",
    "etpt": "ETPT EXEC",
}
#: The column or field of the executed staff and what the change note says is not loaded.
COLUMNS = {
    2017: (CSV_2017.etpt_column, CSV_2017.not_loaded),
    2018: (RECORDS_2018.etpt_column, RECORDS_2018.not_loaded),
    2019: (WORKBOOK_COLUMNS["etpt"], "the columns law, ministry and mission"),
    2020: (WORKBOOK_COLUMNS["etpt"], "the columns law, ministry and mission"),
}
_CHANGES = "{head}{one_row} {detail} {empty} Unit: the {kind} name says ETPT."
_SHEET_DETAIL = (
    "A float cell is read with 15 significant digits, the precision that a spreadsheet shows "
    "(the workbook of 2020 holds for example 4113.8099999999995 for 4113.81)."
)
#: The subject and verb of the sentence on one row for each programme, and what follows it, by year.
_SHAPES = {
    2017: (
        "The file",
        "has",
        "It gives the general budget and the annex budgets only, and a programme with no staff "
        "has an empty cell.",
    ),
    2018: (
        "The records",
        "have",
        "A programme with no staff, and each programme of a special account or a loan account, "
        "has no value.",
    ),
    2019: ("The sheet", "has", _SHEET_DETAIL),
    2020: ("The sheet", "has", _SHEET_DETAIL),
}
_LAYOUTS = {2017: CSV_2017, 2018: RECORDS_2018}


def changes(year: int) -> str:
    """Give the change note of the source of the executed staff of a year (2017 to 2020)."""
    column, not_loaded = COLUMNS[year]
    layout = _LAYOUTS.get(year)
    kind = source_kind(layout is not None and layout.is_records)
    subject, verb, detail = _SHAPES[year]
    return _CHANGES.format(
        head=not_loaded_note(STAGE, kind, column, not_loaded),
        one_row=one_row_sentence(subject, verb),
        detail=detail,
        empty=empty_value_sentence("cell"),
        kind=kind,
    )


def parse_sheet(sheet: pd.DataFrame, name: str, year: int) -> pd.DataFrame:
    """Turn the cells of a staff workbook into rows.

    Args:
        sheet: The first sheet as the engine returns it (`dtype=object`), the header on the
            first row.
        name: The file name, named in the errors.
        year: The year that the column `exercice` must give.

    Returns:
        The rows described in the module docstring.

    Raises:
        StaffFileError: If a column is missing, or as `staff_row`; the message names the file
            and the row of the sheet.
        BudgetRowError: If the budget has an unknown value, a programme code is not three
            digits, or a number has an exponent.
        AmountError: If a text cell is not an exact amount; the message names the file, the
            row and the column.
    """
    sheet = sheet.rename(columns=lambda column: join_spaces(str(column)))
    columns = WORKBOOK_COLUMNS
    etpt = columns["etpt"]
    missing = [column for column in columns.values() if column not in sheet.columns]
    if missing:
        raise StaffFileError(f"{name}: no column {missing} in the header")
    return staff_frame(
        staff_row(
            f"{name}: row {position}",
            year,
            STAGE,
            row[columns["year"]],
            row[columns["budget"]],
            row[columns["programme"]],
            staff_cell_amount(row[columns["etpt"]], f"{name}: row {position}, column {etpt!r}"),
        )
        for position, (_, row) in enumerate(sheet.iterrows(), start=2)
    )


def _load_csv(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    path = paths[CSV_2017.file_name]
    with naming_file(path):
        return parse_staff_file(path, CSV_2017, source.last_year, source.id)


def _load_workbook(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    name = WORKBOOK_FILES[source.last_year]
    with naming_file(paths[name]):
        sheet = read_sheet(paths[name])
        return parse_sheet(sheet, name, source.last_year)


def _load_records(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    path = paths[RECORDS_FILE]
    with naming_file(path):
        return parse_staff_file(path, RECORDS_2018, source.last_year, source.id)


LOADERS: dict[int, Callable[[Source, Mapping[str, Path]], pd.DataFrame]] = {
    2017: _load_csv,
    2018: _load_records,
    2019: _load_workbook,
    2020: _load_workbook,
}


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the staff file of a source (`execution-2017` to `execution-2020`).

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of the parser of the shape of its year.
    """
    return LOADERS[source.last_year](source, paths)
