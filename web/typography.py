"""French typography of the site: spaces before signs, units and apostrophes, and the minus sign."""

import re

NO_BREAK_SPACE = "\u00a0"
NARROW_NO_BREAK_SPACE = "\u202f"
MINUS_SIGN = "\u2212"

STRAIGHT_APOSTROPHE = re.compile(r"(?<=[^\W\d_])'(?=[^\W\d_])")
"""A straight apostrophe between two letters, which `french` sets as U+2019."""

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
