"""What the tests of a control that follows another share: a family list and a programme list."""

import altair as alt
import pandas as pd

from tests.download_support import FAMILY, page_with
from tests.sources_support import MART
from web.charts import chart, chosen
from web.model import Column, Download, Filter, Option, Page, Reading, Row, Select, Table

PROGRAMME = Select(
    "programme",
    "Programme",
    (
        Option("tous", "Tous"),
        Option("Soutien", "Soutien", of=("Défense",)),
        Option("École", "École", of=("Éducation, culture",)),
        Option("Équipement", "Équipement", of=("Défense",)),
    ),
    "tous",
    follows=FAMILY,
)
ROWS = pd.DataFrame(
    {
        "famille": ["Défense", "Éducation, culture", "Défense"],
        "programme": ["Soutien", "École", "Équipement"],
        "montant": [1.0, 2.0, 3.0],
    }
)


def follow_page(
    programme: Select = PROGRAMME,
    leader: Select = FAMILY,
    *,
    leader_first: bool = True,
    readings: tuple[Reading, ...] = (),
) -> Page:
    """A page with a chart and a keyed table that read the family, then the programme."""
    records = ROWS.to_dict("records")
    kept = ((alt.datum.famille == chosen(leader)) | (chosen(leader) == "tous")) & (
        (alt.datum.programme == chosen(programme)) | (chosen(programme) == "tous")
    )
    base = (
        alt.Chart(alt.Data(values=records))
        .transform_filter(kept)
        .mark_text()
        .encode(y="programme:N", text="programme:N")
    )
    table = Table(
        "Programme",
        (Column("Montant (M€)", 1),),
        tuple(
            Row(p, (m,), keys={"famille": f, "programme": p})
            for f, p, m in ROWS.itertuples(index=False)
        ),
    )
    controls = (leader, programme) if leader_first else (programme, leader)
    download = Download(
        "programmes",
        "Programmes",
        ROWS,
        (MART,),
        (Filter(leader, unfiltered="tous"), Filter(programme, unfiltered="tous")),
    )
    drawn = chart("programmes", "Les programmes", base, controls, table, readings=readings)
    return page_with((drawn,), (download,), (MART,))
