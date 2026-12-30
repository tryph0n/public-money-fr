"""Initial finance laws, typed by hand into `fiscal_commitments`.

The article liminaire of an initial finance law (« loi de finances initiale ») gives the planned
effective balance of general government for the year of the law, in per cent of GDP: the deficit
that the Parliament voted, not the deficit that a plan announced. Organic law 2012-1403 of 17
December 2012 (article 7) asked for it; the first law that has one is the law for 2014. No file
gives it, so each law is typed from its text, one typed file for each,
`core/sources/typed/<source id>/fiscal_commitments.csv` (see the page "Type the rows of a pinned
document", `docs/typed_rows.md`). `commitment_type` is `finance_law`, `indicator` `net_lending`
(negative for a deficit) and `unit` `pct_gdp`, as for the programming laws
(`core.tables.fiscal_commitments_laws`), so that the marts compare them. `target_year` is the year
of the law and `document_date` the date of the law. `reference` is the article liminaire and the
page of the pinned file where it is printed (`art. liminaire, p. 3`). Only the effective balance of
the column of the finance law for its own year is typed: not the structural balance, the other
columns (the outturn and the estimate of earlier years, the forecast of the programming law) or the
amending laws, which have an article liminaire too.
"""

from collections.abc import Mapping
from pathlib import Path

from core.tables.fiscal_commitments_rows import Row, committed_frames, committed_rows
from core.tables.manual import ManualFrame

FIRST_YEAR = 2014
LAST_YEAR = 2026
SOURCE_IDS = tuple(f"finance-law-{year}" for year in range(FIRST_YEAR, LAST_YEAR + 1))


def finance_law_frames() -> tuple[ManualFrame, ...]:
    """Declare the typed file of each law (`Builder.manual_frames`)."""
    return committed_frames(SOURCE_IDS)


def finance_law_rows(files: Mapping[str, list[Path]]) -> list[Row]:
    """Read the committed rows of the finance laws as `Row`.

    Args:
        files: The local files of each source, by source id; for a manual source, the committed
            rows that `build` gives.

    Returns:
        The rows of every law, in the order of `SOURCE_IDS`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
    """
    return committed_rows(files, SOURCE_IDS)
