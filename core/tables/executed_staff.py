"""Parsers of the executed staff of 2017 to 2020, one value in ETPT for each programme.

The settlement law (PLR) data of these years gives the executed staff in three shapes: a CSV
file of 2017 (`PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv`, which also holds the credits), the
records export of 2018 (the credits fields are not read) and the workbooks `PLR2019-emplois.xls`
and `PLR2020-emplois.xls`. The CSV file reuses `voted_staff_one_column.parse_staff_file` with
its stage set to `executed`. Every shape returns the rows with the columns `year`,
`budget_part`, `programme_code`, `stage` (`executed`), and `fte` (a `Decimal`); an empty cell
gives no row.
"""

from collections.abc import Callable, Iterable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.budget_rows import budget_part_of_value, exact_cell_amount
from core.parse.numbers import normalise_code
from core.parse.records import read_records
from core.sources.manifest import Source
from core.tables.voted_staff_one_column import PARTS, StaffFile, StaffFileError, parse_staff_file

STAGE = "executed"
CSV_2017 = StaffFile(
    "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv",
    "Année RAP",
    "Type de Budget",
    "Code Programme",
    "EXEC ETPT 2017 RAP 2017",
    "the credit columns (T2 AE=CP, AE and CP outside title 2, AE and CP in total, which the "
    "credit tables read), the mission and ministry codes and the labels",
    stage=STAGE,
)
RECORD_FIELDS_2018 = {
    "year": "annee_rap",
    "budget": "type_de_budget",
    "programme": "code_programme",
    "etpt": "exec_etpt_2018_rap_2018",
}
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
    2018: (
        RECORD_FIELDS_2018["etpt"],
        "the credit fields (T2 AE=CP, AE and CP outside title 2, AE and CP in total), the "
        "ministry and mission codes and the labels",
    ),
    2019: (WORKBOOK_COLUMNS["etpt"], "the columns law, ministry and mission"),
    2020: (WORKBOOK_COLUMNS["etpt"], "the columns law, ministry and mission"),
}
_CHANGES = (
    "Project choices: the {kind} '{column}' gives executed, and {not_loaded} are not loaded, "
    "because the table is by programme and the nomenclature tables hold the codes and labels. "
    "{shape} An empty cell gives no row and a 0 gives a row of 0. Unit: the {kind} name says "
    "ETPT."
)
_SHAPES = {
    2017: "The file has one row for each programme, so nothing is summed. A row of a special "
    "account has no ETPT value, so it gives no row.",
    2018: "The records give one row for each programme, so nothing is summed. A record of a "
    "special account has no ETPT value, so it gives no row.",
    2019: "The sheet has one row for each programme, so nothing is summed.",
    2020: "The sheet has one row for each programme, so nothing is summed.",
}


def changes(year: int) -> str:
    """Give the change note of the source of the executed staff of a year (2017 to 2020)."""
    column, not_loaded = COLUMNS[year]
    return _CHANGES.format(
        kind="field" if year == 2018 else "column",
        column=column,
        not_loaded=not_loaded,
        shape=_SHAPES[year],
    )


def _staff_rows(
    name: str,
    year: int,
    cells: Iterable[tuple[Any, Any, Any, Decimal | None]],
) -> pd.DataFrame:
    """Build the rows of the cells `(year, budget, programme, ETPT)` that have an ETPT value.

    Raises:
        StaffFileError: If a row with a value gives another year or is not of the general or
            an annex budget.
        BudgetRowError: If the budget of such a row has an unknown value.
    """
    rows = []
    for cell_year, budget, programme, etpt in cells:
        if etpt is None:
            continue
        if normalise_code(str(cell_year)) != str(year):
            raise StaffFileError(f"{name}: year {cell_year}, expected {year}")
        part = budget_part_of_value(budget)
        if part not in PARTS:
            raise StaffFileError(f"{name}: budget part {part} with an ETPT value")
        rows.append((year, part, normalise_code(str(programme)), STAGE, etpt))
    return pd.DataFrame(
        rows, columns=["year", "budget_part", "programme_code", "stage", "fte"]
    ).astype({"fte": object})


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
        StaffFileError: If a column is missing, or as `_staff_rows`.
        BudgetRowError: If the budget has an unknown value, or a number has an exponent.
        AmountError: If a text cell is not an exact amount.
    """
    sheet = sheet.rename(columns=lambda column: " ".join(str(column).split()))
    columns = WORKBOOK_COLUMNS
    missing = [column for column in columns.values() if column not in sheet.columns]
    if missing:
        raise StaffFileError(f"{name}: no column {missing} in the header")
    return _staff_rows(
        name,
        year,
        (
            (
                row[columns["year"]],
                row[columns["budget"]],
                row[columns["programme"]],
                exact_cell_amount(row[columns["etpt"]], f"{name}: row {position}"),
            )
            for position, (_, row) in enumerate(sheet.iterrows(), start=2)
        ),
    )


def parse_records(path: Path, source: Source) -> pd.DataFrame:
    """Parse the records export of the executed staff of 2018.

    Args:
        path: The `records.json` file written by the fetcher.
        source: The manifest entry.

    Returns:
        The rows described in the module docstring.

    Raises:
        StaffFileError: If a field is missing, or as `_staff_rows`.
        BudgetRowError: If the budget has an unknown value.
        RecordsError: If a number has an exponent or is not exact.
    """
    fields = RECORD_FIELDS_2018
    table = read_records(
        path,
        source.id,
        amount_fields=[fields["etpt"]],
        code_fields=[fields["programme"]],
    )
    missing = [name for name in fields.values() if name not in table.columns]
    if missing:
        raise StaffFileError(f"{source.id}: no field {missing} in the records")
    return _staff_rows(
        source.id,
        source.last_year,
        zip(
            table[fields["year"]],
            table[fields["budget"]],
            table[fields["programme"]],
            table[fields["etpt"]].map(lambda value: None if pd.isna(value) else value),
            strict=True,
        ),
    )


def _load_csv(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    return parse_staff_file(paths[CSV_2017.file_name], CSV_2017, source.last_year)


def _load_workbook(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    name = WORKBOOK_FILES[source.last_year]
    sheet = pd.read_excel(paths[name], dtype=object, engine="calamine")
    return parse_sheet(sheet, name, source.last_year)


def _load_records(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    return parse_records(paths[RECORDS_FILE], source)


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
