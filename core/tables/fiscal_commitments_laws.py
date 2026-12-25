"""Programming laws of public finances, typed by hand into `fiscal_commitments`.

Six laws set the planned path of the deficit and the debt of general government for several years:
the laws for 2009 to 2012, 2011 to 2014, 2012 to 2017, 2014 to 2019, 2018 to 2022 and 2023 to 2027.
No file gives these paths, so each is typed from the text of its law, one typed file for each,
`core/sources/typed/<source id>/fiscal_commitments.csv` (see the page "Type the rows of a pinned
document", `docs/typed_rows.md`). The indicators are those of the stability programmes
(`core.tables.fiscal_commitments_typed`), so that the marts compare both: `net_lending` and
`gross_debt` of general government, in `pct_gdp`, `net_lending` negative for a deficit.
`commitment_type` is `programming_law`, `document` the title of the manifest entry, `document_date`
the date of the law, and `reference` the article (and the table or the annex) where the law prints
the value. The year before the period of the law, which the law gives as an outturn or an
estimate, has no row; each year of the period named in the title has one, the first year included.
"""

from collections.abc import Mapping
from pathlib import Path

from core.tables.fiscal_commitments_rows import Row, committed_frames, committed_rows
from core.tables.manual import ManualFrame

SOURCE_IDS = (
    "programming-law-2009-2012",
    "programming-law-2011-2014",
    "programming-law-2012-2017",
    "programming-law-2014-2019",
    "programming-law-2018-2022",
    "programming-law-2023-2027",
)


def law_frames() -> tuple[ManualFrame, ...]:
    """Declare the typed file of each law (`Builder.manual_frames`)."""
    return committed_frames(SOURCE_IDS)


def law_rows(files: Mapping[str, list[Path]]) -> list[Row]:
    """Read the committed rows of the six laws as `Row`.

    Args:
        files: The local files of each source, by source id; for a manual source, the committed
            rows that `build` gives.

    Returns:
        The rows of every law, in the order of `SOURCE_IDS`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
    """
    return committed_rows(files, SOURCE_IDS)
