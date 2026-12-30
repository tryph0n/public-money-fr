"""The words of a chart: its last figure and the sentence that a reader sees under the drawing.

A drawing gives nothing to a screen reader, so its sentence gives in words the first and the last
value of a series, with their dates, and its extremes (`Extremes`): the highest value of an amount,
the highest and the lowest of a balance or a gap. The build makes it from the values that the chart
draws: a refresh of the data changes the sentence, and a page types no year and no value in it. A
sentence gives facts, with no reason and no judgment (`docs/wording_rules.md`).

A page gives the values, the function that writes one with its unit, and the words that only it
knows, such as the series that the sentence speaks of. Two values are the same when their texts
are, because the reader sees the texts.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from web.amounts import balance_word
from web.marts import none_if_missing
from web.model import Break, Reading
from web.typography import capital, list_of

type Amount = Callable[[float], str]
"""Writes a value with its unit: « 441,2 Md€ »."""
type Dated = tuple[str, Any]
"""A date as it follows a value in a sentence (« en 2025 », « fin mars 2026 »), then the value:
`None` or a missing value of a mart where the source has none."""
type Meaning = Callable[[float], str]
"""Gives in words what a value is, by its sign: « un déficit » (`web.amounts.by_sign`)."""

HIGHEST, LOWEST = "valeur la plus haute", "valeur la plus basse"
NAMED = 3
"""The dates or names that a sentence gives for one value: a small series can hold it ten times."""
AT_LEAST_THREE = 3
"""The values of a series that make its highest and its lowest more than its two ends."""


@dataclass(frozen=True)
class Extremes:
    """The words that name the highest and the lowest value of a series in its sentence.

    Attributes:
        highest: What the highest value is, or "" when the sentence leaves it out.
        lowest: What the lowest value is, or "" when the sentence leaves it out.
        signed: Whether the sentence keeps their minus sign, which the words « déficit le plus
            élevé » already say.
    """

    highest: str = ""
    lowest: str = ""
    signed: bool = True


TOP = Extremes(highest=HIGHEST)
"""For an amount."""
BOTTOM = Extremes(lowest=LOWEST)
"""For a value that stays below zero and has no word of its own for its size."""
BOTH = Extremes(HIGHEST, LOWEST)
"""For a gap, whose two signs say two things."""
NEITHER = Extremes()
"""For a series whose years do not all compare: an extreme would compare them."""
DEFICITS = Extremes("déficit le plus faible", "déficit le plus élevé", signed=False)
"""For a balance that is never above zero: its highest value is its smallest deficit."""


def _listed(items: Sequence[str], others: str) -> str:
    """Return the items, the first ones only when there are many: « a, b, c et 4 autres fois »."""
    if len(items) <= NAMED:
        return list_of(list(items))
    return f"{', '.join(items[:NAMED])} et {len(items) - NAMED} {others}"


def _dates(items: Sequence[str]) -> str:
    return _listed(items, "autre fois" if len(items) == NAMED + 1 else "autres fois")


def _course(
    known: list[tuple[str, float]], amount: Amount, extremes: Extremes, *, hole: bool
) -> str:
    """Return the sentences on the values of a series that has at least one.

    Args:
        known: The dates and the values that the source gives.
        amount: Writes a value with its unit.
        extremes: The words of the highest and the lowest value.
        hole: Whether the source lacks a value between the first and the last one.
    """
    texts = [(when, amount(value)) for when, value in known]
    (first_when, first), (last_when, last) = texts[0], texts[-1]
    if len(texts) == 1:
        return f"une seule valeur, {first} {first_when}."
    if len({text for _, text in texts}) == 1:
        if hole:
            return (
                f"la même valeur, {first}, {first_when}, {last_when} et chaque fois que la source "
                "en donne une entre les deux."
            )
        return f"toujours la même valeur, {first}, {first_when} comme {last_when}."
    values = [value for _, value in known]
    sought = [
        (name, value)
        for name, value in ((extremes.highest, max(values)), (extremes.lowest, min(values)))
        if name
    ]
    at_end: dict[str, str] = {}
    apart = []
    for name, value in sought if len(texts) >= AT_LEAST_THREE else ():
        extreme = amount(value)
        within = [when for when, text in texts[1:-1] if text == extreme]
        if extreme in (first, last):
            at_end[extreme] = f" ({name}{f', comme {_dates(within)}' if within else ''})"
        else:
            size = extreme if extremes.signed else amount(abs(value))
            apart.append(f"{name} : {size} {_dates(within)}")
    if first == last:
        ends = f"{first} {first_when} comme {last_when}{at_end.get(first, '')}."
    else:
        ends = (
            f"de {first} {first_when}{at_end.get(first, '')} "
            f"à {last} {last_when}{at_end.get(last, '')}."
        )
    return f"{ends} {capital(' ; '.join(apart))}." if apart else ends


def _in_words(value: float, amount: Amount, meaning: Meaning) -> str:
    """Return what a value is, as the reader sees it: one that its text rounds to 0 is zero."""
    return meaning(0.0 if amount(value) == amount(0.0) else value)


def reading(
    points: Iterable[Dated],
    amount: Amount,
    *,
    subject: str = "",
    extremes: Extremes = TOP,
    meaning: Meaning | None = None,
    after: str = "",
    computed: bool = False,
) -> Reading:
    """Return the figure and the sentence of a series: its first and last values, its extremes.

    A value that the source lacks is never one of them: the last value is the last one that exists,
    and the sentence then says that nothing comes after it.

    Args:
        points: The values of the series in the order of time.
        amount: Writes a value with its unit.
        subject: The series that the sentence speaks of, in lower case (« budget dépensé »), when
            the chart draws several or when a choice changes what it draws.
        extremes: The words of its highest and lowest values: `TOP`, `BOTH`, `BOTTOM`, `NEITHER`.
        meaning: Gives the words of the last value beside the figure. A figure with a sign needs
            them: « −8,3 Md€ » alone does not say what is below what.
        after: What the reader must know to compare the values, as a whole sentence.
        computed: Whether the site computes the values: one that lacks an input is then « non
            calculable », and « pas de valeur » is for an amount that the source does not give.
    """
    absent = "non calculable" if computed else "pas de valeur"
    every = [(when, none_if_missing(value)) for when, value in points]
    known = [(when, float(value)) for when, value in every if value is not None]
    places = [place for place, (_, value) in enumerate(every) if value is not None]
    named = f"{subject} : " if subject else ""
    if not known:
        return Reading(f"{capital(f'{named}{absent}')}.")
    when, last = known[-1]
    hole = places[-1] - places[0] >= len(places)
    sentences = [
        capital(f"{named}{_course(known, amount, extremes, hole=hole)}"),
        f"{capital(absent)} ensuite." if every[-1][1] is None else "",
        after,
    ]
    beside = [when, subject, _in_words(last, amount, meaning) if meaning else ""]
    return Reading(" ".join(filter(None, sentences)), amount(last), ", ".join(filter(None, beside)))


def balance_reading(
    points: Iterable[Dated], amount: Amount, *, subject: str = "", after: str = ""
) -> Reading:
    """Return the reading of a balance: its last value is « un déficit » or « un excédent ».

    When no value is above zero, the extremes are the smallest and the largest deficit. « Valeur la
    plus haute » of such a series is its smallest deficit, and a reader can take it for the largest.
    The arguments are those of `reading`.
    """
    every = [(when, none_if_missing(value)) for when, value in points]
    known = [float(value) for _, value in every if value is not None]
    surplus = any(value > 0 and amount(value) != amount(0.0) for value in known)
    return reading(
        every,
        amount,
        subject=subject,
        extremes=BOTH if surplus else DEFICITS,
        meaning=balance_word,
        after=after,
    )


def by_year(values: Iterable[tuple[int, Any]]) -> list[Dated]:
    """Return the values of a series of years as `reading` takes them: « en 2025 »."""
    return [(f"en {year}", value) for year, value in values]


def since_break(
    values: Iterable[tuple[int, Any]], amount: Amount, broken: Break, subject: str = ""
) -> Reading:
    """Return the reading of a series of years whose measure changes at a break.

    The amounts before that year do not compare directly with the later ones, so the sentence
    starts there and says so. A series that ends before it is read as any other.
    """
    every = [(int(year), none_if_missing(value)) for year, value in values]
    since = [(year, value) for year, value in every if year >= broken.year]
    if all(value is None for _, value in since) or len(since) == len(every):
        found = reading(by_year(every), amount, subject=subject)
    else:
        warning = f"Les montants d’avant {broken.year} ne se comparent pas directement."
        found = reading(by_year(since), amount, subject=subject, after=warning)
    return replace(found, broken=broken)


def _named(items: Iterable[tuple[str, Any]], amount: Amount, pick: Callable[..., float]) -> str:
    """Return the highest or the lowest value with its names: « 87,7 Md€ (Défense) », or ""."""
    known = [(name, float(v)) for name, value in items if (v := none_if_missing(value)) is not None]
    if not known:
        return ""
    text = amount(pick(value for _, value in known))
    names = [name for name, value in known if amount(value) == text]
    if len(names) > 1:  # a name can hold « et » and commas of its own
        names = [f"« {name} »" for name in names]
    return f"{text} ({_listed(names, 'autre' if len(names) == NAMED + 1 else 'autres')})"


def ranking(
    when: str,
    total: tuple[str, Any],
    highest: Mapping[str, Sequence[tuple[str, Any]]],
    amount: Amount,
    *,
    lowest: bool = False,
    meaning: Meaning | None = None,
) -> Reading:
    """Return the reading of a chart of one date: its total, and its highest value with its name.

    Args:
        when: The date (« en 2025 »).
        total: What the figure gives, with its value (« toutes les missions »).
        highest: The name and the value of each bar or flow, under the words that name the highest
            of them: `HIGHEST`, or one entry for each side of a chart that has two.
        amount: Writes a value with its unit.
        lowest: Whether to give the lowest value too, for a gap.
        meaning: Gives the words of the total beside the figure, as for `reading`.
    """
    sought = [(words, _named(items, amount, max)) for words, items in highest.items()]
    if lowest:
        every = [item for items in highest.values() for item in items]
        sought.append((LOWEST, _named(every, amount, min)))
    found = " ; ".join(f"{words} : {value}" for words, value in sought if value)
    name, value = total
    sentence, beside = f"{capital(when)}, {found or 'pas de valeur'}.", f"{when}, {name}"
    if none_if_missing(value) is None:
        return Reading(sentence, beside=beside)
    if meaning:
        beside += f", {_in_words(float(value), amount, meaning)}"
    return Reading(sentence, amount(float(value)), beside)
