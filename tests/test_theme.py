import re
from pathlib import Path

import pytest

from web.build import main
from web.theme import COLOURS, Pair, tokens_css

MIN_TEXT_CONTRAST = {"ink": 4.5, "ink-2": 4.5, "link": 4.5, "focus": 3.0, "line-strong": 3.0}


def luminance(colour: str) -> float:
    """Relative luminance of `#rrggbb` (WCAG 2.x)."""
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("token", MIN_TEXT_CONTRAST)
def test_token_reaches_its_contrast_on_the_surface(token: str, mode: str) -> None:
    ratio = contrast(getattr(COLOURS[token], mode), getattr(COLOURS["surface"], mode))
    assert ratio >= MIN_TEXT_CONTRAST[token]


def test_contrast_formula_gives_the_wcag_extremes() -> None:
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast("#777777", "#777777") == pytest.approx(1.0)


def fallback_blocks(css: str) -> dict[str, str]:
    """Split the `@supports not` part of `tokens.css` into its three blocks."""
    fallback = css.split("@supports not", 1)[1]
    root, rest = fallback.split("@media (prefers-color-scheme: dark)", 1)
    system_dark, stored_dark = rest.split(':root[data-theme="dark"]', 1)
    return {"light": root, "system dark": system_dark, "stored dark": stored_dark}


@pytest.mark.parametrize("token", list(COLOURS))
def test_each_token_has_its_value_in_every_block_of_tokens_css(token: str) -> None:
    css = tokens_css()
    pair = COLOURS[token]
    blocks = fallback_blocks(css)
    assert f"--{token}: light-dark({pair.light}, {pair.dark});" in css.split("@supports")[0]
    assert f"--{token}: {pair.light};" in blocks["light"]
    assert f"--{token}: {pair.dark};" in blocks["system dark"]
    assert f"--{token}: {pair.dark};" in blocks["stored dark"]


def test_a_stored_choice_sets_the_colour_scheme_and_the_system_scheme_allows_both() -> None:
    css = tokens_css()
    assert re.search(r":root \{\n  color-scheme: light dark;", css)
    assert ':root[data-theme="light"] {\n  color-scheme: light;\n}' in css
    assert ':root[data-theme="dark"] {\n  color-scheme: dark;\n}' in css


def test_changing_one_colour_changes_tokens_css_and_the_favicon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(COLOURS, "ink", Pair("#010203", "#fafbfc"))
    assert main([str(tmp_path)]) == 0
    for name in ("tokens.css", "favicon.svg"):
        text = (tmp_path / name).read_text()
        assert "#010203" in text and "#fafbfc" in text
    assert ".ink { fill: #010203; }" in (tmp_path / "favicon.svg").read_text()
