import re
from pathlib import Path

import pytest

from web.build import main
from web.theme import COLOURS, FOLDERS, TONES, Pair, tokens, tokens_css

TEXT, GRAPHIC = 4.5, 3.0


def luminance(colour: str) -> float:
    """Relative luminance of `#rrggbb` (WCAG 2.x)."""
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def colour(name: str, mode: str) -> str:
    """Return the value of a colour by the name of its custom property."""
    return str(getattr(tokens()[name], mode))


SHEET_PAIRS = [
    *[(name, "surface", TEXT) for name in ("ink", "ink-2", "link")],
    *[(name, "surface", GRAPHIC) for name in ("focus", "line-strong", *TONES)],
    ("ink", "desk", TEXT),
    ("ink-2", "desk", TEXT),
    ("focus", "desk", GRAPHIC),
    ("line-strong", "desk", GRAPHIC),
    ("surface", "trunk", TEXT),
    ("trunk", "surface", GRAPHIC),
    *[(name, "folder-" + key, TEXT) for key in FOLDERS for name in ("ink", "on-folder")],
]
"""Each pair that the ticket names, as (foreground, background, least ratio): text is 4.5:1 on each
of its backgrounds (WCAG 2.2, 1.4.3), and a line, an outline, the border of a control and the focus
ring are 3:1 on the sheet (1.4.11). A data colour and the second text are never on a folder."""


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize(("front", "back", "least"), SHEET_PAIRS)
def test_each_pair_of_colours_reaches_its_contrast_in_both_themes(
    front: str, back: str, least: float, mode: str
) -> None:
    assert contrast(colour(front, mode), colour(back, mode)) >= least


def test_contrast_formula_gives_known_ratios() -> None:
    assert contrast("#7c8290", "#ffffff") == pytest.approx(3.85, abs=0.01)
    assert contrast("#474d5c", "#ffffff") == pytest.approx(8.45, abs=0.01)
    assert contrast("#eceef3", "#1d212b") == pytest.approx(13.87, abs=0.01)


def fallback_blocks(css: str) -> dict[str, str]:
    """Split the `@supports not` part of `tokens.css` into its three blocks.

    The two dark ones are for the screen only, so that a printed page is light.
    """
    fallback = css.split("@supports not", 1)[1]
    root, rest = fallback.split("@media screen and (prefers-color-scheme: dark)", 1)
    system_dark, stored_dark = rest.split("@media screen {", 1)
    return {"light": root, "system dark": system_dark, "stored dark": stored_dark}


@pytest.mark.parametrize("token", list(tokens()))
def test_each_token_has_its_value_in_every_block_of_tokens_css(token: str) -> None:
    css = tokens_css()
    pair = tokens()[token]
    blocks = fallback_blocks(css)
    assert f"--{token}: light-dark({pair.light}, {pair.dark});" in css.split("@supports")[0]
    assert f"--{token}: {pair.light};" in blocks["light"]
    assert f"--{token}: {pair.dark};" in blocks["system dark"]
    assert ':root:not([data-theme="light"])' in blocks["system dark"]
    assert f"--{token}: {pair.dark};" in blocks["stored dark"]
    assert ':root[data-theme="dark"]' in blocks["stored dark"]


def test_a_stored_choice_sets_the_colour_scheme_and_the_system_scheme_allows_both() -> None:
    css = tokens_css()
    assert re.search(r":root \{\n  color-scheme: light dark;", css)
    for choice in ("light", "dark"):
        pattern = rf':root\[data-theme="{choice}"\]\s*\{{\s*color-scheme:\s*{choice};'
        assert re.search(pattern, css)


def test_changing_one_colour_changes_tokens_css_and_the_favicon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(COLOURS, "ink", Pair("#010203", "#fafbfc"))
    assert main([str(tmp_path)]) == 0
    for name in ("tokens.css", "favicon.svg"):
        text = (tmp_path / name).read_text()
        assert "#010203" in text and "#fafbfc" in text
    assert ".ink { fill: #010203; }" in (tmp_path / "favicon.svg").read_text()
