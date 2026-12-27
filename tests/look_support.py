"""The fixture charts of the look: each concept at each stage, as a line and as a filled mark.

The browser tests and the check of the look by eye (screenshots) read the same charts, so what a
reader sees is what the tests read.
"""

import altair as alt

from web.chart_look import Concept, Stage
from web.charts import chart, fill, label, look, threshold
from web.model import Chart

LOOKS: list[tuple[str, Concept, Stage, int | None]] = [
    ("Dette, exécuté", "debt", "outturn", None),
    ("Dette, voté", "debt", "voted", None),
    ("Dette, prévu", "debt", "forecast", None),
    ("Solde, exécuté", "balance", "outturn", None),
    ("Solde, voté", "balance", "voted", None),
    ("Solde, prévu", "balance", "forecast", None),
    ("Dépenses, exécuté", "spending", "outturn", None),
    ("Dépenses, voté", "spending", "voted", None),
    ("Dépenses, prévu", "spending", "forecast", None),
    ("Recettes, exécuté", "revenue", "outturn", None),
    ("Recettes, voté", "revenue", "voted", None),
    ("Recettes, prévu", "revenue", "forecast", None),
    ("Loi de 2019, annoncé", "announced", "announced", 0),
    ("Loi de 2019, prévu", "announced", "forecast", 0),
    ("Loi de 2022, annoncé", "announced", "announced", 1),
    ("Loi de 2022, prévu", "announced", "forecast", 1),
    ("Loi de 2025, annoncé", "announced", "announced", 2),
    ("Loi de 2025, prévu", "announced", "forecast", 2),
]
"""Name of a series, its concept, its stage and the rank of its law: every look that exists."""
LINES_CAPTION = "Chaque concept à chaque étape du budget, en lignes"
FILLS_CAPTION = "Chaque concept à chaque étape du budget, en barres"
PANELS_CAPTION = "Des petits multiples plus larges qu’un téléphone"


def lines_chart() -> Chart:
    """Return a line and its end label for each look, then a threshold and a rule with no look.

    A series of `spending` or of the oldest law has its label in ink: its tone is for lines only.
    """
    rows = [
        {"annee": year, "serie": name, "valeur": len(LOOKS) - place + 0.1 * (year - 2015)}
        for place, (name, *_) in enumerate(LOOKS)
        for year in range(2015, 2025)
    ]
    x = alt.X("annee:Q", title=None, scale=alt.Scale(domain=[2015, 2032]))
    x = x.axis(format="d", values=[2015, 2020, 2024])
    base = alt.Chart(alt.Data(values=rows)).encode(x=x, y=alt.Y("valeur:Q", title="Part du PIB"))
    lines = [
        base.mark_line(**look(concept, stage, rank=rank)).transform_filter(alt.datum.serie == name)
        for name, concept, stage, rank in LOOKS
    ]
    ends = [
        base.mark_text(
            align="left",
            dx=6,
            **({} if concept == "spending" or rank == 0 else label(concept, rank=rank)),
        )
        .encode(text="serie:N")
        .transform_filter((alt.datum.serie == name) & (alt.datum.annee == 2024))
        for name, concept, _, rank in LOOKS
    ]
    limit = alt.Chart(alt.Data(values=[{"seuil": 0.5}])).mark_rule(**threshold())
    change = alt.Chart(alt.Data(values=[{"rupture": 2020}])).mark_rule()
    drawn = alt.layer(*lines, *ends, limit.encode(y="seuil:Q"), change.encode(x="rupture:Q"))
    return chart("lignes", LINES_CAPTION, drawn.properties(width="container", height=480))


def fills_chart() -> Chart:
    """Return a bar for each look."""
    rows = [{"serie": name, "valeur": 20 - place} for place, (name, *_) in enumerate(LOOKS)]
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("valeur:Q", title="Montant (en milliards d’euros)"),
        y=alt.Y("serie:N", title=None),
    )
    bars = [
        base.mark_bar(**fill(concept, stage, rank=rank)).transform_filter(alt.datum.serie == name)
        for name, concept, stage, rank in LOOKS
    ]
    return chart("barres", FILLS_CAPTION, alt.layer(*bars).properties(width="container"))


def panels_chart() -> Chart:
    """Return three panels with a title, a subtitle, headers and a legend, wider than a phone."""
    rows = [
        {"secteur": sector, "etape": stage, "valeur": place + step}
        for place, sector in enumerate(["État", "Communes", "Sécurité sociale"], start=2)
        for step, stage in enumerate(["Voté", "Exécuté", "Prévu"])
    ]
    panels = (
        alt.Chart(alt.Data(values=rows), width=200, height=120)
        .mark_bar()
        .encode(
            x=alt.X("etape:N", title=None),
            y=alt.Y("valeur:Q", title="Milliards d’euros"),
            color=alt.Color("etape:N", title="Étape"),
        )
        .facet(alt.Column("secteur:N", title="Secteur"))
        .properties(title=alt.TitleParams("Les étapes par secteur", subtitle="Une année"))
    )
    return chart("petits-multiples", PANELS_CAPTION, panels)
