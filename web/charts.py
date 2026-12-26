"""The layout of a chart: `chart` puts a Vega-Lite spec and its filter controls on a page.

The rule on charts has three steps, because one chart tool keeps the weight of each page low, and a
new dependency must earn its place:

1. Each chart is a Vega-Lite spec written with Altair, drawn by the vega-embed that the site
   serves (`web/static/vendor/`).
2. A chart type that Vega-Lite has no mark for is first drawn by the same scripts: a Vega spec
   written by hand, where Vega has a layout transform for it (treemap, partition for a sunburst or
   an icicle, tree), or a layout computed by the build in Python and drawn with Vega-Lite marks
   (Sankey, alluvial). Reason: this adds no script and no licence, and keeps the same locale,
   controls and tests.
3. Another tool comes only when step 2 fails a need that its pull request states. It is loaded on
   the page of that chart only, it is the lightest tool that does the job (d3-sankey before ECharts
   or Plotly.js), and the page stays within the page-weight limit of the site. Its pull request
   names the chart, the tool, its licence, its version and the weight that it adds.

A page gives a chart and its controls, and never an option of vega-embed: this module holds what
every chart shares (the locales, the labels of the actions menu, the default config), so that no
page forgets it and two charts of a page never differ. `formatLocale` and `timeFormatLocale` are
settings of the whole page in vega-embed, so two charts could not differ there anyway.

It returns data: `web.writer` writes the HTML and `web/static/charts.js` draws the chart.

The look of a chart
-------------------
A page writes no colour, no line width and no dash. It names a concept (`debt`, `balance`,
`spending`, `revenue`, `announced`) and a stage of the budget (`outturn`, `voted`, `announced`,
`forecast`), and this module gives the look: `alt.Chart(rows).mark_line(**look("debt", "voted"))`.
A name that does not exist, a concept that has no such stage, and a mark that carries its own
colour, width or dash fail the build in Python, because Vega-Lite ignores an unknown style without
a word and the page would draw the default look.

The values that depend on the theme (colours) sit only in the chart themes, one config for the
light theme and one for the dark, made from `web/theme.py` and written once for the site
(`chart-themes.js`), not in the spec nor in the data block of each chart. `web/static/charts.js`
draws a chart with the config of the theme in force, so a change of theme is a new drawing with
the other config and nothing else. The spec holds the name of a style (`config.style`, which a
mark names in its `style`), and the config holds what it stands for. A style is chosen over a
parameter of the config (`config.params`) for two reasons, checked on the pinned Vega-Lite 6.4.1: a
style gives colour, width and dash together, where a parameter holds one value that each mark
would read through an expression of its own; and Vega-Lite does not carry the parameters of the
config into the compiled chart: a mark that reads one compiles to a read of a signal that the
chart does not hold, so it fails when it draws.

One concept has one tone on every page (`web/theme.py`). One line style per stage, so that the
stage reads without colour (WCAG 2.2, success criterion 1.4.1): `outturn` thick and solid in the
tone of its concept, `voted` thin and solid in the tone, `announced` thin in the grey ramp of the
laws (older laws fainter), `forecast` dashed at any stage. No line is thinner than 1.5 px. A tone
that colours text is at least 4.5:1 on the surface (1.4.3): `label` refuses the tones that are
only for lines (`spending` and the faintest law), and the text of a chart is in ink by default.

The chart theme sets the sans stack of `web/theme.py` and text of 14 px at least ("The minimum font
size for chart text elements is 14 pixels (px) for legibility", ONS Service Manual, Typography):
the title and the labels of an axis, a legend and the header of a facet each have their own size
key in the config, `font` alone does not set a size. The marks are hidden from screen readers
(`"aria": false` on the config and on its marks): a chart has one name for them, the caption of its
figure, and its table gives the values, because a drawing of 237 marks with English labels, 2 of
them with no name, is noise (WCAG 1.1.1, 3.1.2). There is no hover tooltip, because it covered
part of the chart and could not be dismissed (WCAG 1.4.13), and Vega draws a `title` attribute for
a mark with a tooltip even when vega-embed has no handler for it: `chart` refuses a tooltip, and
the end labels and the table give the values.

Rules for the charts of the page tickets, each with its reason:

- Each series is named at its line end. On a plot under 420 px wide, the first and the last law of
  a family of laws keep their label, and a subtitle sentence says what the other lines are,
  because six grey lines with no name cannot be told apart.
- A threshold rule (`threshold()`) is dashed or in ink, with its label at its left end, and the
  label of the outturn sits away from the latest law, because a 1 px grey threshold looked like
  the zero line and its label sat on a law.
- Event labels shorten to their year under 420 px, because two event labels overlapped at 320 px.
- Small multiples have y labels on the first column only and shorter panels on phones, because
  eleven panels with repeated axes made 1,390 px of panels on a phone.
- The year axis labels the first and the last drawn year, forecast years included, because the
  forecast years after the last outturn year were left unlabelled.
- Each claim of a chart title, a key point or a text alternative is checked against the years that
  the chart draws, because a prototype title said the deficit went under 3 % only in 2018 and 2019
  while its chart drew 2006 and 2007 under 3 % too.
- When two charts read one control, the page shows it once, with the first: the title or the
  subtitle of the later chart says which value it draws, because a reader who sees one control
  above the first chart cannot tell that it also drives the second.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

import altair as alt
from altair.expr.core import Expression
from altair.typing import ChartType

from web.model import Chart, Select
from web.theme import COLOURS, FONT_UI, LINE_ONLY_TONES, TONES
from web.typography import MINUS_SIGN, NARROW_NO_BREAK_SPACE, NO_BREAK_SPACE, french

NUMBER_LOCALE = {
    "decimal": ",",
    "thousands": NARROW_NO_BREAK_SPACE,
    "grouping": [3],
    "currency": ["", f"{NARROW_NO_BREAK_SPACE}€"],
    "percent": f"{NARROW_NO_BREAK_SPACE}%",
    "minus": MINUS_SIGN,
}
"""The number locale of d3-format. Its own `fr-FR` locale writes U+00A0 between the groups of digits
and before `€`; Unicode CLDR groups the digits of `fr` with U+202F, and the site sets U+202F before
a unit, in a text as in a chart."""

TIME_LOCALE: dict[str, Any] = json.loads(
    (Path(__file__).parent / "static/vendor/d3-time-format-fr-FR.json").read_text("utf-8")
)

ACTION_LABELS = {
    "CLICK_TO_VIEW_ACTIONS": "Exporter le graphique ou voir son code",
    "SVG_ACTION": "Enregistrer en SVG",
    "PNG_ACTION": "Enregistrer en PNG",
    "SOURCE_ACTION": "Voir le code Vega-Lite",
    "EDITOR_ACTION": "Ouvrir dans l’éditeur de Vega (autre site)",
}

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
"""The formats of the Vega-Lite config of each chart, the same in both themes.
The date formats replace those of Vega, which keep the order of American English (`janv. 07`, `12
PM`) with any locale. A date with a time unit outside an axis, or on a discrete axis (`:O`), takes
neither: give it a format."""


Concept = Literal["debt", "balance", "spending", "revenue", "announced"]
CONCEPTS = get_args(Concept)
Stage = Literal["outturn", "voted", "announced", "forecast"]


@dataclass(frozen=True)
class Line:
    """The width in px and the dash (on, off) of the line of a stage."""

    width: float
    dash: tuple[int, int] | None = None


STAGE_LINES: dict[str, Line] = {
    "outturn": Line(2.5),
    "voted": Line(1.5),
    "announced": Line(1.5),
    "forecast": Line(2, (5, 4)),
}
"""One line style per stage of the budget, read by every chart. No line is under 1.5 px."""

THRESHOLD = Line(1.5, (2, 3))
MIN_FONT_SIZE = 14
"""The smallest text of a chart, in px (ONS Service Manual, Typography)."""
LABEL_GAP = 12
"""The least space in px between two labels of an axis. Vega draws every label of an axis of
amounts, with no space asked for (`labelOverlap` is off and `labelSeparation` is 0), so the euro
labels of a phone, 92 px wide every 31 px, sat on one another. `labelOverlap: parity`
on the x axis drops every other label until the rest keep this gap. The y axis keeps all its
labels: a gap of 12 px there would drop a name of two rows 20 px apart."""
APPEARANCE = ("color", "fill", "stroke", "strokeWidth", "strokeDash")
"""The properties of a mark that a page leaves to the look."""


def _goes_with(concept: str, stage: str) -> bool:
    """Whether a concept has figures at a stage: the laws are announced figures or forecasts."""
    return stage == "forecast" or (concept == "announced") == (stage == "announced")


def _tone(concept: str, rank: int | None) -> str:
    """Return the name of the tone of a concept in `web.theme.TONES`, or raise `ValueError`."""
    if concept == "announced":
        if rank not in (0, 1, 2):
            raise ValueError(f"the laws have a rank from 0 (oldest) to 2 (latest), not {rank!r}")
        return f"announced-{rank}"
    if concept not in CONCEPTS:
        raise ValueError(f"no concept {concept!r}: use one of {', '.join(CONCEPTS)}")
    if rank is not None:
        raise ValueError(f"only the laws of the concept announced have a rank, not {concept}")
    return concept


def look(concept: Concept, stage: Stage = "outturn", *, rank: int | None = None) -> dict[str, str]:
    """Return the properties of a line or an area mark for a concept at a stage of the budget.

    Use it as `alt.Chart(rows).mark_line(**look("debt", "voted"))`. The concept `announced` is the
    figures of the laws, in the greys of `web.theme.TONES`: it takes the stage `announced` or
    `forecast` and the `rank` of the law, from 0 (the oldest, the faintest) to 2 (the latest). The
    stage `announced` takes the concept `announced` only.

    Args:
        concept: What the line is about.
        stage: The stage of the figures. A forecast is dashed at any concept.
        rank: The rank of a law, for the concept `announced` only.

    Raises:
        ValueError: If a name does not exist, or the concept and the stage do not go together.
    """
    tone = _tone(concept, rank)
    if stage not in STAGE_LINES:
        raise ValueError(f"no stage {stage!r}: use one of {', '.join(STAGE_LINES)}")
    if not _goes_with(concept, stage):
        raise ValueError(
            f"the stage {stage} does not go with the concept {concept}: the stage announced is for "
            "the concept announced, and the concept announced has no other stage than forecast"
        )
    return {"style": f"{tone}.{stage}"}


def label(concept: Concept, *, rank: int | None = None) -> dict[str, str]:
    """Return the properties of a text mark in the tone of a concept, for a label at a line end.

    Raises:
        ValueError: If a name does not exist, or the tone is only for lines: `spending` and the
            oldest law are under 4.5:1 on a surface, so their label is in ink (write no colour).
    """
    tone = _tone(concept, rank)
    if tone in LINE_ONLY_TONES:
        raise ValueError(f"the tone {tone} is under 4.5:1: it draws lines, not text")
    return {"style": f"{tone}.label"}


def threshold() -> dict[str, str]:
    """Return the properties of a rule mark that draws a threshold: ink, dashed."""
    return {"style": "threshold"}


def _styles(mode: str) -> dict[str, dict[str, Any]]:
    """Return the `config.style` of a theme: the styles of `look`, `label` and `threshold`."""

    def line(width: float, dash: tuple[int, int] | None, colour: str) -> dict[str, Any]:
        return {"color": colour, "strokeWidth": width} | (
            {"strokeDash": list(dash)} if dash else {}
        )

    styles = {"threshold": line(THRESHOLD.width, THRESHOLD.dash, getattr(COLOURS["ink"], mode))}
    for tone, pair in TONES.items():
        colour = getattr(pair, mode)
        for stage, stroke in STAGE_LINES.items():
            if _goes_with(tone.split("-")[0], stage):
                styles[f"{tone}.{stage}"] = line(stroke.width, stroke.dash, colour)
        if tone not in LINE_ONLY_TONES:
            styles[f"{tone}.label"] = {"color": colour}
    return styles


def _text(mode: str, size: int = MIN_FONT_SIZE) -> dict[str, Any]:
    return {"font": FONT_UI, "fontSize": size, "color": getattr(COLOURS["ink"], mode)}


def chart_config(mode: str) -> dict[str, Any]:
    """Return the Vega-Lite config of a chart in a theme, `light` or `dark`.

    Each colour comes from `web.theme`. The page surface is the background, so a chart that a
    reader saves looks like the page, and the frame, the shadow and the round corners of the
    default look are off. The title and the labels of an axis, a legend and the header of a facet
    each have their own font and size key: `font` alone sets no size.
    """
    ink, ink_2, strong, rule, surface = (
        getattr(COLOURS[name], mode) for name in ("ink", "ink-2", "line-strong", "rule", "surface")
    )
    label_text = {"labelFont": FONT_UI, "labelFontSize": MIN_FONT_SIZE, "labelColor": ink_2}
    title_text = {
        "titleFont": FONT_UI,
        "titleFontSize": MIN_FONT_SIZE,
        "titleFontWeight": 600,
        "titleColor": ink,
    }
    return {
        **FORMATS,
        "background": surface,
        "font": FONT_UI,
        "aria": False,
        "view": {"stroke": None},
        "mark": {"aria": False, "color": ink},
        "text": _text(mode),
        "title": {
            "aria": False,
            "font": FONT_UI,
            "fontSize": 16,
            "fontWeight": 600,
            "color": ink,
            "anchor": "start",
            "subtitleFont": FONT_UI,
            "subtitleFontSize": MIN_FONT_SIZE,
            "subtitleColor": ink_2,
        },
        "axis": {
            "aria": False,
            **label_text,
            **title_text,
            "domainColor": strong,
            "tickColor": strong,
            "gridColor": rule,
        },
        "axisX": {"labelOverlap": "parity", "labelSeparation": LABEL_GAP},
        "legend": {"aria": False, **label_text, **title_text, "symbolType": "square"},
        "header": {**label_text, **title_text},
        "range": {"category": [ink, ink_2, strong]},
        "style": _styles(mode),
    }


CHART_THEMES = {mode: chart_config(mode) for mode in ("light", "dark")}
KNOWN_STYLES = frozenset(CHART_THEMES["light"]["style"])


def themes_script() -> str:
    """Return `chart-themes.js`: the two chart configs, once for the pages of the site.

    The file sets `window.chartThemes`; `charts.js` draws a chart with the config of the theme in
    force. Each page loads it once, from the cache after the first, and no data block repeats it.
    """
    return f"window.chartThemes = {json.dumps(CHART_THEMES, ensure_ascii=False)};\n"


TEXT_KEYS = ("title", "text", "subtitle")
ROW_KEYS = ("data", "datasets")


def chart(name: str, title: str, spec: ChartType, controls: tuple[Select, ...] = ()) -> Chart:
    """Return the block of a chart, for the blocks of a page or of a section.

    A chart reads a control through `chosen`. Two charts that read one control both get it: the
    page then shows it once, with the first of them.

    The titles of the spec get the French typography here. The page gives it to every other text
    that the chart draws, such as a value of a row in a legend, and the rows, the field names and
    the expressions stay as they are. So a text typed inside an expression is not changed: write it
    with the characters of `web.typography`.

    Args:
        name: Short name in ASCII, for the image that a reader saves (`solde-public`).
        title: Text of the caption, which names the chart.
        spec: The chart, written with Altair. A Vega spec written by hand (step 2 of the rule)
            also enters here, when a page first needs one; its controls are then `signals`, and its
            `data` a list, which `_data_urls` must then read.
        controls: The controls that the chart reads.

    Raises:
        ValueError: If the spec holds options of vega-embed, or takes data from a URL: the browser
            of the reader would then ask another host for it. Also if it holds a tooltip, a
            colour, a width or a dash written in a mark, or a style that the module does not
            know (see "The look of a chart").
    """
    parts = _with_french_titles(spec.to_dict())
    if "embedOptions" in parts.get("usermeta", {}):
        raise ValueError(f"chart {name}: a page gives no embed option (`usermeta.embedOptions`)")
    if urls := list(_data_urls(parts)):
        raise ValueError(f"chart {name}: a page takes no data from a URL ({', '.join(urls)})")
    if problems := list(_look_problems(parts)):
        raise ValueError(f"chart {name}: {'; '.join(problems)}")
    parts["params"] = [*map(_parameter, controls), *parts.get("params", [])]
    return Chart(
        title=title,
        spec=parts,
        options=_embed_options(name, controls),
        texts={text: french(text) for text in _strings(parts) if french(text) != text},
        controls=controls,
    )


def chosen(control: Select) -> Expression:
    """Return the value of a control for an expression of Altair, such as a filter.

    The value of a `<select>` is a string, so the expression turns it into a number when the
    options are numbers: `alt.datum.annee == chosen(year)`.
    """
    parameter = alt.param(name=control.name)
    return alt.expr.toNumber(parameter) if control.is_numeric else alt.expr.toString(parameter)


def _parameter(control: Select) -> dict[str, Any]:
    """Return the parameter that holds the value of the control, bound to its HTML element."""
    return alt.VariableParameter(
        name=control.name,
        value=str(control.chosen),
        bind=alt.BindDirect(element=f"#{control.element_id}"),
    ).to_dict()


def _embed_options(name: str, controls: tuple[Select, ...]) -> dict[str, Any]:
    """Return the options of vega-embed.

    The menu keeps the actions that work for a reader. The compiled code calls a function of this
    site (`frenchText`), the full screen shows the drawing at the same size without its title and
    controls, and the editor draws an empty chart when a parameter reads an element of the page.

    `tooltip` is off: vega-embed then adds no handler of its own, and `chart` refuses a spec with a
    tooltip, because Vega would still set a `title` attribute for it. The config is not here: it
    depends on the theme, so `web/static/charts.js` adds the one of the theme in force.

    `defaultStyle` is off because the default style draws a pill and a card with a shadow; the
    style sheet of the site draws the menu, which `forceActionsMenu` then keeps.

    `ast` keeps its default, because the site sets no Content Security Policy. A policy without
    `unsafe-eval` also needs `"ast": True` here: vega-embed then reads the expressions with an
    interpreter instead of making functions of them.
    """
    return {
        "downloadFileName": name,
        "formatLocale": NUMBER_LOCALE,
        "timeFormatLocale": TIME_LOCALE,
        "i18n": {key: french(text) for key, text in ACTION_LABELS.items()},
        "actions": {"compiled": False, "fullscreen": False, "editor": not controls},
        "tooltip": False,
        "defaultStyle": False,
        "forceActionsMenu": True,
    }


def _data_urls(node: Any) -> Iterator[str]:
    """Yield the URL of each `data` of a part of a spec: a chart, a layer, the table of a lookup."""
    if isinstance(node, list):
        for item in node:
            yield from _data_urls(item)
    elif isinstance(node, dict):
        for name, part in node.items():
            if name == "data" and isinstance(part, dict) and "url" in part:
                yield part["url"]
            elif name not in ROW_KEYS:
                yield from _data_urls(part)


def _look_problems(node: Any) -> Iterator[str]:
    """Yield what a part of a spec holds against the look.

    That is a tooltip, an appearance written in a mark, an unknown style, or a config of the page
    beyond the size of the view.
    """
    if isinstance(node, list):
        for item in node:
            yield from _look_problems(item)
    elif isinstance(node, dict):
        for name, part in node.items():
            if name in ROW_KEYS:
                continue
            if name == "tooltip" and part not in (None, False):
                yield "no hover tooltip (the values are in the table and at the line ends)"
            if name == "mark" and isinstance(part, dict):
                yield from _mark_problems(part)
            if name == "config":
                extra = {key for key in part if key != "view"} | set(part.get("view", {})) - {
                    "continuousWidth",
                    "continuousHeight",
                }
                if extra:
                    yield f"a page gives no config ({', '.join(sorted(extra))}): the look is here"
            yield from _look_problems(part)


def _mark_problems(mark: dict[str, Any]) -> Iterator[str]:
    """Yield what a mark holds against the look: its own appearance, or an unknown style."""
    if written := [name for name in APPEARANCE if name in mark]:
        yield f"a mark gives its own {', '.join(written)}: use `look()`"
    styles = mark.get("style", [])
    for style in [styles] if isinstance(styles, str) else styles:
        if style not in KNOWN_STYLES:
            yield f"the style {style!r} does not exist: use `look()`, `label()` or `threshold()`"


def _with_french_titles(node: Any, key: str = "") -> Any:
    """Return a copy of a part of a spec with its titles in French typography, rows left out."""
    if isinstance(node, str):
        return french(node) if key in TEXT_KEYS else node
    if isinstance(node, list):
        return [_with_french_titles(item, key) for item in node]
    if isinstance(node, dict):
        return {
            name: part if name in ROW_KEYS else _with_french_titles(part, name)
            for name, part in node.items()
        }
    return node


def _strings(node: Any) -> Iterator[str]:
    """Yield each string of a part of a spec, the names of its fields included."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)
    elif isinstance(node, dict):
        for name, part in node.items():
            yield name
            yield from _strings(part)
