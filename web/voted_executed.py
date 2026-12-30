"""The figures of the page « Dépenses », from two marts of the finance dataset.

Plain functions on data frames: no HTML, no chart. Amounts are `Decimal` in euros; a value that a
mart lacks is `None`. The page (`web.pages.depenses`) turns them into rows and sentences.

A total adds every row that a stage holds. A programme with one stage only therefore counts in one
total and not in the other, which `Total` lists next to the figure.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, cast

import pandas as pd

from web.state_budget import MISSION_NAMES

KEY = ["year", "budget_part", "programme_code"]
"""The grain of the programme mart."""

PARTS = ("BG", "CAS", "CCF", "BA")
"""The budget parts, the general budget first."""

PART_NAMES = {
    "BG": "du budget général",
    "CAS": "des comptes d’affectation spéciale",
    "CCF": "des comptes de concours financiers",
    "BA": "des budgets annexes",
}
"""The part of the budget in a name of total."""

STATE_REFUNDS = "200"
"""The programme of the refunds and rebates of State taxes."""
LOCAL_REFUNDS = "201"
"""The programme of the refunds and rebates of local taxes."""
REFUND_PROGRAMMES = (STATE_REFUNDS, LOCAL_REFUNDS)
"""The programmes of the refunds and rebates of taxes, which the general budget holds."""

PATH_STEPS = (
    "voted",
    "amending_laws",
    "carried_over",
    "regulatory_moves",
    "funds_attached",
    "asymmetric_fungibility",
)
"""The stages that lead from the vote to the opened credits, in order, `voted` first."""

PATH_TOLERANCE = Decimal(1)
"""A path that misses the opened credits by one euro or less is complete: amounts are rounded."""

RECOVERY_MISSION = MISSION_NAMES["Economic recovery plan 2009"]
RECOVERY_VOTED = Decimal(4_102_000_000)
"""The vote of 2010 for the mission `RECOVERY_MISSION`, which the voted file of 2010 does not hold
(`docs/test_1_vote_and_execution.md`, « The budget général of 2010 »)."""

VOTED_2010_FILE = (
    "Le budget voté de 2010 vient du fichier de la loi de finances pour 2011, qui donne les "
    "montants de 2010 dans les programmes de 2011"
)
NOT_COMPUTABLE_END = " : l’écart n’est pas calculable."

NO_VALUE_REASONS = {
    "voted_2010": VOTED_2010_FILE + NOT_COMPUTABLE_END,
    "no_voted_no_executed": "Ni budget voté ni budget dépensé : il n’y a rien à comparer.",
    "no_voted_part": (
        "Les fichiers utilisés ici ne donnent pas le budget voté de cette ligne cette année-là, "
        "mais la loi de finances le contient" + NOT_COMPUTABLE_END
    ),
    "no_voted_row": (
        "Pas de budget voté pour ce programme cette année : l’écart n’est pas calculable."
    ),
    "no_executed_part": (
        "Les fichiers utilisés ici ne donnent pas le budget dépensé de cette ligne cette "
        "année-là, mais le projet de loi de règlement le contient" + NOT_COMPUTABLE_END
    ),
    "no_executed_row": (
        "Pas de budget dépensé pour ce programme cette année : l’écart n’est pas calculable."
    ),
    "voted_zero": (
        "Le budget voté est nul : l’écart en euros se calcule, l’écart en pourcentage ne se "
        "calcule pas."
    ),
}
"""One sentence for each `no_gap_reason` of the programme mart, the only place that words them."""

TOTAL_WITHOUT = {
    "voted": "Pas de budget voté pour cette ligne cette année" + NOT_COMPUTABLE_END,
    "executed": "Pas de budget dépensé pour cette ligne cette année" + NOT_COMPUTABLE_END,
}
"""The reason of a total that lacks a stage because none of its programmes has it, by the stage."""

VOTED_2010_TOTALS = {
    "general": (
        VOTED_2010_FILE + f" et ne contient pas la mission « {RECOVERY_MISSION} » "
        "({voted} votés)" + NOT_COMPUTABLE_END
    ),
    "recovery": (
        "La loi de finances pour 2010 a voté {voted} pour cette mission, mais le "
        "fichier utilisé ici ne la contient pas" + NOT_COMPUTABLE_END
    ),
}
"""The reason of 2010 for the total of the general budget and for the total of the mission that the
voted file leaves out; the other missions of the general budget give
`NO_VALUE_REASONS["voted_2010"]`. `{voted}` stands for `RECOVERY_VOTED`: `part_notes` writes it in
the unit of the amounts beside the note."""

ABOVE_THE_LAW = {
    (2010, "611"): Decimal(22_568_000),
    (2010, "613"): Decimal(121_552_948),
    (2010, "614"): Decimal(-965_000),
    (2011, "613"): Decimal(160_000_000),
    (2012, "613"): Decimal(160_000_000),
    (2013, "613"): Decimal(192_000_000),
    (2014, "613"): Decimal(165_500_000),
    (2016, "613"): Decimal(160_000_000),
}
"""The voted amount of an annex budget programme, in payment credits, minus état C of the finance
law, for the years where the official file differs from the law (`docs/methods.md`, sections on the
voted annex budgets; `core.tables.state_budget.NOTE_613`; the laws of 2014 and 2016 were read
again). The file is kept as published, so the page says that it differs."""

TOTAL_REASONS = frozenset({"voted_2010", "no_voted_part", "no_executed_part"})
"""The `no_gap_reason` values that say what the data lacks for a whole line."""

BASIS_NAMES = {"pdf_extraction": "extrait d’un PDF"}
"""The sentence part for an amount whose `basis` is not `budget`."""


@dataclass(frozen=True)
class Listed:
    """A programme named under a total, with the amount that explains it."""

    code: str
    label: str
    voted: Decimal | None
    executed: Decimal | None


@dataclass(frozen=True)
class Total:
    """The total of one budget part in one year.

    Attributes:
        year: The year.
        part: The budget part (`BG`, `CAS`, `CCF`, `BA`).
        voted: The sum of the voted amounts, or None where the part has no voted row that year.
        executed: The sum of the executed amounts, or None where it has no executed row.
        gap: Executed minus voted; None where a stage is missing or the year is 2010, where the
            voted amounts do not come from the vote of 2010.
        voted_only: The programmes with a voted amount and no executed row, in a part that has
            executed rows.
        executed_only: The programmes with an executed amount and no voted row, in a part that has
            voted rows.
        voted_zero: The programmes whose voted amount is zero and whose executed amount is above
            zero.
        refunds: Whether the total holds the programmes of the refunds and rebates of taxes.
        reasons: The reasons that the rows of the total carry in the mart, among `voted_2010`,
            `no_voted_part` and `no_executed_part`: what the data lacks for the whole line.
        above_the_law: The amount by which the voted amounts of the rows exceed the finance law
            (`ABOVE_THE_LAW`), or None where none does.
    """

    year: int
    part: str
    voted: Decimal | None
    executed: Decimal | None
    gap: Decimal | None
    voted_only: tuple[Listed, ...]
    executed_only: tuple[Listed, ...]
    voted_zero: tuple[Listed, ...]
    refunds: bool
    reasons: frozenset[str]
    above_the_law: Decimal | None


def each(frame: pd.DataFrame) -> list[Any]:
    """Return the rows as named tuples typed `Any`: pandas types a field as every dtype."""
    return list(frame.itertuples())


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of a mart with `None` for a missing value."""
    rows = frame.astype(object)
    rows = rows.where(rows.notna(), None)
    rows["year"] = rows["year"].astype(int)
    return rows


def last_complete_year(rows: pd.DataFrame) -> int:
    """Return the last year where the general budget has voted and executed amounts."""
    general = rows[rows["budget_part"] == "BG"]
    both = [set(general.loc[general[stage].notna(), "year"]) for stage in ("voted", "executed")]
    return int(max(both[0] & both[1]))


def _where(values: pd.Series, test: Callable[[Decimal], bool]) -> pd.Series:
    """Return a boolean mask: the value is there and passes `test`; also for an empty series."""
    return pd.Series([v is not None and test(v) for v in values], index=values.index, dtype=bool)


def sum_of(values: pd.Series) -> Decimal | None:
    kept = [value for value in values if value is not None]
    return sum(kept, Decimal(0)) if kept else None


def refunded(
    rows: pd.DataFrame, year: int, stage: str, codes: Iterable[str] = REFUND_PROGRAMMES
) -> Decimal | None:
    """Return the voted or the executed amount of the refunds of taxes in a year, if any."""
    kept = rows[
        (rows["year"] == year)
        & (rows["budget_part"] == "BG")
        & rows["programme_code"].isin(list(codes))
    ]
    return sum_of(kept[stage])


def _listed(rows: pd.DataFrame, stage: str) -> tuple[Listed, ...]:
    """Return the programmes of `rows` with a `stage` amount that is not zero, by code."""
    rows = rows[_where(rows[stage], lambda v: v != 0)]
    return tuple(
        Listed(r.programme_code, r.programme_label, r.voted, r.executed)
        for r in each(rows.sort_values("programme_code"))
    )


def summarise(group: pd.DataFrame, year: int, part: str) -> Total:
    """Return the total of some rows of one year, which the page names as part `part`.

    Args:
        group: Rows of the programme mart (from `prepare`) of one year.
        year: That year.
        part: The budget part, or the key of another set of rows that a page names itself.
    """
    voted, executed = sum_of(group["voted"]), sum_of(group["executed"])
    # Outside the general budget, the file of 2010 only moves an amount from one programme of the
    # total to another (722 to 723), so the total is the vote (docs/test_1_vote_and_execution.md).
    moved = (group["no_gap_reason"] == "voted_2010") & (group["budget_part"] != "BG")
    reasons = frozenset(group["no_gap_reason"][~moved].dropna()) & TOTAL_REASONS
    comparable = voted is not None and executed is not None and "voted_2010" not in reasons
    off = [
        ABOVE_THE_LAW[r.year, r.programme_code]
        for r in each(group)
        if (r.year, r.programme_code) in ABOVE_THE_LAW
    ]
    zero = group[_where(group["voted"], lambda v: v == 0)]
    return Total(
        year=year,
        part=part,
        voted=voted,
        executed=executed,
        gap=executed - voted if comparable else None,  # type: ignore[operator]
        voted_only=_listed(group[group["no_gap_reason"] == "no_executed_row"], "voted"),
        executed_only=_listed(group[group["no_gap_reason"] == "no_voted_row"], "executed"),
        voted_zero=_listed(zero[_where(zero["executed"], lambda e: e > 0)], "executed"),
        refunds=bool(group["programme_code"].isin(REFUND_PROGRAMMES).any()),
        reasons=reasons,
        above_the_law=sum(off, Decimal(0)) if off else None,
    )


def totals(rows: pd.DataFrame) -> list[Total]:
    """Return the total of each budget part in each year, years in order, parts as in `PARTS`.

    Args:
        rows: The rows of the programme mart, from `prepare`.
    """
    groups = sorted(
        rows.groupby(["year", "budget_part"]), key=lambda kv: (kv[0][0], PARTS.index(kv[0][1]))
    )
    return [summarise(group, cast(int, year), cast(str, part)) for (year, part), group in groups]


def part_notes(total: Total, in_unit: Callable[[Decimal], str]) -> list[str]:
    """Return what the data lacks for a whole total, when its rows carry that reason in the mart.

    A mission whose programmes have no spending, where the other missions of the part do, has no
    such note: the bills show no spending there, a real zero and not a hole of the files.

    Args:
        total: The total.
        in_unit: Writes an amount in euros in the unit of the amounts that the reader sees beside
            the note, so that the two compare with no conversion.
    """
    notes = []
    if "no_voted_part" in total.reasons:
        notes.append(NO_VALUE_REASONS["no_voted_part"])
    if "voted_2010" in total.reasons:
        if total.voted is None:
            notes.append(VOTED_2010_TOTALS["recovery"].format(voted=in_unit(RECOVERY_VOTED)))
        elif total.part == "BG":
            notes.append(VOTED_2010_TOTALS["general"].format(voted=in_unit(RECOVERY_VOTED)))
        else:
            notes.append(NO_VALUE_REASONS["voted_2010"])
    if "no_executed_part" in total.reasons:
        notes.append(NO_VALUE_REASONS["no_executed_part"])
    return notes


def gap_reasons(total: Total, in_unit: Callable[[Decimal], str]) -> list[str]:
    """Return why the gap of a total is not computed, in sentences; none when it has a gap.

    The arguments are those of `part_notes`.
    """
    if total.gap is not None:
        return []
    return part_notes(total, in_unit) or [
        reason for stage, reason in TOTAL_WITHOUT.items() if getattr(total, stage) is None
    ]


def programmes(rows: pd.DataFrame) -> pd.DataFrame:
    """Return one row for each programme code: its latest label and the families it belongs to."""
    latest = rows.sort_values("year").groupby("programme_code").last()
    latest["families"] = rows.groupby("programme_code")["mission_family"].agg(  # type: ignore[type-var]
        lambda s: tuple(sorted(set(s)))
    )
    return latest.reset_index()[["programme_code", "programme_label", "families"]]


def one_sided_groups(
    by_title: pd.DataFrame, rows: pd.DataFrame
) -> dict[tuple[int, str, str], list[tuple[str, str, Decimal]]]:
    """Find the programmes whose gap compares two different sets of title groups.

    A programme is found when it has a gap and at least one of its title groups has a voted amount
    and no executed amount, or the reverse, and this amount is not zero (a zero amount changes no
    gap). The groups come from the mart by title group, not from a list.

    Args:
        by_title: The rows of the mart by title group, from `prepare`.
        rows: The rows of the programme mart, from `prepare`.

    Returns:
        For each programme found, by `(year, budget_part, programme_code)`, its groups with one
        stage only, as `(title_group, stage, amount)`.
    """
    odd = by_title[by_title["voted"].isna() != by_title["executed"].isna()]
    with_gap = rows[rows["gap_eur"].notna()][KEY]
    found: dict[tuple[int, str, str], list[tuple[str, str, Decimal]]] = {}
    for r in each(odd.merge(with_gap, on=KEY)):
        stage, amount = ("voted", r.voted) if r.voted is not None else ("executed", r.executed)
        if amount != 0:
            found.setdefault((r.year, r.budget_part, r.programme_code), []).append(
                (r.title_group, stage, amount)
            )
    return found


def path_rows(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the rows that have opened credits, with the sum of their steps and what is missing.

    The columns `steps` (the sum of the amounts of `PATH_STEPS`, a missing one counting as zero)
    and `missing` (`opened` minus `steps`) are added.
    """
    opened = rows[rows["opened"].notna()].copy()
    steps = [
        sum((r[c] for c in PATH_STEPS if r[c] is not None), Decimal(0))
        for _, r in opened.iterrows()
    ]
    missing = [o - s for o, s in zip(opened["opened"], steps, strict=True)]
    return opened.assign(
        steps=pd.Series(steps, index=opened.index, dtype=object),
        missing=pd.Series(missing, index=opened.index, dtype=object),
    )


def broken_paths(opened: pd.DataFrame) -> pd.DataFrame:
    """Return the rows whose steps differ from the opened credits by more than `PATH_TOLERANCE`.

    A row with no vote whose steps close on the opened credits (credits carried over, for example)
    is not broken.
    """
    broken: pd.DataFrame = opened[_where(opened["missing"], lambda m: abs(m) > PATH_TOLERANCE)]
    return broken
