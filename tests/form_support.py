"""One fixture chart for each form of `web.chart_forms`, with the series that are hard to draw.

The browser tests and the check of the look by eye (screenshots) read the same charts.
"""

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

from web.chart_forms import (
    Reference,
    Series,
    YearMark,
    gap_bars,
    month_line,
    stage_bars,
    year_bars,
    year_lines,
    year_months,
)
from web.charts import Drawing, chart, forecasts, stages
from web.model import Break, Chart, Option, Select

BREAK = Break(2023)
YEAR = Select("annee", "Année", (Option(2024, "2024"), Option(2025, "2025")), chosen=2025)
VIEW = Select(
    "vue",
    "Montrer",
    (Option("total", "Depuis janvier"), Option("mois", "Chaque mois seul")),
    chosen="total",
    view=True,
)
MONTH_VIEW = replace(VIEW, name="vue_du_mois", chosen="mois")
SPENT = [
    *(294.0, 302.1, 299.7, 311.5, 325.0, 329.6, 331.5, 388.1, 426.9, 446.2, 455.7, 443.3, 449.1),
]
VOTED = [
    *(299.3, 304.7, 296.1, 309.7, 322.6, 330.2, 332.7, 337.8, 363.4, 393.9, 446.3, 453.1, 441.2),
]
DEBT = [
    *(21.2, 21.1, 20.7, 21.9, 25.3, 26.7, 29.0, 30.6, 31.1, 33.5, 33.3, 34.1, 35.6, 36.5, 40.2),
    *(46.6, 50.0, 56.1, 59.8, 61.2, 61.3, 60.6, 59.0, 58.5, 60.5, 64.8, 66.3, 67.8, 65.0, 65.0),
    *(69.3, 83.6, 86.0, 88.5, 91.8, 94.9, 96.4, 97.2, 98.1, 98.7, 98.5, 98.2, 114.8, 112.7, 111.4),
    *(109.8, 113.2, 115.7),
]
GAPS = [
    *(-1.7, -0.5, -0.4, -2.2, -2.7, -2.4, -2.6, -2.9, -3.1, -1.9, -2.4, -1.7, -2.3, -2.8, -4.7),
    *(-6.3, -5.4, -5.1, -3.9, -3.7, -2.4, -1.6, -1.3, -1.4, -3.2, -4.0, -3.6, -3.4, -2.4, -3.0),
    *(-3.5, -7.4, -7.0, -5.3, -5.1, -4.8, -4.6, -3.9, -3.8, -3.4, -2.3, -2.4, -8.9, -6.6, -4.7),
    *(-5.4, -5.8, -5.1),
]
MONTHS = [
    *(-17.3, -27.2, -47.0, -69.3, -90.5, -96.8, -133.2, -160.2, -155.4, -136.2, -155.4, -124.7),
]


def years(first: int, values: list[float]) -> list[tuple[int, float | None]]:
    return [(first + place, value) for place, value in enumerate(values)]


def amounts() -> Drawing:
    """Return an amount with a break and with a second sum in three years."""
    sums = [(2019, 290.0), (2020, 361.5), (2021, 441.0)]
    return year_bars(years(2013, SPENT), "spending", unit="Md€", broken=BREAK, sums=sums)


def holes() -> Drawing:
    """Return 25 years with two missing ones in a row, one alone, and a year at zero."""
    gone = {2004, 2005, 2011}
    values = [(2001 + n, None if 2001 + n in gone else 12.5 * n + 60) for n in range(25)]
    return year_bars([*values[:15], (2016, 0.0), *values[16:]], "revenue", unit="Md€")


def low_ends() -> Drawing:
    """Return 25 years whose first and last values are low, each beside a year with no value."""
    values = [12.4, None, *(1500.0 + 90 * n for n in range(21)), 14.1, None]
    return year_bars([(2002 + n, v) for n, v in enumerate(values)], "revenue", unit="Md€")


def two_stages() -> Drawing:
    """Return two stages, with no vote in 2015 and nothing at all in 2018."""
    rows: list[tuple[int, float | None, float | None]] = [
        (2013 + n, voted, spent) for n, (voted, spent) in enumerate(zip(VOTED, SPENT, strict=True))
    ]
    rows[2], rows[5] = (2015, None, 299.7), (2018, None, None)
    return stage_bars(rows, "spending", ("Voté", "Exécuté"), unit="Md€", broken=BREAK)


def signs() -> Drawing:
    """Return gaps of both signs, with one of zero and a year with no value."""
    values = [-1.2, 3.4, 0.0, -2.8, 5.1, 4.9, -6.3, -0.4, 2.2, None, 1.1, -5.9, 0.6]
    return gap_bars([(2013 + n, v) for n, v in enumerate(values)], "balance", unit="Md€")


def long_gap() -> Drawing:
    """Return a balance of 48 years with three forecast ones, a reference and a marked year."""
    return gap_bars(
        years(1978, GAPS),
        "balance",
        unit="% du PIB",
        forecast=years(2026, [-5.0, -4.1, -2.8]),
        references=(Reference(-3, "Seuil de 3 %"),),
        marks=(YearMark(1995, "Changement de base"),),
    )


def long_line() -> Drawing:
    """Return a debt of 48 years with three forecast ones, a reference and a marked year."""
    return year_lines(
        Series(years(1978, DEBT), "debt", forecast=years(2026, [118.2, 119.3, 118.9])),
        unit="% du PIB",
        references=(Reference(60, "Seuil de 60 %"),),
        marks=(YearMark(1995, "Changement de base"),),
    )


def two_lines() -> Drawing:
    """Return two series that end close to each other, the second one with a missing year."""
    other: list[float | None] = [value * 0.6 + 40 for value in DEBT[18:]]
    other[12] = None
    return year_lines(
        (
            Series(years(1996, DEBT[18:]), "debt", "État"),
            Series([(1996 + n, v) for n, v in enumerate(other)], "comparison", "Organismes"),
        ),
        unit="Md€",
    )


def two_lines_near_zero() -> Drawing:
    """Return two series that start near zero, one of which stays there."""
    low = [3.0 + 1.4 * n for n in range(48)]
    high = [44.3 + 1.2 * n * n for n in range(48)]
    return year_lines(
        (
            Series(years(1978, high), "debt", "État"),
            Series(years(1978, low), "comparison", "Organismes"),
        ),
        unit="Md€",
    )


def months() -> Drawing:
    """Return a rate by month of 40 years that goes under zero."""
    rates = [9 - 0.0275 * n + (n % 37) / 40 for n in range(478)]
    return month_line(
        [(1986 + n // 12, n % 12 + 1, r) for n, r in enumerate(rates)], "rate", unit="%"
    )


def months_of_a_year(view: Select) -> Drawing:
    """Return the months of two years, the last of which stops in October, with a view to open."""
    flows = [-17.3, -9.9, -19.8, -22.3, -21.2, -6.3, -36.4, -27.0, 4.8, 19.2, -19.2, 30.7]
    months = list(zip(range(1, 13), MONTHS, flows, strict=True))
    before = [(month, total * 1.1, alone) for month, total, alone in months]
    return year_months({2024: before, 2025: months[:10]}, "balance", YEAR, view, unit="Md€")


def chosen_year() -> Drawing:
    """Return the total since January."""
    return months_of_a_year(VIEW)


def chosen_months() -> Drawing:
    """Return each month alone."""
    return months_of_a_year(MONTH_VIEW)


FORMS = {
    "Montant par année": amounts,
    "Montant sur 25 ans, avec des années sans valeur": holes,
    "Montant faible à côté d’une année sans valeur": low_ends,
    "Voté et exécuté": two_stages,
    "Écart des deux signes": signs,
    "Solde sur 48 ans, avec une prévision": long_gap,
    "Niveau sur 48 ans, avec une prévision": long_line,
    "Deux niveaux": two_lines,
    "Deux niveaux, dont un près de zéro": two_lines_near_zero,
    "Niveau par mois": months,
    "Mois de l’année choisie": chosen_year,
    "Écart de chaque mois": chosen_months,
}
KEYS = {
    "Voté et exécuté": stages("spending", "Voté", "Exécuté"),
    "Solde sur 48 ans, avec une prévision": forecasts("balance"),
}
CONTROLS = {"Mois de l’année choisie": (YEAR, VIEW), "Écart de chaque mois": (YEAR, MONTH_VIEW)}


def units(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Return the marks of a spec, those of its layers and of the layers in them."""
    if "mark" in spec:
        yield spec
    for layer in spec.get("layer", []):
        yield from units(layer)


def drawn_levels(spec: dict[str, Any], style: str, **keys: Any) -> dict[int, float | None]:
    """Return the level of each year or month that the marks of a look draw, in their order.

    Args:
        spec: The spec of the chart.
        style: The look of the marks, such as `fill.spending.voted`.
        keys: The choice of the reader, by the name of each control.
    """
    return {
        row["x"]: row.get(unit["encoding"]["y"]["field"])
        for unit in units(spec)
        if unit["mark"].get("style") == style and "field" in unit["encoding"]["y"]
        for row in spec["datasets"][unit["data"]["name"]]
        if all(row.get(key, value) == value for key, value in keys.items())
    }


def form_charts() -> tuple[Chart, ...]:
    """Return a chart of each form."""
    return tuple(
        chart(f"forme-{n}", title, form(), CONTROLS.get(title, ()), key=KEYS.get(title, ()))
        for n, (title, form) in enumerate(FORMS.items())
    )
