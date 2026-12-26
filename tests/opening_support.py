"""A fixture data page with key points, key figures and facts, for the tests of its opening."""

from pathlib import Path

import altair as alt

from tests.site_support import CHART_TABLE
from web.charts import chart
from web.model import (
    Cite,
    Content,
    Fact,
    KeyFigure,
    KeyPoint,
    Paragraph,
    Question,
    Section,
    Site,
    Table,
)
from web.model import Page as SitePage
from web.writer import write_site

DEBT = chart(
    "dette",
    "La dette des administrations publiques, en points de PIB",
    alt.Chart(alt.Data(values=[{"a": 1}])).mark_bar().encode(x="a:Q"),
    table=CHART_TABLE,
)
BALANCE = Table(
    CHART_TABLE.header, CHART_TABLE.columns, CHART_TABLE.rows, caption="Le solde, en M€"
)

QUESTION = "La dette de l’État est-elle soutenable, et que finance-t-elle ?"
POINTS = (
    KeyPoint(
        "La dette publique a dépassé 110 % du PIB en 2024, un niveau jamais atteint hors guerre : ",
        Cite(DEBT),
        ".",
    ),
    KeyPoint(
        "Le déficit de l’État reste supérieur à 5 % du PIB depuis 2020, "
        "malgré la fin des mesures : ",
        Cite(BALANCE),
        ".",
    ),
    KeyPoint(
        "La charge des intérêts de la dette double en cinq ans et pèse sur chaque autre dépense : ",
        Cite(DEBT),
        ".",
    ),
)
FIGURES = (
    KeyFigure(115.7, 1, "% du PIB", Paragraph("La dette publique atteint ce niveau fin 2025.")),
    KeyFigure(1234.5, 1, "Md€", Paragraph("Les dépenses des administrations publiques en 2025.")),
)
FACTS = (Fact("Dernière année", "2025"), Fact("Source", "Insee, comptes nationaux"))


def opening_content(**changes: object) -> Content:
    """Return a data page: key points, key figures, facts, a chart, a table and three sections."""
    fields: dict[str, object] = {
        "blocks": (Question(QUESTION), DEBT),
        "sections": (
            Section("Dépenses de l’État", (Paragraph("Les dépenses."), BALANCE)),
            Section("Recettes et solde", (Paragraph("Les recettes."),)),
            Section("Dette", (Paragraph("La dette."),)),
        ),
        "key_points": POINTS,
        "key_figures": FIGURES,
        "facts": FACTS,
    }
    return Content(**{**fields, **changes})  # type: ignore[arg-type]


def write_opening_site(folder: Path, content: Content | None = None) -> Path:
    """Write a site of one page, `index.html`, with the fixture page; return the folder."""
    given = content or opening_content()
    page = SitePage("index.html", "Page de données", lambda _: given)
    write_site(Site(page, ()), {page.path: given}, folder)
    return folder
