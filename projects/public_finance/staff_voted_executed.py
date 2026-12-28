"""Builder of `staff_voted_executed`: the staff that the finance law voted and the State used.

Test 1 of project 2 also compares the staff, in full-time equivalents worked over the year (ETPT),
as it compares the amounts (`docs/test_1_vote_and_execution.md`). The table has one row for each
year, budget part and programme that has the stage `voted` or the stage `executed` in
`state_employment`, with the `mission_family` of the programme from `nomenclature`. It reads those
two tables of the same build, no raw file. The stages `bill` and `amendments` are left out: the
test compares what Parliament voted with what the State used.

Rules, each with its reason:

- The gap, its percent and the reasons of a missing gap are those of the spending mart
  (`gaps.add_gaps`), so that the two marts say the same thing in the same
  words. A missing figure is missing, never zero.
- The voted and the executed files cover different years (`docs/staff_sources.md`): 2011 to 2016
  have a voted file only, 2017 to 2023 have both, 2024 and 2025 have an executed file only. The
  rule reads the rows of the stage and the year, not a list of years, so a new file changes
  nothing here.
- A figure by programme is not the ceiling of jobs that the finance law votes for the general
  budget and for the annex budgets (`docs/staff_sources.md`, "Check of the staff totals"): the
  law gives whole numbers by ministry, the files give decimals by programme.
"""

from collections.abc import Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables import bill_staff
from core.tables.build import Builder, TableRef
from core.tables.schemas import BUDGET_PARTS, MISSION_CODE_PATTERN, PROGRAMME_CODE_PATTERN
from core.tables.state_employment import SOURCES as EMPLOYMENT_SOURCES
from projects.public_finance.gaps import PROGRAMME_KEY, REASONS, add_gaps, add_labels, text_column
from projects.public_finance.mart_limits import five_more_years
from projects.public_finance.spending_voted_executed import NOMENCLATURE

TABLE = "staff_voted_executed"
DATASET = "finance"
STATE_EMPLOYMENT = TableRef("core", "state_employment")
#: The sources of `state_employment` that the mart uses: all but the files of the bill.
STAFF_SOURCES = tuple(
    source_id for source_id in EMPLOYMENT_SOURCES if source_id not in bill_staff.SOURCE_IDS.values()
)
#: The sources of `nomenclature` that name the programmes of the mart, or give their label or
#: their mission: the files of the State budget, the lists of missions, then the finance laws, which
#: label the programmes that no file of the year labels (none of 2015 has staff).
PROGRAMME_SOURCES = (
    "execution-2011-bg-ae",
    "execution-2012-ae",
    "execution-2013",
    "execution-2014",
    "plr-2015-execution",
    "execution-2016",
    "execution-2017",
    "execution-2018-msn",
    "execution-2018-staff",
    "execution-2019",
    "execution-2020",
    "rap-synthese-2021",
    "rap-synthese-2022",
    "execution-2023",
    "plrg-2024-execution",
    "execution-2025",
    "voted-2012-ba",
    "voted-2013-ba",
    "voted-2014-ba",
    "voted-2016",
    "voted-2017",
    "voted-2023-credits",
    "plf-2015-bill",
    "plf-2024-bill",
    "plf-2025-bill",
    "nomenclature-2011",
    "nomenclature-2012",
    "finance-law-2012",
    "finance-law-2013",
    "finance-law-2014",
    "finance-law-2016",
    "finance-law-2017",
)
STAGES = ("voted", "executed")
KEY = PROGRAMME_KEY
#: The rule of 2010 of the spending mart does not apply: no staff file gives voted 2010.
REASON_CODES = tuple(reason for reason in REASONS if reason != "voted_2010")


SCHEMA = pa.DataFrameSchema(
    {
        "year": pa.Column("int16", description="Year of the finance law and of the execution."),
        "budget_part": pa.Column(
            "string",
            pa.Check.isin([part for part in BUDGET_PARTS if part in ("BG", "BA")]),
            description="Budget part: BG or BA (`state_employment` loads no other).",
        ),
        "programme_code": text_column(
            "Programme code, three digits, kept as published.", pattern=PROGRAMME_CODE_PATTERN
        ),
        "programme_label": text_column("Programme label of the year, from `nomenclature`."),
        "mission_code": text_column(
            "Mission code of the year, from `nomenclature`; null where it gives none.",
            nullable=True,
            pattern=MISSION_CODE_PATTERN,
        ),
        "mission_label": text_column(
            "Mission label of the year, from `nomenclature`; null where it gives none.",
            nullable=True,
        ),
        "mission_family": text_column(
            "Stable group of missions, from `nomenclature`: a renamed mission keeps it."
        ),
        "voted": pa.Column(
            "float64",
            nullable=True,
            description="Staff of the finance law (stage `voted`), ETPT, for the programme; "
            "not the ceiling of jobs that the law votes by budget part. Null where "
            "`state_employment` has no row.",
        ),
        "executed": pa.Column(
            "float64",
            nullable=True,
            description="Staff of the settlement (stage `executed`), ETPT, for the programme; "
            "null where `state_employment` has no row.",
        ),
        "gap_fte": pa.Column(
            "float64",
            nullable=True,
            description="`executed` minus `voted`, ETPT; null where one is missing.",
        ),
        "gap_pct": pa.Column(
            "float64",
            nullable=True,
            description="`gap_fte` divided by the absolute `voted`, in per cent; null where "
            "`gap_fte` is null or `voted` is zero.",
        ),
        "no_gap_reason": pa.Column(
            "string",
            pa.Check.isin(list(REASON_CODES)),
            nullable=True,
            description="Why `gap_pct` is null (and `gap_fte` too, except for `voted_zero`): "
            "`no_voted_part` or `no_executed_part` (no programme of the budget part has a row "
            "of the stage in the year: the files do not cover it), `no_voted_row` or "
            "`no_executed_row` (other programmes of the part have one), `voted_zero`; null "
            "where both gaps are given.",
        ),
        "voted_source_id": text_column(
            "Manifest id of the file of the voted staff.", nullable=True
        ),
        "executed_source_id": text_column(
            "Manifest id of the file of the executed staff.", nullable=True
        ),
    },
    strict=True,
    name=TABLE,
)


def staff(employment: pd.DataFrame, nomenclature: pd.DataFrame) -> pd.DataFrame:
    """Build the rows of `staff_voted_executed`.

    Args:
        employment: The frame of `state_employment`.
        nomenclature: The frame of `nomenclature`.

    Returns:
        The rows of the mart, sorted by its key.

    Raises:
        ValueError: If a programme of the staff has no row in `nomenclature` for its year and
            budget part.
    """
    rows = employment[employment["stage"].isin(STAGES)]
    fte = rows.pivot(index=list(KEY), columns="stage", values="fte").reindex(columns=list(STAGES))
    ids = rows.pivot(index=list(KEY), columns="stage", values="source_id").reindex(
        columns=list(STAGES)
    )
    frame = pd.DataFrame(
        {
            "voted": fte["voted"].astype(float),
            "executed": fte["executed"].astype(float),
            "voted_source_id": ids["voted"].astype("string"),
            "executed_source_id": ids["executed"].astype("string"),
        }
    ).reset_index()
    frame = add_labels(frame, nomenclature)
    frame = add_gaps(frame).rename(columns={"gap": "gap_fte"})
    frame["gap_fte"] = frame["gap_fte"].astype(float)
    return frame[list(SCHEMA.columns)].sort_values(list(KEY)).reset_index(drop=True)


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `staff_voted_executed` from the two shared tables of the build.

    Args:
        files: The raw files by source id; empty, the builder reads tables only.
        sources: The sources by id; empty.
        tables: The tables that the builder reads, by reference.

    Returns:
        The rows of `staff_voted_executed`.
    """
    return staff(tables[STATE_EMPLOYMENT], tables[NOMENCLATURE])


def builders() -> list[Builder]:
    """Return the builder of the table (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            max_rows=five_more_years(781, per_year=52),
            reads=(STATE_EMPLOYMENT, NOMENCLATURE),
            uses_sources={STATE_EMPLOYMENT: STAFF_SOURCES, NOMENCLATURE: PROGRAMME_SOURCES},
        )
    ]
