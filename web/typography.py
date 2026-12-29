"""French typography of the site: spaces before signs, units and apostrophes, and the minus sign."""

import datetime
import re
import unicodedata
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import SupportsFloat

NO_BREAK_SPACE = "\u00a0"
NARROW_NO_BREAK_SPACE = "\u202f"
MINUS_SIGN = "\u2212"

STRAIGHT_APOSTROPHE = re.compile(r"(?<=[^\W\d_])'(?=[^\W\d_])")
"""A straight apostrophe between two letters, which `french` sets as U+2019."""

SINGLE_QUOTED = re.compile(r"(?<!\w)'([^']+)'(?!\w)")
"""A group between straight single quotes that no letter touches outside (`Plan 'X'`)."""

DOUBLE_QUOTED = re.compile(r'(?<!\w)"([^"]+)"')
"""A group between straight double quotes."""

NESTED_GUILLEMETS = re.compile("«[^«»]*(?:«[^«»]*»[^«»]*)+»")
"""A group between guillemets that holds another one: « La mission « Défense » en 2025 »."""

INNER_GUILLEMETS = re.compile(r"(?<!^)«\s*([^«»]*?)\s*»")
"""The groups inside one that `NESTED_GUILLEMETS` finds, which starts with its outer «."""

MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)

SHORT_MONTHS = (
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)

_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (STRAIGHT_APOSTROPHE, "\u2019"),
    (SINGLE_QUOTED, "\u00ab \\1 \u00bb"),
    (DOUBLE_QUOTED, "\u00ab \\1 \u00bb"),
    (re.compile(r"\u00ab(?=\S)"), "\u00ab "),
    (re.compile(r"(?<=\S)\u00bb"), " \u00bb"),
    (re.compile(r" (?=[?!;])"), NARROW_NO_BREAK_SPACE),
    (re.compile(r" (?=[:\u00bb])|(?<=\u00ab) "), NO_BREAK_SPACE),
    (re.compile(r"(?<=\d) (?=%|(?:Md?)?\u20ac)"), NARROW_NO_BREAK_SPACE),
    (re.compile(r"(?<=\d) (?=points?\b|ETPT\b)"), NO_BREAK_SPACE),
)


def french(text: str) -> str:
    """Return `text` with the French spaces, the curly apostrophe and the guillemets.

    Args:
        text: Plain text with ordinary spaces, straight apostrophes and straight quotes.

    Returns:
        The text with U+202F before `?`, `!`, `;` and between a number and `%`, `€`, `M€` or `Md€`,
        U+00A0 before `:` and `»` and after `«`, U+2019 between two letters, and a pair of
        straight quotes (single, with no letter outside, or double) as `«` and `»` with their
        spaces. A group between guillemets inside another one takes `“` and `”`, so that a reader
        sees which one ends. An odd quote stays as it is.
    """
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return NESTED_GUILLEMETS.sub(lambda m: INNER_GUILLEMETS.sub(r"“\1”", m[0]), text)


def number(value: SupportsFloat, decimals: int) -> str:
    """Return a number in the form of the site: decimal comma, U+202F between thousands, U+2212.

    The charts write numbers with the locale `NUMBER_LOCALE` of `web.charts` (d3-format), and a page
    shows both next to each other, so a table gives the same text. d3-format rounds the exact value
    of the number and an exact tie away from zero; so does this, where `format` rounds a tie to the
    even digit. A negative number that rounds to zero has no sign, as in d3-format.

    Args:
        value: A finite number. A `Decimal` becomes a float first, as in the data of a chart.
        decimals: The number of decimals, the same for each value of a column.
    """
    as_float = float(value)
    rounded = Decimal(abs(as_float)).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
    text = f"{rounded:,f}".replace(",", NARROW_NO_BREAK_SPACE).replace(".", ",")
    return f"{MINUS_SIGN}{text}" if as_float < 0 and rounded else text


def signed(value: SupportsFloat, decimals: int = 1) -> str:
    """Return a number with its sign, the plus sign included; one that rounds to 0 has none."""
    text = number(value, decimals)
    return f"+{text}" if float(value) > 0 and text != number(0, decimals) else text


def long_date(day: datetime.date) -> str:
    """Return a date as a reader writes it in French: « 1er mars 2026 », « 30 novembre 2026 ».

    The spaces do not break, so that a date does not split between two lines.
    """
    first = "1er" if day.day == 1 else str(day.day)
    return f"{first}{NO_BREAK_SPACE}{MONTHS[day.month - 1]}{NO_BREAK_SPACE}{day.year}"


def capital(text: str) -> str:
    """Return a text with a capital at its start and its other letters as they are."""
    return text[:1].upper() + text[1:]


def list_of(items: list[str]) -> str:
    """Return the items as « a », « a et b » or « a, b et c »."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} et {items[-1]}"


def year_list(years: Sequence[int]) -> str:
    """Return sorted years as « 2002 à 2005, 2007 et 2011 à 2015 »: three in a row make a range."""
    parts: list[str] = []
    start = 0
    for end in range(1, len(years) + 1):
        if end == len(years) or years[end] != years[end - 1] + 1:
            run = years[start:end]
            parts.extend([f"{run[0]} à {run[-1]}"] if len(run) > 2 else map(str, run))
            start = end
    return list_of(parts)


def alphabetical(text: str) -> str:
    """Return the key that sorts French texts: « Écologie » comes with the E, not after the Z."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def period(years: list[int]) -> str:
    """Return « En 2019 », « De 2019 à 2021 » for consecutive years, else « En 2019 et 2021 »."""
    if len(years) == 1:
        return f"En {years[0]}"
    if years == list(range(years[0], years[-1] + 1)):
        return f"De {years[0]} à {years[-1]}"
    return f"En {list_of([str(year) for year in years])}"
