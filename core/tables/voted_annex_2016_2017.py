"""Parser of the voted 2016 and 2017 annex budget files (generation G2).

Each finance law has one file of the annex budgets, `LFI<year>-T2_HT2-BA-Programme.csv`, with a
preamble that gives the year and the part `Budgets annexes`, and one row for each programme
with the credits of title 2 and of the other titles, in AE and in CP, and their totals. The
column `Ministère` is not loaded. `core.parse.pivot` reads the file and
`core.parse.budget_rows.map_annex_rows` maps the rows.
"""

from pathlib import Path

import pandas as pd

from core.parse.pivot import expected_year
from core.sources.manifest import Source
from core.tables.annex import parse_annex_file

CHANGES = (
    "The files give one row for each programme with the credits of title 2 and of the other "
    "titles, in AE and in CP. Each row gives T2 from AE Titre 2 and CP Titre 2, and other from "
    "AE Autres titres and CP Autres titres; all are voted. Total AE and Total CP are not loaded: "
    "each row is checked against the sum of its two columns, and a difference fails. A 0 gives a "
    "row of 0 and an empty cell gives no row. The column Ministère is not loaded. Amounts are "
    "as published."
)


def parse_voted_annex_file(path: Path, source: Source) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Parse the annex budget file of the voted 2016 or 2017.

    Args:
        path: The file.
        source: The manifest entry of the file (`voted-2016` or `voted-2017`); its last year
            is the finance-law year that the preamble must give (the entry of 2016 also
            covers 2015, which this file does not hold).

    Returns:
        The rows of `state_budget_lines` (stage `voted`, part `BA`) and the label frame.

    Raises:
        PivotError: As `parse_annex_file`.
        BudgetRowError: As `parse_annex_file`.
        AmountError: If a cell is not an exact amount.
    """
    return parse_annex_file(
        path, source, year=expected_year(source, source.last_year), stage="voted"
    )
