"""The places of the bands of a flow chart with one node, computed at the build.

The wide forms have the inflows on the left, a trunk, and the outflows on the right, as the diagrams
of Sankey (1898). The trunk stands for the one budget: each side fills it, and no band goes from an
inflow to an outflow. A band is as high as its amount. The names of the two sides need about 600 px:
under that width, the same flows are two lists of bars.

This module holds numbers and texts only: it draws nothing and knows no chart library.
"""

import textwrap
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from web.chart_look import Concept

LINE_HEIGHT = 17
"""The height of a line of a name, in px, for the text of the charts."""
BETWEEN = 7
"""The least height between two ends or two names of one side, in px."""
TRUNK_HEIGHT = 440
"""The height of the trunk for the largest total of all the years, in px: with it, the names of the
small outflows take about the height that their bands leave."""
LIST_BAR = 11
"""The thickness of the bar of a list, in px."""
TO_BAR = 3
"""The height between a name of a list and its bar, in px."""
BETWEEN_ITEMS = 9
"""The height between two items of a list, in px."""
BETWEEN_LISTS = 28
"""The height between the two lists, in px."""


@dataclass(frozen=True)
class Flow:
    """One flow to or from the node.

    Attributes:
        name: The name as the reader sees it. A line of it ends at an ordinary space only.
        text: The amount with its unit, as the reader sees it.
        amount: The amount, above zero, in the unit of the chart.
        inflow: Whether the flow goes to the node; else it leaves it.
        tone: The concept of its colour (`web.chart_look`).
    """

    name: str
    text: str
    amount: float
    inflow: bool
    tone: Concept


@dataclass(frozen=True)
class Band:
    """The place of a flow beside the trunk, in px from the middle of the trunk, down.

    Attributes:
        flow: The flow.
        size: Its height at the trunk, at the scale of the drawing.
        trunk: The top of its part of the trunk.
        end: The middle of its end and of its name. The amount of an inflow is a line more under its
            name; the one of an outflow is beside it.
        lines: The name, cut in lines.
    """

    flow: Flow
    size: float
    trunk: float
    end: float
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Sides:
    """The bands of each year, with one scale and one middle of the trunk for all the years.

    Attributes:
        height: The height of the drawing, with the middle of the trunk at its middle.
        trunks: The height of the trunk of each year.
        bands: The bands of each year.
    """

    height: float
    trunks: Mapping[int, float]
    bands: Mapping[int, tuple[Band, ...]]


@dataclass(frozen=True)
class Item:
    """The place of a flow in its list, in px from the top of the drawing.

    Attributes:
        flow: The flow.
        share: The length of its bar, as a part of the longest one of all the years.
        bar: The middle of its bar. The name is over the bar.
        lines: The name, cut in lines.
    """

    flow: Flow
    share: float
    bar: float
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Lists:
    """The two lists of each year, one under the other, with one scale for all the years.

    Attributes:
        height: The height of the longest year.
        titles: The middle of the title of each list of a year, the inflows first.
        items: The items of each year.
    """

    height: float
    titles: Mapping[int, tuple[float, float]]
    items: Mapping[int, tuple[Item, ...]]


def lines_of(text: str, letters: int) -> tuple[str, ...]:
    """Return a text in lines of at most `letters`, cut at its ordinary spaces."""
    return tuple(textwrap.wrap(text, letters, break_long_words=False, break_on_hyphens=False))


def _by_side(flows: Sequence[Flow]) -> tuple[list[Flow], list[Flow]]:
    """Return the inflows and the outflows of a year."""
    return [flow for flow in flows if flow.inflow], [flow for flow in flows if not flow.inflow]


def _total(flows: Sequence[Flow]) -> float:
    """Return the total of a year, the same on its two sides."""
    return sum(flow.amount for flow in flows if flow.inflow)


def largest_total(years: Mapping[int, Sequence[Flow]]) -> float:
    """Return the largest total of all the years, which has the height of `TRUNK_HEIGHT`."""
    return max(_total(flows) for flows in years.values())


def longest(years: Mapping[int, Sequence[Flow]]) -> float:
    """Return the largest amount of all the years, which has the longest bar of the lists."""
    return max(flow.amount for flows in years.values() for flow in flows)


def _side(flows: Sequence[Flow], letters: int, scale: float, trunk: float) -> tuple[Band, ...]:
    """Return the bands of a side, in the order of the trunk, with their ends around its middle."""
    names = [lines_of(flow.name, letters) for flow in flows]
    heights = [
        max(flow.amount * scale, LINE_HEIGHT * (len(lines) + flow.inflow))
        for flow, lines in zip(flows, names, strict=True)
    ]
    top = -(sum(heights) + BETWEEN * (len(heights) - 1)) / 2
    bands = []
    for flow, lines, height in zip(flows, names, heights, strict=True):
        size = flow.amount * scale
        bands.append(Band(flow, size, trunk, top + height / 2, lines))
        top += height + BETWEEN
        trunk += size
    return tuple(bands)


def _lowest(band: Band) -> float:
    """Return the bottom of the end of a band, or of its name when that is lower."""
    return band.end + max(band.size, LINE_HEIGHT * (len(band.lines) + band.flow.inflow)) / 2


def sides(years: Mapping[int, Sequence[Flow]], inflow_letters: int, outflow_letters: int) -> Sides:
    """Return the places of the bands of each year on the two sides of the trunk.

    The scale and the middle of the trunk are the same for each year, so that a reader who changes
    the year sees the bands change and nothing else.

    Args:
        years: The flows of each year, inflows and outflows, each side in the order of the drawing.
            Each year has both sides, with the same total.
        inflow_letters: The most letters of a line in the name of an inflow.
        outflow_letters: The same for an outflow.
    """
    scale = TRUNK_HEIGHT / largest_total(years)
    trunks = {year: _total(flows) * scale for year, flows in years.items()}
    bands = {}
    for year, flows in years.items():
        inflows, outflows = _by_side(flows)
        top = -trunks[year] / 2
        bands[year] = (
            *_side(inflows, inflow_letters, scale, top),
            *_side(outflows, outflow_letters, scale, top),
        )
    lowest = max(_lowest(band) for of_year in bands.values() for band in of_year)
    return Sides(2 * max(lowest, TRUNK_HEIGHT / 2), trunks, bands)


def lists(years: Mapping[int, Sequence[Flow]], letters: int) -> Lists:
    """Return the places of the flows of each year in two lists of bars.

    Args:
        years: As for `sides`.
        letters: The most letters of a line in a name.
    """
    most = longest(years)
    titles, items = {}, {}
    height = 0.0
    for year, flows in years.items():
        top = 0.0
        heads: list[float] = []
        placed: list[Item] = []
        for side in _by_side(flows):
            top += BETWEEN_LISTS if heads else 0
            heads.append(top + LINE_HEIGHT / 2)
            top += LINE_HEIGHT
            for flow in side:
                lines = lines_of(flow.name, letters)
                top += BETWEEN_ITEMS + LINE_HEIGHT * len(lines) + TO_BAR
                placed.append(Item(flow, flow.amount / most, top + LIST_BAR / 2, lines))
                top += LIST_BAR
        titles[year] = (heads[0], heads[1])
        items[year] = tuple(placed)
        height = max(height, top)
    return Lists(height, titles, items)
