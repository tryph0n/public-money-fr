"""French typography of the text of a page: spaces before signs, units and apostrophes."""

import re

NO_BREAK_SPACE = "\u00a0"
NARROW_NO_BREAK_SPACE = "\u202f"

_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<=[^\W\d_])'(?=[^\W\d_])"), "\u2019"),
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
