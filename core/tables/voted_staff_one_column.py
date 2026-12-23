"""Parser of the staff files with one row for each programme and one column of ETPT.

The files of 2018 (`LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv`, which also holds the
credits of title 2 and of the other titles) and of 2020 to 2022 (`LFI<year>-Emplois.csv`) give
the ETPT of the voted law in one column. The records of 2019 (`voted-2019-staff`, the export of
a dataset of the Direction du budget) give it in one field with the same meaning, and the same
fields as the columns of the 2018 file, so they use the same row rules: the layout names
`records.json` as its file. `FILES` holds the names of the columns of each year as data, so a
year with the same shape adds one entry. The credit columns of the 2018 file and the credit
fields of the records of 2019 are read by the parsers of the credits, not here. The layout names
the stage, so the executed file of 2017 and the executed records of 2018
(`core.tables.executed_staff`) use the same parser.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.fetch.adapters import RECORDS_FILE
from core.parse.budget_rows import PROGRAMME_CODE
from core.parse.decoding import read_table_by_line
from core.parse.numbers import parse_amount
from core.parse.records import read_records
from core.sources.manifest import Source
from core.tables.build import naming_file
from core.tables.staff_rows import (
    StaffFileError,
    empty_value_sentence,
    not_loaded_note,
    one_row_sentence,
    require_fields,
    source_kind,
    staff_frame,
    staff_row,
)

#: The word that a phase cell of a layout with `year_in_phase` starts with.
BILL_PHASE = "PLF"


@dataclass(frozen=True)
class StaffFile:
    """The layout of one staff file.

    Column names are compared with each run of whitespace joined into one space and none at
    the ends, because the 2018 file has a leading space (` AE HORS T2 LFI 2018`) and the header
    cells of the executed file of 2017 hold line breaks.
    """

    file_name: str
    year_column: str
    budget_column: str
    programme_column: str
    etpt_column: str
    #: The columns that the file holds and that are not loaded, for the change note.
    not_loaded: str
    stage: str = "voted"
    #: Whether the year cell holds a phase and the year (`PLF 2019`): the year is its last word.
    year_in_phase: bool = False

    @property
    def is_records(self) -> bool:
        """Whether the file is the `records.json` export of a portal, with fields as columns."""
        return self.file_name == RECORDS_FILE


FILES: dict[int, StaffFile] = {
    2018: StaffFile(
        "LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv",
        "Année LFI",
        "Type de Budget",
        "Code Programme",
        "ETPT LFI 2018",
        "the credit columns (T2 AE=CP, AE and CP outside title 2, AE and CP in total, which the "
        "credit tables read), the mission and ministry codes and the labels",
    ),
    2019: StaffFile(
        RECORDS_FILE,
        "annee_lfi",
        "type_de_budget",
        "code_programme",
        "etpt_lfi_2019",
        "the five credit fields (title 2 AE=CP, AE and CP outside title 2, AE and CP in total, "
        "which the credit tables read: `lfi-2019-voted` gives those of the general budget, the "
        "special accounts and the loan accounts, and these records those of the annex budgets), "
        "the mission and ministry codes and the labels",
    ),
    **{
        year: StaffFile(
            f"LFI{year}-Emplois.csv",
            "Exercice",
            "typeBudget",
            "programme",
            f"ETPT LFI {year}",
            "the columns of the law, the ministry and the mission",
        )
        for year in (2020, 2021, 2022)
    },
}

_CHANGES = "{head}{one_row} {empty} {unit}{limit}"
_UNIT_CEILING = (
    "Unit: the column name says ETPT, and the sum of the file for the general budget and the "
    "annex budgets equals the ceiling of authorised jobs of the finance law of {year}, "
    "{ceiling:,} ETPT, within the rounding of the cells (at most 0.5 ETPT each)."
)
#: The proof of the unit of a year that its source states, for a year whose sum is not compared
#: here with the ceiling of the finance law.
UNIT_PROOFS = {
    2019: (
        "Unit: the label of the field says ETPT LFI 2019, and the description of the dataset "
        "says \"les plafonds d'emploi en emploi temps plein travaillé (ETPT) du budget de l'Etat "
        "après le vote de loi de finances pour 2019 par le Parlement tels que publiés au "
        'Journal Officiel (décret de répartition)".'
    )
}
#: The ceiling of authorised jobs of the finance law of each year, in ETPT, that the sum of
#: the voted column equals within 0.5 ETPT for each cell (article 57 III of the text adopted
#: n° 65 for 2018, article 96 III of n° 374 for 2020, article 93 III of n° 538 for 2021 and
#: article 56 III of n° 737 for 2022, Assemblée nationale).
LAW_CEILING = {2018: 1_960_333, 2020: 1_943_108, 2021: 1_945_129, 2022: 1_941_470}


#: A limit that comes from the file and not from a choice of the project, by year.
SOURCE_LIMITS = {
    2022: (
        " Source limit (Direction du budget, file LFI2022-Emplois.csv): the file gives ETPT "
        "with two decimals, while the finance law gives whole numbers by ministry; the file "
        "sums to 1,941,469.82, 0.18 below the ceiling."
    ),
    2019: (
        " Source gap (Direction du budget, dataset loi-de-finances-initiale-pour-2019-lfi-2019):"
        " the dataset gives the voted law only, no bill and no amendments."
    ),
}


def changes(year: int) -> str:
    """Give the change note of the source of the voted staff of a year."""
    layout = FILES[year]
    unit = UNIT_PROOFS.get(year) or _UNIT_CEILING.format(year=year, ceiling=LAW_CEILING[year])
    kind = source_kind(layout.is_records)
    return _CHANGES.format(
        head=not_loaded_note(layout.stage, kind, layout.etpt_column, layout.not_loaded),
        one_row=one_row_sentence("The records file" if layout.is_records else "The file"),
        empty=empty_value_sentence("field" if layout.is_records else "cell"),
        unit=unit,
        limit=SOURCE_LIMITS.get(year, ""),
    )


def _etpt(cell: Any, where: str) -> Decimal | None:
    """Give the ETPT of a cell of a file (text) or of a field of the records (`Decimal` or null)."""
    if isinstance(cell, str):
        return parse_amount(cell, where)
    return None if pd.isna(cell) else cell


def _cell_year(cell: Any, layout: StaffFile, where: str) -> Any:
    """Give the year of a year cell: the cell, or the year of its phase (`PLF 2019`).

    Raises:
        StaffFileError: If the layout holds the year in a phase and the cell is not the word
            `PLF` and a year (the message names `where`).
    """
    if layout.year_in_phase and isinstance(cell, str):
        words = cell.split()
        if len(words) != 2 or words[0] != BILL_PHASE or not words[1].isdigit():
            raise StaffFileError(f"{where}: phase {cell!r}, expected {BILL_PHASE} and a year")
        return words[1]
    return cell


def parse_staff_file(path: Path, layout: StaffFile, year: int, source_id: str) -> pd.DataFrame:
    """Parse one staff file, or the records of a source, with one column or field of ETPT.

    Args:
        path: The file, or the `records.json` of a layout that names it.
        layout: Its layout.
        year: The finance-law year that the year column must give.
        source_id: The manifest id, named in the errors.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` (that of the
        layout) and `fte` (a `Decimal`). An empty ETPT cell gives no row.

    Raises:
        StaffFileError: If a column or field of the layout is missing, a phase cell is not `PLF`
            and a year (layout with `year_in_phase`), or a row with an ETPT value gives another
            year, a programme code that is not three digits, or is not of the general or an
            annex budget. The message names the source and the line of a file or the record.
        BudgetRowError: If the budget column of such a row has an unknown value.
        AmountError: If a cell is not an exact amount (the message names the source, the line
            and the column).
        RecordsError: If a field of the records has an exponent or is not an exact amount.
    """
    where = source_id
    wanted = [
        layout.year_column,
        layout.budget_column,
        layout.programme_column,
        layout.etpt_column,
    ]
    if layout.is_records:
        table = read_records(
            path,
            where,
            amount_fields=[layout.etpt_column],
            code_fields=[layout.programme_column],
        )
        require_fields(table, where, wanted)
    else:
        table = read_table_by_line(path)
        table.columns = [" ".join(name.split()) for name in table.columns]
        missing = [name for name in wanted if name not in table.columns]
        if missing:
            raise StaffFileError(f"{where}: no column {missing} in the header")
    place = "record" if layout.is_records else "line"
    rows = []
    for position, row in table.iterrows():
        here = f"{where}: {place} {position}"
        parsed = staff_row(
            here,
            year,
            layout.stage,
            _cell_year(row[layout.year_column], layout, here),
            row[layout.budget_column],
            row[layout.programme_column],
            _etpt(row[layout.etpt_column], f"{here}, column {layout.etpt_column!r}"),
        )
        if parsed is not None and not PROGRAMME_CODE.fullmatch(parsed["programme_code"]):
            raise StaffFileError(
                f"{here}: programme {parsed['programme_code']!r} is not a three-digit code"
            )
        rows.append(parsed)
    return staff_frame(rows)


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the staff file of a source (`voted-2018`, `voted-2019-staff`, `voted-2020` to 2022).

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_file`.

    Raises:
        BuildError: As `naming_file`, for a file (the message starts with the file name).
    """
    layout = FILES[source.last_year]
    path = paths[layout.file_name]
    with naming_file(path):
        return parse_staff_file(path, layout, source.last_year, source.id)
