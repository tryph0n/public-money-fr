"""Rule B of tests 2 and 3, the arithmetic of the debt: its section on both pages.

Test 3 shows the gap `pb - pb*` of each year from the mart `debt_arithmetic`. Test 2 says that the
rule is « non calculable » for a voted budget, with the reason of `docs/test_2_voted_budget.md`; it
reads no mart, so it holds whether or not the mart is published.
"""

from collections.abc import Hashable
from statistics import mean
from typing import Any

import altair as alt
import pandas as pd
from altair.typing import ChartType

from core.publish.mart import Mart
from web.amounts import balance_word, by_sign
from web.charts import chart
from web.marts import mart_blocks
from web.model import (
    LONG_TABLE,
    Block,
    Cite,
    Column,
    Download,
    Link,
    MartRef,
    Marts,
    PageLink,
    Paragraph,
    Row,
    Strong,
    Table,
)
from web.pages.rules import BudgetTest
from web.pages.rules.drawing import CHART_HEIGHT, gap_layers
from web.pages.rules.wording import AMECO, COMMISSION, INSEE, WORLD, gap_reading, points
from web.typography import number

HEADING = "Règle B : l’arithmétique de la dette"
DEBT = MartRef(
    "finance",
    "debt_arithmetic",
    (
        "year",
        "interest_rate",
        "gdp_growth",
        "previous_debt_ratio",
        "debt_ratio",
        "primary_balance",
        "stable_primary_balance",
        "gap",
        "stock_flow_adjustment",
    ),
)


def marts(test: BudgetTest) -> tuple[MartRef, ...]:
    """Return the marts that the section reads: none for test 2, which reads no mart."""
    return () if test is BudgetTest.VOTED_BUDGET else (DEBT,)


LYONNAIS_YEAR = 1995
"""The year of the defeasance of the Crédit lyonnais (EPFR and CDR), marked on the chart."""
ADJUSTMENT_BREAK = 1996
"""The first year of the second period of the stock-flow adjustments, as in the method page."""
INSEE_ES_321 = Link(
    "Insee, Économie et Statistique n° 321-322, encadré 3",
    "https://www.insee.fr/fr/metadonnees/source/fichier/cmptes_natio_sect_instit.pdf",
)
EXECUTION_PATH = "budget-execute.html"
COUR_DES_COMPTES = Link(
    "Cour des comptes, l’intervention de l’État dans la crise du secteur financier",
    "https://www.ccomptes.fr/sites/default/files/EzPublish/SyntheseInterventionEtatCriseSecteurFinancier.pdf",
)
INSEE_BACK_CAST = Link(
    "Insee, fiche méthodologique n° 17",
    "https://insee.fr/fr/metadonnees/source/fichier/fichemethodo17_B2020_retropolation.pdf",
)

CAPTION = "Écart entre le solde primaire et celui qui stabiliserait la dette"
FILE = "regle-b-dette"


def gap_chart(rows: pd.DataFrame) -> ChartType:
    """Return the bars of the gap of each year, with the zero line and the mark of 1995."""
    drawn = rows[["year", "gap"]].astype({"year": int})
    years = alt.X(
        "year:O",
        title="Année",
        axis=alt.Axis(labelAngle=0, values=[1980, 1990, 2000, 2010, 2020]),
    )
    layers = gap_layers(drawn, "gap", "balance", years, "Écart (points de PIB)")
    lyonnais = pd.DataFrame(
        {"year": [LYONNAIS_YEAR], "text": [f"{LYONNAIS_YEAR} :\nCrédit lyonnais"]}
    )
    event = alt.Chart(lyonnais).mark_rule().encode(x="year:O")
    name = (
        alt.Chart(lyonnais)
        .mark_text(align="left", dx=4, dy=-4, baseline="top", lineBreak="\n")
        .encode(x="year:O", y=alt.value(0), text="text:N")
    )
    return alt.layer(*layers, event, name).properties(width="container", height=CHART_HEIGHT)


def table_of(records: list[dict[Hashable, Any]]) -> Table:
    """Return the values of the chart and the inputs of the gap, one row per year.

    Above `LONG_TABLE` rows the table scrolls in a box that opens on its first rows, which are then
    the latest years: it starts with the newest year, as the other long tables.
    """
    newest_first = len(records) > LONG_TABLE
    return Table(
        "Année",
        (
            Column("Écart (points de PIB)", 2),
            Column("Solde primaire (points de PIB)", 2),
            Column("Solde primaire qui stabiliserait la dette (points de PIB)", 2),
            Column("Taux apparent de la dette (%)", 2),
            Column("Croissance du PIB, hausse des prix comprise (%)", 2),
            Column("Dette de l’année précédente (% du PIB)", 1),
        ),
        tuple(
            Row(
                str(row["year"]),
                (
                    row["gap"],
                    row["primary_balance"],
                    row["stable_primary_balance"],
                    row["interest_rate"] * 100,
                    row["gdp_growth"] * 100,
                    row["previous_debt_ratio"],
                ),
            )
            for row in (reversed(records) if newest_first else records)
        ),
    )


def balance_in_words(value: float) -> str:
    """Return the primary balance with its sign in words: a deficit or a surplus."""
    return f"{points(value, 2)} ({balance_word(value)})"


def years_sentence(records: list[dict[Hashable, Any]]) -> Paragraph:
    """Say the last year of the mart, then how the gap stood over all the years.

    Args:
        records: The rows of the mart, by year.
    """
    last = records[-1]
    below = sum(row["gap"] < 0 for row in records)
    lowest = min(records, key=lambda row: row["gap"])
    highest = max(records, key=lambda row: row["gap"])
    return Paragraph(
        f"En {last['year']}, le solde primaire des administrations publiques est de "
        f"{balance_in_words(last['primary_balance'])}. Le solde primaire qui stabiliserait la "
        f"dette serait de {points(last['stable_primary_balance'], 2)} : l’écart est de "
        f"{points(last['gap'], 2)}. "
        f"Le ratio de la dette publique est passé de {number(last['previous_debt_ratio'], 1)} % "
        f"à {number(last['debt_ratio'], 1)} % du PIB. Sur les {len(records)} années de "
        f"{records[0]['year']} à {last['year']}, l’écart est sous zéro dans {below} d’entre "
        f"elles ; le plus bas est de {points(lowest['gap'], 2)} en {lowest['year']}, "
        f"le plus haut de {points(highest['gap'], 2)} en {highest['year']}."
    )


def adjustments_paragraph(adjustments: dict[int, float]) -> Paragraph:
    """Say that the rule ignores the stock-flow adjustments, and their size before and after 1996.

    Args:
        adjustments: The stock-flow adjustment of each year, in points of GDP.
    """
    before = {year: value for year, value in adjustments.items() if year < ADJUSTMENT_BREAK}
    after = {year: value for year, value in adjustments.items() if year >= ADJUSTMENT_BREAK}
    raised = sum(value > 0 for value in before.values())
    return Paragraph(
        "La règle ignore les ajustements stock-flux : la dette change aussi pour des raisons qui "
        "ne sont pas dans le solde de l’année, par exemple un prêt que l’État accorde, une "
        "participation qu’il vend, de la trésorerie qu’il garde ou une dette qu’il reprend. "
        "Alors, la variation de la dette n’est pas seulement le déficit, et l’écart n’explique "
        f"qu’une partie de la variation du ratio. Avant {ADJUSTMENT_BREAK}, ces ajustements "
        f"augmentent la dette dans {raised} des {len(before)} années de {min(before)} à "
        f"{max(before)}, de {points(mean(before.values()))} par an en moyenne, jusqu’à "
        f"{points(max(before.values()))} en {max(before, key=before.__getitem__)}, contre "
        f"{points(mean(after.values()))} par an en moyenne de {ADJUSTMENT_BREAK} à {max(after)}. "
        f"Avant {ADJUSTMENT_BREAK}, l’écart explique donc moins la variation du ratio. Des années "
        f"plus récentes en ont de grands aussi : environ {points(max(after.values()), 0)} en "
        f"{max(after, key=after.__getitem__)}."
    )


def lyonnais_paragraph(adjustment: float) -> Paragraph:
    """Say why the debt of 1995 stands out, with the figures of the Insee box and no share of it."""
    return Paragraph(
        f"En {LYONNAIS_YEAR}, la dette a augmenté d’environ {points(adjustment)} de plus que ne "
        "l’explique l’écart. Cette année-là, la dette des structures qui ont repris les actifs "
        "compromis du Crédit lyonnais s’ajoute à la dette publique : l’Établissement public de "
        "financement et de restructuration (EPFR), créé par la loi du 28 novembre 1995, et le "
        "Consortium de réalisation (CDR). Dans un article de 1999, l’Insee évaluait cette dette à "
        "186 milliards de francs fin 1995, soit 2,4 % du PIB de l’année, et comptait aussi dans le "
        "déficit public de 1995 un transfert de 45,5 milliards de francs (0,6 % du PIB) lié à "
        "cette opération (",
        INSEE_ES_321,
        "). Ce qui est compté dans le solde est dans l’écart, et non dans ces "
        "points de PIB de plus. L’État prend en charge les pertes (",
        COUR_DES_COMPTES,
        ").",
    )


def interest_paragraph() -> Paragraph:
    """Say which interest the rule uses and that another choice leaves the gap unchanged."""
    return Paragraph(
        "Les intérêts, le solde primaire et le PIB viennent d’AMECO (",
        AMECO,
        "), qui donne les intérêts des administrations publiques selon la définition de la "
        "procédure de déficit excessif. Le choix de la mesure des intérêts ne change pas "
        "l’écart de la règle : pour un même solde public (ensemble des administrations "
        "publiques), des intérêts plus élevés relèvent d’autant le solde primaire et le solde "
        "primaire qui stabiliserait la dette.",
    )


def part(mart: Mart) -> tuple[Block, ...]:
    """Return the section of test 3 from the mart."""
    rows = mart.rows.sort_values("year").reset_index(drop=True)
    records = rows.to_dict("records")
    adjustments = {int(row["year"]): float(row["stock_flow_adjustment"]) for row in records}
    drawing = chart(
        "regle-b",
        CAPTION,
        gap_chart(rows),
        table=table_of(records),
        system=WORLD,
        sources=(INSEE, COMMISSION),
        readings=(
            gap_reading(
                ((row["year"], row["gap"]) for row in records),
                lambda v: points(v, 2),
                by_sign(
                    "un solde primaire trop bas pour garder stable le ratio de la dette",
                    "un solde primaire plus élevé que nécessaire pour garder stable le ratio de "
                    "la dette",
                    "un solde primaire qui garde stable le ratio de la dette",
                ),
            ),
        ),
        file=FILE,
    )
    return (
        Paragraph(
            "La règle B demande si, chaque année, le solde primaire (solde hors intérêts) des "
            "administrations publiques était assez élevé pour que le ratio de la dette (la dette "
            "publique divisée par le PIB) ne monte pas. Un écart sous zéro dit que le solde "
            "primaire était trop bas pour garder le ratio stable ; au-dessus de zéro, qu’il était "
            "plus élevé que nécessaire (",
            Cite(drawing),
            "). L’écart n’est pas une prévision : un ratio stable est un point de "
            "comparaison, non un objectif que ce site fixe.",
        ),
        years_sentence(records),
        drawing,
        Paragraph(
            "La dette est celle de l’Insee en comptabilité nationale, la même série pour toutes "
            "les années. L’Insee a reconstitué en base 2020 les comptes nationaux des années "
            "antérieures à 2019 (",
            INSEE_BACK_CAST,
            "). Le taux apparent de la dette est le rapport des intérêts de l’année à la dette de "
            "l’année précédente. La première année est 1979, car il faut la dette de l’année "
            "d’avant.",
        ),
        interest_paragraph(),
        adjustments_paragraph(adjustments),
        lyonnais_paragraph(adjustments[LYONNAIS_YEAR]),
    )


def not_computable() -> tuple[Block, ...]:
    """Return the section of test 2: the rule cannot be computed for a voted budget."""
    return (
        Paragraph(
            "La règle B demande si le solde primaire (solde hors intérêts) des administrations "
            "publiques suffit pour que le ratio de la dette (la dette publique divisée par le PIB) "
            "ne monte pas. Pour le budget voté, elle est ",
            Strong("non calculable"),
            ". Elle a besoin des intérêts et du solde primaire de l’ensemble des administrations "
            "publiques, et du PIB en euros, et aucune table du site ne contient les prévisions de "
            "ces trois montants faites pour le budget voté. Le budget de l’État ne les remplace "
            "pas : ses intérêts et son solde sont dans un autre monde comptable, celui de la "
            "caisse, et pour l’État seul.",
        ),
        Paragraph(
            PageLink("Le test 3", EXECUTION_PATH),
            " montre la règle sur ce qui s’est passé.",
        ),
    )


def blocks(marts: Marts, test: BudgetTest) -> tuple[Block, ...]:
    """Return the content of the section for one test."""
    if test is BudgetTest.VOTED_BUDGET:
        return not_computable()
    return mart_blocks(marts, part, DEBT)


def downloads(marts: Marts, test: BudgetTest) -> tuple[Download, ...]:
    """Return the file of the section: the rows of the mart, for test 3 once it is published."""
    mart = marts.get(DEBT)
    if test is BudgetTest.VOTED_BUDGET or mart is None:
        return ()
    return (
        Download(
            FILE,
            "Arithmétique de la dette de chaque année",
            mart.rows.sort_values("year"),
            (DEBT,),
        ),
    )
