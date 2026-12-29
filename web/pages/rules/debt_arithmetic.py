"""Rule B of tests 2 and 3, the arithmetic of the debt: its section on both pages.

Test 3 shows the gap `pb - pb*` of each year from the mart `debt_arithmetic`. Test 2 says that the
rule is « non calculable » for a voted budget, with the reason of `docs/test_2_voted_budget.md`; it
reads no mart, so it holds whether or not the mart is published.
"""

from collections.abc import Hashable
from statistics import mean
from typing import Any

import pandas as pd

from core.publish.mart import Mart
from web.amounts import balance_word, by_sign, more_or_less
from web.chart_forms import gap_bars
from web.charts import Drawing, chart
from web.model import (
    FIRST_ROWS,
    Caveat,
    Chart,
    Cite,
    Column,
    Download,
    Fold,
    Link,
    MartRef,
    Marts,
    Paragraph,
    Row,
    Strong,
    Summary,
    Table,
)
from web.pages.rules import BudgetTest, Part, not_published
from web.pages.rules.wording import (
    AMECO,
    COMMISSION,
    CREDIT_LYONNAIS,
    EXECUTION_PAGE,
    INSEE,
    WORLD,
    balance_in_points,
    gap_reading,
    points,
)
from web.small_chart import small_bars
from web.typography import number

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


ADJUSTMENT_BREAK = 1996
"""The first year of the second period of the stock-flow adjustments, as in the method page."""
INSEE_ES_321 = Link(
    "Insee, Économie et Statistique n° 321-322, encadré 3",
    "https://www.insee.fr/fr/metadonnees/source/fichier/cmptes_natio_sect_instit.pdf",
)
COUR_DES_COMPTES = Link(
    "Cour des comptes, l’intervention de l’État dans la crise du secteur financier",
    "https://www.ccomptes.fr/sites/default/files/EzPublish/SyntheseInterventionEtatCriseSecteurFinancier.pdf",
)
INSEE_BACK_CAST = Link(
    "Insee, fiche méthodologique n° 17",
    "https://insee.fr/fr/metadonnees/source/fichier/fichemethodo17_B2020_retropolation.pdf",
)

TITLE = (
    "Le solde primaire de l’ensemble des administrations publiques suffit-il à stabiliser la "
    "dette ? Solde primaire moins solde stabilisant"
)
VOTED_HEADING = "La dette face au budget voté"
EXECUTED_HEADING = "Le solde primaire face à la dette"
FOLD_ID = "regle-b-l-arithmetique-de-la-dette"
"""The id that the section of the rule had before: the fold of the rule takes it."""
FOLD_LINE = "Règle B : ce que suppose le solde primaire qui stabiliserait la dette"
VOTED_FOLD_LINE = "Règle B : ce qu’elle demande, et pourquoi un budget voté ne la permet pas"
FILE = "regle-b-dette"


def gap_chart(rows: pd.DataFrame) -> Drawing:
    """Return the bars of the gap of each year, with the mark of 1995."""
    return gap_bars(
        zip(rows["year"], rows["gap"], strict=True),
        "balance",
        unit="Points de PIB",
        decimals=2,
        marks=(CREDIT_LYONNAIS,),
    )


def table_of(records: list[dict[Hashable, Any]]) -> Table:
    """Return the values of the chart and the inputs of the gap, one row per year.

    Above `FIRST_ROWS` rows the table opens on its first rows, which are then
    the latest years: it starts with the newest year, as the other long tables.
    """
    newest_first = len(records) > FIRST_ROWS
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
    year = CREDIT_LYONNAIS.year
    return Paragraph(
        f"En {year}, la dette a augmenté d’environ {points(adjustment)} de plus que ne "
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


def about_paragraph() -> Paragraph:
    """Say what rule B is, which the fold of its id holds, and how its numbers are made."""
    return Paragraph(
        "La règle B demande si, chaque année, le solde primaire des administrations publiques "
        "était assez élevé pour que le ratio de la dette ne monte pas. La dette est celle de "
        "l’Insee en comptabilité nationale, la même série pour toutes les années. L’Insee a "
        "reconstitué en base 2020 les comptes nationaux des années antérieures à 2019 (",
        INSEE_BACK_CAST,
        "). Le taux apparent de la dette est le rapport des intérêts de l’année à la dette de "
        "l’année précédente. La première année est 1979, car il faut la dette de l’année "
        "d’avant.",
    )


def summary_of(records: list[dict[Hashable, Any]], drawing: Chart) -> Summary:
    """Return the answer and the drawing of the gap, for the folder of the page."""
    last = records[-1]
    gap = last["gap"]
    return Summary(
        f"En {last['year']}, en comptabilité nationale, le solde primaire (solde hors intérêts) "
        "de l’ensemble des administrations publiques est "
        f"{balance_in_points(last['primary_balance'], 2)}. Le solde primaire qui stabiliserait "
        f"la dette serait {balance_in_points(last['stable_primary_balance'], 2)}.",
        (
            small_bars(
                [(row["year"], row["gap"]) for row in records],
                "balance",
                "Solde primaire moins celui qui stabiliserait la dette",
                unit="points de PIB",
                system=WORLD,
                decimals=2,
                last=(
                    f"{points(abs(gap), 2)} {more_or_less(gap)} en {last['year']}"
                    if number(gap, 2) != number(0, 2)
                    else f"écart nul en {last['year']}"
                ),
            ),
        ),
        exhibits=(drawing,),
    )


def executed_part(mart: Mart) -> Part:
    """Return the part of test 3 from the mart."""
    rows = mart.rows.sort_values("year").reset_index(drop=True)
    records = rows.to_dict("records")
    adjustments = {int(row["year"]): float(row["stock_flow_adjustment"]) for row in records}
    drawing = chart(
        "regle-b",
        TITLE,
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
    return Part(
        EXECUTED_HEADING,
        (
            Paragraph(
                "Le solde primaire est le solde hors intérêts. Le site le compare, chaque "
                "année, à celui qui garderait stable le ratio de la dette (la dette publique "
                "divisée par le PIB). L’écart est le solde primaire moins ce solde : sous zéro, "
                "le solde primaire était trop bas pour garder le ratio stable ; au-dessus de "
                "zéro, il était plus élevé que nécessaire (",
                Cite(drawing),
                "). L’écart n’est pas une prévision : un ratio stable est un point de "
                "comparaison, non un objectif que ce site fixe.",
            ),
            years_sentence(records),
            drawing,
        ),
        (Fold(FOLD_LINE, (about_paragraph(), interest_paragraph()), id=FOLD_ID),),
        (
            Caveat(
                "Qu’est-ce qui fait aussi bouger la dette ?",
                (
                    adjustments_paragraph(adjustments),
                    lyonnais_paragraph(adjustments[CREDIT_LYONNAIS.year]),
                ),
            ),
        ),
        summary_of(records, drawing),
    )


def voted_part() -> Part:
    """Return the part of test 2: the rule cannot be computed for a voted budget."""
    return Part(
        VOTED_HEADING,
        (
            Paragraph(
                "Pour un budget voté, l’écart entre le solde primaire et celui qui stabiliserait "
                "la dette est ",
                Strong("non calculable"),
                " : aucune table du site ne contient les prévisions de ses trois données, les "
                "intérêts, le solde primaire et le PIB. La page ",
                EXECUTION_PAGE,
                " le calcule sur ce qui s’est passé.",
            ),
        ),
        (
            Fold(
                VOTED_FOLD_LINE,
                (
                    Paragraph(
                        "La règle B demande si le solde primaire (solde hors intérêts) des "
                        "administrations publiques suffit pour que le ratio de la dette (la "
                        "dette publique divisée par le PIB) ne monte pas. Elle a besoin des "
                        "intérêts et du solde primaire de l’ensemble des administrations "
                        "publiques, et du PIB en euros. Le budget de l’État ne les remplace pas : "
                        "ses intérêts et son solde sont dans un autre monde comptable, celui de "
                        "la caisse, et pour l’État seul."
                    ),
                ),
                id=FOLD_ID,
            ),
        ),
    )


def part(marts: Marts, test: BudgetTest) -> Part:
    """Return the part of the rule for one test: test 2 reads no mart, so it never waits for one."""
    if test is BudgetTest.VOTED_BUDGET:
        return voted_part()
    mart = marts[DEBT]
    if mart is None:
        return not_published(EXECUTED_HEADING, Fold(FOLD_LINE, (), id=FOLD_ID))
    return executed_part(mart)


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
