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
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import altair as alt
from altair.expr.core import Expression
from altair.typing import ChartType

from web.model import Chart, Select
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
    "EDITOR_ACTION": "Ouvrir dans l'éditeur de Vega (autre site)",
}

CONFIG: dict[str, Any] = {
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
"""The Vega-Lite config under the config of each chart: the look that every chart shares goes here.
The date formats replace those of Vega, which keep the order of American English (`janv. 07`, `12
PM`) with any locale. A date with a time unit outside an axis, or on a discrete axis (`:O`), takes
neither: give it a format."""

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
            of the reader would then ask another host for it.
    """
    parts = _with_french_titles(spec.to_dict())
    if "embedOptions" in parts.get("usermeta", {}):
        raise ValueError(f"chart {name}: a page gives no embed option (`usermeta.embedOptions`)")
    if urls := list(_data_urls(parts)):
        raise ValueError(f"chart {name}: a page takes no data from a URL ({', '.join(urls)})")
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
        "i18n": {key: french(label) for key, label in ACTION_LABELS.items()},
        "actions": {"compiled": False, "fullscreen": False, "editor": not controls},
        "config": CONFIG,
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
