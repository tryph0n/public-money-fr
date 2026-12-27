"""The colours and fonts of the site: the one place to change them.

The writer turns this module into `tokens.css`, `favicon.svg` and, through `web/chart_look.py`, the
two looks of the charts (`chart-themes.js`) at each build, and the style sheet reads colours only
through `var(--...)`. A change of colour is therefore one edit here, and a page and its charts
always share their colours. Each colour is a pair (light theme, dark theme) chosen for its own
surface, not computed: an inverted colour on a dark surface reads as a neon accent.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pair:
    """A colour in the light theme and in the dark theme, as `#rrggbb`."""

    light: str
    dark: str


INK = Pair("#1e2430", "#e8e9ec")
SURFACE = Pair("#ffffff", "#17191d")

COLOURS: dict[str, Pair] = {
    "surface": SURFACE,
    "ink": INK,
    "ink-2": Pair("#5b6270", "#a3a8b2"),
    "line-strong": Pair("#878d97", "#6c727c"),
    "rule": Pair("#e4e6ea", "#2e3238"),
    "link": INK,
    "focus": INK,
}
"""Roles of the interface. Links and the focus ring are in ink, so a colour on a page keeps one
meaning for data. `rule` draws decoration only; `line-strong` draws the lines that must stay
visible."""

TONES: dict[str, Pair] = {
    "debt": Pair("#2d5fb4", "#6f9ae8"),
    "balance": Pair("#913e4b", "#cf6b78"),
    "spending": Pair("#2da68e", "#32b699"),
    "revenue": Pair("#865602", "#b97c17"),
    "announced-0": Pair("#8c919a", "#6d727b"),
    "announced-1": Pair("#6b717b", "#8f949d"),
    "announced-2": Pair("#4b515c", "#b6bac2"),
}
"""Tones of the charts: one pair for each concept, the same on every page, so a reader learns that
one colour means one concept. The three `announced` tones are the laws, oldest to latest: the older
the law, the fainter the grey. Each tone is at least 3:1 on the surface in both themes (WCAG 2.2,
success criterion 1.4.11); `LINE_ONLY_TONES` are the ones under 4.5:1 in a theme, which colour no
text (1.4.3)."""

LINE_ONLY_TONES = frozenset({"spending", "announced-0"})
"""The tones that draw lines and areas, never text: `spending` is 3.02:1 on the light surface and
the faintest law 3.17:1."""

THEME_KEY = "public-money-fr.theme"
"""Key of `localStorage` that holds the chosen theme. The project sites of one GitHub account share
an origin, so a short key such as `theme` would collide with another site."""

FONT_TEXT = '"PMF Serif", ui-serif, Georgia, Cambria, "Times New Roman", serif'
FONT_UI = '"PMF Sans", system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif'
FONT_CODE = 'ui-monospace, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace'

FONTS: dict[str, str] = {"font-text": FONT_TEXT, "font-ui": FONT_UI, "font-code": FONT_CODE}


def _block(selector: str, lines: list[str], indent: str = "") -> str:
    body = "\n".join(f"{indent}  {line}" for line in lines)
    return f"{indent}{selector} {{\n{body}\n{indent}}}"


def _values(mode: str) -> list[str]:
    return [f"--{name}: {getattr(pair, mode)};" for name, pair in COLOURS.items()]


def tokens_css() -> str:
    """Return the text of `tokens.css`: colours as `light-dark()` pairs, fonts, theme rules.

    A browser without `light-dark()` drops each pair, so a fallback under `@supports not` gives
    the light values, the dark values under `prefers-color-scheme: dark` when no light choice is
    stored, and the dark values for a stored dark choice.

    A printed page is light in each theme, because browsers leave the backgrounds out by default,
    and light ink does not read on white.
    """
    pairs = [f"--{name}: light-dark({p.light}, {p.dark});" for name, p in COLOURS.items()]
    fonts = [f"--{name}: {stack};" for name, stack in FONTS.items()]
    fallback = "\n".join(
        [
            "@supports not (color: light-dark(#000, #fff)) {",
            _block(":root", _values("light"), "  "),
            "  @media screen and (prefers-color-scheme: dark) {",
            _block(':root:not([data-theme="light"])', _values("dark"), "    "),
            "  }",
            "  @media screen {",
            _block(':root[data-theme="dark"]', _values("dark"), "    "),
            "  }",
            "}",
        ]
    )
    return "\n".join(
        [
            _block(":root", ["color-scheme: light dark;", *pairs, *fonts]),
            _block(':root[data-theme="light"]', ["color-scheme: light;"]),
            _block(':root[data-theme="dark"]', ["color-scheme: dark;"]),
            "@media print {",
            _block(":root, :root[data-theme]", ["color-scheme: light;"], "  "),
            "}",
            fallback,
            "",
        ]
    )


def favicon_svg() -> str:
    """Return the favicon: a double rule (two bars of the surface colour) on a square of ink.

    The media query of the file picks the pair of the system theme.
    """
    ink, paper = COLOURS["ink"], COLOURS["surface"]
    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">',
            "<style>",
            f".ink {{ fill: {ink.light}; }} .paper {{ fill: {paper.light}; }}",
            "@media (prefers-color-scheme: dark) {",
            f"  .ink {{ fill: {ink.dark}; }} .paper {{ fill: {paper.dark}; }}",
            "}",
            "</style>",
            '<rect class="ink" width="32" height="32"/>',
            '<rect class="paper" x="7" y="11" width="18" height="3"/>',
            '<rect class="paper" x="7" y="18" width="18" height="3"/>',
            "</svg>",
            "",
        ]
    )
