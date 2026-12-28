"""Documents of `fiscal_commitments` typed by hand: the programmes, the plan and its reports.

The values are typed from the PDF documents, one typed file for each,
`core/sources/typed/<source id>/fiscal_commitments.csv` (see the page "Type the rows of a pinned
document", `docs/typed_rows.md`): the programmes of April 2015 to April 2024, which come after the
last vintage of the Commission file, four older programmes that this file gets wrong (`LEFT_OUT` in
`core.tables.fiscal_commitments_scp`), the plan of October 2024 and its two progress reports.
`reference` gives the page of the PDF file, counted from 1, which is not the number printed on the
page, and the table.

In a programme of 2015 to 2024, each value is the one of the scenario that the government presents
as its own, in the statistical tables that the European code of conduct asks for in an annex:
`real_growth` is line 1 of table 1A (volume of GDP), `net_lending` is line 1 of table 2A (general
government, code B.9, as a share of GDP) and `gross_debt` is line 1 of table 4 (gross debt, as a
share of GDP). The programme of April 2020 has no table 4 and gives the debt of 2020 in the last
line of table 2A (suite).

The four older programmes print other tables, and the values are those of the scenario with the
lower growth where there are two. `docs/methods.md` gives the tables, the scenario and the reason.

The medium-term plan of October 2024 and its progress reports of April 2025 and April 2026 are
typed in the same way, with `commitment_type` `medium_term_plan` (`MEDIUM_TERM_IDS`). Besides the
three indicators they give two of `pct`: `net_primary_expenditure_growth`, the yearly growth of net
primary expenditure that the document plans, and `net_primary_expenditure_growth_council`, the one
that the Council recommended on 21 January 2025, where the document gives it.
`docs/methods.md` says in which table of each document each indicator is read.

The rows are the target years from the year of the document: the column of the year before is the
outturn or the estimate of that year, which `macro_fr` gives, so it is not a target. A cell that
the document marks `N/A` has no row. A fraction that the document prints as a symbol is typed as a
decimal (`1¾` is 1.75). `net_lending` keeps the sign of the Commission file: negative for a deficit.
`document` is the title of the manifest entry, and `document_date` is the first day of the month of
the document.
"""

from collections.abc import Mapping
from pathlib import Path

from core.tables.fiscal_commitments_rows import Row, committed_frames, committed_rows
from core.tables.manual import ManualFrame

PROGRAMME_IDS = (
    "stability-programme-france-2001-01",
    "stability-programme-france-2004-12",
    "stability-programme-france-2006-12",
    "stability-programme-france-2007-11",
    *(f"stability-programme-france-{year}" for year in range(2015, 2025)),
)
MEDIUM_TERM_IDS = (
    "medium-term-plan-france-2024",
    "progress-report-france-2025",
    "progress-report-france-2026",
)
SOURCE_IDS = (*PROGRAMME_IDS, *MEDIUM_TERM_IDS)


def typed_frames() -> tuple[ManualFrame, ...]:
    """Declare the typed file of each programme, plan and report (`Builder.manual_frames`)."""
    return committed_frames(SOURCE_IDS)


def typed_rows(files: Mapping[str, list[Path]]) -> list[Row]:
    """Read the committed rows of the typed documents as `Row`.

    Args:
        files: The local files of each source, by source id.

    Returns:
        The rows of every document, in the order of `SOURCE_IDS`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
    """
    return committed_rows(files, SOURCE_IDS)
