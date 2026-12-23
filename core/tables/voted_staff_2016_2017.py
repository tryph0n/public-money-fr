"""Parser of the voted 2016 and 2017 staff files by programme (generation G2).

Each finance law has two files, `LFI<year>-ETP-BG-Programme.csv` (budget général) and
`LFI<year>-ETP-BA-Programme.csv` (annex budgets). A file has a preamble that gives the year and
the budget part, and one row for each programme, action and job category with the staff of the
bill (`ETPPLF`), of the amendments (`ETPAMT`) and of the vote (`ETPLF`), and the vote of the year
before (`ETPLF 2015` in 2016). It also has total rows by mission. `core.parse.pivot` reads the
file; the rows come back at the grain of the file, and `core.tables.state_employment` sums them
by programme and stage. The 2016 files are also the only source of voted 2015, from their
column of the year before, because no staff file by programme of the finance law for 2015 is
known.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.parse.budget_rows import exact_cell_amount
from core.parse.numbers import normalise_code
from core.parse.pivot import PivotError, PivotFile, expected_year, read_pivot, year_before_column
from core.sources.manifest import Source
from core.tables.build import naming_file
from core.tables.staff_rows import StaffFileError, vote_problem

PARTS = ("BG", "BA")
FILE_NAME = "LFI{year}-ETP-{part}-Programme.csv"
#: The staff columns of the finance-law year (lower case, as `read_pivot` names them), with
#: their stage. The column of the year before (`etplf 2015`) is not in it: `_year_before_rows`
#: reads it.
STAGE_COLUMNS = {"etpplf": "bill", "etpamt": "amendments", "etplf": "voted"}
#: The ceiling of authorised jobs of the finance law of each year, in ETPT, which the sum of
#: `ETPLF` of the two files equals (article 57 III of the text adopted n° 648 for 2016 and
#: article 50 III of the text adopted n° 865 for 2017, Assemblée nationale).
LAW_CEILING = {2016: 1_919_744, 2017: 1_944_325}
#: The finance-law years whose column of the year before gives the voted staff of that year,
#: because the year has no file of its own.
YEAR_BEFORE_LOADED = (2016,)

_PREVIOUS_LOADED = (
    "The column of the year before (ETPLF 2015) gives voted of 2015, because no staff file by "
    "programme of the finance law for 2015 is known and state_budget_lines makes the same "
    "choice; it has no bill and no amendments, and an empty cell gives no row. It uses the "
    "programme codes of 2016. The column sums 11,609 ETPT for the annex budgets, as in article "
    "54 of the finance law for 2015. Source limit (Direction du budget, file "
    "LFI2016-ETP-BG-Programme.csv): the column sums 1,889,227 ETPT for the budget général, "
    "against 1,889,490 in article 54 of the finance law for 2015 (-263, in the ministries of "
    "Écologie and Intérieur; the cause is not known). "
)
_PREVIOUS_NOT_LOADED = (
    "The column of the year before ({previous}) is not loaded, because {before} is read from "
    "its own file, and the column can differ from it. "
)
_CHANGES = (
    "Project choices: ETPPLF gives bill, ETPAMT gives amendments and ETPLF gives voted. "
    "{previous_note}The total rows of the files (labelled Total) are not loaded, because a sum "
    "would count them twice. The rows of each action and job category are summed by "
    "programme, because the table is by programme. A 0 gives a row of 0 and a row with the "
    "three cells empty gives no row of {year}. The build stops on a row whose bill plus "
    "amendments is not the vote, or with one or two of the three cells empty. Source limit "
    "(Direction du budget, files {files}): the files do not state "
    "the unit of their ETP columns. They are loaded as ETPT, because the sum of ETPLF of the "
    "two files, {ceiling:,}, equals the ceiling of authorised jobs of the finance law of "
    "{year}, which is stated in ETPT."
)


def changes(year: int) -> str:
    """Give the change note of the source of the voted staff of a year (2016 or 2017)."""
    previous_note = _PREVIOUS_LOADED if year in YEAR_BEFORE_LOADED else _PREVIOUS_NOT_LOADED
    return _CHANGES.format(
        previous_note=previous_note.format(previous=f"ETPLF {year - 1}", before=year - 1),
        files=" and ".join(FILE_NAME.format(year=year, part=part) for part in PARTS),
        ceiling=LAW_CEILING[year],
        year=year,
    )


def _place(pivot: PivotFile, line: object, column: str) -> str:
    """Name the file, the line and the column of a cell, for the errors."""
    return f"{pivot.name}: line {line}, column {column!r}"


def _year_before_rows(pivot: PivotFile, source: Source, part: str) -> pd.DataFrame:
    """Read the column `ETPLF <year before>` as the voted staff of the year before."""
    year_before = source.last_year - 1
    expected_year(source, year_before)
    column = year_before_column(pivot, "etplf", source.last_year)
    cells = pivot.rows[column]
    loaded = cells.notna()
    return pd.DataFrame(
        {
            "year": year_before,
            "budget_part": part,
            "programme_code": pivot.rows.loc[loaded, "programme"].map(normalise_code),
            "stage": "voted",
            "fte": [
                exact_cell_amount(cell, _place(pivot, line, column))
                for line, cell in cells[loaded].items()
            ],
        }
    ).reset_index(drop=True)


def parse_staff_file(path: Path, source: Source, part: str) -> pd.DataFrame:
    """Parse one voted staff file of 2016 or 2017.

    Args:
        path: The file.
        source: The manifest entry of the file (`voted-2016` or `voted-2017`); its last year
            is the finance-law year that the preamble must give.
        part: The budget part that the preamble must give, `BG` or `BA`.

    Returns:
        The rows at the grain of the file, with the columns `year`, `budget_part`,
        `programme_code`, `stage` and `fte` (a `Decimal`). A row with the three cells empty
        gives no row of the year of the file. For a source of `YEAR_BEFORE_LOADED`, the rows of
        voted of the year before come too, from the column `ETPLF <year before>` (an empty cell
        gives no row).

    Raises:
        PivotError: As `read_pivot` (wrong year, unknown part, amount in scientific notation,
            a row that is neither a programme nor a total row), the preamble part is not
            `part`, a column of `STAGE_COLUMNS` is missing, a column name comes twice, or the
            column of the year before is missing or of another year (the message names the
            file and the columns found).
        AmountError: If a cell is not an exact amount; the message names the file, the line
            and the column.
        StaffFileError: If the bill plus the amendments differs from the vote in a row, or one
            or two of the three values are empty; the message names the line in the file of
            every such row.
    """
    pivot = read_pivot(path, expected_year(source, source.last_year), drop_totals=True)
    if pivot.budget_part != part:
        raise PivotError(f"{path.name}: budget part {pivot.budget_part!r}, expected {part!r}")
    missing = [name for name in STAGE_COLUMNS if name not in pivot.rows.columns]
    if missing:
        raise PivotError(f"{path.name}: no column {missing} in the header")
    amounts = pd.DataFrame(
        {
            column: [
                exact_cell_amount(cell, _place(pivot, line, column))
                for line, cell in pivot.rows[column].items()
            ]
            for column in STAGE_COLUMNS
        },
        index=pivot.rows.index,
        dtype=object,
    )
    problems = [
        problem
        for line, programme, votes in zip(
            pivot.rows.index,
            pivot.rows["programme"],
            amounts.itertuples(index=False, name=None),
            strict=True,
        )
        if (problem := vote_problem(f"{path.name}: line {line} (programme {programme})", *votes))
    ]
    if problems:
        raise StaffFileError("; ".join(problems))
    long = pd.concat([pivot.rows[["programme"]], amounts], axis=1).melt(
        id_vars=["programme"],
        value_vars=list(STAGE_COLUMNS),
        var_name="stage",
        value_name="fte",
    )
    long = long[long["fte"].notna()]
    rows = pd.DataFrame(
        {
            "year": pivot.year,
            "budget_part": part,
            "programme_code": long["programme"].map(normalise_code),
            "stage": long["stage"].map(STAGE_COLUMNS),
            "fte": long["fte"],
        }
    ).reset_index(drop=True)
    if source.last_year not in YEAR_BEFORE_LOADED:
        return rows
    return pd.concat([rows, _year_before_rows(pivot, source, part)], ignore_index=True)


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the two staff files of a source (`voted-2016` or `voted-2017`) by their title.

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_file` for the budget général and the annex budgets.
    """
    frames = []
    for part in PARTS:
        path = paths[FILE_NAME.format(year=source.last_year, part=part)]
        with naming_file(path):
            frames.append(parse_staff_file(path, source, part))
    return pd.concat(frames, ignore_index=True)
