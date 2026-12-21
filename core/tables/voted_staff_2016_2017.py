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

import re
from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.parse.numbers import normalise_code, parse_amount
from core.parse.pivot import PivotError, PivotFile, expected_year, read_pivot
from core.sources.manifest import Source
from core.tables.staff_rows import StaffFileError, vote_problem

PARTS = ("BG", "BA")
FILE_NAME = "LFI{year}-ETP-{part}-Programme.csv"
#: The staff columns of the finance-law year (lower case, as `read_pivot` names them), with
#: their stage. The column of the year before (`etplf 2015`) is not in it: `_year_before_rows`
#: reads it.
STAGE_COLUMNS = {"etpplf": "bill", "etpamt": "amendments", "etplf": "voted"}
_VOTED_OF_YEAR = re.compile(r"etplf (\d{4})")
#: The ceiling of authorised jobs of the finance law of each year, in ETPT, which the sum of
#: `ETPLF` of the two files equals (article 57 III of the text adopted n° 648 for 2016 and
#: article 50 III of the text adopted n° 865 for 2017, Assemblée nationale).
LAW_CEILING = {2016: 1_919_744, 2017: 1_944_325}
#: The finance-law years whose column of the year before gives the voted staff of that year,
#: because the year has no file of its own.
YEAR_BEFORE_LOADED = (2016,)

_PREVIOUS_LOADED = (
    "The column of the year before ({previous}) gives voted of {before}, because no staff file "
    "by programme of the finance law for {before} is known and state_budget_lines makes the "
    "same choice; it has no bill and no amendments, and an empty cell gives no row. It uses "
    "the programme codes of {year}. Source gap (Direction du budget, file {before_file}): the "
    "column sums 1,889,227 ETPT for the budget général, against 1,889,490 in article 54 of the "
    "finance law for {before} (-263, in the ministries of Écologie and Intérieur; the cause is "
    "not known), and 11,609 for the annex budgets, as in the law. "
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
    "three cells empty gives no row. The build stops on a row whose bill plus amendments is "
    "not the vote, or with one or two of the three cells empty. Source limit (Direction du "
    "budget, files {files}): the files do not state "
    "the unit of their ETP columns. They are loaded as ETPT, because the sum of ETPLF of the "
    "two files, {ceiling:,}, equals the ceiling of authorised jobs of the finance law of "
    "{year}, which is stated in ETPT."
)


def changes(year: int) -> str:
    """Give the change note of the source of the voted staff of a year (2016 or 2017)."""
    before_file = FILE_NAME.format(year=year, part="BG")
    previous_note = _PREVIOUS_LOADED if year in YEAR_BEFORE_LOADED else _PREVIOUS_NOT_LOADED
    return _CHANGES.format(
        previous_note=previous_note.format(
            previous=f"ETPLF {year - 1}", before=year - 1, year=year, before_file=before_file
        ),
        files=" and ".join(FILE_NAME.format(year=year, part=part) for part in PARTS),
        ceiling=LAW_CEILING[year],
        year=year,
    )


def _year_before_rows(pivot: PivotFile, path: Path, source: Source, part: str) -> pd.DataFrame:
    """Read the column `ETPLF <year before>` as the voted staff of the year before."""
    year_before = source.last_year - 1
    expected_year(source, year_before)
    found = [name for name in pivot.rows.columns if _VOTED_OF_YEAR.fullmatch(name)]
    if len(found) != 1 or found[0] != f"etplf {year_before}":
        raise PivotError(
            f"{path.name}: expected one column 'ETPLF {year_before}', found "
            f"{[name.upper() for name in found] or 'none'}"
        )
    cells = pivot.rows[found[0]]
    loaded = cells.notna()
    return pd.DataFrame(
        {
            "year": year_before,
            "budget_part": part,
            "programme_code": pivot.rows.loc[loaded, "programme"].map(normalise_code),
            "stage": "voted",
            "fte": cells[loaded].map(parse_amount),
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
        gives no row. For a source of `YEAR_BEFORE_LOADED`, the rows of voted of the year before
        come too, from the column `ETPLF <year before>` (an empty cell gives no row).

    Raises:
        PivotError: As `read_pivot` (wrong year, unknown part, amount in scientific notation,
            a row that is neither a programme nor a total row), the preamble part is not
            `part`, a column of `STAGE_COLUMNS` is missing, or the column of the year before is
            missing, twice or of another year (the message names the file and the columns found).
        AmountError: If a cell is not an exact amount.
        StaffFileError: If the bill plus the amendments differs from the vote in a row, or one
            or two of the three values are empty; the message names every such row.
    """
    pivot = read_pivot(path, expected_year(source, source.last_year), drop_totals=True)
    if pivot.budget_part != part:
        raise PivotError(f"{path.name}: budget part {pivot.budget_part!r}, expected {part!r}")
    missing = [name for name in STAGE_COLUMNS if name not in pivot.rows.columns]
    if missing:
        raise PivotError(f"{path.name}: no column {missing} in the header")
    amounts = pivot.rows[list(STAGE_COLUMNS)].map(
        lambda cell: None if pd.isna(cell) else parse_amount(cell)
    )
    problems = [
        problem
        for position, programme in enumerate(pivot.rows["programme"], start=1)
        if (
            problem := vote_problem(
                f"{path.name}: data row {position}, total rows not counted (programme {programme})",
                *amounts.iloc[position - 1],
            )
        )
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
    return pd.concat([rows, _year_before_rows(pivot, path, source, part)], ignore_index=True)


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the two staff files of a source (`voted-2016` or `voted-2017`) by their title.

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_file` for the budget général and the annex budgets.
    """
    return pd.concat(
        [
            parse_staff_file(
                paths[FILE_NAME.format(year=source.last_year, part=part)], source, part
            )
            for part in PARTS
        ],
        ignore_index=True,
    )
