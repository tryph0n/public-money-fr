"""The figures of the page « Dépenses : voté et exécuté », from two marts of the finance dataset.

Plain functions on data frames: no HTML, no chart. Amounts are `Decimal` in euros; a value that a
mart lacks is `None`. The page (`web.pages.depenses`) turns them into rows and sentences.

A total adds every row that a stage holds. A programme with one stage only therefore counts in one
total and not in the other, which `Total` lists next to the figure.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, cast

import pandas as pd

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

REFUND_PROGRAMMES = ("200", "201")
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

NO_VALUE_REASONS = {
    "voted_2010": (
        "Le budget voté de 2010 vient de la colonne « 2010 » de la loi de finances pour 2011, qui "
        "reprend les programmes de 2011 : l’écart n’est pas calculable."
    ),
    "no_voted_no_executed": "Ni budget voté ni budget dépensé : il n’y a rien à comparer.",
    "no_voted_part": "Ce budget n’a pas de budget voté cette année dans les données.",
    "no_voted_row": (
        "Pas de budget voté pour ce programme cette année : l’écart n’est pas calculable."
    ),
    "no_executed_part": "Ce budget n’a pas de budget dépensé cette année dans les données.",
    "no_executed_row": (
        "Pas de budget dépensé pour ce programme cette année : l’écart n’est pas calculable."
    ),
    "voted_zero": (
        "Le budget voté est nul : l’écart en euros se calcule, l’écart en pourcentage ne se "
        "calcule pas."
    ),
}
"""One sentence for each `no_gap_reason` of the programme mart, the only place that words them."""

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
        voted_2010: Whether the voted amounts are those of 2010 on the programmes of 2011.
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
    voted_2010: bool


def each(frame: pd.DataFrame) -> list[Any]:
    """Return the rows as named tuples typed `Any`: pandas types a field as every dtype."""
    return list(frame.itertuples())


QUOTED = re.compile(r"(?<![^\W\d_])'([^']+)'(?![^\W\d_])")
"""A word group between straight single quotes in a label (`Plan 'France Très haut débit'`)."""


def guillemets(label: str | None) -> str | None:
    """Return a label with its straight single quotes as French quotation marks."""
    return None if label is None else QUOTED.sub("\u00ab\u00a0\\1\u00a0\u00bb", label)


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of a mart with `None` for missing values and French quotation marks."""
    rows = frame.astype(object)
    rows = rows.where(rows.notna(), None)
    rows["year"] = rows["year"].astype(int)
    for column in rows.columns.intersection(["programme_label", "mission_label"]):
        rows[column] = rows[column].map(guillemets)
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


def _listed(rows: pd.DataFrame) -> tuple[Listed, ...]:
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
    voted_2010 = "voted_2010" in set(group["no_gap_reason"].dropna())
    comparable = voted is not None and executed is not None and not voted_2010
    zero = group[_where(group["voted"], lambda v: v == 0)]
    return Total(
        year=year,
        part=part,
        voted=voted,
        executed=executed,
        gap=executed - voted if comparable else None,  # type: ignore[operator]
        voted_only=_listed(group[group["no_gap_reason"] == "no_executed_row"]),
        executed_only=_listed(group[group["no_gap_reason"] == "no_voted_row"]),
        voted_zero=_listed(zero[_where(zero["executed"], lambda e: e > 0)]),
        refunds=bool(group["programme_code"].isin(REFUND_PROGRAMMES).any()),
        voted_2010=voted_2010,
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


def part_notes(total: Total) -> list[str]:
    """Return what a stage lacks in a total, as the reasons of the mart say it."""
    notes = []
    if total.voted is None:
        notes.append(NO_VALUE_REASONS["no_voted_part"])
    elif total.voted_2010:
        notes.append(NO_VALUE_REASONS["voted_2010"])
    if total.executed is None:
        notes.append(NO_VALUE_REASONS["no_executed_part"])
    return notes


def families(rows: pd.DataFrame, fallback: dict[str, str]) -> dict[str, str]:
    """Return the French name of each mission family, by its stable key.

    The name is the latest mission label of the family; `fallback` gives one to a family that has
    no label in any year.
    """
    named = rows.dropna(subset=["mission_label"]).sort_values("year")
    names = named.groupby("mission_family")["mission_label"].last().to_dict()
    return {
        family: names.get(family) or fallback[family]
        for family in sorted(rows["mission_family"].unique())
    }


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
