"""The look of a chart: the styles that a mark names, the two chart themes, the check of a spec.

A page does not import this module: `web.chart_forms` draws its charts, and `web.charts` gives a
page that draws its own marks `look`, `fill`, `label`, `threshold`, `trunk` and the type `Concept`,
and puts each spec through `look_problems`.

The values of the look sit only in the two chart themes, one Vega-Lite config for the light theme
and one for the dark, made from `web/theme.py` and written once for the site (`chart-themes.js`),
not in the data block of each chart. `web/static/charts.js` draws a chart with the config of the
theme in force, so a change of theme is a new drawing with the other config and nothing else. A mark
names a style of the config (`config.style`), and not one parameter of the config for each value,
because a style gives the colour, the width and the dash together.

One concept has one tone on every page. One table gives the line of each stage (`STAGE_LINES`), so
that the stage reads without colour (WCAG 2.2, success criterion 1.4.1). On a line: `outturn` thick
and solid, `voted` thin and solid, `forecast` dashed. On a bar or an area: `outturn` is filled with
the tone (the revenue has its own inside and a 1 px outline in its tone, because the inside alone
is 1.73:1 on the light sheet), and the other stages are an outline in the tone, with no dash: a
dash on the short side of a thin bar draws two marks and no outline. A voted bar and a forecast
one have one form, and never stand in one chart: the key of the chart says which it is. No text has
a tone: a name or a value is in the text colour (`label`), and on the trunk of the flow chart in the
colour of the sheet. A mark that names no look is in ink, and a colour read from a field is a grey
(the third one is, in the light theme, also the grey of the comparison), and a text reads none,
because a tone means one concept.

The themes set the sans stack of `web/theme.py` and text of 14.5 px, over the least size ("The
minimum font size for chart text elements is 14 pixels (px) for legibility.", ONS Service Manual,
Typography, "Default styling for all text"); `charts.js` makes it larger with the font of the
browser. The title and the labels of an axis, a legend and the header of a facet each have their
own size key in the config, `font` alone does not set a size.

The marks are hidden from screen readers (`"aria": false` on the config and on its marks): the
caption of the figure names the chart, a sentence gives its first, last and highest values, and its
table gives the others, because a drawing of 237 marks with English labels, 2 of them with no name,
is noise (WCAG 2.2, 1.1.1 and 3.1.2).
"""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Literal, get_args

from web.theme import COLOURS, FILLS, FONT_UI, TONES
from web.typography import NO_BREAK_SPACE

Concept = Literal["debt", "balance", "spending", "revenue", "comparison", "rate", "growth"]
CONCEPTS = get_args(Concept)
Stage = Literal["outturn", "voted", "forecast"]
Rank = Literal["first", "second", "others"]
LabelRole = Literal["name", "value", "note", "halo", "on-trunk"]
LABEL_ROLES = get_args(LabelRole)


@dataclass(frozen=True)
class Line:
    """The width in px and the dash (on, off) of a line, or of the outline of a filled mark."""

    width: float
    dash: tuple[int, int] | None = None


MIN_WIDTH = 1.5
"""The least width in px of a line that carries the values of a chart: a thinner one is hard to see.
A reference and the lines of the other years are thinner, because they stand behind the values."""

STAGE_LINES: dict[str, Line] = {
    "outturn": Line(3),
    "voted": Line(MIN_WIDTH),
    "forecast": Line(3, (6, 5)),
}
"""One line per stage of the budget, for each chart. A forecast has the width of what it goes on
from, so that only the dash tells them apart."""
RANK_WIDTHS = {"second": 1.8, "others": 1.2}
"""The width of the line that is not the subject of its chart: the second of two series, and the
lines of the other years behind the chosen one."""

BAR_OUTLINE = Line(MIN_WIDTH)
"""The outline of a bar that is not done yet: voted, or forecast."""
THRESHOLD = Line(1.4, (2, 3))
BREAK = Line(1.4, (5, 5))
TICK_THICKNESS = 3.4
"""The short line over a bar that marks a second amount of the same year."""
VALUE_WEIGHT = 700
"""The weight of the figure of a bar."""
HALO_WIDTH = 6
"""The width in px of the stroke of a halo, half of it outside the letters."""
OUTLINE_WIDTH = 1
"""The width in px of the outline of a filled bar whose inside is not its tone."""
FONT_SIZE = 14.5
"""The text of a chart, in px at the default font of the browser."""
LABEL_LIMITS = {"axis": 180, "legend": 160}
"""The widest label, in px: the defaults of Vega, written here so that `charts.js` makes them larger
with the text."""
LABEL_SEPARATION = 4
"""The least space between two labels of an axis, in px: with less, one label of two goes, so the
years stay apart on a small screen with a larger text."""

YEAR_PADDING = 4
"""Between a tick of the horizontal axis and its label, in px. The 2 px of Vega let the first year
touch the lowest number of the vertical axis when `charts.js` makes the text larger."""

TEXT_TONES = {"rate": COLOURS["ink"], "growth": COLOURS["ink-2"]}
"""The concepts that are none of the four kinds of amount: they take a colour of the text."""

FORMATS: dict[str, Any] = {
    "timeFormat": "%-d %B %Y",
    "axisTemporal": {
        "format": {
            "week": "%-d %b",
            "date": "%-d %b",
            "hours": f"%-H{NO_BREAK_SPACE}h",
            "minutes": "%H:%M",
        }
    },
}
"""The formats of the config of each chart, the same in both themes.
The date formats replace those of Vega, which keep the order of American English (`janv. 07`, `12
PM`) with any locale. A date with a time unit outside an axis, or on a discrete axis (`:O`), takes
neither: give it a format."""


def _staged(kind: str, concept: str, stage: str) -> dict[str, Any]:
    """Return the style of a kind (`line` or `fill`) for a concept at a stage."""
    if concept not in CONCEPTS:
        raise ValueError(f"no concept {concept!r}: use one of {', '.join(CONCEPTS)}")
    if stage not in STAGE_LINES:
        raise ValueError(f"no stage {stage!r}: use one of {', '.join(STAGE_LINES)}")
    return {"style": f"{kind}.{concept}.{stage}"}


def look(concept: Concept, stage: Stage = "outturn", rank: Rank = "first") -> dict[str, Any]:
    """Return the properties of a line or a rule for a concept at a stage of the budget.

    Use it as `alt.Chart(rows).mark_line(**look("debt", "voted"))`.

    Args:
        concept: What the line is about.
        stage: The stage of the figures. A forecast is dashed at any concept.
        rank: `second` for the second series of a chart and `others` for the lines behind the
            chosen one: thinner lines, of what was done only.

    Raises:
        ValueError: If a name does not exist, or if a line that is not the first has a stage.
    """
    styles = _staged("line", concept, stage)
    if rank == "first":
        return styles
    if rank not in RANK_WIDTHS or stage != "outturn":
        raise ValueError(f"no line {rank!r} at the stage {stage!r}")
    return {"style": f"line.{concept}.{rank}"}


def fill(concept: Concept, stage: Stage = "outturn") -> dict[str, Any]:
    """Return the properties of a bar, an area or another filled mark, as `look` for a line.

    Use it as `alt.Chart(rows).mark_bar(**fill("spending", "voted"))`. The stage `outturn` is filled
    with the tone; another stage is an outline in the tone.

    Raises:
        ValueError: As `look`.
    """
    return _staged("fill", concept, stage)


def label(role: LabelRole = "name") -> dict[str, Any]:
    """Return the properties of a text mark: always the text colour, never a tone.

    Args:
        role: `name` for a series at a line end, `value` for the figure of a bar (weight 700),
            `note` for what helps to read the drawing, such as the name of a reference (the second
            text colour), `halo` for the same text drawn first in the colour of the sheet, so that
            no line behind it crosses its letters (one of `others`, that of a year or of a break),
            `on-trunk` for the text on the trunk of the flow chart (the colour of the sheet).

    Raises:
        ValueError: If the role does not exist.
    """
    if role not in LABEL_ROLES:
        raise ValueError(f"no label role {role!r}: use one of {', '.join(LABEL_ROLES)}")
    return {"style": f"label.{role}"}


def trunk() -> dict[str, Any]:
    """Return the properties of the mark that draws the trunk of the flow chart."""
    return {"style": "fill.trunk"}


def threshold() -> dict[str, Any]:
    """Return the properties of a rule mark that draws a reference: dotted, second text colour."""
    return {"style": "line.threshold"}


def break_line() -> dict[str, Any]:
    """Return the properties of the rule mark of a break in a series: ink, in dashes."""
    return {"style": "line.break"}


def _styles(mode: str) -> dict[str, dict[str, Any]]:
    """Return the `config.style` of a theme. The first word of a name is the kind of the style."""

    def drawn(line: Line, colour: str) -> dict[str, Any]:
        dash = {"strokeDash": list(line.dash)} if line.dash else {}
        return {"color": colour, "strokeWidth": line.width, **dash}

    ink, ink_2, sheet, trunk_colour = (
        getattr(COLOURS[name], mode) for name in ("ink", "ink-2", "surface", "trunk")
    )
    styles = {
        "line.threshold": drawn(THRESHOLD, ink_2),
        "line.break": drawn(BREAK, ink),
        "fill.trunk": {"color": trunk_colour, "filled": True},
        "label.name": {"color": ink},
        "label.value": {"color": ink, "fontWeight": VALUE_WEIGHT},
        "label.note": {"color": ink_2},
        "label.halo": {
            "color": sheet,
            "stroke": sheet,
            "strokeWidth": HALO_WIDTH,
            "strokeJoin": "round",
            "fontWeight": VALUE_WEIGHT,
        },
        "label.on-trunk": {"color": sheet},
    }
    for tone, pair in {**TONES, **TEXT_TONES}.items():
        colour = getattr(pair, mode)
        inside = getattr(FILLS[tone], mode) if tone in FILLS else colour
        for stage, line in STAGE_LINES.items():
            styles[f"line.{tone}.{stage}"] = drawn(line, colour)
            styles[f"fill.{tone}.{stage}"] = (
                {
                    "color": inside,
                    "filled": True,
                    **({"stroke": colour, "strokeWidth": OUTLINE_WIDTH} if tone in FILLS else {}),
                }
                if stage == "outturn"
                else {**drawn(BAR_OUTLINE, colour), "filled": False}
            )
        for rank, width in RANK_WIDTHS.items():
            styles[f"line.{tone}.{rank}"] = drawn(Line(width), colour)
    return styles


def chart_config(mode: str) -> dict[str, Any]:
    """Return the Vega-Lite config of a chart in a theme, `light` or `dark`.

    Each colour comes from `web.theme`. The page surface is the background, so a chart that a
    reader saves looks like the page, and the frame, the shadow and the round corners of the
    default look are off. A plain rule and a plain tick have a style with the name of the mark: the
    ink of the `mark` key does not reach a rule, and a width in the `rule` key would win over the
    width of the style that a mark names. The opacity is set, because Vega-Lite draws a point, a
    circle, a square and a tick at 0.7, which takes their tone under 3:1 on the surface.
    """
    ink, ink_2, strong, rule, surface = (
        getattr(COLOURS[name], mode) for name in ("ink", "ink-2", "line-strong", "rule", "surface")
    )
    text = {"font": FONT_UI, "fontSize": FONT_SIZE, "color": ink}
    label_text = {"labelFont": FONT_UI, "labelFontSize": FONT_SIZE, "labelColor": ink_2}
    title_text = {
        "titleFont": FONT_UI,
        "titleFontSize": FONT_SIZE,
        "titleFontWeight": 600,
        "titleColor": ink,
    }
    greys = {"scheme": [strong, ink_2, ink]}
    return {
        **FORMATS,
        "background": surface,
        "font": FONT_UI,
        "aria": False,
        "view": {"stroke": None},
        "mark": {"aria": False, "color": ink, "opacity": 1},
        "text": text,
        "title": {
            "aria": False,
            **text,
            "fontSize": 16,
            "fontWeight": 600,
            "anchor": "start",
            "subtitleFont": FONT_UI,
            "subtitleFontSize": FONT_SIZE,
            "subtitleColor": ink_2,
        },
        "axis": {
            "aria": False,
            **label_text,
            **title_text,
            "domainColor": strong,
            "tickColor": strong,
            "gridColor": rule,
            "labelLimit": LABEL_LIMITS["axis"],
            "labelOverlap": True,
            "labelSeparation": LABEL_SEPARATION,
        },
        "axisX": {"labelPadding": YEAR_PADDING},
        "legend": {
            "aria": False,
            **label_text,
            **title_text,
            "symbolType": "square",
            "labelLimit": LABEL_LIMITS["legend"],
        },
        "header": {**label_text, **title_text},
        "range": {
            "category": [ink, ink_2, strong],
            **dict.fromkeys(("ordinal", "ramp", "heatmap", "diverging"), greys),
        },
        "scale": {"minStrokeWidth": MIN_WIDTH, "minFontSize": FONT_SIZE},
        "style": {
            "rule": {"color": ink, "strokeWidth": MIN_WIDTH},
            "tick": {"thickness": TICK_THICKNESS},
            **_styles(mode),
        },
    }


CHART_THEMES = {mode: chart_config(mode) for mode in ("light", "dark")}


def themes_script() -> str:
    """Return `chart-themes.js`: the two chart configs, once for the pages of the site.

    The file sets `window.chartThemes`; `charts.js` draws a chart with the config of the theme in
    force. Each page loads it once, from the cache after the first, and no data block repeats it.
    """
    return f"window.chartThemes = {json.dumps(CHART_THEMES, ensure_ascii=False)};\n"


KIND_OF_MARK = {
    "line": "line",
    "rule": "line",
    "text": "label",
    **dict.fromkeys(
        ("arc", "area", "bar", "circle", "geoshape", "point", "rect", "square", "tick", "trail"),
        "fill",
    ),
}
"""The kind of style that each mark takes. A trail takes `fill`: Vega draws it as a filled shape, so
the width and the dash of a line do not show on it. A mark made of several marks (`boxplot`,
`errorbar`, `errorband`) takes no style in the schema of Vega-Lite."""

WHICH = (
    "`look()`, `threshold()` or `break_line()` on a line or a rule, `fill()` on a bar, an area, a "
    "point or another filled mark, `label()` on a text"
)
LOOK_PROPERTY = re.compile(
    "font|dash$|(color|fill|stroke|strokewidth|background|filled|(domain|grid|tick)width)$"
    "|^thickness$",
    re.IGNORECASE,
)
"""The names, in a Vega-Lite spec, of a colour, a font, a text size or weight, a width of a line and
a dash. `filled` is one of them, because full or outline is the stage of a filled mark."""
LOOK_CHANNELS = {"color", "fill", "stroke", "strokeWidth", "strokeDash"}
SIZE_IS_LOOK = {"line", "rule", "text", "trail", ""}
"""The marks whose `size` is the width of a line or the size of a text; on a bar or a point it is
the size of the mark. The empty name is a channel shared by layers of several marks."""
TEXT_REFUSED = {"color", "fill", "stroke", "opacity"}
"""The channels that a text refuses: each one could draw it in a data colour or too pale."""
NOT_READ = {"data", "datasets", "resolve"}
"""What the check does not read: the rows, whose fields may have any name, and `resolve`, which only
says which scales the parts of a chart share."""


def look_problems(node: Any, name: str = "", mark: str = "") -> Iterator[str]:
    """Yield what a part of a spec holds against the look, each time with what to write.

    One rule holds for the whole spec: a page names a look, and the themes give the values. So a
    property of the look (`LOOK_PROPERTY`, and the `size` of a line or a text) is refused wherever
    it stands: a mark, a part of a mark, an axis, a legend, a title, a header, the chart. A channel
    of the look (`LOOK_CHANNELS`, and `size` in the same way) takes a field: a constant (`value`,
    `datum`), also in a condition, a range, a scheme or no scale is refused. A style is refused when
    it does not exist or does not fit its mark. A tooltip is refused, and a config beyond the size
    of the view.

    A colour or an opacity channel on a text, or on a layer that holds one, is refused too.
    Nothing else is refused, for example the opacity of a mark, the size of a bar or a point, round
    corners, the domain of a scale, a hidden axis or legend, and the place, the angle and the
    length limit (`labelLimit`) of a text.

    Args:
        node: The part of the spec.
        name: The key that holds the part.
        mark: The type of the mark of the view that the part is in, when it is known.
    """
    if isinstance(node, list):
        for item in node:
            yield from look_problems(item, name, mark)
    if not isinstance(node, dict):
        return
    if "mark" in node:
        mark = node["mark"].get("type", "") if isinstance(node["mark"], dict) else node["mark"]
    holder = node.get("type", name) if name == "mark" else name
    for key, part in node.items():
        if key == "encoding" and _holds_text(node):
            yield from _text_problems(part)
        if key == "tooltip" and part not in (None, False):
            yield "no hover tooltip: remove it, the table and the end labels give the values"
        elif key == "config":
            yield from _config_problems(part)
        elif key == "style":
            yield from _style_problems(part, holder)
        elif name == "encoding" and (
            key in LOOK_CHANNELS or key == "size" and mark in SIZE_IS_LOOK
        ):
            yield from _channel_problems(key, part)
            yield from look_problems(part, key, mark)
        elif name != "encoding" and (
            LOOK_PROPERTY.search(key) or key == "size" and holder in SIZE_IS_LOOK
        ):
            yield (
                f"`{key}` in {holder or 'the chart'}: remove it, the themes give the look; a mark "
                f"names its own with {WHICH}"
            )
        elif key not in NOT_READ:
            yield from look_problems(part, key, mark)


def _holds_text(node: dict[str, Any]) -> bool:
    """Tell whether a view is a text, or a layer that holds one: its encoding reaches the text."""
    mark = node.get("mark", "")
    if (mark.get("type", "") if isinstance(mark, dict) else mark) == "text":
        return True
    return any(isinstance(part, dict) and _holds_text(part) for part in node.get("layer", []))


def _text_problems(encoding: dict[str, Any]) -> Iterator[str]:
    """Yield each channel of a colour or an opacity on a text, which has a role and no tone."""
    for key in TEXT_REFUSED & set(encoding):
        yield (
            f"`{key}` on a text: remove it, a text is in the text colour; name its role with "
            "`label()`"
        )


def _config_problems(config: dict[str, Any]) -> Iterator[str]:
    """Yield the parts of a config of the page beyond the size of the view, which Altair writes."""
    size = {"continuousWidth", "continuousHeight"}
    if extra := {key for key in config if key != "view"} | set(config.get("view", {})) - size:
        yield f"a page gives no config: remove {', '.join(sorted(extra))}, the themes give the look"


def _style_problems(styles: str | list[str], holder: str) -> Iterator[str]:
    """Yield each style that does not exist, or that is not of the kind that its mark takes."""
    for style in [styles] if isinstance(styles, str) else styles:
        if style not in CHART_THEMES["light"]["style"]:
            yield f"no style {style!r}: use {WHICH}"
        elif style.split(".")[0] != KIND_OF_MARK.get(holder):
            yield f"the style {style!r} does not fit {holder}: use {WHICH}, and none elsewhere"


def _channel_problems(channel: str, definition: dict[str, Any]) -> Iterator[str]:
    """Yield what a channel of the look, or a condition of it, holds beside a field."""
    conditions = definition.get("condition", [])
    for part in [definition, *(conditions if isinstance(conditions, list) else [conditions])]:
        scale = part.get("scale", {})
        written = [key for key in ("value", "datum") if key in part] + (
            ["scale=None"]
            if scale is None
            else [f"scale.{key}" for key in scale if key.startswith("range") or key == "scheme"]
        )
        if written:
            yield (
                f"{', '.join(written)} on the channel {channel}: remove it, the channel reads a "
                f"field and the themes give its values; a mark names its look with {WHICH}"
            )
