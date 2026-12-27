"""What the tests of the download share: a page with rows, a chart with filters, and its build."""

import json
import re
from pathlib import Path

import altair as alt
import pandas as pd

from tests.site_support import tabled
from tests.sources_support import MART, fixture_manifest
from web.build import build_site
from web.charts import chart
from web.model import (
    Chart,
    Content,
    Download,
    Filter,
    MethodPage,
    Option,
    Page,
    Paragraph,
    Select,
    Site,
)
from web.pages import home

YEAR = Select(
    "annee", "Année", (Option(0, "Toutes"), Option(2023, "2023"), Option(2024, "2024")), 0
)
FAMILY = Select(
    "famille",
    "Famille",
    (Option("tous", "Toutes"), Option("Défense", "Défense"), Option("Éducation, culture", "É")),
    "tous",
)
FILTERS = (Filter(YEAR, unfiltered=0), Filter(FAMILY, unfiltered="tous"))
ROWS = pd.DataFrame(
    {
        "annee": [2023, 2024, 2024, 2024],
        "famille": ["Défense", "Défense", "Éducation, culture", "Défense"],
        "programme": ['Équipement "spécial"', "Soutien, logistique", "École", "Ligne\nsuivante"],
        "montant": [1234.5, -20.25, None, 0.1],
    }
)


def bars(*controls: Select) -> Chart:
    """A chart that shows each control, which is all that the download needs of it."""
    base = alt.Chart(alt.Data(values=[{"montant": 1.0}])).mark_bar().encode(x="montant:Q")
    return chart("barres", "Les barres", base, controls)


def page_of(
    download: Download | None, *controls: Select, marts: bool = True
) -> tuple[Page, Content]:
    blocks = (bars(*controls),) if controls else (Paragraph("Corps."),)
    content = tabled(Content(blocks=blocks, download=download))
    page = Page(
        "depenses.html",
        "Dépenses",
        lambda _: content,
        (MART,) if marts else (),
        method=MethodPage.COMMON_RULES if marts else None,
    )
    return page, content


def build(folder: Path, download: Download | None, *controls: Select, marts: bool = True) -> Path:
    """Build a site with the page `depenses.html` and return its folder."""
    page, _ = page_of(download, *controls, marts=marts)
    build_site(Site(home.PAGE, (page,)), folder, fixture_manifest())
    return folder


def settings_of(html: str) -> dict[str, object]:
    found = re.search(
        r'<script type="application/json" id="download-settings">(.*?)</script>', html
    )
    assert found
    return json.loads(found.group(1))
