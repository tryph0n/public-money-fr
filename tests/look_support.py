"""The fixture charts of the look: each concept at each stage, as a line and as a filled mark.

The browser tests and the check of the look by eye (screenshots) read the same charts, so what a
reader sees is what the tests read.
"""

import altair as alt

from web.chart_look import Concept, Rank, Stage, break_line
from web.charts import chart, fill, label, look, threshold, trunk
from web.model import Chart

LOOKS: list[tuple[str, Concept, Stage]] = [
    ("Dette, exécuté", "debt", "outturn"),
    ("Dette, voté", "debt", "voted"),
    ("Dette, prévu", "debt", "forecast"),
    ("Solde, exécuté", "balance", "outturn"),
    ("Solde, voté", "balance", "voted"),
    ("Solde, prévu", "balance", "forecast"),
    ("Dépenses, exécuté", "spending", "outturn"),
    ("Dépenses, voté", "spending", "voted"),
    ("Dépenses, prévu", "spending", "forecast"),
    ("Recettes, exécuté", "revenue", "outturn"),
    ("Recettes, voté", "revenue", "voted"),
    ("Recettes, prévu", "revenue", "forecast"),
    ("Comparaison, exécuté", "comparison", "outturn"),
    ("Comparaison, voté", "comparison", "voted"),
    ("Comparaison, prévu", "comparison", "forecast"),
]
"""Name of a series, its concept and its stage: every look that exists."""
RANKS: tuple[Rank, ...] = ("second", "others")
"""The lines that are not the subject of their chart."""
LINES_CAPTION = "Chaque concept à chaque étape du budget, en lignes"
FILLS_CAPTION = "Chaque concept à chaque étape du budget, en barres"
PANELS_CAPTION = "Des petits multiples plus larges qu’un téléphone"
TRUNK_CAPTION = "Un tronc, son texte et la valeur d’une barre"


def lines_chart() -> Chart:
    """Return a line and its end label for each look, the thinner lines, then the rules.

    The rules are a threshold, a break and one with no look.

    Each end label is in the text colour: a tone is never the colour of a text.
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
        base.mark_line(**look(concept, stage)).transform_filter(alt.datum.serie == name)
        for name, concept, stage in LOOKS
    ]
    lines += [
        base.mark_line(**look("comparison", rank=rank)).transform_filter(
            alt.datum.serie == "Comparaison, exécuté"
        )
        for rank in RANKS
    ]
    ends = [
        base.mark_text(align="left", dx=6, **label())
        .encode(text="serie:N")
        .transform_filter((alt.datum.serie == name) & (alt.datum.annee == 2024))
        for name, *_ in LOOKS
    ]
    limit = alt.Chart(alt.Data(values=[{"seuil": 0.5}])).mark_rule(**threshold())
    change = alt.Chart(alt.Data(values=[{"rupture": 2020}]))
    years = [change.mark_rule(**break_line()), change.mark_rule()]
    rules = [limit.encode(y="seuil:Q"), *(rule.encode(x="rupture:Q") for rule in years)]
    drawn = alt.layer(*lines, *ends, *rules)
    return chart("lignes", LINES_CAPTION, drawn.properties(width="container", height=480))


def fills_chart() -> Chart:
    """Return a bar for each look."""
    rows = [{"serie": name, "valeur": 20 - place} for place, (name, *_) in enumerate(LOOKS)]
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("valeur:Q", title="Montant (en milliards d’euros)"),
        y=alt.Y("serie:N", title=None),
    )
    bars = [
        base.mark_bar(**fill(concept, stage)).transform_filter(alt.datum.serie == name)
        for name, concept, stage in LOOKS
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


def trunk_chart() -> Chart:
    """Return a trunk with its text in the colour of the sheet, and a bar with its value."""
    rows = [{"nom": "Tronc", "valeur": 10}, {"nom": "Barre", "valeur": 6}]
    base = alt.Chart(alt.Data(values=rows)).encode(y=alt.Y("nom:N", title=None))
    bars = base.transform_filter(alt.datum.nom == "Barre")
    trunk_bar = base.transform_filter(alt.datum.nom == "Tronc")
    x = alt.X("valeur:Q", title=None)
    drawn = alt.layer(
        trunk_bar.mark_bar(**trunk()).encode(x=x),
        trunk_bar.mark_text(align="right", dx=-4, **label("on-trunk")).encode(x=x, text="nom:N"),
        bars.mark_bar(**fill("spending")).encode(x=x),
        bars.mark_text(align="left", dx=4, **label("value")).encode(x=x, text="valeur:Q"),
    )
    return chart("tronc", TRUNK_CAPTION, drawn.properties(width="container"))
