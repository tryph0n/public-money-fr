"""The layout of a chart: `chart` puts a Vega-Lite spec and its filter controls on a page.

The rule on charts has three steps, because one chart tool keeps the weight of each page low, and a
new dependency must earn its place:

1. Each chart is a Vega-Lite spec written with Altair, drawn by the vega-embed that the site
   serves (`web/static/vendor/`).
2. A chart type that Vega-Lite has no mark for is first drawn by the same scripts: a Vega spec
   written by hand, where Vega has a layout transform for it (treemap, partition for a sunburst or
   an icicle, tree), or a layout computed by the build in Python and drawn with Vega-Lite marks
   (Sankey, alluvial): `web/flow_chart.py` does this for the flows of the budget. Reason: this adds
   no script and no licence, and keeps the same locale, controls and tests.
3. Another tool comes only when step 2 fails a need that its pull request states. It is loaded on
   the page of that chart only, it is the lightest tool that does the job (d3-sankey before ECharts
   or Plotly.js), and the page stays within the page-weight limit of the site. Its pull request
   names the chart, the tool, its licence, its version and the weight that it adds.

A page gives a chart and its controls, and never an option of vega-embed: this module holds what
every chart shares (the locales, the labels of the actions menu, the check of the look), so that no
page forgets it and two charts of a page never differ. `formatLocale` and `timeFormatLocale` are
settings of the whole page in vega-embed, so two charts could not differ there anyway.

It returns data: `web.writer` writes the HTML and `web/static/charts.js` draws the chart.

The forms
---------
A function of `web/chart_forms.py` draws each kind of data by year or by month: a page gives its
values and what they are about, and the form sets the marks, the axes, the labels and their places.
A page draws its own marks only for a drawing that no form covers.

The look of a chart
-------------------
A page writes no colour, no font, no text size, no line width and no dash. It names a concept
(`debt`, `balance`, `spending`, `revenue`, `comparison`, `rate`, `growth`) and a stage of the budget
(`outturn`, `voted`, `forecast`), with the function that fits the mark:

- `mark_line(**look("debt", "forecast"))`, for a line or a rule;
- `mark_bar(**fill("spending", "voted"))`, for a bar, an area, a point or another filled mark;
- `mark_text(**label())`, for the text at a line end, and `label("value")` for the figure of a bar:
  text is never in a data colour, so a text mark takes no concept;
- `mark_rect(**trunk())` and `mark_text(**label("on-trunk"))` for the trunk of the flow chart and
  its text, in the colour of the sheet;
- `mark_rule(**threshold())`, for a level or a year to compare with.

A mark that names no look is in ink, a colour read from a field is a grey, and a text reads none.
`chart` stops the build on a look that a page writes itself, because it would be the same in both
themes, and on a style that does not exist or does not fit its mark, because Vega-Lite says
nothing: it draws the first in ink, and a bar with the style of a line loses its stage.
`web/chart_look.py` holds the looks and the exact rule of the check (`look_problems`), and
`web/theme.py` the colours.

There is no hover tooltip, because it covered part of the chart and could not be dismissed (WCAG
2.2, success criterion 1.4.13), and Vega draws a `title` attribute for a mark with a tooltip even
when vega-embed has no handler for it: the end labels and the table give the values.

Rules for a drawing that no form covers, each with its reason:

- Each series is named at its line end, or at its first year when the line ends are too close to
  each other or to a rule.
- Small multiples have y labels on the first column only and shorter panels on phones, because
  eleven panels with repeated axes made 1,390 px of panels on a phone.
- The year axis labels the first and the last drawn year, forecast years included, because the
  forecast years after the last outturn year were left unlabelled. On an axis of numbers (`:Q`),
  give the years of `web.chart_plot.few_years`, five at most: when two labels touch on a phone, Vega
  drops every other one, so the first and the last of five stay, and the last of six can go.
- A long name keeps its end with `labelLimit` (in px) of its axis or its legend, because Vega cuts
  a label at 180 px on an axis and at 160 px in a legend, with an ellipsis.

Rules for every chart:

- Each claim of a chart title, a key point or a text alternative is checked against the years that
  the chart draws, because a prototype title said the deficit went under 3 % only in 2018 and 2019
  while its chart drew 2006 and 2007 under 3 % too.
- A voted bar stands next to the executed one (`yOffset` or `xOffset`), not over it, because its
  outline has the same tone and disappears inside a longer executed bar.
- When two charts read one control, the page shows it once, with the first: the title or the
  subtitle of the later chart says which value it draws, because a reader who sees one control
  above the first chart cannot tell that it also drives the second.
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
from altair.expr.core import Expression
from altair.typing import ChartType

from web.chart_look import Concept, Stage, fill, label, look, look_problems, threshold, trunk
from web.model import Break, Chart, KeyItem, Reading, Select, Table
from web.typography import MINUS_SIGN, NARROW_NO_BREAK_SPACE, french

__all__ = [
    "Concept",
    "Drawing",
    "Stage",
    "break_rule",
    "chart",
    "chosen",
    "fill",
    "five_years",
    "forecasts",
    "label",
    "look",
    "stages",
    "threshold",
    "trunk",
]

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

ENLARGED = "enlarged"
"""The parameter of a chart that keeps its text size with a larger browser font. `charts.js` sets it
to true then, so a spec can read it and take another form."""

TEXT_GROWTH = "text_growth"
"""The parameter of each other chart: how much larger its text is, from 1. `charts.js` sets it for
the font of the browser, so that a distance that a spec gives in px can grow with the text."""

TEXT_KEYS = ("title", "text", "subtitle")
ROW_KEYS = ("data", "datasets")


@dataclass(frozen=True)
class Drawing:
    """A spec with what its page would else have to say again: its parameters, its break, its notes.

    `web.chart_forms` makes one for each form. A page that draws a form of its own makes one to
    declare a break.

    Attributes:
        spec: The chart, written with Altair.
        params: The parameters that the marks read, each one with its expression.
        broken: The break of the series.
        notes: What the text under the drawing says of it, such as the years with no value.
    """

    spec: ChartType
    params: Mapping[str, str] = field(default_factory=dict)
    broken: Break | None = None
    notes: tuple[str, ...] = ()


def chart(
    name: str,
    title: str,
    spec: ChartType | Drawing,
    controls: tuple[Select, ...] = (),
    table: Table | None = None,
    *,
    system: str = "",
    sources: tuple[str, ...] = (),
    readings: tuple[Reading, ...] = (),
    key: tuple[KeyItem, ...] = (),
    file: str = "",
    note: str | None = None,
    fixed_text: bool = False,
) -> Chart:
    """Return the block of a chart, for the blocks of a page or of a section.

    A chart reads a control through `chosen`. Two charts that read one control both get it: the
    page then shows it once, with the first of them.

    The rows and the filters of the page go to the script of the download in `Content.downloads`
    (`web.model.Download`), not in this function: each `Filter` of it wraps a control of a chart
    and the value of that control that keeps every row, and the column that it filters is
    `Filter.column_name`. The build refuses a control of a chart that no download declares. A
    table of the page follows the controls through the `keys` of its rows (`web.model.Row`).

    The titles of the spec get the French typography here. The page gives it to every other text
    that the chart draws, such as a value of a row in a legend, and the rows, the field names and
    the expressions stay as they are. So a text typed inside an expression is not changed: write it
    with the characters of `web.typography`.

    Args:
        name: Short name in ASCII, for the image that a reader saves (`solde-public`).
        title: The heading of the chart, which says what it draws. The number, the accounting
            system and the source are not in it: they are on the line under the drawing.
        spec: The chart: a form of `web.chart_forms`, or a spec written with Altair. A Vega spec
            written by hand (step 2 of the rule) also enters here, when a page first needs one; its
            controls are then `signals`, and its `data` a list, which `data_urls` must then read.
        controls: The controls that the chart reads.
        table: The values of the chart, as a table with no caption: the title is its caption.
        system: The accounting system of the amounts, or the name of the series.
        sources: The producers of the values.
        readings: The last figure and the sentence, from `web.readings`.
        key: The names of the stages, from `stages`.
        file: The name of the file of `Content.downloads` that holds the values.
        note: How to read the drawing (`web.model.Chart.note`).
        fixed_text: Whether the text keeps its size when the browser has a larger font: only for a
            chart whose labels would then be cut or cover each other on a phone. The section
            « Charts » of `docs/site_design.md` lists them.

    Raises:
        ValueError: If the spec holds options of vega-embed, or takes data from a URL: the browser
            of the reader would then ask another host for it. Also if it holds a tooltip, or
            its own look (`web.chart_look.look_problems` gives the rule), or if the drawing, a
            reading and the table do not have the same break.
    """
    drawing = spec if isinstance(spec, Drawing) else Drawing(spec)
    if table and table.caption is None:
        table = replace(table, broken=drawing.broken)
    parts = _with_french_titles(drawing.spec.to_dict())
    if "embedOptions" in parts.get("usermeta", {}):
        raise ValueError(f"chart {name}: a page gives no embed option (`usermeta.embedOptions`)")
    if urls := list(data_urls(parts)):
        raise ValueError(f"chart {name}: a page takes no data from a URL ({', '.join(urls)})")
    if problems := list(look_problems(parts)):
        raise ValueError(f"chart {name}: {'; '.join(problems)}")
    breaks = {part.broken for part in readings} | ({table.broken} if table else set())
    if breaks - {drawing.broken}:
        raise ValueError(f"chart {name}: its drawing, its readings and its table have one break")
    own = {"name": ENLARGED, "value": False} if fixed_text else {"name": TEXT_GROWTH, "value": 1}
    computed = [{"name": key, "expr": text} for key, text in drawing.params.items()]
    parts["params"] = [*map(_parameter, controls), own, *computed, *parts.get("params", [])]
    return Chart(
        title=title,
        spec=parts,
        options=_embed_options(name, controls),
        texts={text: french(text) for text in _strings(parts) if french(text) != text},
        controls=controls,
        system=system,
        sources=sources,
        readings=readings,
        key=key,
        table=table,
        file=file,
        note=" ".join([*([note] if note else []), *drawing.notes]) or None,
    )


def stages(concept: Concept, voted: str, outturn: str) -> tuple[KeyItem, KeyItem]:
    """Return the key of a chart of two stages: the name of the voted one, then of the other."""
    return KeyItem(voted, concept, "voted"), KeyItem(outturn, concept, "outturn")


def forecasts(concept: Concept) -> tuple[KeyItem, KeyItem]:
    """Return the key of a chart of bars with forecasts, whose outline is not a vote."""
    return KeyItem("Constaté", concept, "outturn"), KeyItem("Prévision", concept, "forecast")


def five_years(first: int, last: int) -> list[int]:
    """Return up to five years from `first` to `last`, with both ends, to fit 390 px."""
    years = list(range(first, last + 1))
    if len(years) <= 5:
        return years
    return sorted({years[round(index * (len(years) - 1) / 4)] for index in range(5)})


def break_rule(year: int) -> ChartType:
    """Return the vertical rule at the start of the band of `year`, between it and the year before.

    The x axis of the chart that it joins has the years as an ordinal field named `year`.
    """
    # bandPosition 0 puts the rule at the start of the band of the year.
    rule: ChartType = (
        alt.Chart(pd.DataFrame({"year": [year]}))
        .mark_rule()
        .encode(x=alt.X("year:O", bandPosition=0))
    )
    return rule


def zero_line() -> ChartType:
    """Return the line at zero, in ink so that it differs from the grid.

    It joins a chart whose y axis is a quantitative field. A form of `web.chart_forms` has its own.
    """
    line: ChartType = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule().encode(y=alt.Y("zero:Q"))
    return line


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
    depends on the theme, so `web/static/charts.js` puts the one of the theme in force in the spec.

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


def data_urls(node: Any) -> Iterator[str]:
    """Yield the URL of each `data` of a part of a spec: a chart, a layer, the table of a lookup."""
    if isinstance(node, list):
        for item in node:
            yield from data_urls(item)
    elif isinstance(node, dict):
        for name, part in node.items():
            if name == "data" and isinstance(part, dict) and "url" in part:
                yield part["url"]
            elif name not in ROW_KEYS:
                yield from data_urls(part)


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
