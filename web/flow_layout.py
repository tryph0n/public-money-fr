"""The places of the bands of a flow chart with one node, computed at the build.

The drawing is a trunk, as the steam in the diagram of Sankey (1898) and the flows of Minard: the
inflows join it one under the other, a line across it is the node, and the outflows leave it one
under the other until nothing is left. A branch is as thick as its amount, and the parts of the
trunk have the same scale, so the trunk is as wide as the total on both sides of the line. Only the
amounts under `drawn_true_from` are thicker than the scale says. Two columns of names with curves
between them need about 600 px; a trunk needs one column, so it also fits a phone.

This module holds numbers and texts only: it draws nothing and knows no chart library.
"""

import textwrap
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from web.chart_look import Concept

LINE_HEIGHT = 17
"""The height of a line of a name, in px, for the 14 px text of the charts."""
BETWEEN = 6
"""The least height between two bands or two names, in px."""
AROUND_NODE = 34
"""The height between the line of the node and the nearest name, in px: the label of the node stands
on the line, in two lines on a phone, and stays apart from the names above and below it."""
SPLIT = 1
"""The empty width that keeps two bands of one colour apart in the trunk, in px. Each part of the
trunk gives it up from its own width; a branch has its full thickness."""
THINNEST_PART = 1
"""The least width of a part of the trunk, in px."""
THINNEST_BRANCH = 2
"""The least thickness of a branch, in px. A line of 1 px that falls between two pixels of the
screen is mixed with the page, under the contrast of 3:1 that WCAG 2.2 asks (1.4.11); one of 2 px
always fills a whole pixel."""


@dataclass(frozen=True)
class Flow:
    """One flow to or from the node.

    Attributes:
        label: The name and the amount as the reader sees them. A line of it ends at an ordinary
            space only, so a no-break space keeps an amount with its unit.
        amount: The amount, above zero, in the unit of the chart.
        inflow: Whether the flow goes to the node; else it leaves it.
        tone: The concept of its colour (`web.chart_look`).
    """

    label: str
    amount: float
    inflow: bool
    tone: Concept


@dataclass(frozen=True)
class Form:
    """The sizes of the drawing for a range of screens, in px.

    Attributes:
        name: The name of the form in the rows of the chart.
        left: The left edge of the trunk: the room for the names of the inflows on its left.
        trunk: The width of the trunk for the largest total of all the years.
        inflow_letters: The most letters of a line in the label of an inflow.
        outflow_letters: The same for an outflow.
    """

    name: str
    left: float
    trunk: float
    inflow_letters: int
    outflow_letters: int

    @property
    def inflows_from_left(self) -> bool:
        """Whether the names of the inflows are on the left of the trunk, not over the others."""
        return self.left > 0


@dataclass(frozen=True)
class Band:
    """The place of a flow: its part of the trunk, from `x` to `x2`, and its branch, `y` to `y2`.

    Attributes:
        flow: The flow.
        x: The left edge in the trunk.
        x2: The right edge in the trunk.
        y: The top of the branch.
        y2: The bottom of the branch.
        lines: The label, cut in lines.
        first_line: The middle of the first line of the label.
    """

    flow: Flow
    x: float
    x2: float
    y: float
    y2: float
    lines: tuple[str, ...]
    first_line: float


@dataclass(frozen=True)
class Layout:
    """The drawing of each year in one form, with one scale and one place of the node for all.

    Attributes:
        node: The place of the line of the node, from the top.
        height: The height of the drawing.
        bands: The bands of each year.
    """

    node: float
    height: float
    bands: Mapping[int, tuple[Band, ...]]


def lines_of(text: str, letters: int) -> tuple[str, ...]:
    """Return a text in lines of at most `letters`, cut at its ordinary spaces."""
    return tuple(textwrap.wrap(text, letters, break_long_words=False, break_on_hyphens=False))


def _side(flows: Sequence[Flow], form: Form, scale: float, top: float) -> tuple[Band, ...]:
    """Return the bands of one side of the node, one under the other from `top`.

    The order of the trunk is the one in which no branch crosses another band: the first inflow,
    at the top, is the farthest from the names of the inflows, and the first outflow is the
    nearest to the names of the outflows.
    """
    total = sum(flow.amount for flow in flows)
    bands = []
    before = 0.0
    for flow in flows:
        letters = form.inflow_letters if flow.inflow else form.outflow_letters
        lines = lines_of(flow.label, letters)
        size = flow.amount * scale
        thickness = max(size, THINNEST_BRANCH)
        height = max(thickness, LINE_HEIGHT * len(lines))
        middle = top + height / 2
        from_right = form.inflows_from_left or not flow.inflow
        x = form.left + scale * (total - before - flow.amount if from_right else before)
        bands.append(
            Band(
                flow,
                x,
                x + max(size - SPLIT, THINNEST_PART),
                middle - thickness / 2,
                middle + thickness / 2,
                lines,
                middle - LINE_HEIGHT * (len(lines) - 1) / 2,
            )
        )
        before += flow.amount
        top += height + BETWEEN
    return tuple(bands)


def drawn_true_from(form: Form, largest: float) -> float:
    """Return the least amount whose branch has its true thickness; a smaller one is drawn thicker.

    Args:
        form: The sizes of the drawing.
        largest: The largest total of all the years, which fills the trunk.
    """
    return THINNEST_BRANCH * largest / form.trunk


def _bottom(sides: Iterable[tuple[Band, ...]]) -> float:
    """Return the lowest edge of the bands and of their names."""
    return max(
        max(band.y2, band.first_line + LINE_HEIGHT * (len(band.lines) - 0.5))
        for side in sides
        for band in side
    )


def layout(years: Mapping[int, Sequence[Flow]], form: Form) -> Layout:
    """Return the places of the bands of each year in a form.

    The scale and the place of the node are the same for each year, so that a reader who changes
    the year sees the bands change and nothing else.

    Args:
        years: The flows of each year, inflows and outflows, each side in the order of the drawing.
            Each year has both sides, with the same total.
        form: The sizes of the drawing.
    """
    inflows = {year: [f for f in flows if f.inflow] for year, flows in years.items()}
    outflows = {year: [f for f in flows if not f.inflow] for year, flows in years.items()}
    scale = form.trunk / max(sum(f.amount for f in side) for side in inflows.values())
    above = {year: _side(side, form, scale, 0) for year, side in inflows.items()}
    node = _bottom(above.values()) + AROUND_NODE
    below = {year: _side(side, form, scale, node + AROUND_NODE) for year, side in outflows.items()}
    return Layout(
        node, _bottom(below.values()), {year: above[year] + below[year] for year in years}
    )
