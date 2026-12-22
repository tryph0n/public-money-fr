import pytest

from core.markdown import escape

SPECIAL = "\\ ` * _ { } [ ] < > | # & ~"


def test_each_markup_character_is_escaped_with_a_backslash() -> None:
    assert escape(SPECIAL) == r"\\ \` \* \_ \{ \} \[ \] \< \> \| \# \& \~"


def test_lines_and_spaces_are_joined_with_one_space() -> None:
    assert escape("a  b\nc\r\n d ") == "a b c d"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Page: https://example.org/a_b/c-d?x=1&y=2 and <programme> with **bold**",
            r"Page: https://example.org/a_b/c-d?x=1&y=2 and \<programme\> with \*\*bold\*\*",
        ),
        (
            "Ends with https://example.org/legal_notice_.",
            "Ends with https://example.org/legal_notice_.",
        ),
        (
            "two https://a.org/x_y and https://b.org/p_q_",
            "two https://a.org/x_y and https://b.org/p_q_",
        ),
        ("no url a_b", r"no url a\_b"),
        (
            "see HTTPS://Example.org/a_b_c and Http://x.org/_y_",
            "see HTTPS://Example.org/a_b_c and Http://x.org/_y_",
        ),
        ("see www.example.org/a_b_ now", "see www.example.org/a_b_ now"),
        ("(www.example.org/a_b) x_y", r"(www.example.org/a_b) x\_y"),
        ("a_www.example.org b", r"a\_www.example.org b"),
        ("https://example.org/a>b", "https://example.org/a&gt;b"),
        ("x https://example.org/a_b<c", "x https://example.org/a_b&lt;c"),
        ("x https://example.org/a_b<<c", r"x https://example.org/a_b&lt;\<c"),
        ("https://example.org/?q=a|b and a|b", r"https://example.org/?q=a%7Cb and a\|b"),
    ],
    ids=[
        "url and markup",
        "url then full stop",
        "two urls",
        "no url",
        "upper-case scheme",
        "www address",
        "www after a parenthesis",
        "www glued to a word",
        "greater-than right after a url",
        "less-than right after a url",
        "two less-than after a url",
        "pipe in a url and outside",
    ],
)
def test_a_bare_url_gets_no_escape_character_inside_or_right_after_it(
    text: str, expected: str
) -> None:
    assert escape(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("- a bullet", r"\- a bullet"),
        ("+ a bullet", r"\+ a bullet"),
        ("1. first", r"1\. first"),
        ("12) second", r"12\) second"),
        ("-", r"\-"),
        ("  - after spaces", r"\- after spaces"),
        ("a - b, 2. c, 3) d", "a - b, 2. c, 3) d"),
        ("-1 degree and 1.5 times", "-1 degree and 1.5 times"),
        ("2024-01 starts", "2024-01 starts"),
        ("1234567890. too long for a marker", "1234567890. too long for a marker"),
    ],
    ids=[
        "hyphen",
        "plus",
        "number-dot",
        "number-parenthesis",
        "hyphen-alone",
        "after-spaces",
        "elsewhere",
        "no-space-after",
        "date",
        "ten-digits",
    ],
)
def test_a_text_that_starts_with_a_list_marker_does_not_open_a_list(text, expected) -> None:
    assert escape(text) == expected
