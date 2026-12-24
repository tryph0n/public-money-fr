"""Documents of `fiscal_commitments` typed by hand: the programmes, the plan and its reports.

No file gives these vintages, so the values are typed from the thirteen PDF documents (ten
stability programmes of April 2015 to April 2024, the plan of October 2024 and two progress
reports), one typed file for each, `core/sources/typed/<source id>/fiscal_commitments.csv` (see the
page "Type the rows of a pinned document", `docs/typed_rows.md`). In a programme, each value is the
one of the scenario that the government presents as its own, in the statistical tables that the
European code of conduct asks for in an annex: `real_growth` is line 1 of table 1A (volume of
GDP), `net_lending` is line 1 of table 2A (general government, code B.9, as a share of GDP)
and `gross_debt` is line 1 of table 4 (gross debt, as a share of GDP). The programme of April 2020
has no table 4 and gives the debt of 2020 in the last line of table 2A (suite). `reference` gives
the page of the PDF file, counted from 1, which is not the number printed on the page, and the
table.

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

from core.tables.fiscal_commitments_rows import Row
from core.tables.manual import ManualFrame, read_rows, rows_file_name, typed_frame

TABLE = "fiscal_commitments"
PROGRAMME_IDS = tuple(f"stability-programme-france-{year}" for year in range(2015, 2025))
MEDIUM_TERM_IDS = (
    "medium-term-plan-france-2024",
    "progress-report-france-2025",
    "progress-report-france-2026",
)
SOURCE_IDS = (*PROGRAMME_IDS, *MEDIUM_TERM_IDS)
PLACE_COLUMN = "reference"


def committed_frames(source_ids: tuple[str, ...]) -> tuple[ManualFrame, ...]:
    """Declare the typed file of each document of `source_ids` (`Builder.manual_frames`)."""
    return tuple(typed_frame(source_id, TABLE, PLACE_COLUMN) for source_id in source_ids)


def committed_rows(files: Mapping[str, list[Path]], source_ids: tuple[str, ...]) -> list[Row]:
    """Read the committed rows of typed documents as `Row`.

    Args:
        files: The local files of each source, by source id; for a manual source, the committed
            rows that `build` gives.
        source_ids: The documents to read.

    Returns:
        The rows of every document, in the order of `source_ids`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
    """
    rows: list[Row] = []
    for source_id in source_ids:
        (path,) = [p for p in files[source_id] if p.name == rows_file_name(TABLE)]
        frame = read_rows(path, TABLE)
        rows.extend(Row(*record) for record in frame[list(Row._fields)].itertuples(index=False))
    return rows


def typed_frames() -> tuple[ManualFrame, ...]:
    """Declare the typed file of each programme, plan and report (`Builder.manual_frames`)."""
    return committed_frames(SOURCE_IDS)


def typed_rows(files: Mapping[str, list[Path]]) -> list[Row]:
    """Read the committed rows of the thirteen documents as `Row`.

    Args:
        files: The local files of each source, by source id.

    Returns:
        The rows of every document, in the order of `SOURCE_IDS`.

    Raises:
        ManualRowsError: If a committed file is for another table or a cell does not convert.
    """
    return committed_rows(files, SOURCE_IDS)
