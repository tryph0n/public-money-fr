"""Parser of the voted staff files with one row for each programme and one column of ETPT.

The files of 2018 (`LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv`, which also holds the
credits of title 2 and of the other titles) and of 2020 to 2022 (`LFI<year>-Emplois.csv`) give
the ETPT of the voted law in one column. `FILES` holds the names of the columns of each year
as data, so a year with the same shape adds one entry. The credit columns of the 2018 file are
read by the parsers of the credits, not here.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import budget_part_of_value
from core.parse.decoding import read_table
from core.parse.numbers import normalise_code, parse_amount
from core.sources.manifest import Source


class StaffFileError(ValueError):
    """A staff file does not have the layout that its description says."""


@dataclass(frozen=True)
class StaffFile:
    """The layout of one voted staff file.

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


PARTS = ("BG", "BA")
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

_CHANGES = (
    "Project choices: the column '{column}' gives voted, and {not_loaded} are not loaded, "
    "because the table is by programme and the nomenclature tables hold the codes and labels. "
    "The file has one row for each programme, so nothing is summed. An empty cell gives no "
    "row and a 0 gives a row of 0. Unit: the column "
    "name says ETPT, and the sum of the file for the general budget and the annex budgets "
    "equals the ceiling of authorised jobs of the finance law of {year}, {ceiling:,} ETPT, "
    "within the rounding of the cells (at most 0.5 ETPT each).{limit}"
)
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
    )
}


def changes(year: int) -> str:
    """Give the change note of the source of the voted staff of a year."""
    return _CHANGES.format(
        column=FILES[year].etpt_column,
        not_loaded=FILES[year].not_loaded,
        ceiling=LAW_CEILING[year],
        year=year,
        limit=SOURCE_LIMITS.get(year, ""),
    )


def parse_staff_file(path: Path, layout: StaffFile, year: int) -> pd.DataFrame:
    """Parse one voted staff file with one column of ETPT.

    Args:
        path: The file.
        layout: Its layout.
        year: The finance-law year that the year column must give.

    Returns:
        The rows with the columns `year`, `budget_part`, `programme_code`, `stage` (that of the
        layout) and `fte` (a `Decimal`). An empty ETPT cell gives no row.

    Raises:
        StaffFileError: If a column of the layout is missing, the year column gives another
            year, or a row with an ETPT value is not of the general or an annex budget.
        BudgetRowError: If the budget column of such a row has an unknown value.
        AmountError: If a cell is not an exact amount (as in `parse_amount`).
    """
    table = read_table(path)
    table.columns = [" ".join(name.split()) for name in table.columns]
    wanted = [
        layout.year_column,
        layout.budget_column,
        layout.programme_column,
        layout.etpt_column,
    ]
    missing = [name for name in wanted if name not in table.columns]
    if missing:
        raise StaffFileError(f"{path.name}: no column {missing} in the header")
    table = table[table[layout.etpt_column].map(parse_amount).notna()]
    years = set(table[layout.year_column].str.strip())
    if years != {str(year)}:
        raise StaffFileError(f"{path.name}: year column gives {sorted(years)}, expected {year}")
    parts = table[layout.budget_column].map(budget_part_of_value)
    unknown = sorted(set(parts) - set(PARTS))
    if unknown:
        raise StaffFileError(f"{path.name}: budget part {unknown} with an ETPT value")
    return pd.DataFrame(
        {
            "year": year,
            "budget_part": parts,
            "programme_code": table[layout.programme_column].map(normalise_code),
            "stage": layout.stage,
            "fte": table[layout.etpt_column].map(parse_amount),
        }
    ).reset_index(drop=True)


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the staff file of a source (`voted-2018`, `voted-2020` to `voted-2022`).

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_file`.
    """
    layout = FILES[source.last_year]
    return parse_staff_file(paths[layout.file_name], layout, source.last_year)
