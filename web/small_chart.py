"""The small drawings of the folder of a page: SVG shapes made at the build, with no script.

The folder of a page tells its answer on the home page and at the end of the
page before it. The drawing beside the answer gives its shape over the years, in the forms of
`web.chart_forms`: a full bar for what was done, an outline for what was voted or is a forecast, a
dashed line for the forecast of a line, a dashed rule at a break. It has no axis and no figure, so
the build writes under it its unit, its years, its accounting system and what each sign means.

- `small_bars`: an amount, a gap or a balance by year, from zero, up to 25 years.
- `small_lines`: one series, or two on one scale, over more years.

A drawing is stretched to the width of its place, so its shapes hold no width of a line: the style
sheet gives them, with the colours.
"""

from collections.abc import Callable, Mapping, Sequence

from web.chart_forms import Series, Values, absent_years, known_and_missing
from web.chart_look import Concept, Stage
from web.chart_plot import BAR_SHARE
from web.model import Break, Mark, SmallChart
from web.typography import capital, number, year_list

WIDTH, HEIGHT = 300, 84
"""The size of a drawing in its own units (the `viewBox` of its SVG)."""
MARGIN = 3
"""The space over the highest mark and under the lowest one, for the width of their lines."""


def small_bars(
    values: Values,
    concept: Concept,
    name: str,
    *,
    unit: str,
    system: str,
    stage: Stage = "outturn",
    forecast: Values = (),
    decimals: int = 1,
    broken: Break | None = None,
    sums: Values = (),
    ends: tuple[float, float] = (0, 0),
    last: str = "",
    computed: bool = False,
) -> SmallChart:
    """Draw an amount, a gap or a balance by year: a bar from zero, none for a value of zero.

    Args:
        values: The years and their values, in the unit of the drawing, which starts at the first
            year that has one.
        concept: What the values are about.
        name: What is drawn, written over it.
        unit: The unit, as a text gives it (« Md€ », « points de PIB »).
        system: The accounting system of the values.
        stage: `voted` for what was voted only, which is an outline.
        forecast: The years after the last measured one, with their forecast.
        decimals: The decimals that the page shows: a value that they round to zero has no bar.
        broken: The break of the series.
        sums: The sums of the lines of a year whose published total is another amount.
        ends: The least ends of the scale, which give one scale to several drawings: the lowest and
            the highest value of them all.
        last: The last figure, with its unit and its year.
        computed: Whether the site computes the values, as for `web.chart_forms.absent_years`.

    Raises:
        ValueError: If there is no value to draw.
    """
    given = list(values)
    done, expected, lines = (known_and_missing(each)[0] for each in (given, forecast, sums))
    years = _years(name, done, later=[expected])
    drawn = [*done.values(), *expected.values(), *lines.values()]
    height = _height(min(0, ends[0], *drawn), max(0, ends[1], *drawn))
    step = WIDTH / len(years)
    crossed = broken if broken is not None and broken.within(years) else None

    def at(year: int) -> float:
        return (year - years[0]) * step

    def bar(year: int, value: float, look: Stage) -> Mark:
        left = at(year) + (1 - BAR_SHARE) / 2 * step
        right = left + BAR_SHARE * step
        base, end = height(0), height(value)
        path = f"M{left:.2f} {base:.2f}V{end:.2f}H{right:.2f}V{base:.2f}Z"
        return Mark(f"bar {concept} {look}", path)

    bars = [
        bar(year, value, look)
        for amounts, look in ((done, stage), (expected, "forecast"))
        for year, value in amounts.items()
        if number(value, decimals) != number(0, decimals)
    ]
    ticks = [
        Mark("tick", f"M{at(year):.2f} {height(value):.2f}h{step:.2f}")
        for year, value in lines.items()
    ]
    notes = [
        _scope(unit, years, system),
        f"Trait vertical : {crossed.label.lower()}." if crossed else "",
        f"Trait court ({year_list([*lines])}) : somme des lignes, qui diffère du total publié."
        if lines
        else "",
        f"Contour : prévision ({year_list([*expected])})." if expected else "",
        absent_years(
            [(year, value) for year, value in given if year >= years[0]],
            decimals,
            marked=False,
            computed=computed,
        ),
    ]
    return SmallChart(
        name,
        tuple(note for note in notes if note),
        (
            _base(height(0)),
            *([Mark("break", f"M{at(crossed.year):.2f} 0V{HEIGHT}")] if crossed else []),
            *bars,
            *ticks,
        ),
        last,
    )


def small_lines(
    series: Series | tuple[Series, Series],
    name: str,
    *,
    unit: str,
    system: str,
    last: str = "",
) -> SmallChart:
    """Draw a level by year from zero: a thick line, and a thin one for the second of two series.

    A year with no value cuts its line. The forecast goes on from the last measured value in dashes.

    Args:
        series: The series, or the two series that the page compares, the main one first.
        name: What is drawn, written over it.
        unit: The unit, as a text gives it.
        system: The accounting system of the values.
        last: The last figure, with its unit and its year.

    Raises:
        ValueError: If a series has no value to draw, or if one of two has no name.
    """
    pair = series if isinstance(series, tuple) else (series,)
    given = [known_and_missing(one.values) for one in pair]
    known = [
        (done, known_and_missing(one.forecast)[0])
        for (done, _), one in zip(given, pair, strict=True)
    ]
    if len(pair) > 1 and not all(one.name for one in pair):
        raise ValueError(f"the small drawing {name!r} has two lines: give a name to each")
    years = _years(name, *(done for done, _ in known), later=[later for _, later in known])
    drawn = [value for parts in known for part in parts for value in part.values()]
    height = _height(min(0, *drawn), max(0, *drawn))
    step = WIDTH / len(years)

    def line(amounts: Mapping[int, float]) -> str:
        # `h0` gives a dot to a year that has no neighbour, which a line alone does not show.
        return "".join(
            f"L{x:.2f} {y:.2f}" if year - 1 in amounts else f"M{x:.2f} {y:.2f}h0"
            for year, x, y in (
                (year, (year - years[0] + 0.5) * step, height(value))
                for year, value in amounts.items()
            )
        )

    marks = []
    for (done, expected), one, rank in zip(known, pair, ("first", "second"), strict=False):
        marks.append(Mark(f"line {rank} {one.concept}", line(done)))
        if expected:
            end = max(done)
            marks.append(
                Mark(f"line {rank} {one.concept} forecast", line({end: done[end], **expected}))
            )
    cut = sorted({year for _, missing in given for year in missing})
    foreseen = sorted({year for _, expected in known for year in expected})
    notes = [
        _scope(unit, years, system),
        f"Trait épais : {pair[0].name}. Trait fin : {pair[-1].name}." if len(pair) > 1 else "",
        f"Tirets : prévision ({year_list(foreseen)})." if foreseen else "",
        f"Ligne coupée : pas de valeur ({year_list(cut)})." if cut else "",
    ]
    return SmallChart(
        name,
        tuple(note for note in notes if note),
        (_base(height(0)), *marks),
        last,
    )


def _years(name: str, *done: Mapping[int, float], later: list[dict[int, float]]) -> range:
    """Return the years of a drawing, from the first one that has a value to the last one."""
    every = [year for each in (*done, *later) for year in each]
    if not all(done):
        raise ValueError(f"the small drawing {name!r} has no value: give the page no summary")
    return range(min(every), max(every) + 1)


def _height(low: float, high: float) -> Callable[[float], float]:
    """Return the function that gives the place of a value on the scale from `low` to `high`."""
    extent = (high - low) or 1
    return lambda value: MARGIN + (high - value) / extent * (HEIGHT - 2 * MARGIN)


def _base(level: float) -> Mark:
    return Mark("base", f"M0 {level:.2f}H{WIDTH}")


def _scope(unit: str, years: Sequence[int], system: str) -> str:
    """Return the sentences on what a drawing shows, which each drawing must give."""
    when = f"de {years[0]} à {years[-1]}" if len(years) > 1 else f"en {years[0]}"
    return f"{capital(unit)}, {when}. {capital(system)}."
