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
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
from pandera.engines import pandas_engine

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.schemas import BUDGET_PARTS, MISSION_CODE_PATTERN, PROGRAMME_CODE_PATTERN
from core.tables.state_budget import TABLE as STATE_BUDGET_TABLE

TABLE = "spending_voted_executed"
PROGRAMME_TABLE = "spending_voted_executed_programme"
DATASET = "finance"
STATE_BUDGET = TableRef("core", STATE_BUDGET_TABLE)
NOMENCLATURE = TableRef("core", "nomenclature")
CREDIT_TYPE = "CP"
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
#: Budget parts and programmes of 2010 whose gap is not calculable (method page of test 1, "The
#: budget général of 2010"): the voted amounts come from the file of the law for 2011.
YEAR_2010 = 2010
NO_GAP_2010_PARTS = ("BG",)
NO_GAP_2010_PROGRAMMES = (("CAS", "722"), ("CAS", "723"))
#: Why a gap is null. `voted_zero` leaves `gap_eur` and nulls `gap_pct`. `*_part`: no programme of
#: the budget part has a row of the stage in the year; `*_row`: others have, this one has not.
REASONS = (
    "voted_2010",
    "no_voted_no_executed",
    "no_voted_part",
    "no_voted_row",
    "no_executed_part",
    "no_executed_row",
    "voted_zero",
)
PERCENT_PLACES = Decimal("0.000001")
TITLE_KEY = ("year", "budget_part", "programme_code", "title_group")
PROGRAMME_KEY = ("year", "budget_part", "programme_code")
_BASES = ("budget", "pdf_extraction")

_EUROS = pandas_engine.Decimal(18, 2)


def _euros(description: str) -> pa.Column:
    return pa.Column(_EUROS, nullable=True, description=description)


def _text(description: str, *, nullable: bool = False, pattern: str | None = None) -> pa.Column:
    checks = pa.Check.str_matches(rf"^{pattern}\Z") if pattern else None
    return pa.Column("string", checks, nullable=nullable, description=description)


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
        "programme_code": _text(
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
        "programme_label": _text("Programme label of the year, from `nomenclature`."),
        "mission_code": _text(
            "Mission code of the year, from `nomenclature`; null where it gives none.",
            nullable=True,
            pattern=MISSION_CODE_PATTERN,
        ),
        "mission_label": _text(
            "Mission label of the year, from `nomenclature`; null where it gives none.",
            nullable=True,
        ),
        "mission_family": _text(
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
        "+417,135.00 for programme 200 of the budget général and +246,721.00 for programme 833 "
        "of the loan accounts, because the source of `opened` rounds their voted amount to the "
        "million euros. The page must not present the path as complete there. A row with "
        "`opened` and no `voted` (2023, budget général, programme 367) has no path from the vote."
    )
    columns |= {
        "voted_basis": _basis("voted"),
        "executed_basis": _basis("executed"),
        "voted_source_id": _text(
            "Manifest id of the file of the voted amount (ids joined by `; ` where the row sums "
            "rows of several files).",
            nullable=True,
        ),
        "executed_source_id": _text(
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


def _reason(
    voted: object,
    executed: object,
    year: int,
    part: str,
    programme: str,
    voted_part: bool,
    executed_part: bool,
) -> str | None:
    """Give the reason why a gap is null, `voted_zero`, or None where both gaps are given."""
    if year == YEAR_2010 and (
        part in NO_GAP_2010_PARTS or (part, programme) in NO_GAP_2010_PROGRAMMES
    ):
        return "voted_2010"
    missing_voted, missing_executed = pd.isna(voted), pd.isna(executed)
    if missing_voted and missing_executed:
        return "no_voted_no_executed"
    if missing_voted:
        return "no_voted_row" if voted_part else "no_voted_part"
    if missing_executed:
        return "no_executed_row" if executed_part else "no_executed_part"
    return "voted_zero" if voted == 0 else None


def add_gaps(frame: pd.DataFrame) -> pd.DataFrame:
    """Add `gap_eur`, `gap_pct` and `no_gap_reason` to the rows of a mart.

    Args:
        frame: Rows with `year`, `budget_part`, `programme_code`, `voted` and `executed`.

    Returns:
        A copy with the three columns; the gaps are computed in `Decimal`. A budget part has a
        stage in a year where at least one row of the frame has an amount of it.
    """
    stage_in_part = {
        stage: frame.groupby(["year", "budget_part"])[stage].transform(lambda s: s.notna().any())
        for stage in ("voted", "executed")
    }
    reasons = [
        _reason(v, e, y, b, p, vp, ep)
        for v, e, y, b, p, vp, ep in zip(
            frame["voted"],
            frame["executed"],
            frame["year"],
            frame["budget_part"],
            frame["programme_code"],
            stage_in_part["voted"],
            stage_in_part["executed"],
            strict=True,
        )
    ]
    gaps: list[Decimal | None] = []
    percents: list[float | None] = []
    for voted, executed, reason in zip(frame["voted"], frame["executed"], reasons, strict=True):
        if reason is not None and reason != "voted_zero":
            gaps.append(None)
            percents.append(None)
            continue
        gap = Decimal(str(executed)) - Decimal(str(voted))
        gaps.append(gap)
        if reason == "voted_zero":
            percents.append(None)
        else:
            percent = (gap / abs(Decimal(str(voted))) * 100).quantize(
                PERCENT_PLACES, rounding=ROUND_HALF_EVEN
            )
            percents.append(float(percent))
    out = frame.copy()
    out["gap_eur"] = pd.Series(gaps, index=frame.index, dtype="object")
    out["gap_pct"] = pd.Series(percents, index=frame.index, dtype="float64")
    out["no_gap_reason"] = pd.Series(reasons, index=frame.index, dtype="string")
    return out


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
    frame = add_gaps(frame)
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
        ),
        Builder(
            PROGRAMME_TABLE,
            DATASET,
            (),
            assemble_programmes,
            schema=PROGRAMME_SCHEMA,
            key=PROGRAMME_KEY,
            reads=reads,
        ),
    ]
