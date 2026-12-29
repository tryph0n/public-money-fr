"""Rule C of tests 2 and 3, the realism of the forecasts: its section on both pages.

The section is the same for the two tests, because the forecast is that of the bill as filed,
before the vote; the government can change it during the debate. It
shows the growth that each budget bill relied on against the growth that happened, from the mart
`budget_growth_forecasts`. The revenue part is on the page « Recettes et solde budgétaire »,
which the section links, so the gap of the revenue is computed once.
"""

import datetime
from collections.abc import Hashable, Iterable
from typing import Any

import altair as alt
import pandas as pd
from altair.typing import ChartType

from core.publish.mart import Mart
from web.amounts import by_sign
from web.charts import chart
from web.marts import mart_blocks
from web.model import (
    NOT_COMPUTABLE,
    Block,
    Cite,
    Column,
    Download,
    Inline,
    Link,
    MartRef,
    Marts,
    PageLink,
    Paragraph,
    Row,
    Strong,
    Table,
)
from web.pages import recettes_et_solde
from web.pages.rules import BudgetTest
from web.pages.rules.drawing import CHART_HEIGHT, gap_layers
from web.pages.rules.wording import AMECO, COMMISSION, gap_reading, points
from web.typography import long_date, number

HEADING = "Règle C : le réalisme des prévisions"
FORECASTS = MartRef(
    "finance",
    "budget_growth_forecasts",
    (
        "year",
        "document",
        "document_date",
        "forecast_growth",
        "realised_growth",
        "growth_error",
        "reference",
        "source_id",
    ),
)
FIRST_YEAR = 1999
LAST_YEAR = 2025
"""The last budget year drawn at least; a later year of the mart extends the chart."""
UPPER_BOUND_YEAR = 1999
"""The year whose filing date is an upper bound (`docs/methods.md`, growth forecasts)."""
COMMITTEE_REPORT_1999 = Link(
    "rapport n° 1111 de l’Assemblée nationale",
    "https://www.assemblee-nationale.fr/budget/plf99/1111a1.pdf",
)
FILE = "regle-c-previsions"
CAPTION = (
    "Écart entre la croissance observée et celle que le projet de budget prévoyait, "
    "en points de croissance du PIB en volume"
)


def marts(test: BudgetTest) -> tuple[MartRef, ...]:
    """Return the marts that the section reads: the same for the two tests."""
    return (FORECASTS,)


def growth_points(value: float) -> str:
    """Return a gap of growth in points of growth, with two decimals."""
    return points(value, 2, "de croissance")


def percent(value: float) -> str:
    """Return a growth rate in per cent."""
    return f"{number(value, 2)} %"


def date_text(year: int, day: datetime.date) -> str:
    """Return the filing date; the date of 1999 says that it is an upper bound."""
    return f"au plus tard le {long_date(day)}" if year == UPPER_BOUND_YEAR else long_date(day)


def last_year(years: Iterable[int]) -> int:
    """Return the last budget year drawn: `LAST_YEAR`, or a later year that the mart holds."""
    return max(LAST_YEAR, *years)


def gap_chart(rows: pd.DataFrame) -> ChartType:
    """Return the bars of the error of each budget year, with the zero line.

    A budget year with no row has a place on the axis and no bar.
    """
    drawn = rows[["year", "growth_error"]].astype({"year": int})
    last = last_year(drawn["year"])
    labelled = sorted({FIRST_YEAR, *range(2005, last + 1, 5), last})
    years = alt.X(
        "year:O",
        title="Année du budget",
        scale=alt.Scale(domain=list(range(FIRST_YEAR, last + 1))),
        axis=alt.Axis(labelAngle=0, values=labelled),
    )
    layers = gap_layers(drawn, "growth_error", "balance", years, "Écart (points de croissance)")
    return alt.layer(*layers).properties(width="container", height=CHART_HEIGHT)


def missing_years(records: list[dict[Hashable, Any]]) -> list[int]:
    """Return the budget years of the rule that the mart has no row for."""
    present = {int(row["year"]) for row in records}
    last = last_year(present)
    return [year for year in range(FIRST_YEAR, last + 1) if year not in present]


def table_of(records: list[dict[Hashable, Any]]) -> Table:
    """Return the values of the chart by budget year; a year with no row is not computable."""
    by_year = {int(row["year"]): row for row in records}
    rows = []
    for year in range(FIRST_YEAR, last_year(by_year) + 1):
        row = by_year.get(year)
        values = (
            (NOT_COMPUTABLE,) * 3 + (None,)
            if row is None
            else (
                row["growth_error"],
                row["forecast_growth"],
                row["realised_growth"],
                date_text(year, row["document_date"]),
            )
        )
        rows.append(Row(str(year), values))
    return Table(
        "Année du budget",
        (
            Column("Écart (points de croissance)", 2),
            Column("Croissance prévue, hors prix (%)", 2),
            Column("Croissance observée, hors prix (%)", 2),
            Column("Date de dépôt du projet"),
        ),
        tuple(rows),
    )


def years_sentence(records: list[dict[Hashable, Any]]) -> Paragraph:
    """Say the last year of the mart, then how the gap stood over all the years.

    Args:
        records: The rows of the mart, by year.
    """
    last = records[-1]
    below = sum(row["growth_error"] < 0 for row in records)
    lowest = min(records, key=lambda row: row["growth_error"])
    highest = max(records, key=lambda row: row["growth_error"])
    return Paragraph(
        f"En {last['year']}, le projet de budget comptait sur une croissance de "
        f"{percent(last['forecast_growth'])} ; la croissance observée est de "
        f"{percent(last['realised_growth'])}, soit un écart de "
        f"{growth_points(last['growth_error'])}. "
        f"Sur les {len(records)} années de {records[0]['year']} à {last['year']}, la croissance "
        f"observée est plus faible que prévu dans {below} d’entre elles ; l’écart le plus bas est "
        f"de {growth_points(lowest['growth_error'])} en {lowest['year']}, le plus haut de "
        f"{growth_points(highest['growth_error'])} en {highest['year']}."
    )


def missing_paragraph(years: list[int]) -> Paragraph:
    """Say which budget years have no figure and why, so that an empty place is not read as zero."""
    named = ", ".join(str(year) for year in years)
    return Paragraph(
        Strong("Non calculable"),
        f" pour {'l’année' if len(years) == 1 else 'les années'} {named} : le site n’a pas à la "
        "fois la croissance prévue par le projet de budget et la croissance observée.",
    )


def filing_paragraph(records: list[dict[Hashable, Any]]) -> Paragraph:
    """Say where the forecast comes from, the midpoints, and why the date of 1999 is the latest."""
    parts: list[Inline] = [
        "La prévision de chaque année vient du rapport économique, social et financier annexé "
        "au projet de budget ; pour 2000, elle vient du projet de loi lui-même. "
        "Quand le document ne donne "
        "qu’une fourchette, la prévision est son milieu : 2,80 % pour 2000 (de 2,6 % à 3 %), "
        "2,25 % pour 2006 et 2007 (de 2 % à 2,5 %). La date est celle du dépôt du projet à "
        "l’Assemblée nationale."
    ]
    bound = next((row for row in records if int(row["year"]) == UPPER_BOUND_YEAR), None)
    if bound is not None:
        parts += [
            f" Pour {UPPER_BOUND_YEAR}, le site n’a pas trouvé la date du dépôt : "
            f"le {long_date(bound['document_date'])} est la date la plus tardive possible, car "
            "le rapport de la commission des finances sur ce projet est enregistré à cette date (",
            COMMITTEE_REPORT_1999,
            ").",
        ]
    return Paragraph(*parts)


def part(mart: Mart) -> tuple[Block, ...]:
    """Return the section from the mart."""
    rows = mart.rows.sort_values("year").reset_index(drop=True)
    records = rows.to_dict("records")
    drawing = chart(
        "regle-c",
        CAPTION,
        gap_chart(rows),
        table=table_of(records),
        system="comptabilité nationale",
        sources=("Gouvernement français", "Assemblée nationale", COMMISSION),
        readings=(
            gap_reading(
                ((row["year"], row["growth_error"]) for row in records),
                growth_points,
                by_sign(
                    "une croissance plus faible que prévu",
                    "une croissance plus forte que prévu",
                    "une croissance égale à la prévision",
                ),
            ),
        ),
        file=FILE,
    )
    absent = missing_years(records)
    return (
        Paragraph(
            "La règle C demande si les prévisions sur lesquelles un budget s’est appuyé étaient "
            "réalistes. Pour chaque année de budget, le site met la croissance du PIB en volume "
            "(la hausse de la production, hors hausse des prix) que le projet de budget "
            "prévoyait face à celle qui a eu lieu. L’écart est la croissance observée moins la "
            "croissance prévue, en points de croissance : sous zéro, la croissance a été plus "
            "faible que prévu (",
            Cite(drawing),
            "). Un écart n’est pas une faute : il compare une prévision à ce qui s’est passé "
            "ensuite. La prévision est celle du projet de budget à son dépôt, avant le vote ; le "
            "gouvernement peut la changer pendant le débat. Cette section est la même pour le "
            "budget voté et pour son exécution.",
        ),
        years_sentence(records),
        Paragraph(
            "La croissance observée est calculée avec le PIB en volume de la dernière publication "
            "de la ",
            AMECO,
            ", non avec la première estimation de l’année. Quand une publication révise une "
            "année passée, l’écart de cette année change aussi, sans que la prévision ait "
            "changé.",
        ),
        *((missing_paragraph(absent),) if absent else ()),
        drawing,
        filing_paragraph(records),
        Paragraph(
            "Les recettes sont à part : le budget voté est la prévision des recettes, et la page ",
            PageLink(recettes_et_solde.PAGE.title, recettes_et_solde.PAGE.path),
            " montre les recettes votées face aux recettes encaissées.",
        ),
    )


def blocks(marts: Marts, test: BudgetTest) -> tuple[Block, ...]:
    """Return the content of the section, the same for the two tests."""
    return mart_blocks(marts, part, FORECASTS)


def downloads(marts: Marts, test: BudgetTest) -> tuple[Download, ...]:
    """Return the file of the section: the rows of the mart, once it is published."""
    mart = marts.get(FORECASTS)
    if mart is None:
        return ()
    return (
        Download(
            FILE,
            "Prévisions de croissance des projets de budget et croissance observée",
            mart.rows.sort_values("year"),
            (FORECASTS,),
        ),
    )
