"""The fixture charts of the look: a chart with each concept and each stage, and one in euros.

The unit tests, the browser tests and the check of the look by eye (screenshots) read the same
charts, so what a reader sees is what the tests read.
"""

import altair as alt

from web.charts import Concept, Stage, chart, label, look, threshold
from web.model import Chart

YEARS = range(2015, 2027)
LAST_OUTTURN = 2024
SERIES: list[tuple[str, Concept, Stage, int | None, float]] = [
    ("Dette", "debt", "outturn", None, 3.0),
    ("Solde voté", "balance", "voted", None, 1.5),
    ("Dépenses", "spending", "outturn", None, 6.0),
    ("Recettes", "revenue", "outturn", None, 4.5),
    ("Loi de 2019", "announced", "announced", 0, 7.5),
    ("Loi de 2022", "announced", "announced", 1, 8.2),
    ("Loi de 2025", "announced", "announced", 2, 8.9),
    ("Dette prévue", "debt", "forecast", None, 3.8),
]
"""Name of a series, its concept, its stage, the rank of its law, and the level of its line."""
LONG_LIVED = {"Dette prévue", "Loi de 2025"}


def end_label(concept: Concept, rank: int | None) -> dict[str, str]:
    """Return the tone of a label, or none (ink) when the tone is for lines only."""
    try:
        return label(concept, rank=rank)
    except ValueError:
        return {}


def look_chart() -> Chart:
    """Return a chart with a line for each concept and each stage, end labels and a threshold."""
    rows = [
        {"annee": year, "serie": name, "valeur": level + 0.1 * (year - 2015)}
        for name, _, _, _, level in SERIES
        for year in YEARS
        if year <= LAST_OUTTURN or name in LONG_LIVED
    ]
    base = alt.Chart(alt.Data(values=rows))
    x = alt.X("annee:Q", title=None, axis=alt.Axis(format="d", values=[2015, 2026]))
    y = alt.Y("valeur:Q", title="Part du PIB (en %)", scale=alt.Scale(domain=[0, 10]))
    lines = [
        base.mark_line(**look(concept, stage, rank=rank))
        .encode(x=x, y=y)
        .transform_filter(alt.datum.serie == name)
        for name, concept, stage, rank, _ in SERIES
    ]
    ends = [
        base.mark_text(align="left", dx=6, **end_label(concept, rank))
        .encode(x=x, y=y, text="serie:N")
        .transform_filter(alt.datum.serie == name)
        .transform_filter(alt.datum.annee == (2026 if name in LONG_LIVED else LAST_OUTTURN))
        for name, concept, _, rank, _ in SERIES
    ]
    rule = alt.Chart(alt.Data(values=[{"seuil": 3}])).mark_rule(**threshold()).encode(y="seuil:Q")
    drawn = alt.layer(*lines, *ends, rule).properties(width="container", height=320)
    return chart("mise-en-forme", "Chaque concept à chaque étape du budget", drawn)


def euro_chart() -> Chart:
    """Return bars with amounts in euros on the x axis, as a page of the money gives."""
    rows = [
        {"mission": name, "montant": amount}
        for name, amount in [("Enseignement", 78.5e9), ("Défense", 47.2e9), ("Recherche", 33.1e9)]
    ]
    bars = (
        alt.Chart(alt.Data(values=rows), width="container")
        .mark_bar(**look("spending"))
        .encode(
            x=alt.X("montant:Q", title="Montant payé", axis=alt.Axis(format="$,.0f")),
            y=alt.Y("mission:N", title=None),
        )
    )
    return chart("montants", "Des montants en euros", bars)
