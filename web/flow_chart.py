"""A flow chart with one node, for a page: the drawing of the places of `web.flow_layout`.

The build computes the places of every year in two forms, one for a phone and one for a wider
page, and Vega-Lite draws them as rectangles, rules and texts. The browser only keeps the rows of
the chosen year and of the form that fits, so the chart needs no other script.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any

import altair as alt
from altair.typing import ChartType

from web.charts import ENLARGED, Concept, chosen, fill
from web.flow_layout import LINE_HEIGHT, Flow, Form, Layout, layout, lines_of
from web.model import Select
from web.typography import french

NARROW = Form("narrow", left=0, trunk=112, inflow_letters=18, outflow_letters=18)
WIDE = Form("wide", left=200, trunk=215, inflow_letters=26, outflow_letters=40)
WIDE_FROM = 710
"""The width of the drawing, in px, from which the names of the inflows fit on the left."""
TO_NAME = 6
"""The space between a band and its name, in px."""
BRANCH = 14
"""The length of the branch of a band at the edge of the widest trunk, in px."""
MESSAGE_LETTERS = {NARROW: 38, WIDE: 90}
MESSAGE_HEIGHT = 120
"""The height of the drawing of a year with no flow, in px: room for a message of six lines."""


def _rows(
    form: Form, places: Layout, nodes: Mapping[int, str], messages: Mapping[int, str]
) -> list[dict[str, Any]]:
    """Return the rows of the chart in a form: one for each band, each node and each message."""
    common = {"form": form.name}
    rows: list[dict[str, Any]] = [
        {
            **common,
            "year": year,
            "part": "in" if band.flow.inflow else "out",
            "tone": band.flow.tone,
            "x": round(band.x, 1),
            "x2": round(band.x2, 1),
            "y": round(band.y, 1),
            "y2": round(band.y2, 1),
            "text": "\n".join(band.lines),
            "text_y": round(band.first_line, 1),
        }
        for year, bands in places.bands.items()
        for band in bands
    ]
    for year, label in nodes.items():
        text = lines_of(french(label), form.outflow_letters)
        rows.append(
            {
                **common,
                "year": year,
                "part": "node",
                "text": "\n".join(text),
                "text_y": round(places.node - LINE_HEIGHT * (len(text) - 1) / 2, 1),
            }
        )
    for year, sentence in messages.items():
        text = lines_of(french(sentence), MESSAGE_LETTERS[form])
        rows.append(
            {
                **common,
                "year": year,
                "part": "none",
                "text": "\n".join(text),
                "text_y": LINE_HEIGHT,
            }
        )
    return rows


def _place(field: str) -> Any:
    """Return a place in px from a column of the rows, with no scale and no axis."""
    return {"field": field, "type": "quantitative", "scale": None, "axis": None}


def _drawing(
    rows: list[dict[str, Any]],
    places: Mapping[Form, Layout],
    year: Select,
    without_flow: Iterable[int],
) -> ChartType:
    """Return the chart of the chosen year, in the form that fits the width of the page.

    The rows hold the places in px, so the chart has no scale. A band is two rectangles: its part of
    the trunk, up to the line of the node, and its branch, up to its name.

    Args:
        rows: The rows of each form (`_rows`).
        places: The layout of each form.
        year: The control of the year.
        without_flow: The years that have a message in place of the bands.
    """

    def by_form(value: Callable[[Form], float]) -> str:
        return f"(narrow ? {round(value(NARROW), 1)} : {round(value(WIDE), 1)})"

    node = by_form(lambda form: places[form].node)
    left = by_form(lambda form: form.left)
    right = by_form(lambda form: form.left + form.trunk + BRANCH)
    over = "(datum.part == 'in' && !narrow)"
    base = (
        alt.Chart()
        .transform_filter(alt.datum.year == chosen(year))
        .transform_filter("datum.form == (narrow ? 'narrow' : 'wide')")
    )

    def boxes(tone: Concept, x: str, x2: str, y: str, y2: str, **corners: str) -> ChartType:
        round_: dict[str, Any] = {
            name: alt.ExprRef(f"{when} ? (datum.x2 - datum.x) / 2 : 0")
            for name, when in corners.items()
        }
        drawn: ChartType = (
            base.transform_filter(alt.datum.tone == tone)
            .transform_calculate(left=x, right=x2, top=y, bottom=y2)
            .mark_rect(**round_, **fill(tone))
            .encode(x=_place("left"), x2="right:Q", y=_place("top"), y2="bottom:Q")
        )
        return drawn

    layers: list[ChartType] = []
    for tone in ("revenue", "balance", "spending"):
        layers.append(
            boxes(
                tone,
                "datum.x",
                "datum.x2",
                f"datum.part == 'in' ? datum.y : {node} + 3",
                f"datum.part == 'in' ? {node} - 3 : datum.y2",
                cornerRadiusTopLeft="datum.part == 'in' && narrow",
                cornerRadiusTopRight=over,
                cornerRadiusBottomLeft="datum.part == 'out'",
            )
        )
        layers.append(
            boxes(
                tone,
                f"{over} ? {left} - {BRANCH} : (datum.x + datum.x2) / 2",
                f"{over} ? (datum.x + datum.x2) / 2 : {right}",
                "datum.y",
                "datum.y2",
            )
        )
    line = base.transform_filter(alt.datum.part == "node")
    layers += [
        line.transform_calculate(left=left, right=right, at=f"{node} + {shift}")
        .mark_rule()
        .encode(x=_place("left"), x2="right:Q", y=_place("at"))
        for shift in (-1.5, 1.5)
    ]
    names = base.transform_calculate(
        at=f"datum.part == 'none' ? 0 : {over} ? {left} - {BRANCH + TO_NAME} : {right} + {TO_NAME}"
    )
    layers.append(
        names.mark_text(
            align=alt.ExprRef(f"{over} ? 'right' : 'left'"),
            baseline="middle",
            lineBreak="\n",
            lineHeight=LINE_HEIGHT,
        ).encode(x=_place("at"), y=_place("text_y"), text="text:N")
    )
    height = (
        f"indexof({sorted(without_flow)}, {chosen(year)}) >= 0 ? {MESSAGE_HEIGHT} : "
        f"{by_form(lambda form: places[form].height)}"
    )
    return (
        alt.layer(*layers, data=alt.InlineData(values=rows), width="container")
        .properties(height=round(places[NARROW].height))
        .add_params(
            # `charts.js` sets it with a larger browser font: the places of the names are made for
            # one text size, so the chart takes the form of a small screen and its text stays.
            alt.param(name=ENLARGED, value=False),
            alt.param(name="narrow", expr=f"width < {WIDE_FROM} || {ENLARGED}"),
            # The height of the view is a signal of Vega, and a parameter of its name sets it.
            alt.param(name="height", expr=height),
        )
    )


def flow_chart(
    flows: Mapping[int, Sequence[Flow]],
    nodes: Mapping[int, str],
    messages: Mapping[int, str],
    year: Select,
) -> ChartType:
    """Return the chart of the flows of the chosen year.

    The texts get the French spaces before they are cut in lines, so that a line never ends between
    an amount and its unit or before a colon.

    Args:
        flows: The flows of each year (`web.flow_layout.layout`).
        nodes: The label of the node of each year, its name and its total.
        messages: The sentence of each year that has no flow, in place of its bands.
        year: The control of the year.
    """
    typeset = {
        y: [replace(flow, label=french(flow.label)) for flow in of_year]
        for y, of_year in flows.items()
    }
    places = {form: layout(typeset, form) for form in (NARROW, WIDE)}
    rows = [row for form in places for row in _rows(form, places[form], nodes, messages)]
    return _drawing(rows, places, year, messages)
