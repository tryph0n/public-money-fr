"""A fixture data page with a question, a chart, a table and three sections, for its contents."""

from pathlib import Path

import altair as alt

from tests.site_support import CHART_TABLE, complete, project_site
from web.charts import chart
from web.model import (
    Content,
    Paragraph,
    Section,
    Table,
)
from web.model import Page as SitePage
from web.pages.finances_publiques import QUESTION
from web.writer import write_site

DEBT = complete(
    chart(
        "dette",
        "La dette des administrations publiques, en points de PIB",
        alt.Chart(alt.Data(values=[{"a": 1}])).mark_bar().encode(x="a:Q"),
    )
)
BALANCE = Table(
    CHART_TABLE.header, CHART_TABLE.columns, CHART_TABLE.rows, caption="Le solde, en M€"
)


def opening_content(**changes: object) -> Content:
    """Return a data page: a question, a chart, a table and three sections."""
    fields: dict[str, object] = {
        "question": QUESTION,
        "blocks": (DEBT,),
        "sections": (
            Section("Dépenses de l’État", (Paragraph("Les dépenses."), BALANCE)),
            Section("Recettes et solde", (Paragraph("Les recettes."),)),
            Section("Dette", (Paragraph("La dette."),)),
        ),
    }
    return Content(**{**fields, **changes})  # type: ignore[arg-type]


def write_opening_site(folder: Path, content: Content | None = None) -> Path:
    """Write a site of one page, `index.html`, with the fixture page; return the folder."""
    given = content or opening_content()
    page = SitePage("index.html", "Page de données", lambda _: given)
    write_site(project_site(page), {page.path: given}, folder)
    return folder
