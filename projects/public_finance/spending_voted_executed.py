"""Builder of `spending_voted_executed`: the voted and the executed spending of the State.

Test 1 of project 2 asks whether the execution follows the vote
(`docs/test_1_vote_and_execution.md`).
The table gives, for each year, budget part, programme and title group, in payment credits (CP),
the amount that the initial finance law voted, the amount that the State executed, the gap
between them, and the `mission_family` of the programme. From 2023 it also gives the stages from
`voted` to `opened` (`docs/state_budget_model.md`). It reads `state_budget_lines` and
`nomenclature` of the same build and reads no raw file.

Rules, each with its reason:

- A missing amount is missing, never zero: `gap_eur` and `gap_pct` are null when `voted` or
  `executed` has no row, and `gap_pct` also when `voted` is zero (no percent of zero).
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
#: Why a gap is null, in the order of the tests; `voted_zero` leaves `gap_eur` and nulls `gap_pct`.
REASONS = ("voted_2010", "no_voted_no_executed", "no_voted", "no_executed", "voted_zero")
PERCENT_PLACES = Decimal("0.000001")
KEY = ("year", "budget_part", "programme_code", "title_group")
_BASES = ("budget", "pdf_extraction")

_EUROS = pandas_engine.Decimal(18, 2)


def _euros(description: str) -> pa.Column:
    return pa.Column(_EUROS, nullable=True, description=description)


def _text(description: str, *, nullable: bool = False, pattern: str | None = None) -> pa.Column:
    checks = pa.Check.str_matches(rf"^{pattern}\Z") if pattern else None
    return pa.Column("string", checks, nullable=nullable, description=description)


SCHEMA = pa.DataFrameSchema(
    {
        "year": pa.Column("int16", description="Year of the finance law and of the execution."),
        "budget_part": pa.Column(
            "string",
            pa.Check.isin(list(BUDGET_PARTS)),
            description="Budget part: BG, BA, CAS or CCF.",
        ),
        "programme_code": _text(
            "Programme code, three digits, kept as published.", pattern=PROGRAMME_CODE_PATTERN
        ),
        "title_group": pa.Column(
            "string",
            pa.Check.isin(["T2", "other", UNSPLIT]),
            description="T2 (title 2, staff), other (titles 1 and 3 to 7), or unsplit: the "
            "programme total, where a file gives no title for an amount of the programme.",
        ),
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
            "Credits of the initial finance law (stage `voted`), CP, in euros; null where "
            "`state_budget_lines` has no row."
        ),
        "executed": _euros(
            "Credits used in the year (stage `executed`), CP, in euros; net where a file gives "
            "a gross and a net amount; null where `state_budget_lines` has no row."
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
        "gap_unavailable_reason": pa.Column(
            "string",
            pa.Check.isin(list(REASONS)),
            nullable=True,
            description="Why `gap_pct` is null (and `gap_eur` too, except for `voted_zero`): "
            + ", ".join(REASONS)
            + "; null where both gaps are given.",
        ),
        "amending_laws": _euros("Stage `amending_laws`, CP, euros; 2023 to 2025."),
        "carried_over": _euros("Stage `carried_over`, CP, euros; 2023 to 2025."),
        "regulatory_moves": _euros("Stage `regulatory_moves`, CP, euros; 2023 to 2025."),
        "funds_attached": _euros("Stage `funds_attached`, CP, euros; 2023 to 2025."),
        "asymmetric_fungibility": _euros(
            "Stage `asymmetric_fungibility`, CP, euros; 2023 to 2025."
        ),
        "opened": _euros("Stage `opened`, CP, euros: all credits open for the year; 2023 to 2025."),
        "voted_basis": pa.Column(
            "string",
            pa.Check.isin(list(_BASES)),
            nullable=True,
            description="`basis` of the voted amount in `state_budget_lines`.",
        ),
        "executed_basis": pa.Column(
            "string",
            pa.Check.isin(list(_BASES)),
            nullable=True,
            description="`basis` of the executed amount in `state_budget_lines`.",
        ),
        "voted_source_id": _text(
            "Manifest id of the file of the voted amount (ids joined by `; ` where a programme "
            "total sums rows of several files).",
            nullable=True,
        ),
        "executed_source_id": _text(
            "Manifest id of the file of the executed amount (same rule).", nullable=True
        ),
    },
    strict=True,
    name=TABLE,
)


def collapse_unsplit(lines: pd.DataFrame) -> pd.DataFrame:
    """Give the title group `unsplit` to every row of a programme that has an `unsplit` row.

    Args:
        lines: Rows of `state_budget_lines` with the columns `year`, `budget_part`,
            `programme_code` and `title_group`.

    Returns:
        A copy where each row of such a programme (same year and budget part) has the title group
        `unsplit`, so that all its title groups sum into one row in each stage.
    """
    programme = ["year", "budget_part", "programme_code"]
    has_unsplit = (
        lines["title_group"].eq(UNSPLIT).groupby([lines[c] for c in programme]).transform("any")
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


def stage_amounts(lines: pd.DataFrame) -> pd.DataFrame:
    """Sum the CP rows of each stage by the key of the mart.

    Args:
        lines: Rows of `state_budget_lines`.

    Returns:
        One row for each key, with one column for each stage of `STAGES` (null where the stage has
        no row), `voted_basis`, `executed_basis`, `voted_source_id` and `executed_source_id`.

    Raises:
        ValueError: If the rows of one stage of one key have several bases.
    """
    rows = lines[(lines["credit_type"] == CREDIT_TYPE) & lines["stage"].isin(STAGES)]
    rows = collapse_unsplit(rows)
    grouped = rows.groupby([*KEY, "stage"])
    amounts = grouped["amount_eur"].agg(_sum).unstack("stage").reindex(columns=list(STAGES))
    wide = amounts.copy()
    for stage in ("voted", "executed"):
        part = rows[rows["stage"] == stage].groupby(list(KEY))
        wide[f"{stage}_basis"] = part["basis"].agg(_one_basis)
        wide[f"{stage}_source_id"] = part["source_id"].agg(_joined)
    return wide.reset_index()


def _gap(
    voted: object, executed: object, year: int, part: str, programme: str
) -> tuple[Decimal | None, float | None, str | None]:
    if year == YEAR_2010 and (
        part in NO_GAP_2010_PARTS or (part, programme) in NO_GAP_2010_PROGRAMMES
    ):
        return None, None, "voted_2010"
    missing_voted, missing_executed = pd.isna(voted), pd.isna(executed)
    if missing_voted and missing_executed:
        return None, None, "no_voted_no_executed"
    if missing_voted:
        return None, None, "no_voted"
    if missing_executed:
        return None, None, "no_executed"
    voted, executed = Decimal(str(voted)), Decimal(str(executed))
    gap = executed - voted
    if voted == 0:
        return gap, None, "voted_zero"
    percent = (gap / abs(voted) * 100).quantize(PERCENT_PLACES, rounding=ROUND_HALF_EVEN)
    return gap, float(percent), None


def add_gaps(frame: pd.DataFrame) -> pd.DataFrame:
    """Add `gap_eur`, `gap_pct` and `gap_unavailable_reason` to the rows of the mart.

    Args:
        frame: Rows with `year`, `budget_part`, `programme_code`, `voted` and `executed`.

    Returns:
        A copy with the three columns; the gaps are computed in `Decimal`.
    """
    results = [
        _gap(v, e, y, b, p)
        for v, e, y, b, p in zip(
            frame["voted"],
            frame["executed"],
            frame["year"],
            frame["budget_part"],
            frame["programme_code"],
            strict=True,
        )
    ]
    out = frame.copy()
    out["gap_eur"] = pd.Series([r[0] for r in results], index=frame.index, dtype="object")
    out["gap_pct"] = pd.Series([r[1] for r in results], index=frame.index, dtype="float64")
    out["gap_unavailable_reason"] = pd.Series(
        [r[2] for r in results], index=frame.index, dtype="string"
    )
    return out


def spending(lines: pd.DataFrame, nomenclature: pd.DataFrame) -> pd.DataFrame:
    """Build the rows of `spending_voted_executed`.

    Args:
        lines: The frame of `state_budget_lines`.
        nomenclature: The frame of `nomenclature`.

    Returns:
        The rows of the mart, sorted by the key.

    Raises:
        ValueError: If a programme of the amounts has no row in `nomenclature` for its year and
            budget part.
    """
    labels = nomenclature[
        [
            "year",
            "budget_part",
            "programme_code",
            "programme_label",
            "mission_code",
            "mission_label",
            "mission_family",
        ]
    ]
    frame = stage_amounts(lines).merge(
        labels, on=["year", "budget_part", "programme_code"], how="left", validate="m:1"
    )
    unlabelled = frame.loc[frame["mission_family"].isna(), "programme_code"]
    if not unlabelled.empty:
        raise ValueError(f"no nomenclature row for the programmes {sorted(set(unlabelled))}")
    frame = add_gaps(frame)
    for column in (*STAGES, "voted_basis", "executed_basis"):
        frame[column] = frame[column].astype(object).where(frame[column].notna(), None)
    ordered = frame[list(SCHEMA.columns)].sort_values(list(KEY)).reset_index(drop=True)
    return ordered


def assemble(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build the mart from the two shared tables of the build.

    Args:
        files: The raw files by source id; empty, the builder reads tables only.
        sources: The sources by id; empty.
        tables: The tables that the builder reads, by reference.

    Returns:
        The rows of `spending_voted_executed`.
    """
    return spending(tables[STATE_BUDGET], tables[NOMENCLATURE])


def builders() -> list[Builder]:
    """Return the builder of `spending_voted_executed` (entry point of the package)."""
    return [
        Builder(
            TABLE,
            DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            reads=(STATE_BUDGET, NOMENCLATURE),
        )
    ]
