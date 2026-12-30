"""The frame of a chart form: its axes, its rows of text, its labels and their places.

`web.chart_forms` draws the marks of each form in a `Plot`. A drawing has the width of its place,
from 240 px, and a text that grows with the font of the browser, so the browser computes each place
that depends on the two. It reads the parameters of `Plot.drawing`, and `text_growth`. The height of
a drawing grows with its text, so a distance in height is always the same part of the axis: the
build computes how high each label stands over the marks beside it, for each number of marks that
the label can cover.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any

import altair as alt

from web.chart_look import LabelRole, break_line, label, threshold
from web.charts import TEXT_GROWTH, Drawing, chosen
from web.model import Break, Select
from web.typography import SHORT_MONTHS, capital, french

type Rows = list[dict[str, Any]]

HEIGHT = 320
"""The height of a drawing in px, without the labels of its years."""
ROW = 20
"""The height in px of a line of text."""
NARROWEST = 150
"""The least width in px of the axis of the years, at the size of the text: a font of 200 % in a
place of 298 px, on a phone, leaves as much as a place of 200 px."""
LEAST_BAR, WIDEST_BAR = 3, 46
BAR_SHARE = 0.66
"""The part of the step of a year that its bar takes."""
MISSING = "n. c."
MISSING_WIDTH = 32
"""The width in px of `MISSING`, with the space around it."""
MISSING_STEP = 24
"""The least width in px of a missing year that has `MISSING` on the zero line."""
LABEL_STEP = 48
"""The width in px of the label of a year, with the 12 px that it leaves before the next one."""
LONG = 25
"""The number of years over which the labels stand at the tens."""
STEP, BAR, LABELLED = "step", "bar", "labelled"
"""The parameters of a drawing: the width in px of a place, that of a bar, and the places that have
a label."""
OVER, UNDER = -7, 18
"""How far from the end of its mark the foot of a value stands, in px."""


@dataclass(frozen=True)
class Reference:
    """A level to compare the values with, such as the limit of a treaty, in the unit of the chart.

    A dotted line draws it. Its name stands over the left end of the line when no mark is there, and
    else over the drawing, beside a piece of the line.
    """

    level: float
    name: str


@dataclass(frozen=True)
class YearMark:
    """A year that the text of the page explains, which a dotted line marks.

    Attributes:
        year: The year.
        name: What happened, over the drawing. One that is too narrow for it gives the year alone.
    """

    year: int
    name: str


def text_width(text: str) -> float:
    """Return a width in px that a text does not pass, at the size of the charts.

    The digits and the signs of the font have one width, 8.7 px, and its letters are narrower on
    average.
    """
    return sum(3.9 if char in ",. \u00a0\u202f" else 8.7 for char in text)


def labelled_years(first: int, last: int, least: int) -> list[int]:
    """Return the years that take a label: both ends, and between them those of one regular step.

    Up to 25 years, the step starts at the first year, and it is one that also falls on the last
    year when there is one. Over 25 years, it falls on the tens. A year too close to an end leaves
    its place to it.

    Args:
        first: The first year of the chart.
        last: Its last year.
        least: The number of years from which two labels are apart.
    """
    span = last - first
    if span < least:
        return [first]
    if span >= LONG:
        step = next((tens for tens in (10, 20, 50) if tens >= least), span)
        between = range(first + (-first) % step, last, step)
    else:
        whole = (step for step in range(least, 2 * least + 1) if span % step == 0)
        step = next(whole, least)
        between = range(first + step, last, step)
    inner = [year for year in between if year - first >= least and last - year >= least]
    return [first, *inner, last] if last > first else [first]


def few_years(first: int, last: int) -> list[int]:
    """Return up to five years with a regular step, for a drawing of a page that is no `Plot`."""
    return labelled_years(first, last, -(-(last - first + 1) // 5))


def expr(expression: str) -> dict[str, str]:
    """Return a value of a spec that the browser computes."""
    return {"expr": expression}


def px(size: float | str) -> dict[str, str]:
    """Return a distance that grows with the text."""
    return expr(f"({size}) * {TEXT_GROWTH}")


def covered(width: str, levels: str) -> str:
    """Return the expression of the place in `levels`, a list made as `Plot.over` makes one.

    The first level is that of a text no wider than one place, the next one of two places.
    """
    return f"min(ceil(({width}) * {TEXT_GROWTH} / {STEP}), length({levels})) - 1"


def _cut(value: Any) -> Any:
    """Return a value with no more digits than a drawing can show: they are weight for the page."""
    if isinstance(value, list):
        return [_cut(item) for item in value]
    return float(f"{value:.6g}") if isinstance(value, float) else value


@dataclass(frozen=True)
class Plot:
    """The frame that the marks of one drawing share.

    Attributes:
        places: The years or the months, from the first to the last, also those with no value.
        low: The low end of the value axis, zero or less.
        high: The high end of the value axis, zero or more.
        unit: The unit, on the first row of text over the marks.
        controls: The controls that choose among the rows. The axis then follows the values of the
            choice, and `low` and `high` only tell which signs they have.
        head: What has a row of text under the unit: a reference with no room at its line, a marked
            year, a break.
        references: The levels that have their name at their line.
        foot: Whether a value can stand under the lowest mark.
        share: The part of the step that a bar takes.
        right: The width in px of the texts after the last mark.
        months: `of_year` when the places are the months of one year, from 1 to 12; `of_years` when
            they are those of several years, each one as 12 times its year plus 0 to 11.
        broken: The break that the page declares; it is drawn when the years go over it.
    """

    places: range
    low: float
    high: float
    unit: str
    controls: tuple[Select, ...] = ()
    head: tuple[Reference | YearMark | Break, ...] = ()
    references: tuple[Reference, ...] = ()
    foot: bool = False
    share: float = BAR_SHARE
    right: float = 0
    months: str = ""
    broken: Break | None = None

    @property
    def top(self) -> int:
        """The height in px over the highest mark: the rows of text, then the value of the mark."""
        return ROW * (len(self.head) + 1) + 22

    @property
    def bottom(self) -> int:
        """The height in px under the lowest mark, for its value."""
        return 24 if self.foot else 0

    @property
    def pixel(self) -> float:
        """The size of 1 px of height in the unit of the axis."""
        return (self.high - self.low) / (HEIGHT - self.top - self.bottom)

    @property
    def x(self) -> alt.X:
        """The axis of the years, each one in the middle of its step."""
        words = {
            "of_year": f"{list(SHORT_MONTHS)}[datum.value - 1]",
            "of_years": "format(floor(datum.value / 12), 'd')",
        }.get(self.months, "datum.label")
        # The axis has every place, and shows some: when the width changes the list in `values`,
        # Vega can lose the first one.
        shown = f"indexof({LABELLED}, datum.value) >= 0"
        return alt.X(
            "x:O",
            title=None,
            scale=alt.Scale(type="band", domain=list(self.places), padding=0),
            axis=alt.Axis(
                labelAngle=0,
                labelOverlap=False,
                domain=False,
                tickSize=4,
                tickOpacity=alt.condition(shown, alt.value(1), alt.value(0)),
                labelExpr=f"{shown} ? {words} : ''",
            ),
        )

    def y(self, name: str = "v") -> alt.Y:
        """The axis of the values, which holds zero, for a field of the rows.

        An axis that follows the choice of the reader can hold zero alone: Vega then finds no step
        between two labels to round to, and writes « 0,000000 ».
        """
        ends: dict[str, Any] = {"domain": [self.low, self.high]}
        words: dict[str, Any] = {}
        if self.controls:
            ends, words = {}, {"labelExpr": "datum.value === 0 ? '0' : datum.label"}
        room = [expr(f"height - {self.bottom} * {TEXT_GROWTH}"), px(self.top)]
        return alt.Y(
            f"{name}:Q",
            title=None,
            scale=alt.Scale(zero=True, nice=False, range=room, **ends),
            axis=alt.Axis(domain=False, ticks=False, labelPadding=7, tickCount=4, **words),
        )

    def rows(self, rows: Rows) -> alt.Chart:
        """Return a chart of the rows, those of the choice of the reader when there is one."""
        chart = alt.Chart(
            alt.InlineData(values=[{key: _cut(v) for key, v in row.items()} for row in rows])
        )
        for control in self.controls:
            field = alt.datum[control.name]
            chart = chart.transform_filter(~alt.expr.isValid(field) | (field == chosen(control)))
        return chart

    def reach(self, width: float) -> int:
        """Return the width of a text as a number of places, at the narrowest."""
        axis = max(NARROWEST - self.right, LABEL_STEP)
        return min(math.ceil((width + 4) * len(self.places) / axis), len(self.places))

    def over(
        self, levels: Sequence[Sequence[float]], place: int, width: float, *, up: bool
    ) -> list[float]:
        """Return where the foot of a text stands to be clear of the marks beside its own.

        Args:
            levels: The ends of the marks of each place.
            place: The place of the text.
            width: The width of the text in px.
            up: Whether the text stands over the marks, or under them.

        Returns:
            The level of a text as wide as one place, then as two places, and so on. The last one
            holds from there on. The text is where `values` draws it: in the middle of its place, or
            as near as the two ends of the axis let it.
        """
        pick = max if up else min
        found: list[float] = []
        for wide in range(1, self.reach(width) + 1):
            middle = min(max(place + 0.5, wide / 2), len(levels) - wide / 2)
            beside = levels[math.floor(middle - wide / 2) : math.ceil(middle + wide / 2)]
            found.append(self.clear(pick(level for ends in beside for level in ends), up=up))
        while len(found) > 1 and found[-1] == found[-2]:
            found.pop()
        return found

    def clear(self, level: float, *, up: bool) -> float:
        """Return the level that keeps a text off zero and the references, from that of its mark."""
        if self.controls:
            return level
        lines = sorted([0.0, *(ref.level for ref in self._every_reference())], reverse=not up)
        for line in lines:
            distance = (line - level if up else level - line) / self.pixel
            if 0 < distance < ROW + 4:
                level = line
        return level

    def values(self, rows: Rows, role: LabelRole = "value", when: str = "true") -> alt.LayerChart:
        """Return the texts over or under their marks.

        Each row has its place `x`, the level `v` of its mark, its text `t` with its width `w`, `up`
        and the levels `c` of `over`. The text stands in the middle of its place, or as near as the
        two ends of the axis let it, with a space after the labels of the axis of the values. The
        line of a break or of a marked year can be there: a halo then keeps it off the letters.

        Args:
            rows: The rows.
            role: The role of the text.
            when: The expression that tells whether a text is drawn. It empties the text and keeps
                its row: with no row at all, the axis of a drawing with controls would have no end.
        """
        middle = f"(datum.i + 0.5) * {STEP}"
        half = f"datum.w / 2 * {TEXT_GROWTH}"
        first = self.places[0]
        # Only a text that starts at the labels of the axis has the space after them.
        width = f"datum.w + (datum.i < {len(self.places) / 2} ? 4 : 0)"
        places = self.rows([{**row, "i": row["x"] - first} for row in rows]).transform_calculate(
            y=f"datum.c[{covered(width, 'datum.c')}]", s=f"{when} ? datum.t : ''"
        )
        crossed = any(not isinstance(item, Reference) for item in self.head)
        roles: tuple[LabelRole, ...] = ("halo", role) if crossed else (role,)
        return alt.LayerChart(
            layer=[
                places.mark_text(
                    **label(each),
                    baseline="alphabetic",
                    dx=expr(
                        f"clamp({middle}, {half} + 4, max(width - {half}, {half} + 4)) - {middle}"
                    ),
                    dy=px(f"datum.up ? {OVER} : {UNDER}"),
                ).encode(x=self.x, y=self.y("y"), text="s:N")
                for each in roles
            ]
        )

    def missing(
        self, rows: Rows, side: str = "0", values: Sequence[dict[str, Any]] = ()
    ) -> alt.Chart:
        """Return the layer that names the years with no value on the zero line, where one fits.

        Of two such years in a row, only one has it when they are too close for both, and one beside
        a value that stands as low gives way to it: the text under the drawing gives every one.

        Args:
            rows: The place `x` of each, and `n`, its rank among those in a row.
            side: The expression of the distance from the middle of the year.
            values: The rows of `values` that can be wider than their place.
        """
        rows = [{**row, "beside": self._room_beside(row, values)} for row in rows]
        wide = f"{MISSING_WIDTH} * {TEXT_GROWTH}"
        fits = f"{STEP} >= {wide} || {STEP} >= {MISSING_STEP} * {TEXT_GROWTH} && datum.n % 2 == 0"
        drawn: alt.Chart = (
            self.rows(rows)
            .transform_filter(f"datum.side ? {STEP} >= 2 * {wide} : {fits}")
            .transform_filter(f"{STEP} >= datum.beside * {TEXT_GROWTH}")
            .mark_text(**label("note"), baseline="alphabetic", dx=expr(side), dy=px(OVER + 1))
            .encode(x=self.x, y=alt.datum(0), text=alt.value(MISSING))
        )
        return drawn

    def _room_beside(self, hole: dict[str, Any], values: Sequence[dict[str, Any]]) -> float:
        """Return the least step in px that keeps `MISSING` apart from the values of its neighbours.

        A value over a high mark stands above it. The size of a pixel is not known when the axis
        follows the choice of the reader: each value over its mark is then taken as a low one.
        """
        room = 0.0
        for row in values:
            low = self.controls or min(row["c"]) < ROW * self.pixel
            same = all(row.get(one.name) == hole.get(one.name) for one in self.controls)
            if row["up"] and low and same and abs(row["x"] - hole["x"]) == 1:
                room = max(room, (row["w"] + MISSING_WIDTH) / 2)
                if row["x"] in (self.places[0], self.places[-1]):
                    # The text stands against the end of the axis, 4 px after its labels.
                    room = max(room, (row["w"] + 4 + MISSING_WIDTH / 2) / 1.5)
        return room

    def drawing(
        self,
        marks: Iterable[alt.Chart],
        texts: Iterable[alt.Chart | alt.LayerChart] = (),
        notes: Iterable[str] = (),
    ) -> Drawing:
        """Return the drawing, from the back: references, marks, zero, rows of text, texts."""
        zero = self.one({"v": 0}).mark_rule().encode(y=self.y())
        edge = expr(f"width + {self.right} * {TEXT_GROWTH}")
        # The browser makes the axis shorter by what stands after it. This rule has no colour: it
        # keeps the same room for each choice of the reader, whose texts differ.
        room = [self.one({}).mark_rule(opacity=0).encode(x=alt.value(edge))] if self.right else []
        spec = alt.layer(
            *self._reference_layers(), *marks, zero, *self._head_layers(), *texts, *room
        )
        return Drawing(
            # A choice of the reader can bring wider numbers on the axis: Vega then makes room for
            # them only with `resize`, else the frame cuts them.
            spec.properties(
                width="container",
                height=HEIGHT,
                autosize=alt.AutoSizeParams(type="fit-x", contains="padding", resize=True),
            ),
            params={
                STEP: f"width / {len(self.places)}",
                BAR: f"clamp({STEP} * {self.share}, {LEAST_BAR}, {WIDEST_BAR})",
                LABELLED: self._labelled(),
            },
            broken=self.broken,
            notes=tuple(notes),
        )

    @staticmethod
    def one(row: dict[str, Any]) -> alt.Chart:
        """Return a chart of one row, which no choice changes."""
        chart: alt.Chart = alt.Chart(alt.InlineData(values=[row]))
        return chart

    def with_names(self, levels: Sequence[Sequence[float]], texts: Rows) -> "Plot":
        """Return the frame with each reference named at its line, when that place is free.

        Args:
            levels: The ends of the marks of each place.
            texts: The rows of the values that `values` draws.
        """
        heads = [item for item in self.head if isinstance(item, Reference)]
        free = []
        for ref in heads:
            low, high = ref.level - 6 * self.pixel, ref.level + (ROW + 4) * self.pixel
            near = levels[: self.reach(text_width(ref.name))]
            taken = [level for ends in near for level in ends]
            for row in texts:
                feet = row["c"]
                size = ROW * self.pixel * (1 if row["up"] else -1)
                taken += [foot + part * size for foot in feet for part in (0, 0.5, 1, 1.5)]
            if not any(low < level < high for level in taken):
                free.append(ref)
        head = tuple(item for item in self.head if item not in free)
        return replace(self, head=head, references=(*self.references, *free))

    def _every_reference(self) -> list[Reference]:
        return [*self.references, *(item for item in self.head if isinstance(item, Reference))]

    def _reference_layers(self) -> list[alt.Chart]:
        """Return the lines of the references, and the names of those with room at their line."""
        lines = [
            self.one({"v": ref.level}).mark_rule(**threshold()).encode(y=self.y())
            for ref in self._every_reference()
        ]
        names = [
            self.one({"v": ref.level})
            .mark_text(**label("note"), align="left", baseline="alphabetic", dy=px(-6))
            .encode(x=alt.value(0), y=self.y(), text=alt.value(ref.name))
            for ref in self.references
        ]
        return [*lines, *names]

    def _head_layers(self) -> list[alt.Chart]:
        """Return the rows of text over the marks: the unit, then one for each part of `head`."""
        layers = [self._row_text(0, capital(self.unit))]
        for row, item in enumerate(self.head, 1):
            if isinstance(item, Reference):
                middle = alt.value(px(row * ROW + 8))
                sample = self.one({}).mark_rule(**threshold())
                layers += [
                    sample.encode(x=alt.value(0), x2=alt.value(px(22)), y=middle, y2=middle),
                    self._row_text(row, item.name, dx=px(28)),
                ]
            else:
                layers += self._year_line(row, item)
        return layers

    def _row_text(self, row: int, words: Any, x: Any = 0, **mark: Any) -> alt.Chart:
        mark = {"align": "left", "baseline": "top", **mark}
        drawn: alt.Chart = (
            self.one({})
            .mark_text(**label("note"), **mark)
            .encode(x=alt.value(x), y=alt.value(px(row * ROW)), text=alt.value(words))
        )
        return drawn

    def _year_line(self, row: int, item: YearMark | Break) -> list[alt.Chart]:
        """Return the vertical line of a year or of a break, and its name on its own row.

        A break is before its year and its name before the line; a year has its line in its middle
        and its name after the line. A name with no room on its side goes to the other one.
        """
        place = self.places.index(item.year)
        before = isinstance(item, Break)
        at = f"{STEP} * {place if before else place + 0.5}"
        name = french(item.label if isinstance(item, Break) else item.name)
        size = f"{text_width(name) + 7} * {TEXT_GROWTH}"
        left, right = f"{at} >= {size}", f"width - {at} >= {size}"
        to_left = (
            f"{left} || !({right}) && {at} > width / 2"
            if before
            else (f"!({right}) && ({left} || {at} > width / 2)")
        )
        words = f"{left} || {right} ? {_quoted(name)} : {_quoted(str(item.year))}"
        rule = self.one({}).mark_rule(**(break_line() if before else threshold()))
        return [
            rule.encode(
                x=alt.value(expr(at)),
                x2=alt.value(expr(at)),
                y=alt.value(px(row * ROW)),
                y2=alt.value(expr("height")),
            ),
            self._row_text(
                row,
                expr(words),
                expr(at),
                align=expr(f"{to_left} ? 'right' : 'left'"),
                dx=px(f"{to_left} ? -7 : 7"),
            ),
        ]

    def _labelled(self) -> str:
        """Return the expression of the places with a label: the closest that leave 12 px."""
        if self.months == "of_year":
            choices = [(1, [*self.places]), (2, [1, 4, 7, 10, 12]), (5, [1, 6, 12])]
        else:
            size = 12 if self.months else 1
            first, last = -(-self.places[0] // size), self.places[-1] // size
            choices = [
                (least * size, [year * size for year in labelled_years(first, last, least)])
                for least in range(1, max(last - first, 1) + 1)
            ]
        # Of the counts that give the same places, the last one tells how far apart they are.
        *others, (_, widest) = [
            one for one, after in pairwise([*choices, (0, [])]) if one[1] != after[1]
        ]
        room = f"{LABEL_STEP} * {TEXT_GROWTH}"
        return "".join(f"{n} * {STEP} >= {room} ? {on} : " for n, on in others) + str(widest)


def _quoted(text: str) -> str:
    """Return a text as a string of a Vega expression."""
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
