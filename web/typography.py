"""French typography of the site: spaces before signs, units and apostrophes, and the minus sign."""

import datetime
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import SupportsFloat

NO_BREAK_SPACE = "\u00a0"
NARROW_NO_BREAK_SPACE = "\u202f"
MINUS_SIGN = "\u2212"

STRAIGHT_APOSTROPHE = re.compile(r"(?<=[^\W\d_])'(?=[^\W\d_])")
"""A straight apostrophe between two letters, which `french` sets as U+2019."""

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

_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (STRAIGHT_APOSTROPHE, "\u2019"),
    (re.compile(r" (?=[?!;])"), NARROW_NO_BREAK_SPACE),
    (re.compile(r" (?=[:\u00bb])|(?<=\u00ab) "), NO_BREAK_SPACE),
    (re.compile(r"(?<=\d) (?=%|(?:Md)?\u20ac)"), NARROW_NO_BREAK_SPACE),
)


def french(text: str) -> str:
    """Return `text` with the French spaces and the curly apostrophe.

    Args:
        text: Plain text with ordinary spaces and straight apostrophes.

    Returns:
        The text with U+202F before `?`, `!`, `;` and between a number and `%`, `€` or `Md€`,
        U+00A0 before `:` and `»` and after `«`, and U+2019 between two letters.
    """
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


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


def long_date(day: datetime.date) -> str:
    """Return a date as a reader writes it in French: « 1er mars 2026 », « 30 novembre 2026 »."""
    first = "1er" if day.day == 1 else str(day.day)
    return f"{first} {MONTHS[day.month - 1]} {day.year}"
