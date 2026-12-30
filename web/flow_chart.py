"""A flow chart with one node, for a page: the drawing of the places of `web.flow_layout`.

The build computes the places of every year in each form, and Vega-Lite draws them as areas, bars
and texts. The browser keeps the rows of the chosen year, takes the places of the form that fits,
and computes the points of the curves: written by the build, they weighed three times the chart. So
the chart needs no other script.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import altair as alt
from altair.typing import ChartType

from web.charts import ENLARGED, PAPER_WIDTH, Concept, chosen, fill, label, trunk
from web.flow_layout import (
    LINE_HEIGHT,
    LIST_BAR,
    TO_BAR,
    TRUNK_HEIGHT,
    Flow,
    Lists,
    Sides,
    largest_total,
    lines_of,
    lists,
    longest,
    sides,
)
from web.model import Select
from web.typography import french


@dataclass(frozen=True)
class Form:
    """The sizes of a drawing with a trunk, in px.

    Attributes:
        name: The name of the form, and of its column in the rows of the chart.
        from_width: The least width of the drawing. The least one of the two forms is the width of
            the drawing on a page of 720 px, less 2 px because it is not the same in each browser:
            under it, the chart is two lists.
        left: The room for the names of the inflows.
        right: The room for the amounts and the names of the outflows.
        inflow_letters: The most letters of a line in the name of an inflow.
        outflow_letters: The same for an outflow.
    """

    name: str
    from_width: int
    left: int
    right: int
    inflow_letters: int
    outflow_letters: int


MEDIUM = Form("medium", 620, left=146, right=262, inflow_letters=18, outflow_letters=23)
WIDE = Form("wide", 850, left=230, right=390, inflow_letters=28, outflow_letters=40)
SHEET_WIDTH = 640
"""The width of the drawing with its margins on paper, that of the text of an A4 sheet: `MEDIUM`."""
LISTS = "lists"
"""The name of the form of the two lists, and of its column in the rows of the chart."""
LIST_LETTERS = 34
"""The most letters of a line of a name in a list."""
LIST_WIDTH = 278
"""The width of the drawing on a page of 320 px, the narrowest one."""
AFTER_BAR = 82
"""The room for the amount after the longest bar of a list, in px."""
END = 9
"""The length of the end of a band, in px."""
TO_TEXT = 8
"""The space between an end or a bar and its text, in px."""
AMOUNT = 68
"""The width of the amounts of the outflows, in px, between their ends and their names."""
TRUNK_WIDTH = 84
THINNEST_END = 3
"""The least height of the end of a band and length of the bar of a list, in px: a small amount
shows."""
STEPS = 16
"""The number of straight pieces of the edge of a band."""
OPACITY = 0.4
"""The opacity of a band: its end, in the full colour, stays apart from it."""
BAR_LENGTH = f"max({THINNEST_END}, datum.share * (width - {AFTER_BAR}))"
"""The expression of the length of the bar of a list."""
MESSAGE_LETTERS = {LISTS: 36, MEDIUM.name: 80, WIDE.name: 90}
MESSAGE_HEIGHT = 120
"""The height of the drawing of a year with no flow, in px: room for a message of six lines."""


def drawn_true_from(flows: Mapping[int, Sequence[Flow]]) -> tuple[float, float]:
    """Return the least amount that has its true size, beside the trunk and in the narrowest lists.

    A smaller amount is drawn larger, with `THINNEST_END`.
    """
    return (
        THINNEST_END * largest_total(flows) / TRUNK_HEIGHT,
        THINNEST_END * longest(flows) / (LIST_WIDTH - AFTER_BAR),
    )


def _texts_by_form(lines: Mapping[str, Iterable[str]]) -> dict[str, str]:
    """Return the columns of a text that is cut in other lines in each form."""
    return {f"{form}_name": "\n".join(cut) for form, cut in lines.items()}


def _rows(
    in_lists: Lists,
    placed: Mapping[str, Sides],
    totals: Mapping[int, tuple[str, ...]],
    titles: Mapping[int, tuple[str, str]],
    messages: Mapping[int, str],
) -> list[dict[str, Any]]:
    """Return the rows of the chart: one for each flow, trunk, title of a list and message.

    A row has a column with its place for each form that draws it. The size and the text of a flow
    are the same in the forms, so one row for all of them weighs less than half of one row each.
    """
    rows: list[dict[str, Any]] = []
    for year, items in in_lists.items.items():
        by_form = {name: places.bands[year] for name, places in placed.items()}
        for at, item in enumerate(items):
            bands = {name: bands[at] for name, bands in by_form.items()}
            band = next(iter(bands.values()))
            rows.append(
                {
                    "year": year,
                    "part": "in" if item.flow.inflow else "out",
                    "tone": item.flow.tone,
                    "amount": item.flow.text,
                    "size": round(band.size, 2),
                    "trunk": round(band.trunk, 2),
                    "share": round(item.share, 4),
                    LISTS: round(item.bar, 1),
                    **{name: round(band.end, 1) for name, band in bands.items()},
                    **_texts_by_form(
                        {LISTS: item.lines, **{name: band.lines for name, band in bands.items()}}
                    ),
                }
            )
        rows += [
            {"year": year, "part": "title", "amount": title, LISTS: at}
            for title, at in zip(titles[year], in_lists.titles[year], strict=True)
        ]
        rows.append(
            {
                "year": year,
                "part": "trunk",
                "size": round(next(iter(placed.values())).trunks[year], 2),
                **dict.fromkeys(placed, 0),
                **_texts_by_form(dict.fromkeys(placed, [french(line) for line in totals[year]])),
            }
        )
    rows += [
        {
            "year": year,
            "part": "none",
            **dict.fromkeys(MESSAGE_LETTERS, 0),
            **_texts_by_form(
                {form: lines_of(french(said), most) for form, most in MESSAGE_LETTERS.items()}
            ),
        }
        for year, said in messages.items()
    ]
    return rows


def _place(field: str) -> Any:
    """Return a place in px from a column of the rows, with no scale and no axis."""
    return {"field": field, "type": "quantitative", "scale": None, "axis": None}


def _marks(base: ChartType, tones: Iterable[Concept]) -> list[ChartType]:
    """Return the curve of each band, then its end or the bar of a list.

    A band is one area, whose two edges go from its end to its part of the trunk: there it has the
    height of its amount, so that each side fills the trunk. It has no outline: at the opacity of a
    band, the outline of a filled mark is a second line inside it.
    """
    flows = base.transform_filter("isValid(datum.tone)").transform_calculate(
        half=f"(form == '{LISTS}' ? {LIST_BAR} : max({THINNEST_END}, datum.size)) / 2",
    )
    curves = (
        flows.transform_filter(f"form != '{LISTS}'")
        .transform_calculate(step=f"sequence({STEPS + 1})")
        .transform_flatten(["step"])
        # From 0 on the left to 1 on the right, then the same with a slow start and a slow end.
        .transform_calculate(along=f"datum.step / {STEPS}")
        .transform_calculate(eased="datum.along * datum.along * (3 - 2 * datum.along)")
        .transform_calculate(
            near_trunk="datum.part == 'in' ? datum.eased : 1 - datum.eased",
            across="datum.part == 'in' ? lerp([left, trunk_left], datum.along) : "
            "lerp([trunk_right, right], datum.along)",
        )
        .transform_calculate(
            top="lerp([datum.at - datum.half, middle + datum.trunk], datum.near_trunk)",
            bottom="lerp([datum.at + datum.half, middle + datum.trunk + datum.size], "
            "datum.near_trunk)",
        )
    )
    ends = flows.transform_calculate(
        start=f"form == '{LISTS}' ? 0 : datum.part == 'in' ? left - {END} : right",
        stop=f"form == '{LISTS}' ? {BAR_LENGTH} : datum.part == 'in' ? left : right + {END}",
        top="datum.at - datum.half",
        bottom="datum.at + datum.half",
    )
    layers: list[ChartType] = []
    for tone in tones:
        layers += [
            curves.transform_filter(alt.datum.tone == tone)
            .mark_area(**fill(tone), opacity=OPACITY, strokeOpacity=0)
            .encode(
                x=_place("across"), y=_place("top"), y2="bottom:Q", detail=["part:N", "trunk:Q"]
            ),
            ends.transform_filter(alt.datum.tone == tone)
            .mark_rect(**fill(tone))
            .encode(x=_place("start"), x2="stop:Q", y=_place("top"), y2="bottom:Q"),
        ]
    return layers


def _trunk(base: ChartType) -> list[ChartType]:
    """Return the trunk and its text."""
    node = base.transform_filter("datum.part == 'trunk'")
    return [
        node.transform_calculate(
            start="trunk_left",
            stop="trunk_right",
            top="datum.at - datum.size / 2",
            bottom="datum.at + datum.size / 2",
        )
        .mark_rect(**trunk())
        .encode(x=_place("start"), x2="stop:Q", y=_place("top"), y2="bottom:Q"),
        node.transform_calculate(
            start="(trunk_left + trunk_right) / 2",
            top=f"datum.at - {LINE_HEIGHT} * (datum.lines - 1) / 2",
        )
        .mark_text(
            align="center",
            baseline="middle",
            lineBreak="\n",
            lineHeight=LINE_HEIGHT,
            **label("on-trunk"),
        )
        .encode(x=_place("start"), y=_place("top"), text="name:N"),
    ]


def _texts(base: ChartType) -> list[ChartType]:
    """Return the names, the messages and the amounts.

    Beside the trunk, a name is around the middle of its end, and the amount of an inflow is a line
    more under it. In a list, the name is over the bar and the amount after it.
    """
    beside = f"form != '{LISTS}' && datum.part"
    align = alt.ExprRef(f"{beside} == 'in' ? 'right' : 'left'")
    placed = base.transform_filter("datum.part != 'trunk'").transform_calculate(
        first=f"datum.part == 'none' ? {LINE_HEIGHT} : form == '{LISTS}' ? "
        f"datum.at - {LIST_BAR / 2 + TO_BAR} - {LINE_HEIGHT} * (datum.lines - 0.5) : "
        f"datum.at - {LINE_HEIGHT} * (datum.lines - (datum.part == 'in' ? 0 : 1)) / 2",
        inner=f"left - {END + TO_TEXT}",
    )
    return [
        placed.transform_filter("isValid(datum.name)")
        .transform_calculate(
            start=f"{beside} == 'in' ? datum.inner : "
            f"{beside} == 'out' ? right + {END + AMOUNT + 2 * TO_TEXT} : 0"
        )
        .mark_text(
            align=align, baseline="middle", lineBreak="\n", lineHeight=LINE_HEIGHT, **label()
        )
        .encode(x=_place("start"), y=_place("first"), text="name:N"),
        placed.transform_filter("isValid(datum.amount)")
        .transform_calculate(
            start=f"{beside} == 'in' ? datum.inner : "
            f"{beside} == 'out' ? right + {END + AMOUNT + TO_TEXT} : "
            "datum.part == 'title' ? 0 : "
            f"{BAR_LENGTH} + {TO_TEXT}",
            line=f"{beside} == 'in' ? datum.first + {LINE_HEIGHT} * datum.lines : datum.at",
        )
        .mark_text(
            align=alt.ExprRef(f"{beside} != 'title' && form != '{LISTS}' ? 'right' : 'left'"),
            baseline="middle",
            **label("value"),
        )
        .encode(x=_place("start"), y=_place("line"), text="amount:N"),
    ]


def _drawing(
    rows: list[dict[str, Any]],
    heights: Mapping[str, float],
    year: Select,
    without_flow: Iterable[int],
) -> ChartType:
    """Return the chart of the chosen year, in the form that fits the width of the page.

    The rows hold the places in px from the top, so the chart has no scale. The places from the left
    follow the width of the page.

    Args:
        rows: The rows of the chart (`_rows`).
        heights: The height of the drawing in each form, by its name.
        year: The control of the year.
        without_flow: The years that have a message in place of the bands.
    """

    def by_form(in_lists: Any, value: Callable[[Form], Any]) -> str:
        return (
            f"(form == '{LISTS}' ? {in_lists} : "
            f"form == '{MEDIUM.name}' ? {value(MEDIUM)} : {value(WIDE)})"
        )

    parameters = {
        # `charts.js` sets `ENLARGED` with a larger browser font: the places of the names are made
        # for one text size, so the chart takes the form of a small screen and its text stays.
        "form": f"width < {MEDIUM.from_width} || {ENLARGED} ? '{LISTS}' : "
        f"width < {WIDE.from_width} ? '{MEDIUM.name}' : '{WIDE.name}'",
        "left": by_form(0, lambda form: form.left),
        "right": f"width - {by_form(0, lambda form: form.right)}",
        "trunk_left": f"(left + right - {TRUNK_WIDTH}) / 2",
        "trunk_right": f"(left + right + {TRUNK_WIDTH}) / 2",
        "middle": by_form(0, lambda form: round(heights[form.name] / 2, 1)),
        # The height of the view is a signal of Vega, and a parameter of its name sets it.
        "height": f"indexof({sorted(without_flow)}, {chosen(year)}) >= 0 ? {MESSAGE_HEIGHT} : "
        + by_form(round(heights[LISTS]), lambda form: round(heights[form.name])),
    }
    base = (
        alt.Chart()
        .transform_filter(alt.datum.year == chosen(year))
        .transform_filter("isValid(datum[form])")
        .transform_calculate(at="middle + datum[form]", name="datum[form + '_name']")
        .transform_calculate(lines="length(split(datum.name, '\\n'))")
    )
    tones = sorted({row["tone"] for row in rows if "tone" in row})
    return (
        alt.layer(
            *_marks(base, tones),
            *_trunk(base),
            *_texts(base),
            data=alt.InlineData(values=rows),
            width="container",
        )
        .properties(height=round(heights[LISTS]))
        .add_params(
            alt.param(name=ENLARGED, value=False),
            alt.param(name=PAPER_WIDTH, value=SHEET_WIDTH),
            *(alt.param(name=name, expr=expr) for name, expr in parameters.items()),
        )
    )


def flow_chart(
    flows: Mapping[int, Sequence[Flow]],
    totals: Mapping[int, tuple[str, ...]],
    titles: Mapping[int, tuple[str, str]],
    messages: Mapping[int, str],
    year: Select,
) -> ChartType:
    """Return the chart of the flows of the chosen year.

    The texts get the French spaces before they are cut in lines, so that a line never ends before a
    colon or between a number and its unit.

    Args:
        flows: The flows of each year (`web.flow_layout.sides`).
        totals: The lines on the trunk of each year, its name and its total: each one fits in
            `TRUNK_WIDTH`.
        titles: The title of the list of the inflows of each year, then of the outflows.
        messages: The sentence of each year that has no flow, in place of its bands.
        year: The control of the year.
    """
    typeset = {
        y: [replace(flow, name=french(flow.name), text=french(flow.text)) for flow in of_year]
        for y, of_year in flows.items()
    }
    in_lists = lists(typeset, LIST_LETTERS)
    placed = {
        form.name: sides(typeset, form.inflow_letters, form.outflow_letters)
        for form in (MEDIUM, WIDE)
    }
    named = {y: (french(into), french(out)) for y, (into, out) in titles.items()}
    rows = _rows(in_lists, placed, totals, named, messages)
    heights = {LISTS: in_lists.height, **{form: places.height for form, places in placed.items()}}
    return _drawing(rows, heights, year, messages)
