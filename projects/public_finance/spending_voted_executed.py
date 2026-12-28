"""Builders of the voted and executed spending of the State, in two tables.

Test 1 of project 2 asks whether the execution follows the vote
(`docs/test_1_vote_and_execution.md`). Both tables give, in payment credits (CP), the amount that
the initial finance law voted, the amount that the State executed, the gap between them, and the
`mission_family` of the programme; from 2023 they also give the stages from `voted` to `opened`
(`docs/state_budget_model.md`). They read `state_budget_lines` and `nomenclature` of the same
build, no raw file, and both are made by the same functions:

- `spending_voted_executed`: one row for each year, budget part, programme and title group.
- `spending_voted_executed_programme`: one row for each year, budget part and programme, which is
  the grain of the rules of test 1 and of the highlights: both title groups together.

Rules, each with its reason:

- A missing amount is missing, never zero: `gap_eur` and `gap_pct` are null when `voted` or
  `executed` has no row, and `gap_pct` also when `voted` is zero (no percent of zero).
- `no_gap_reason` says which case applies, and tells a programme with no row from a budget part
  with no row in the year (the annex budgets have no executed amount before 2017). The rule reads
  the rows of the stage and the year, not a list of years.
- The voted amounts of 2010 are not those of the law for 2010 (state budget model, "Voted 2010,
  2015 and 2023"), so the gaps of the budget général and of programmes 722 and 723 of the special
  accounts are null in 2010, and the amounts stay in the row.
- A programme that has an `unsplit` row in some stage is compared on its total: all its title
  groups are summed, in every stage, into one row with the title group `unsplit`. A join on
  `title_group` would give two rows with one amount missing each.
- The gaps are computed in `Decimal`, from the exact amounts, and the percent is rounded once.
"""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
from pandera.engines import pandas_engine

from core.sources.manifest import Source
from core.tables import bill_sources
from core.tables.build import Builder, TableRef
from core.tables.schemas import BUDGET_PARTS, MISSION_CODE_PATTERN, PROGRAMME_CODE_PATTERN
from core.tables.state_budget import EXECUTION_G1
from core.tables.state_budget import SOURCE_IDS as STATE_BUDGET_SOURCES
from core.tables.state_budget import TABLE as STATE_BUDGET_TABLE
from projects.public_finance.gaps import REASONS, add_gaps, text_column

TABLE = "spending_voted_executed"
PROGRAMME_TABLE = "spending_voted_executed_programme"
DATASET = "finance"
STATE_BUDGET = TableRef("core", STATE_BUDGET_TABLE)
NOMENCLATURE = TableRef("core", "nomenclature")
CREDIT_TYPE = "CP"
#: The sources of `state_budget_lines` that the marts use: all but the files that hold only the
#: bill, or only the commitment credits (AE). The marts still credit those through
#: `nomenclature`, which has no `source_id`; the declaration drops their change notes on amounts.
SPENDING_SOURCES = tuple(
    source_id
    for source_id in STATE_BUDGET_SOURCES
    if source_id not in bill_sources.SOURCES
    and EXECUTION_G1.get(source_id, (CREDIT_TYPE,))[0] == CREDIT_TYPE
)
#: The five stages between `voted` and `opened` that the files give from 2023, then `opened`.
PATH_STAGES = (
    "amending_laws",
    "carried_over",
    "regulatory_moves",
    "funds_attached",
    "asymmetric_fungibility",
    "opened",
)
STAGES = ("voted", "executed", *PATH_STAGES)
UNSPLIT = "unsplit"
TITLE_KEY = ("year", "budget_part", "programme_code", "title_group")
PROGRAMME_KEY = ("year", "budget_part", "programme_code")
_BASES = ("budget", "pdf_extraction")

_EUROS = pandas_engine.Decimal(18, 2)


def _euros(description: str) -> pa.Column:
    return pa.Column(_EUROS, nullable=True, description=description)


def _basis(stage: str) -> pa.Column:
    return pa.Column(
        "string",
        pa.Check.isin(list(_BASES)),
        nullable=True,
        description=f"`basis` of the {stage} amount in `state_budget_lines`.",
    )


def _schema(name: str, *, by_title_group: bool) -> pa.DataFrameSchema:
    """Make the schema of one of the two tables; they differ by the column `title_group`."""
    grain = (
        "a title group"
        if by_title_group
        else "a programme: where one title group has a row of a stage and the other has not, "
        "the amount is that of the group that has one (a missing group is not zero), and it is "
        "null only where no group has a row"
    )
    columns = {
        "year": pa.Column("int16", description="Year of the finance law and of the execution."),
        "budget_part": pa.Column(
            "string",
            pa.Check.isin(list(BUDGET_PARTS)),
            description="Budget part: BG, BA, CAS or CCF.",
        ),
        "programme_code": text_column(
            "Programme code, three digits, kept as published.", pattern=PROGRAMME_CODE_PATTERN
        ),
    }
    if by_title_group:
        columns["title_group"] = pa.Column(
            "string",
            pa.Check.isin(["T2", "other", UNSPLIT]),
            description="T2 (title 2, staff), other (titles 1 and 3 to 7), or unsplit: the "
            "programme total, where a file gives no title for an amount of the programme.",
        )
    columns |= {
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
        "voted": _euros(
            f"Credits of the initial finance law (stage `voted`), CP, in euros, for {grain}; "
            "null where `state_budget_lines` has no row."
        ),
        "executed": _euros(
            "Credits used in the year (stage `executed`), CP, in euros, net where a file gives "
            f"a gross and a net amount, for {grain}; null where `state_budget_lines` has no row."
        ),
        "gap_eur": _euros(
            "`executed` minus `voted`, in euros; null where one is missing, and in 2010 for the "
            "budget général and programmes 722 and 723."
        ),
        "gap_pct": pa.Column(
            "float64",
            nullable=True,
            description="`gap_eur` divided by the absolute `voted`, in per cent; null where "
            "`gap_eur` is null or `voted` is zero.",
        ),
        "no_gap_reason": pa.Column(
            "string",
            pa.Check.isin(list(REASONS)),
            nullable=True,
            description="Why `gap_pct` is null (and `gap_eur` too, except for `voted_zero`): "
            "`voted_2010` (voted amounts of 2010 are on the programmes of 2011), "
            "`no_voted_no_executed`, `no_voted_part` or `no_executed_part` (no programme of the "
            "budget part has a row of the stage in the year: a limit of the files), "
            "`no_voted_row` or `no_executed_row` (other programmes of the part have one), "
            "`voted_zero`; null where both gaps are given.",
        ),
    }
    for stage in PATH_STAGES[:-1]:
        columns[stage] = _euros(f"Stage `{stage}`, CP, euros, for {grain}; 2023 to 2025.")
    columns["opened"] = _euros(
        f"Stage `opened`, CP, euros, for {grain}: all credits open for the year, 2023 to 2025. "
        "It is not always `voted` plus the five stages above: in 2023 the difference is "
        "-417,135.00 for programme 200 of the budget général and -246,721.00 for programme 833 "
        "of the loan accounts, because the source of `opened` rounds their voted amount to the "
        "million euros. The page must not present the path as complete there. A row with "
        "`opened` and no `voted` (2023, budget général, programme 367) has no path from the vote."
    )
    columns |= {
        "voted_basis": _basis("voted"),
        "executed_basis": _basis("executed"),
        "voted_source_id": text_column(
            "Manifest id of the file of the voted amount (ids joined by `; ` where the row sums "
            "rows of several files).",
            nullable=True,
        ),
        "executed_source_id": text_column(
            "Manifest id of the file of the executed amount (same rule).", nullable=True
        ),
    }
    return pa.DataFrameSchema(columns, strict=True, name=name)


SCHEMA = _schema(TABLE, by_title_group=True)
PROGRAMME_SCHEMA = _schema(PROGRAMME_TABLE, by_title_group=False)


def collapse_unsplit(lines: pd.DataFrame) -> pd.DataFrame:
    """Give the title group `unsplit` to every row of a programme that has an `unsplit` row.

    Args:
        lines: Rows of `state_budget_lines` with the columns `year`, `budget_part`,
            `programme_code` and `title_group`.

    Returns:
        A copy where each row of such a programme (same year and budget part) has the title group
        `unsplit`, so that all its title groups sum into one row in each stage.
    """
    has_unsplit = (
        lines["title_group"].eq(UNSPLIT).groupby([lines[c] for c in PROGRAMME_KEY]).transform("any")
    )
    return lines.assign(title_group=lines["title_group"].mask(has_unsplit, UNSPLIT))


def _joined(values: pd.Series) -> str:
    return "; ".join(sorted(set(values)))


def _one_basis(values: pd.Series) -> str:
    bases = set(values)
    if len(bases) > 1:
        raise ValueError(f"one stage of one programme has several bases: {sorted(bases)}")
    return str(next(iter(bases)))


def _sum(values: pd.Series) -> Decimal:
    return sum(values, Decimal(0))


def stage_amounts(lines: pd.DataFrame, key: tuple[str, ...]) -> pd.DataFrame:
    """Sum the CP rows of each stage by a key of the mart.

    Args:
        lines: Rows of `state_budget_lines`.
        key: `TITLE_KEY` or `PROGRAMME_KEY`. With `PROGRAMME_KEY`, the title groups of a
            programme are summed: a group with no row of a stage adds nothing to it.

    Returns:
        One row for each key, with one column for each stage of `STAGES` (null where the stage has
        no row), `voted_basis`, `executed_basis`, `voted_source_id` and `executed_source_id`.

    Raises:
        ValueError: If the rows of one stage of one key have several bases.
    """
    rows = lines[(lines["credit_type"] == CREDIT_TYPE) & lines["stage"].isin(STAGES)]
    if "title_group" in key:
        rows = collapse_unsplit(rows)
    amounts = (
        rows.groupby([*key, "stage"])["amount_eur"]
        .agg(_sum)
        .unstack("stage")
        .reindex(columns=list(STAGES))
    )
    for stage in ("voted", "executed"):
        part = rows[rows["stage"] == stage].groupby(list(key))
        amounts[f"{stage}_basis"] = part["basis"].agg(_one_basis)
        amounts[f"{stage}_source_id"] = part["source_id"].agg(_joined)
    return amounts.reset_index()


def spending(
    lines: pd.DataFrame, nomenclature: pd.DataFrame, *, by_title_group: bool = True
) -> pd.DataFrame:
    """Build the rows of `spending_voted_executed` or of `spending_voted_executed_programme`.

    Args:
        lines: The frame of `state_budget_lines`.
        nomenclature: The frame of `nomenclature`.
        by_title_group: True for one row for each title group, False for one row for each
            programme.

    Returns:
        The rows of the mart, sorted by its key.

    Raises:
        ValueError: If a programme of the amounts has no row in `nomenclature` for its year and
            budget part, or if one stage of one key has several bases.
    """
    key = TITLE_KEY if by_title_group else PROGRAMME_KEY
    schema = SCHEMA if by_title_group else PROGRAMME_SCHEMA
    labels = nomenclature[
        [
            *PROGRAMME_KEY,
            "programme_label",
            "mission_code",
            "mission_label",
            "mission_family",
        ]
    ]
    frame = stage_amounts(lines, key).merge(
        labels, on=list(PROGRAMME_KEY), how="left", validate="m:1"
    )
    unlabelled = frame.loc[frame["mission_family"].isna(), "programme_code"]
    if not unlabelled.empty:
        raise ValueError(f"no nomenclature row for the programmes {sorted(set(unlabelled))}")
    frame = add_gaps(frame).rename(columns={"gap": "gap_eur"})
    for column in (*STAGES, "voted_basis", "executed_basis"):
        frame[column] = frame[column].astype(object).where(frame[column].notna(), None)
    return frame[list(schema.columns)].sort_values(list(key)).reset_index(drop=True)


def assemble_title_groups(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `spending_voted_executed` from the two shared tables of the build.

    Args:
        files: The raw files by source id; empty, the builder reads tables only.
        sources: The sources by id; empty.
        tables: The tables that the builder reads, by reference.

    Returns:
        The rows of `spending_voted_executed`.
    """
    return spending(tables[STATE_BUDGET], tables[NOMENCLATURE])


def assemble_programmes(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `spending_voted_executed_programme` from the two shared tables of the build.

    Args:
        files: The raw files by source id; empty, the builder reads tables only.
        sources: The sources by id; empty.
        tables: The tables that the builder reads, by reference.

    Returns:
        The rows of `spending_voted_executed_programme`.
    """
    return spending(tables[STATE_BUDGET], tables[NOMENCLATURE], by_title_group=False)


def builders() -> list[Builder]:
    """Return the builders of the two tables (entry point of the package)."""
    reads = (STATE_BUDGET, NOMENCLATURE)
    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble_title_groups,
            schema=SCHEMA,
            key=TITLE_KEY,
            reads=reads,
            uses_sources={STATE_BUDGET: SPENDING_SOURCES},
        ),
        Builder(
            PROGRAMME_TABLE,
            DATASET,
            (),
            assemble_programmes,
            schema=PROGRAMME_SCHEMA,
            key=PROGRAMME_KEY,
            reads=reads,
            uses_sources={STATE_BUDGET: SPENDING_SOURCES},
        ),
    ]
