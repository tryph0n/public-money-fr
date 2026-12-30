"""The forms of the charts by year and by month: one function draws each form for every page.

A page gives its values and what they are about (`Concept`), and gets a `Drawing` for
`web.charts.chart`. It sets no axis, no width and no place of a label (`web.chart_plot` does). The
table that gives the form of each kind of data is in `docs/site_design.md`, section « Charts ».

- `year_bars`: one amount by year, up to 25 years. `stage_bars`: what was voted and what was done.
- `gap_bars`: a gap or a balance by year, from zero.
- `year_lines`, `month_line`: a level over more than 25 years, or by month.
- `year_months`: the months of the chosen year, as a total since January in front of the other
  years, or each month alone.

The build refuses no number of years: a table that grows by a year must not stop the site.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import altair as alt

from web.chart_look import Concept, LabelRole, Stage, fill, label, look, threshold
from web.chart_plot import (
    BAR,
    LEAST_BAR,
    MISSING,
    ROW,
    STEP,
    UNDER,
    Plot,
    Reference,
    Rows,
    YearMark,
    covered,
    expr,
    px,
    text_width,
)
from web.charts import TEXT_GROWTH, Drawing, chosen
from web.marts import none_if_missing
from web.model import Break, Select
from web.typography import MONTHS, list_of, number, signed, year_list

__all__ = [
    "Choice",
    "Reference",
    "Series",
    "YearMark",
    "absent_stages",
    "absent_years",
    "gap_bars",
    "known_and_missing",
    "month_line",
    "stage_bars",
    "year_bars",
    "year_lines",
    "year_months",
]

type Values = Iterable[tuple[int, Any]]
"""A year, or a month from 1 to 12, then its value: `None` or a missing value of a mart where the
source has none."""

DOT: dict[str, Any] = {"shape": "circle", "size": 78}
"""The dot at the last measured value of a line, 10 px across."""
SINGLE: dict[str, Any] = {"shape": "circle", "size": 24}
"""The dot of a value with none before and none after it, which no line shows."""
LONGEST_NAME = 14
"""The length of the name of a line that has room after its end on a phone."""
TWO_NAMES = 38
"""The least height in px between two names, each one over its value."""
FORECAST = "prévision"


@dataclass(frozen=True)
class Choice:
    """The values that a chart draws for one choice of the reader.

    Attributes:
        keys: The choice of each control, by the name of the control. A control that does not
            change what is drawn is left out, as for a reading (`web.model.Reading.keys`).
        values: The years and their values, as the function of the form takes them.
    """

    keys: Mapping[str, str | float]
    values: Iterable[tuple[Any, ...]]


@dataclass(frozen=True)
class Series:
    """The line of one series.

    Attributes:
        values: The years and their measured values.
        concept: What the values are about.
        name: The name at the end of the line, when the chart draws two.
        forecast: The years after the last measured one, with their forecast.
    """

    values: Values
    concept: Concept
    name: str = ""
    forecast: Values = ()


def absent_years(
    values: Values,
    decimals: int = 1,
    *,
    zero: bool = True,
    marked: bool = True,
    computed: bool = False,
) -> str:
    """Return the sentences on the years with no bar, or "": those with no value, those at zero.

    `chart` puts them under the drawing when the reader has no choice. A page whose reader chooses
    what the chart draws gives them in the reading of each choice.

    Args:
        values: The years and their values.
        decimals: The decimals that the chart shows: a value that they round to zero is zero.
        zero: Whether to name the years at zero.
        marked: Whether the drawing writes `MISSING` in the place of a year with no value.
        computed: Whether the site computes the values: a year that lacks an input is then « non
            calculable », and « pas de valeur » is for an amount that the source does not give.
    """
    absent = "Non calculable" if computed else "Pas de valeur"
    known, missing = known_and_missing(values)
    at_zero = [
        year
        for year, value in known.items()
        if zero and number(value, decimals) == number(0, decimals)
    ]
    return " ".join(
        f"{words} : {year_list(years)}."
        for words, years in (
            (f"{absent} ({MISSING})" if marked else absent, missing),
            ("Valeur de zéro, sans barre", at_zero),
        )
        if years
    )


def absent_stages(values: Iterable[tuple[int, Any, Any]], names: tuple[str, str]) -> list[str]:
    """Return the sentences on the years that lack a stage, as `absent_years` for one amount.

    Each stage has its own, or the two have one when they lack the same years.

    Args:
        values: The years, each one with its two amounts, as `stage_bars` takes them.
        names: The names of the two stages.
    """
    every = list(values)
    texts = [absent_years([(row[0], row[side]) for row in every], zero=False) for side in (1, 2)]
    if texts[0] == texts[1]:
        return texts[:1] if texts[0] else []
    return [
        f"{name}, {text[0].lower()}{text[1:]}"
        for name, text in zip(names, texts, strict=True)
        if text
    ]


def year_bars(
    values: Values | Iterable[Choice],
    concept: Concept,
    *,
    unit: str,
    stage: Stage = "outturn",
    decimals: int = 1,
    broken: Break | None = None,
    sums: Values = (),
    top: float = 0,
    controls: tuple[Select, ...] = (),
) -> Drawing:
    """Draw one amount by year, up to 25 years: a bar for each year.

    The first and the last bars have their value, and every bar when the values fit.

    Args:
        values: The years and their amounts, in the unit of the chart.
        concept: What the amounts are about.
        unit: The unit, written over the axis (« Md€ »).
        stage: `voted` draws the bars as outlines.
        decimals: The decimals of the values.
        broken: The break of the series.
        sums: A second amount of some years, which a short line marks beside the end of the bar,
            such as the sum of the lines of a total.
        top: The least end of the axis, which gives one scale to charts side by side: the highest
            value of them all.
        controls: The controls that the keys of the choices name.
    """
    return _bars(
        values,
        concept,
        unit=unit,
        stage=stage,
        decimals=decimals,
        broken=broken,
        sums=sums,
        ends=(0, top),
        controls=controls,
    )


def gap_bars(
    values: Values | Iterable[Choice],
    concept: Concept,
    *,
    unit: str,
    forecast: Values = (),
    decimals: int = 1,
    broken: Break | None = None,
    references: tuple[Reference, ...] = (),
    marks: tuple[YearMark, ...] = (),
    ends: tuple[float, float] = (0, 0),
    controls: tuple[Select, ...] = (),
    computed: bool = False,
) -> Drawing:
    """Draw a gap or a balance by year: a filled bar from zero, and the sign on the value.

    The lowest, the highest and the last bars have their value, and every bar when the values fit.

    Args:
        values: The years and their gaps, in the unit of the chart.
        concept: What the gap is of.
        unit: The unit, written over the axis.
        forecast: The years after the last measured one, with their forecast: outlines, which the
            key of the chart names (`web.charts.forecasts`).
        decimals: The decimals of the values.
        broken: The break of the series.
        references: Levels to compare with the gaps.
        marks: Years that the text of the page explains.
        ends: The least ends of the axis, which give one scale to charts side by side: the lowest
            and the highest value of them all.
        controls: The controls that the keys of the choices name.
        computed: Whether the site computes the values, as for `absent_years`.
    """
    return _bars(
        values,
        concept,
        unit=unit,
        forecast=forecast,
        decimals=decimals,
        broken=broken,
        head=(*references, *marks),
        ends=ends,
        controls=controls,
        gaps=True,
        computed=computed,
    )


def stage_bars(
    values: Iterable[tuple[int, Any, Any]] | Iterable[Choice],
    concept: Concept,
    names: tuple[str, str],
    *,
    unit: str,
    broken: Break | None = None,
    controls: tuple[Select, ...] = (),
    picked: Select | None = None,
) -> Drawing:
    """Draw two stages of one amount side by side: the voted one in outline, the other one filled.

    The bars have no value: two would not fit over a year, and the reading and the table give them.

    Args:
        values: The years, each one with its voted amount, then the other one.
        concept: What the amounts are about.
        names: The names of the two stages, voted first, as the key of the chart gives them
            (`web.charts.stages`).
        unit: The unit, written over the axis.
        broken: The break of the series.
        controls: The controls that the keys of the choices name.
        picked: The control of a year that chooses what the page shows beside the chart: a triangle
            stands over the bars of that year.
    """
    choices = _choices(values)
    places = _places(year for choice in choices for year, *_ in choice.values)
    bars: Rows = []
    holes: Rows = []
    for choice in choices:
        both = [known_and_missing((row[0], row[side]) for row in choice.values) for side in (1, 2)]
        empty = [year for year in both[0][1] if year in both[1][1]]
        holes += _holes(empty, choice.keys)
        of_year: dict[int, dict[str, Any]] = {}
        for side, field, (known, missing) in zip((-1, 1), "ab", both, strict=True):
            for year, value in known.items():
                of_year.setdefault(year, {**choice.keys, "x": year})[field] = value
            alone = [year for year in missing if year not in empty]
            holes += [{**choice.keys, "x": year, "side": side, "n": 0} for year in alone]
        bars += of_year.values()
    low, high = _range(row[field] for row in bars for field in "ab" if field in row)
    plot = Plot(
        places,
        low,
        high,
        unit,
        controls=controls,
        share=0.38,
        broken=broken,
        head=_drawn_break(broken, places),
    )
    # The layers read one list of rows, which the page then holds once.
    sides: tuple[tuple[int, str, Stage, str], ...] = (
        (-1, "a", "voted", f"{BAR} - 1.5"),
        (1, "b", "outturn", BAR),
    )
    layers = [
        plot.rows(bars)
        .mark_bar(
            **fill(concept, stage), size=expr(size), xOffset=expr(f"{side} * ({BAR} / 2 + 1)")
        )
        .encode(x=plot.x, y=plot.y(field))
        for side, field, stage, size in sides
    ]
    layers.append(plot.missing(holes, f"datum.side * {STEP} / 4"))
    if picked:
        layers.append(
            plot.rows(bars)
            .transform_filter(alt.datum.x == chosen(picked))
            .transform_calculate(y="max(datum.a || 0, datum.b || 0)")
            .mark_point(shape="triangle-down", size=90, yOffset=px(-11))
            .encode(x=plot.x, y=plot.y("y"))
        )
    return plot.drawing(layers, notes=[] if controls else absent_stages(choices[0].values, names))


def year_lines(
    series: Series | tuple[Series, Series],
    *,
    unit: str,
    decimals: int = 1,
    references: tuple[Reference, ...] = (),
    marks: tuple[YearMark, ...] = (),
) -> Drawing:
    """Draw a level over more than 25 years: a line, with its first and its last measured value.

    A forecast goes on from the last measured value in dashes, with the word « prévision » over it.
    Two series share a chart only when they have one unit and one accounting system: the second
    line is thinner, and each one has its name at its end.

    Args:
        series: The series, or the first and the second one.
        unit: The unit, written over the axis.
        decimals: The decimals of the values.
        references: Levels to compare with the values.
        marks: Years that the text of the page explains.

    Raises:
        ValueError: If one of two series has a forecast, no name, or one too long for a phone.
    """
    every = (series,) if isinstance(series, Series) else series
    if len(every) > 1:
        for one in every:
            if not 0 < len(one.name) <= LONGEST_NAME:
                raise ValueError(
                    f"the name of a line has 1 to {LONGEST_NAME} letters, not {one.name!r}"
                )
            if tuple(one.forecast):
                raise ValueError(f"line {one.name!r}: a chart of two series draws no forecast")
    return _lines(every, unit, decimals, (*references, *marks))


def month_line(
    values: Iterable[tuple[int, int, Any]],
    concept: Concept,
    *,
    unit: str,
    decimals: int = 1,
    references: tuple[Reference, ...] = (),
) -> Drawing:
    """Draw a level by month over several years, as `year_lines` draws years.

    The label of a year stands under its month of January.

    Args:
        values: The years and the months, from 1 to 12, with their values.
        concept: What the values are about.
        unit: The unit, written over the axis.
        decimals: The decimals of the values.
        references: Levels to compare with the values.
    """
    months = [(year * 12 + month - 1, value) for year, month, value in values]
    return _lines((Series(months, concept),), unit, decimals, references, months="of_years")


def year_months(
    values: Mapping[int, Iterable[tuple[int, Any, Any]]],
    concept: Concept,
    year: Select,
    view: Select,
    *,
    unit: str,
    decimals: int = 1,
) -> Drawing:
    """Draw the months of the chosen year in one of two views, on one axis of months.

    The first view has the total since January: a line in front of those of the other years, which
    are thin and grey, with its year and its last value at its end. The second one has each month
    alone, as `gap_bars` draws a year. A month with no value in the source cuts the line.

    Args:
        values: For each year, the months from 1 to 12 with their total since January, then with
            their own value.
        concept: What the values are about.
        year: The control of the year.
        view: The control of the view: the value of its first option draws the total since January,
            that of its second one each month alone.
        unit: The unit, written over the axis.
        decimals: The decimals of the values.
    """
    total, alone = (option.value for option in view.options)
    rows: Rows = []
    single: Rows = []
    ends: Rows = []
    choices: list[Choice] = []
    for of_year, months in values.items():
        every = list(months)
        keys = {year.name: of_year, view.name: total}
        known, missing = known_and_missing((month, value) for month, value, _ in every)
        rows += [
            {**keys, "x": month, "v": known.get(month)} for month in sorted([*known, *missing])
        ]
        single += [
            {**keys, "x": month, "v": value} for month, value in _with_no_line(known).items()
        ]
        ends += [
            {**keys, "x": month, "v": known[month], "t": number(known[month], decimals)}
            for month in list(known)[-1:]
        ]
        own = [(month, value) for month, _, value in every]
        choices.append(Choice({year.name: of_year, view.name: alone}, own))
    given = [known_and_missing(choice.values) for choice in choices]
    low, high = _range(
        [
            *(row["v"] for row in rows if row["v"] is not None),
            *(value for known, _ in given for value in known.values()),
        ]
    )
    plot = Plot(
        range(1, 13),
        low,
        high,
        unit,
        controls=(view,),
        foot=low < 0,
        right=max((text_width(end["t"]) for end in ends), default=0) + 12,
        months="of_year",
    )
    this = alt.datum[year.name] == chosen(year)
    end = plot.rows(ends).transform_filter(this)
    texts: tuple[tuple[LabelRole, str, int], ...] = (
        ("halo", year.name, -4),
        ("halo", "t", 14),
        ("name", year.name, -4),
        ("value", "t", 14),
    )
    marks = [
        plot.rows(rows)
        .transform_filter(~this)
        .mark_line(**look("comparison", rank="others"))
        .encode(x=plot.x, y=plot.y(), detail=f"{year.name}:N"),
        plot.rows(rows)
        .transform_filter(this)
        .mark_line(**look(concept))
        .encode(x=plot.x, y=plot.y()),
        plot.rows(single)
        .transform_filter(this)
        .mark_point(**fill(concept), **SINGLE)
        .encode(x=plot.x, y=plot.y()),
        end.mark_point(**fill(concept), **DOT).encode(x=plot.x, y=plot.y()),
        *(
            end.mark_text(
                **label(role), align="left", baseline="alphabetic", dx=px(10), dy=px(dy)
            ).encode(x=plot.x, y=plot.y(), text=f"{name}:N")
            for role, name, dy in texts
        ),
    ]
    bars, values_ = _bar_marks(
        replace(plot, controls=(year, view)), concept, choices, given, decimals=decimals, gaps=True
    )
    name = view.options[0].text
    notes = [f"En gris dans « {name} » : les autres années."] if len(values) > 1 else []
    return plot.drawing([*marks, *bars], values_, notes)


def _known(value: Any) -> float | None:
    found = none_if_missing(value)
    return None if found is None else float(found)


def _choices(values: Iterable[Any]) -> list[Choice]:
    """Return the choices of a chart, one with no key when the reader has none."""
    every = list(values)
    if every and isinstance(every[0], Choice):
        return [replace(choice, values=list(choice.values)) for choice in every]
    return [Choice({}, every)]


def _places(years: Iterable[int]) -> range:
    every = [int(year) for year in years]
    return range(min(every), max(every) + 1)


def _range(values: Iterable[float], ends: Sequence[float] = ()) -> tuple[float, float]:
    """Return the ends of an axis that holds the values and zero."""
    every = [0.0, *ends, *values]
    return (min(every), max(every)) if any(every) else (0.0, 1.0)


def _drawn_break(broken: Break | None, places: range) -> tuple[Break, ...]:
    return (broken,) if broken and broken.within(places) else ()


def known_and_missing(values: Values) -> tuple[dict[int, float], list[int]]:
    """Return the years that have a value, and those with none from the first to the last one.

    A year between two others is missing also when the source has no row for it.
    """
    found = {int(year): _known(value) for year, value in values}
    known = {year: value for year, value in sorted(found.items()) if value is not None}
    return known, [year for year in (_places(found) if found else ()) if year not in known]


def _with_no_line(known: Mapping[int, float]) -> dict[int, float]:
    """Return the values with none in the place before and none in the place after."""
    return {x: value for x, value in known.items() if not {x - 1, x + 1} & known.keys()}


def _holes(missing: Iterable[int], keys: Mapping[str, Any]) -> Rows:
    """Return the rows of the years with no value, each with its rank among those in a row."""
    rows: Rows = []
    for year in missing:
        after = bool(rows) and rows[-1]["x"] == year - 1
        rows.append({**keys, "x": year, "side": 0, "n": rows[-1]["n"] + 1 if after else 0})
    return rows


def _bars(
    values: Values | Iterable[Choice],
    concept: Concept,
    *,
    unit: str,
    stage: Stage = "outturn",
    forecast: Values = (),
    decimals: int = 1,
    broken: Break | None = None,
    sums: Values = (),
    head: tuple[Reference | YearMark, ...] = (),
    ends: tuple[float, float] = (0, 0),
    controls: tuple[Select, ...] = (),
    gaps: bool = False,
    computed: bool = False,
) -> Drawing:
    """Return the bars of one amount: the common part of `year_bars` and `gap_bars`."""
    choices = _choices(values)
    given = [known_and_missing(choice.values) for choice in choices]
    later, second = known_and_missing(forecast)[0], known_and_missing(sums)[0]
    measured = [int(year) for choice in choices for year, _ in choice.values]
    places = _places([*measured, *later])
    drawn = [value for known, _ in given for value in known.values()]
    levels = [item.level for item in head if isinstance(item, Reference)]
    low, high = _range([*drawn, *later.values(), *second.values(), *levels], ends)
    write = signed if gaps else number
    after = write(later[max(later)], decimals) if later else ""
    plot = Plot(
        places,
        low,
        high,
        unit,
        controls=controls,
        head=(*_on(head, places), *_drawn_break(broken, places)),
        foot=low < 0,
        right=text_width(after) + 6 if later else 0,
        broken=broken,
    )
    bars, texts = _bar_marks(
        plot,
        concept,
        choices,
        given,
        decimals=decimals,
        gaps=gaps,
        stage=stage,
        beside=(later, second),
    )
    note = "" if controls else absent_years(choices[0].values, decimals, computed=computed)
    marks = [
        *bars,
        *_later_bars(plot, concept, later, after),
        *_sum_marks(plot, given[0][0], second),
    ]
    return plot.drawing(marks, texts, [note] if note else [])


def _bar_marks(
    plot: Plot,
    concept: Concept,
    choices: Sequence[Choice],
    given: Sequence[tuple[dict[int, float], list[int]]],
    *,
    decimals: int,
    gaps: bool,
    stage: Stage = "outturn",
    beside: Sequence[Mapping[int, float]] = (),
) -> tuple[list[alt.Chart], list[alt.LayerChart]]:
    """Return the bars of each choice and the marks of the missing values, then the values.

    Args:
        plot: The frame, whose controls the keys of the choices name.
        concept: What the amounts are about.
        choices: The choices of the reader.
        given: For each choice, what `known_and_missing` gives of its values.
        decimals: The decimals of the values.
        gaps: Whether the bars are gaps, whose values have a sign.
        stage: The stage of the bars.
        beside: The levels of the other marks of the drawing, which a value stands clear of.
    """
    write = signed if gaps else number
    bars: Rows = []
    holes: Rows = []
    every: Rows = []
    ends_: Rows = []
    for choice, (known, missing) in zip(choices, given, strict=True):
        bars += [{**choice.keys, "x": year, "v": value} for year, value in known.items()]
        holes += _holes(missing, choice.keys)
        marks = [
            [each[year] for each in (known, *beside) if year in each] + [0.0]
            for year in plot.places
        ]
        texts = {year: write(value, decimals) for year, value in known.items()}
        rows: Rows = [
            {**choice.keys, "x": year, "t": texts[year], "w": text_width(texts[year])}
            for year in known
        ]
        for row in rows:
            up = known[row["x"]] >= 0
            level = (max if up else min)(marks[plot.places.index(row["x"])])
            every.append({**row, "up": up, "c": [plot.clear(level, up=up)]})
        ends_ += _end_values(plot, known, rows, marks, gaps=gaps)
    whole = f"{max((row['w'] for row in every), default=0) + 2} * {TEXT_GROWTH} < {STEP}"
    near = f"datum.near[{covered('datum.last', 'datum.near')}]"
    apart = f"(datum.far + 0.5) * {STEP} > {near} * {TEXT_GROWTH}"
    size = BAR if stage == "outturn" else f"{BAR} - 1.5"
    layers = [
        plot.rows(bars)
        .mark_bar(**fill(concept, stage), size=expr(size))
        .encode(x=plot.x, y=plot.y()),
        plot.missing(holes, values=ends_),
    ]
    return layers, [
        plot.values(every, when=whole),
        plot.values(ends_, when=f"!({whole}) && {apart}"),
    ]


def _end_values(
    plot: Plot, known: Mapping[int, float], rows: Rows, marks: list[list[float]], *, gaps: bool
) -> Rows:
    """Return the values that a drawing too narrow for every one keeps.

    They are the first and the last one of an amount, and the lowest, the highest and the last one
    of a gap. The last value stands on the side of zero of its sign: a reader takes a value under
    the zero line for one below zero.

    With no room for two values, the last amount stays. The last gap gives way to the lowest or the
    highest one: moved to the end of that longer bar, it would read as the value of that bar, and
    the figure of the chart gives it.

    `last` is the width of the last value and `far` the number of years from it to the other one.
    `near` is the room in px that the two then need, for each number of places that the last one
    covers: zero when they cannot touch, on two sides of zero or at two heights.
    """
    if not known:
        return []
    last = max(known)
    if gaps:
        sides = {max(known, key=known.__getitem__): True, min(known, key=known.__getitem__): False}
    else:
        sides = {min(known): known[min(known)] >= 0}
    sides[last] = known[last] >= 0
    of_year = {row["x"]: row for row in rows}
    found: dict[int, dict[str, Any]] = {
        year: {
            **of_year[year],
            "up": up,
            "c": plot.over(marks, plot.places.index(year), of_year[year]["w"], up=up),
            "last": of_year[last]["w"],
            "far": 0,
            "near": [0],
        }
        for year, up in sides.items()
    }
    for year, other in found.items():
        if year != last and other["up"] == found[last]["up"]:
            wide = other["last"] + other["w"] / 2 + 6
            found[last if gaps else year] |= {
                "far": last - year,
                "near": [
                    0 if _apart(plot, other["c"], level) else wide for level in found[last]["c"]
                ],
            }
    return [*found.values()]


def _apart(plot: Plot, feet: Iterable[float], level: float) -> bool:
    """Return whether a text at a level is a line of text away from one at each of the feet.

    The size of a pixel is not known when the axis follows the choice of the reader.
    """
    return not plot.controls and all(abs(foot - level) >= ROW * plot.pixel for foot in feet)


def _on(items: Iterable[Reference | YearMark], places: range) -> list[Reference | YearMark]:
    """Return the references, and the marked years that the drawing has."""
    return [item for item in items if isinstance(item, Reference) or item.year in places]


def _later_bars(
    plot: Plot, concept: Concept, later: Mapping[int, float], after: str
) -> list[alt.Chart]:
    """Return the bars of a forecast, in outline, and the last value after the last one."""
    if not later:
        return []
    bars = plot.rows([{"x": year, "v": value} for year, value in later.items()])
    return [
        bars.mark_bar(
            **fill(concept, "forecast"), size=expr(f"max({BAR} - 1.5, {LEAST_BAR})")
        ).encode(x=plot.x, y=plot.y()),
        _after(plot, later[max(later)], after),
    ]


def _after(plot: Plot, level: float, text: str) -> alt.Chart:
    """Return the last value of a forecast, in normal weight, after the end of the axis."""
    drawn: alt.Chart = (
        plot.one({"v": level})
        .mark_text(**label(), align="left", dx=px(6))
        .encode(x=alt.value(expr("width")), y=plot.y(), text=alt.value(text))
    )
    return drawn


def _sum_marks(
    plot: Plot, known: Mapping[int, float], second: Mapping[int, float]
) -> list[alt.Chart]:
    """Return the short line of the second amount of a year, tied to the end of its bar."""
    if not second:
        return []
    marks = plot.rows([{"x": x, "v": known.get(x, 0.0), "s": s} for x, s in second.items()])
    return [
        marks.mark_rule(**threshold()).encode(x=plot.x, y=plot.y(), y2="s:Q"),
        marks.mark_tick(orient="horizontal", size=expr(BAR)).encode(x=plot.x, y=plot.y("s")),
    ]


def _lines(
    series: tuple[Series, ...],
    unit: str,
    decimals: int,
    head: tuple[Reference | YearMark, ...],
    months: str = "",
) -> Drawing:
    """Return the lines of `year_lines` and of `month_line`."""
    given = [known_and_missing(one.values) for one in series]
    later = known_and_missing(series[0].forecast)[0]
    places = _places([*later, *(year for known, gone in given for year in (*known, *gone))])
    drawn = [*later.values(), *(value for known, _ in given for value in known.values())]
    levels = [item.level for item in head if isinstance(item, Reference)]
    low, high = _range([*drawn, *levels])
    ends = [
        (one, max(known), known[max(known)], number(known[max(known)], decimals))
        for one, (known, _) in zip(series, given, strict=True)
        if known
    ]
    after = number(later[max(later)], decimals) if later else ""
    room = [text_width(after), *(text_width(name) for one, *_, name in ends for name in [one.name])]
    if not later:
        room += [text_width(text) for *_, text in ends]
    lines = [known for known, _ in given]
    if later:
        lines.append({**dict(sorted(given[0][0].items())[-1:]), **later})
    marks = [[level for line in lines for level in _heights(line, x)] for x in places]
    plot = Plot(
        places,
        low,
        high,
        unit,
        head=tuple(_on(head, places)),
        foot=low < 0,
        right=max(room) + 12,
        months=months,
    )
    texts = _line_values(plot, given, later, marks, decimals)
    if any(not row["up"] and min(row["c"]) - ROW * 1.3 * plot.pixel < low for row in texts):
        plot = replace(plot, foot=True)
        texts = _line_values(plot, given, later, marks, decimals)
    plot = plot.with_names(marks, texts)
    layers: list[alt.Chart] = []
    for rank, (one, (known, missing)) in enumerate(zip(series, given, strict=True)):
        rows = [{"x": x, "v": known.get(x)} for x in sorted([*known, *missing])]
        single = [{"x": x, "v": value} for x, value in _with_no_line(known).items()]
        layers += [
            plot.rows(rows)
            .mark_line(**look(one.concept, rank="second" if rank else "first"))
            .encode(x=plot.x, y=plot.y()),
            plot.rows(single)
            .mark_point(**fill(one.concept), **SINGLE)
            .encode(x=plot.x, y=plot.y()),
        ]
    if later:
        last = ends[0][1:3]
        joined = [{"x": x, "v": v} for x, v in ([last] if ends else []) + [*later.items()]]
        layers += [
            plot.rows(joined)
            .mark_line(**look(series[0].concept, "forecast"))
            .encode(x=plot.x, y=plot.y()),
            _after(plot, later[max(later)], after),
        ]
    layers += [
        plot.rows([{"x": x, "v": v}])
        .mark_point(**fill(one.concept), **DOT)
        .encode(x=plot.x, y=plot.y())
        for one, x, v, _ in ends
    ]
    holes = [row for _, gone in given for row in _holes(gone, {})]
    layers.append(plot.missing(holes, values=texts))
    words = [_line_value(plot, row) for row in texts]
    if not later:
        words += _end_names(plot, ends)
    return plot.drawing(layers, words, _absent_from_lines(series, months))


def _heights(line: Mapping[int, float], x: int) -> list[float]:
    """Return the ends and the middle of the part of a line that stands in a place."""
    if x not in line:
        return []
    return [line[x], *((line[x] + line[by]) / 2 for by in (x - 1, x + 1) if by in line)]


def _line_values(
    plot: Plot,
    given: list[tuple[dict[int, float], list[int]]],
    later: Mapping[int, float],
    marks: list[list[float]],
    decimals: int,
) -> Rows:
    """Return the texts beside the lines: the first values, and those of the start of a forecast.

    The first value stands on the side of its line where it is the closest to it; of two lines, the
    higher one has it above. A first value that would then stand on the other side of zero is left
    out: a reader takes a value under the zero line for one below zero. The last measured value
    before a forecast stands under the forecast, because the word « prévision » is over it.
    """
    rows: Rows = []
    starts = [known[min(known)] for known, _ in given if known]
    for known, _ in given:
        if len(known) < 2:
            continue
        first, start = min(known), known[min(known)]
        text = number(start, decimals)
        sides = {
            up: plot.over(marks, plot.places.index(first), text_width(text), up=up)
            for up in (True, False)
        }
        if len(given) > 1:
            up = start == max(starts)
        else:
            up = abs(sides[True][-1] - start) <= abs(sides[False][-1] - start)
        if (start >= 0) == up or start * sides[up][-1] > 0:
            rows.append({"x": first, "t": text, "up": up, "c": sides[up], "role": "value"})
    if later:
        for x, value in sorted(given[0][0].items())[-1:]:
            level = plot.clear(min(value, *later.values()), up=False)
            text = number(value, decimals)
            rows.append({"x": x, "t": text, "up": False, "c": [level], "role": "value", "at": True})
        over = plot.over(marks, len(marks) - 1, text_width(FORECAST), up=True)
        rows.append({"x": max(later), "t": FORECAST, "up": True, "c": over, "role": "note"})
    return [{**row, "w": text_width(row["t"])} for row in rows]


def _line_value(plot: Plot, row: dict[str, Any]) -> alt.Chart | alt.LayerChart:
    """Return the layer of one text of `_line_values`; one with `at` starts at its year."""
    if "at" not in row:
        return plot.values([row], row["role"])
    drawn: alt.Chart = (
        plot.rows([{"x": row["x"], "v": row["c"][0]}])
        .mark_text(**label(row["role"]), align="left", baseline="alphabetic", dy=px(UNDER + 2))
        .encode(x=plot.x, y=plot.y(), text=alt.value(row["t"]))
    )
    return drawn


def _end_names(plot: Plot, ends: list[tuple[Series, int, float, str]]) -> list[alt.Chart]:
    """Return the last value of each line after its dot, under its name when there are two lines.

    The names of two lines that end close to each other move apart by the same distance.
    """
    if len(ends) < 2:
        return [
            plot.rows([{"x": x, "v": v}])
            .mark_text(**label("value"), align="left", dx=px(10))
            .encode(x=plot.x, y=plot.y(), text=alt.value(text))
            for _, x, v, text in ends
        ]
    upper, lower = sorted(ends, key=lambda end: -end[2])
    places = [(plot.high - end[2]) / plot.pixel for end in (upper, lower)]
    push = max(TWO_NAMES - (places[1] - places[0]), 0) / 2
    floor = (plot.high - plot.low) / plot.pixel - 14
    down = min(places[1] + push, floor)
    middles = [min(places[0] - push, down - TWO_NAMES), down]
    parts: tuple[tuple[LabelRole, int], ...] = (("name", -4), ("value", 14))
    return [
        plot.rows([{"x": x, "v": v}])
        .mark_text(
            **label(role),
            align="left",
            baseline="alphabetic",
            dx=px(10),
            dy=px(middle - place + dy),
        )
        .encode(x=plot.x, y=plot.y(), text=alt.value(text if role == "value" else one.name))
        for (one, x, v, text), place, middle in zip((upper, lower), places, middles, strict=True)
        for role, dy in parts
    ]


def _absent_from_lines(series: tuple[Series, ...], months: str) -> list[str]:
    """Return the sentence on the years or the months with no value of each line."""
    found = []
    for one in series:
        if months:
            missing = known_and_missing(one.values)[1]
            names = [f"{MONTHS[month % 12]} {month // 12}" for month in missing]
            text = f"Pas de valeur : {list_of(names)}." if names else ""
        else:
            text = absent_years(one.values, zero=False)
        if text:
            found.append(f"{one.name} : {text[0].lower()}{text[1:]}" if one.name else text)
    return found
