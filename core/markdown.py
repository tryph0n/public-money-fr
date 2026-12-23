"""Write the parts that the Markdown pages of the project share.

The dataset card and the generated pages of the documentation (data catalogue, data dictionary,
coverage and quality) use them, so a fix of the rules reaches each one. The module imports
nothing from the project, so `core.tables` and `core.publish` can both use it.
"""

import re

_MARKUP = re.compile(r"([\\`*_{}\[\]<>|#&~])")
_URL = re.compile(r"(?i:https?://|(?<![^\s(])www\.)[^\s<>]+")
_LIST_MARKER = re.compile(r"^(\d{1,9}(?=[.)](?: |$))|(?=[-+](?: |$)))")
_AFTER_URL = {"<": "&lt;", ">": "&gt;"}


def escape(text: str) -> str:
    """Escape the characters that Markdown reads as markup, and join the lines.

    A backslash before an ASCII punctuation character is an escape in CommonMark, so the
    reader sees the text as given. A bare URL stays as written, because the Hub (and any
    renderer with the GitHub Flavored Markdown autolink) makes a link of it, and an escape
    character inside the URL or right after it would become part of its address:

    - A URL is `http://` or `https://` in any case, or `www.` after a space, an opening
      parenthesis or the start of the text, up to the next space, `<` or `>`.
    - A `<` or `>` right after a URL is written as `&lt;` or `&gt;`, which ends the link and
      shows the character.
    - A `|` inside a URL is written `%7C`: a table cell ends at an unescaped `|`, and the
      backslash that escapes it would show in a text that is not in a table.
    - A text that starts with a list marker (`-` or `+`, or up to nine digits and `.` or `)`,
      then a space or the end of the text) gets a backslash before the marker character, so it
      does not open a nested list after a list marker of the page. The same characters
      elsewhere in the text stay as written.

    Limits: a character glued to the end of a URL stays in the URL, so write a space after a
    URL, or end the text with it. A URL is not escaped, so two URLs with a `*` or a `_` in one
    text make the words between them italic.

    Args:
        text: The text; its lines are joined with one space.

    Returns:
        The text, escaped, with no line break.
    """
    normal = join_spaces(text)
    parts: list[str] = []
    end = 0
    for match in _URL.finditer(normal):
        parts.append(_MARKUP.sub(r"\\\1", normal[end : match.start()]))
        parts.append(match.group().replace("|", "%7C"))
        end = match.end()
        if normal[end : end + 1] in _AFTER_URL:
            parts.append(_AFTER_URL[normal[end]])
            end += 1
    parts.append(_MARKUP.sub(r"\\\1", normal[end:]))
    return _LIST_MARKER.sub(r"\1\\", "".join(parts))


def join_spaces(text: str) -> str:
    """Return a text on one line, with single spaces and no space at its ends.

    Each run of whitespace (spaces, tabs, line breaks) becomes one space.
    """
    return " ".join(text.split())


def year_range(first_year: int, last_year: int) -> str:
    """Return a range of years as text: `2012`, or `2012 to 2014`.

    Args:
        first_year: The first year.
        last_year: The last year, included.

    Returns:
        The one year, or the first and the last.
    """
    return str(first_year) if first_year == last_year else f"{first_year} to {last_year}"
