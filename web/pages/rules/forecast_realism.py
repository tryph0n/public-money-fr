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

import pandas as pd

from core.publish.mart import Mart
from web.amounts import by_sign
from web.chart_forms import gap_bars
from web.charts import Drawing, chart
from web.model import (
    NOT_COMPUTABLE,
    Cite,
    Column,
    Download,
    Fold,
    Inline,
    Link,
    MartRef,
    Marts,
    PageLink,
    Paragraph,
    Row,
    Strong,
    Table,
    years_in_order,
)
from web.pages import recettes_et_solde
from web.pages.rules import BudgetTest, Part, not_published
from web.pages.rules.wording import AMECO, COMMISSION, VOTED_PAGE, gap_reading, points
from web.typography import long_date, number, year_list

HEADING = "Les prévisions de croissance"
FOLD_ID = "regle-c-le-realisme-des-previsions"
"""The id that the section of the rule had before: the fold of the rule takes it."""
FOLD_LINE = "Règle C : d’où vient la prévision de chaque année"
FOLD_LINE_EXECUTED = "Règle C : ce qu’elle compare"
TITLE = "La croissance prévue se réalise-t-elle ?"
MEANING = by_sign(
    "une croissance plus faible que prévu",
    "une croissance plus forte que prévu",
    "une croissance égale à la prévision",
)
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


def gap_chart(rows: pd.DataFrame) -> Drawing:
    """Return the bars of the error of each budget year; a year with no row is a missing one."""
    found = dict(zip(rows["year"].astype(int), rows["growth_error"], strict=True))
    return gap_bars(
        [(year, found.get(year)) for year in range(FIRST_YEAR, last_year(found) + 1)],
        "growth",
        unit="Points de croissance",
        decimals=2,
        computed=True,
    )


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
            Column("Date de dépôt du projet", phrase=True),
        ),
        years_in_order(rows),
    )


def last_sentence(last: dict[Hashable, Any]) -> str:
    """Say the forecast and the growth of the last year of the mart, and what the sign means."""
    return (
        f"En {last['year']}, le projet de budget comptait sur une croissance de "
        f"{percent(last['forecast_growth'])} ; la croissance observée est de "
        f"{percent(last['realised_growth'])}, soit un écart de "
        f"{growth_points(last['growth_error'])} ({MEANING(last['growth_error'])})."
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
        f"{last_sentence(last)} "
        f"Sur les {len(records)} années de {records[0]['year']} à {last['year']}, la croissance "
        f"observée est plus faible que prévu dans {below} d’entre elles ; l’écart le plus bas est "
        f"de {growth_points(lowest['growth_error'])} en {lowest['year']}, le plus haut de "
        f"{growth_points(highest['growth_error'])} en {highest['year']}."
    )


def missing_paragraph(years: list[int]) -> Paragraph:
    """Say which budget years have no figure and why, so that an empty place is not read as zero."""
    return Paragraph(
        Strong("Non calculable"),
        f" pour {'l’année' if len(years) == 1 else 'les années'} {year_list(years)} : le "
        "site n’a pas à la fois la croissance prévue par le projet de budget et la croissance "
        "observée.",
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


def about_paragraph() -> Paragraph:
    """Say what rule C is, which the fold of its id holds."""
    return Paragraph(
        "La règle C demande si les prévisions sur lesquelles un budget s’est appuyé étaient "
        "réalistes. Pour chaque année de budget, le site met la croissance du PIB en volume (la "
        "hausse de la production, hors hausse des prix) que le projet de budget prévoyait face à "
        "celle qui a eu lieu. Un écart n’est pas une faute : il compare une prévision à ce qui "
        "s’est passé ensuite. La prévision est celle du projet de budget à son dépôt, avant le "
        "vote ; le gouvernement peut la changer pendant le débat."
    )


def voted_part(mart: Mart) -> Part:
    """Return the part of test 2: the chart of the gaps, with the sources of the forecasts."""
    rows = mart.rows.sort_values("year").reset_index(drop=True)
    records = rows.to_dict("records")
    drawing = chart(
        "regle-c",
        TITLE,
        gap_chart(rows),
        table=table_of(records),
        system="comptabilité nationale",
        sources=("Gouvernement français", "Assemblée nationale", COMMISSION),
        readings=(
            gap_reading(
                ((row["year"], row["growth_error"]) for row in records),
                growth_points,
                MEANING,
            ),
        ),
        file=FILE,
    )
    absent = missing_years(records)
    return Part(
        HEADING,
        (
            drawing,
            Paragraph(
                "Le projet de budget prévoit une croissance du PIB en volume (la hausse de la "
                "production, hors hausse des prix). Le site la compare à celle qui a eu lieu. "
                "L’écart est la croissance observée moins la croissance prévue, en points de "
                "croissance : sous zéro, la croissance a été plus faible que prévu (",
                Cite(drawing),
                "). Les recettes sont à part : le budget voté est la prévision des recettes, et "
                "la page ",
                PageLink(recettes_et_solde.PAGE.title, recettes_et_solde.PAGE.path),
                " montre les recettes votées face aux recettes encaissées.",
            ),
            years_sentence(records),
            *((missing_paragraph(absent),) if absent else ()),
        ),
        (
            Fold(
                FOLD_LINE,
                (
                    about_paragraph(),
                    Paragraph(
                        "La croissance observée est calculée avec le PIB en volume de la "
                        "dernière publication de la ",
                        AMECO,
                        ", non avec la première estimation de l’année. Quand une publication "
                        "révise une année passée, l’écart de cette année change aussi, sans que "
                        "la prévision ait changé.",
                    ),
                    filing_paragraph(records),
                ),
                id=FOLD_ID,
            ),
        ),
    )


def executed_part(mart: Mart) -> Part:
    """Return the part of test 3: the last year of the rule, and where its chart is."""
    last = mart.rows.sort_values("year").iloc[-1].to_dict()
    return Part(
        HEADING,
        (
            Paragraph(
                f"{last_sentence(last)} Les prévisions de croissance des projets de budget de "
                "chaque année sont comparées à la croissance observée sur la page ",
                VOTED_PAGE,
                ", car la prévision est celle du projet de budget, avant le vote.",
            ),
        ),
        (Fold(FOLD_LINE_EXECUTED, (about_paragraph(),), id=FOLD_ID),),
    )


def part(marts: Marts, test: BudgetTest) -> Part:
    """Return the part of the rule for one test."""
    mart = marts[FORECASTS]
    if mart is None:
        return not_published(HEADING, Fold(FOLD_LINE, (), id=FOLD_ID))
    return voted_part(mart) if test is BudgetTest.VOTED_BUDGET else executed_part(mart)


def downloads(marts: Marts, test: BudgetTest) -> tuple[Download, ...]:
    """Return the file of the chart: the rows of the mart, for test 2 once it is published."""
    mart = marts.get(FORECASTS)
    if mart is None or test is BudgetTest.EXECUTION:
        return ()
    return (
        Download(
            FILE,
            "Prévisions de croissance des projets de budget et croissance observée",
            mart.rows.sort_values("year"),
            (FORECASTS,),
        ),
    )
