"""Parsers of the bill (PLF) staff files of 2019 to 2022, one value in ETPT for each programme.

The datasets of the bills of these years give the staff that the government asks for in one
file each: the file `PLF 2019 budget de l’État - décompte des emplois équivalent temps plein
(ETP) par ministère.csv` (by programme, although its title says by ministry),
`PLF_2020_Emplois.csv`, `PLF_2021_emplois.csv` and `PLF_2022_emplois.csv`. Each file has one
row for each programme and one column of ETPT, so they use `voted_staff_one_column.parse_staff_file`
with the stage `bill`. The same datasets give the bill credits of their year, which
`core.tables.bill_sources` reads for `state_budget_lines` and, for each staff file, lists in
`skipped`.

A second kind of bill staff source (another file shape) adds its parser module and its entries
to `core.tables.state_employment.SOURCES`; the totals test finds the sources of the stage
`bill` by their id ending in `-bill`.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from core.sources.manifest import Source
from core.tables.build import naming_file
from core.tables.staff_rows import (
    empty_value_sentence,
    not_loaded_note,
    one_row_sentence,
    source_kind,
)
from core.tables.voted_staff_one_column import StaffFile, parse_staff_file

STAGE = "bill"
FILES: dict[int, StaffFile] = {
    2019: StaffFile(
        "PLF 2019 budget de l’État - décompte des emplois équivalent temps plein (ETP) par "
        "ministère.csv",
        "PHASE",
        "Type de Budget",
        "Code Programme",
        "ETPT PLF 2019",
        "the credit column (title 2, AE=CP), the ministry and mission codes and labels"
        " and the programme label",
        stage=STAGE,
        year_in_phase=True,
    ),
    2020: StaffFile(
        "PLF_2020_Emplois.csv",
        "Exercice",
        "typeBudget",
        "programme",
        "etp",
        "the columns law, ministry and mission",
        stage=STAGE,
    ),
    2021: StaffFile(
        "PLF_2021_emplois.csv",
        "Exercice",
        "typeBudget",
        "programme",
        "ETPT PLF",
        "the columns law, ministry and mission",
        stage=STAGE,
    ),
    2022: StaffFile(
        "PLF_2022_emplois.csv",
        "exercice",
        "typeBudget",
        "programme",
        "etpt",
        "the columns law, ministry and mission",
        stage=STAGE,
    ),
}
#: The manifest id of each year, which is the dataset of the bill credits of that year.
SOURCE_IDS = {year: f"plf-{year}-bill" for year in FILES}
#: The ceiling of authorised jobs of the general budget in the bill of each year, in ETPT, the
#: article of the bill that gives it, and the ceiling of the annex budgets (the sum of the file
#: equals it). Projet de loi de finances, Assemblée nationale, 15th legislature: n° 1255 for
#: 2019, n° 2272 for 2020, n° 3360 for 2021 and n° 4482 for 2022.
CEILINGS = {
    2019: (1_953_310, 11_349, 43),
    2020: (1_939_264, 11_164, 42),
    2021: (1_934_410, 11_138, 37),
    2022: (1_938_620, 11_066, 24),
}
_UNIT = (
    "Unit: {name} The sums of the file, for the general budget and the annex budgets, equal the "
    "ceilings of authorised jobs of article {article} of the bill of {year}, {ceiling:,} and "
    "{annex:,} ETPT, within the rounding of the cells (at most 0.5 ETPT each), so the unit is "
    "ETPT."
)
#: A limit that comes from the file and not from a choice of the project, by year.
SOURCE_LIMITS = {
    2019: (
        " Source limit (Direction du budget, file {file}): the title says by ministry, but the "
        "file has one row for each programme; 126 of its 177 rows have an empty ETPT cell, so "
        "they give no row. The sum for the general budget is 1 ETPT above the ceiling of the "
        "bill, because the cells are rounded."
    ),
    2022: (
        " Source limit (Direction du budget, file {file}): the sum for the general budget is 1 "
        "ETPT above the ceiling of the bill, because the cells are rounded."
    ),
}
_CHANGES = "{head}{one_row} {empty} {unit}{limit}"


def changes(year: int) -> str:
    """Give the change note of the source of the bill staff of a year."""
    layout = FILES[year]
    ceiling, annex, article = CEILINGS[year]
    name = (
        f"the column is named {layout.etpt_column}, not ETPT."
        if "etpt" not in layout.etpt_column.lower()
        else "the column name says ETPT."
    )
    return _CHANGES.format(
        head=not_loaded_note(STAGE, source_kind(False), layout.etpt_column, layout.not_loaded),
        one_row=one_row_sentence("The file"),
        empty=empty_value_sentence("cell"),
        unit=_UNIT.format(name=name, article=article, year=year, ceiling=ceiling, annex=annex),
        limit=SOURCE_LIMITS.get(year, "").format(file=layout.file_name),
    )


def load_staff(source: Source, paths: Mapping[str, Path]) -> pd.DataFrame:
    """Load the bill staff file of a source (`plf-2019-bill` to `plf-2022-bill`).

    Args:
        source: The manifest entry.
        paths: The local files of the entry, by file name.

    Returns:
        The rows of `parse_staff_file`, of the stage `bill`.

    Raises:
        BuildError: If the file lacks a column, or a row has another year, a programme code that
            is not three digits or a staff figure that is not a number. The message names the
            file and, for a row, its line.
    """
    layout = FILES[source.last_year]
    path = paths[layout.file_name]
    with naming_file(path):
        return parse_staff_file(path, layout, source.last_year, source.id)
