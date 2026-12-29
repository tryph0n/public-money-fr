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


INK = Pair("#1b2030", "#eceef3")
SURFACE = Pair("#ffffff", "#1d212b")

COLOURS: dict[str, Pair] = {
    "desk": Pair("#f1f2f4", "#13161d"),
    "surface": SURFACE,
    "ink": INK,
    "ink-2": Pair("#474d5c", "#b3b9c7"),
    "line-strong": Pair("#7c8290", "#80899b"),
    "rule": Pair("#d5d8de", "#3a4150"),
    "link": INK,
    "focus": INK,
    "trunk": Pair("#1b2030", "#b3b9c7"),
    "on-folder": Pair("#1b2030", "#f4f5f8"),
}
"""Roles of the interface. `desk` is the page background and `surface` the sheet that holds each
chart and table. Links and the focus ring are in ink, so a colour on a page keeps one meaning for
data. `rule` draws decoration only; `line-strong` draws the border of a control and the lines that
must stay visible. `trunk` is the trunk of the flow chart, and `on-folder` the text on a folder
colour (`FOLDERS`)."""

TONES: dict[str, Pair] = {
    "debt": Pair("#4656d3", "#8993e4"),
    "balance": Pair("#a10967", "#c2417f"),
    "spending": Pair("#009088", "#22b2a6"),
    "revenue": Pair("#a17606", "#c4923a"),
    "comparison": Pair("#7c8290", "#8b93a5"),
}
"""Tones of the charts: one pair for each concept, the same on every page, so a reader learns that
one colour means one concept. `comparison` is for other years and other series. A tone draws a
line, an outline or a shape, never text (`docs/site_design.md`): each one is at least 3:1 on the
surface in both themes (WCAG 2.2, success criterion 1.4.11)."""

FILLS: dict[str, Pair] = {"revenue": Pair("#f0be3c", "#c4923a")}
"""The inside of a filled mark where it is not the tone. The yellow of the revenue is 1.73:1 on the
light surface, so a revenue bar always has its outline of 1 px in the tone."""

FOLDERS: dict[str, Pair] = {
    "overview": Pair("#a3dcf7", "#14547a"),
    "revenue": Pair("#ffd657", "#73490b"),
    "spending": Pair("#86dacb", "#0b4f4c"),
    "debt": Pair("#afc0ff", "#303c8c"),
    "public": Pair("#cdd7ff", "#283163"),
    "vote": Pair("#c6ccd5", "#414857"),
    "execution": Pair("#d9dde4", "#353b48"),
    "gaps": Pair("#ffffff", "#1d212b"),
}
"""The colour of each folder (page of a project), by the key that the page names. A folder colour
names a page and never a figure; only `ink` and `on-folder` are text on it."""


def tokens() -> dict[str, Pair]:
    """Return each colour that `tokens.css` writes, by the name of its custom property."""
    return {
        **COLOURS,
        **TONES,
        **{f"{tone}-fill": pair for tone, pair in FILLS.items()},
        **{f"folder-{key}": pair for key, pair in FOLDERS.items()},
    }


THEME_KEY = "public-money-fr.theme"
"""Key of `localStorage` that holds the chosen theme. The project sites of one GitHub account share
an origin, so a short key such as `theme` would collide with another site."""

FONT_TEXT = '"Young Serif", ui-serif, Georgia, Cambria, "Times New Roman", serif'
FONT_UI = '"Rethink Sans", system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif'
FONT_CODE = 'ui-monospace, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace'

FONTS: dict[str, str] = {"font-text": FONT_TEXT, "font-ui": FONT_UI, "font-code": FONT_CODE}


def _block(selector: str, lines: list[str], indent: str = "") -> str:
    body = "\n".join(f"{indent}  {line}" for line in lines)
    return f"{indent}{selector} {{\n{body}\n{indent}}}"


def _values(mode: str) -> list[str]:
    return [f"--{name}: {getattr(pair, mode)};" for name, pair in tokens().items()]


def tokens_css() -> str:
    """Return the text of `tokens.css`: colours as `light-dark()` pairs, fonts, theme rules.

    A browser without `light-dark()` drops each pair, so a fallback under `@supports not` gives
    the light values, the dark values under `prefers-color-scheme: dark` when no light choice is
    stored, and the dark values for a stored dark choice.

    Each folder key gives a class `folder-<key>` that sets `--folder` to the colour of that folder,
    so that the style sheet names no key.

    A printed page is light in each theme, because browsers leave the backgrounds out by default,
    and light ink does not read on white.
    """
    pairs = [f"--{name}: light-dark({p.light}, {p.dark});" for name, p in tokens().items()]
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
            *(_block(f".folder-{key}", [f"--folder: var(--folder-{key});"]) for key in FOLDERS),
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
