"""The gap of a voted and an executed figure, shared by the marts that compare the two.

`spending_voted_executed` compares amounts in euros and `staff_voted_executed` compares staff in
full-time equivalents worked. Both give the gap, its percent and the reason of a missing gap with
the same rule, so that the two marts say the same thing in the same words. Both also take the
labels of the programme and of its mission from `nomenclature` (`add_labels`), and stop the build
when a programme has no row there. A missing figure is
missing, never zero. The gaps are computed in `Decimal`, from the exact figures, and the percent
is rounded once (`percent_of_voted`). `joined_sources` is the one form of a text column that names
several source ids.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_EVEN, Decimal

import pandas as pd
import pandera.pandas as pa

#: Budget parts and programmes of 2010 whose gap is not calculable (method page of test 1, "The
#: budget général of 2010"): the voted amounts come from the file of the law for 2011.
YEAR_2010 = 2010
NO_GAP_2010_PARTS = ("BG",)
NO_GAP_2010_PROGRAMMES = (("CAS", "722"), ("CAS", "723"))
#: Why a gap is null. `voted_zero` leaves `gap` and nulls `gap_pct`. `*_part`: no programme of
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
#: Between two source ids in a text column that names the files of an amount.
SOURCE_SEPARATOR = "; "
#: The key of a programme in the marts and in `nomenclature`, and the labels taken from there.
PROGRAMME_KEY = ("year", "budget_part", "programme_code")
LABELS = ("programme_label", "mission_code", "mission_label", "mission_family")


def text_column(
    description: str, *, nullable: bool = False, pattern: str | None = None
) -> pa.Column:
    """Return a text column of a mart schema, with the pattern that its whole text must match."""
    checks = pa.Check.str_matches(rf"^{pattern}\Z") if pattern else None
    return pa.Column("string", checks, nullable=nullable, description=description)


def percent_of_voted(gap: Decimal, voted: Decimal) -> float:
    """Return a gap as a percentage of the absolute voted figure, rounded once.

    Args:
        gap: The gap.
        voted: The voted figure, not zero.

    Returns:
        The percentage, with the sign of the gap.
    """
    return float((gap / abs(voted) * 100).quantize(PERCENT_PLACES, rounding=ROUND_HALF_EVEN))


def joined_sources(cells: Iterable[str]) -> str:
    """Join the source ids of several cells in one text: each id once, sorted.

    Args:
        cells: Source ids, or texts that this function already joined.

    Returns:
        The ids, with `SOURCE_SEPARATOR` between two.
    """
    return SOURCE_SEPARATOR.join(
        sorted({source_id for cell in cells for source_id in cell.split(SOURCE_SEPARATOR)})
    )


def add_labels(frame: pd.DataFrame, nomenclature: pd.DataFrame) -> pd.DataFrame:
    """Add the labels of the programme and of its mission to the rows of a mart.

    Args:
        frame: Rows with the columns of `PROGRAMME_KEY`.
        nomenclature: The frame of `nomenclature`.

    Returns:
        A copy with the columns `LABELS`.

    Raises:
        ValueError: If a programme has no row in `nomenclature` for its year and budget part.
    """
    key = list(PROGRAMME_KEY)
    out = frame.merge(nomenclature[[*key, *LABELS]], on=key, how="left", validate="m:1")
    unlabelled = out.loc[out["mission_family"].isna(), "programme_code"]
    if not unlabelled.empty:
        raise ValueError(f"no nomenclature row for the programmes {sorted(set(unlabelled))}")
    return out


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
    """Add `gap`, `gap_pct` and `no_gap_reason` to the rows of a mart.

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
            percents.append(percent_of_voted(gap, Decimal(str(voted))))
    out = frame.copy()
    out["gap"] = pd.Series(gaps, index=frame.index, dtype="object")
    out["gap_pct"] = pd.Series(percents, index=frame.index, dtype="float64")
    out["no_gap_reason"] = pd.Series(reasons, index=frame.index, dtype="string")
    return out
