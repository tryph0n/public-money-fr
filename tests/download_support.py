"""What the tests of the downloads share: a page with two files, a chart, a table and its build."""

import json
import re
from pathlib import Path

import altair as alt
import pandas as pd

from tests.site_support import completed
from tests.sources_support import MART, fixture_manifest
from web.build import build_site
from web.charts import chart, chosen
from web.model import (
    Block,
    Chart,
    Column,
    Content,
    Download,
    Filter,
    MartRef,
    MethodPage,
    Option,
    Page,
    Paragraph,
    Project,
    Row,
    Select,
    Site,
    Table,
)
from web.pages import home

OTHER_MART = MartRef("finance", "macro_fr", ("year", "value"))
YEAR = Select(
    "annee", "Année", (Option(0, "Toutes"), Option(2023, "2023"), Option(2024, "2024")), 0
)
FAMILY = Select(
    "famille",
    "Famille",
    (Option("tous", "Toutes"), Option("Défense", "Défense"), Option("Éducation, culture", "É")),
    "tous",
)
FILTERS = (
    Filter(YEAR, unfiltered=0, column="year"),
    Filter(FAMILY, unfiltered="tous", column="line_label"),
)
SPENDING = pd.DataFrame(
    {
        "year": [2023, 2024, 2024, 2024],
        "line_label": ["Défense", "Défense", "Éducation, culture", "Défense"],
        "programme_code": ['Équipement "spécial"', "Soutien, logistique", "École", "C# et F#"],
        "voted_eur": [1234.5, -20.25, None, 0.1],
    }
)
REVENUE = pd.DataFrame({"year": [2022, 2023, 2024], "executed_eur": [10.5, 11.0, 12.25]})


def spending_table() -> Table:
    """The rows of `SPENDING` as a table of the page, each with the choices that show it."""
    return Table(
        "Programme",
        (Column("Montant (M€)", 2),),
        tuple(
            Row(
                str(programme),
                (montant if montant == montant else None,),
                keys={"annee": annee, "famille": famille},
            )
            for annee, famille, programme, montant in SPENDING.itertuples(index=False)
        ),
    )


def plain_table() -> Table:
    """A table with no keys: it shows every row whatever the choices."""
    return Table("Programme", (Column("Montant (M€)", 2),), (Row("Défense", (1.0,)),))


def bars(table: Table | None, *controls: Select) -> Chart:
    """A chart that shows each control, with `table` for its values."""
    base = alt.Chart(alt.Data(values=[{"montant": 1.0}])).mark_bar().encode(x="montant:Q")
    return chart("barres", "Les barres", base, controls, table)


def programmes_chart(table: Table) -> Chart:
    """A chart that writes the name of each programme that the choices keep."""
    named = SPENDING.rename(
        columns={"year": YEAR.name, "line_label": FAMILY.name, "programme_code": "programme"}
    )
    records = named.astype(object).where(named.notna(), None).to_dict("records")
    kept = ((alt.datum.annee == chosen(YEAR)) | (chosen(YEAR) == 0)) & (
        (alt.datum.famille == chosen(FAMILY)) | (chosen(FAMILY) == "tous")
    )
    base = (
        alt.Chart(alt.Data(values=records))
        .transform_filter(kept)
        .mark_text()
        .encode(y="programme:N", text="programme:N")
    )
    return chart("programmes", "Les programmes", base, (YEAR, FAMILY), table)


def two_files() -> tuple[Download, Download]:
    """The revenue of every year with no filter, and the spending that follows the choices."""
    return (
        Download("depenses", "Dépenses par programme", SPENDING, (MART,), FILTERS),
        Download("recettes", "Recettes de chaque année", REVENUE, (OTHER_MART,)),
    )


def page_with(
    blocks: tuple[Block, ...],
    downloads: tuple[Download, ...],
    marts: tuple[MartRef, ...] = (MART, OTHER_MART),
) -> Page:
    """The page `depenses.html`, whose content is `blocks` and `downloads`, each chart complete."""
    content = completed(Content(blocks=blocks, downloads=downloads))
    return Page(
        "depenses.html",
        "Dépenses",
        lambda _: content,
        marts,
        method=MethodPage.COMMON_RULES if marts else None,
    )


def with_chart(*downloads: Download) -> Page:
    """The page of `two_files`: a chart that follows both controls, with its keyed table."""
    return page_with((programmes_chart(spending_table()),), downloads)


def with_text(*downloads: Download, marts: tuple[MartRef, ...] = (MART, OTHER_MART)) -> Page:
    """A page that shows a paragraph only, so its downloads have no control."""
    return page_with((Paragraph("Corps."),), downloads, marts)


def build(folder: Path, page: Page) -> Path:
    """Build a site of `page`, in a project when it has a folder colour, and return its folder."""
    entry = Project("Projet", (page,)) if page.folder else page
    build_site(Site(home.PAGE, (entry,)), folder, fixture_manifest())
    return folder


def settings_of(html: str) -> dict[str, object]:
    found = re.search(
        r'<script type="application/json" id="download-settings">(.*?)</script>', html
    )
    assert found
    return json.loads(found.group(1))


def credit_of(site: Path, name: str, page: str = "depenses.html") -> str:
    """The credit lines of the download `name`, as one text."""
    settings = settings_of((site / page).read_text(encoding="utf-8"))
    (found,) = [d for d in settings["downloads"] if d["id"] == name]  # type: ignore[index]
    return "\n".join(found["credit"])
