"""Rule A of tests 2 and 3, the commitments: its part on both pages.

The mart `commitment_deviations` gives, for each target year, the plan of the State, the voted
balance (test 2) or the outturn (test 3), and the gap. The two tests take the same plan. A result
that cannot be computed has a reason code in the mart, which the part turns into a sentence.
"""

import datetime
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Any

import pandas as pd

from core.publish.mart import Mart
from web.amounts import by_sign
from web.chart_forms import gap_bars
from web.chart_look import Concept
from web.charts import Drawing, chart
from web.marts import none_if_missing
from web.model import (
    NOT_COMPUTABLE,
    Caveat,
    Chart,
    ChartRow,
    Cite,
    Column,
    Download,
    Fold,
    MartRef,
    Marts,
    Paragraph,
    Reading,
    Row,
    Strong,
    Summary,
    Table,
    years_in_order,
)
from web.pages.rules import BudgetTest, Part, not_published
from web.pages.rules.wording import (
    AMECO,
    EXECUTION_PAGE,
    WORLD,
    balance_in_points,
    gap_reading,
    points,
)
from web.readings import Meaning
from web.small_chart import small_bars
from web.typography import MONTHS, long_date, number, year_list

VOTED_HEADING = "Le solde voté face au plan"
EXECUTED_HEADING = "Le solde et la dette face au plan"
FOLD_ID = "regle-a-les-engagements"
"""The id that the section of the rule had before: the fold of the rule takes it."""
FOLD_LINE = "Règle A : ce que le site compare, et d’où viennent les plans"
VOTED_TITLE = "Le solde voté de l’ensemble des administrations publiques suit-il le plan ?"
DEVIATIONS = MartRef(
    "finance",
    "commitment_deviations",
    (
        "test",
        "target_year",
        "indicator",
        "unit",
        "planned_value",
        "commitment_type",
        "document",
        "document_date",
        "reference",
        "planned_source_id",
        "compared_value",
        "compared_source_id",
        "outturn_release_date",
        "deviation",
        "no_deviation_reason",
    ),
)
TEST_NUMBERS = {BudgetTest.VOTED_BUDGET: 2, BudgetTest.EXECUTION: 3}
BALANCE = "net_lending"
DEBT = "gross_debt"
REASON_NO_VOTED_VALUE = "no_voted_value"
REASON_NO_OUTTURN = "no_outturn"
REASON_NOT_IN_TABLES = "not_in_tables"

DOCUMENT_NAMES = {
    "stability_programme": "programme de stabilité",
    "programming_law": "loi de programmation",
    "medium_term_plan": "plan à moyen terme",
}
PROGRESS_REPORT = "Rapport"
"""How the title of a progress report starts in the mart, which gives it the type of its plan."""

type Records = list[dict[Hashable, Any]]


@dataclass(frozen=True)
class Measure:
    """How test 3 names and draws one indicator.

    Attributes:
        exhibit: The name of its chart.
        subject: The indicator in a sentence, with its article.
        caption: The caption of its chart, before the world of the figures.
        compared: The start of the caption of its table, before the years.
        concept: What it is about, for the colour of the bars.
        unit: The unit of the outturn and of the plan.
        observed: The header of the outturn, without the unit.
        planned: The header of the plan, without the unit.
        meaning: Says what the sign of its gap means.
    """

    exhibit: str
    subject: str
    caption: str
    compared: str
    concept: Concept
    unit: str
    observed: str
    planned: str
    meaning: Meaning


MEASURES = {
    BALANCE: Measure(
        "regle-a-solde",
        "le solde public (ensemble des administrations publiques)",
        "Le solde public suit-il le plan ?",
        "Le solde public face au plan",
        "balance",
        "points de PIB",
        "Solde observé",
        "Solde prévu",
        by_sign(
            "un déficit plus élevé que prévu",
            "un déficit plus faible que prévu",
            "un solde égal au solde prévu",
        ),
    ),
    DEBT: Measure(
        "regle-a-dette",
        "la dette publique (ensemble des administrations publiques)",
        "La dette publique suit-elle le plan ?",
        "La dette publique face au plan",
        "balance",
        "% du PIB",
        "Dette observée",
        "Dette prévue",
        by_sign(
            "une dette plus basse que prévu",
            "une dette plus élevée que prévu",
            "une dette égale à la dette prévue",
        ),
    ),
}

VOTED_MEANING = by_sign(
    "un déficit voté plus élevé que prévu",
    "un déficit voté plus faible que prévu",
    "un solde voté égal au solde prévu",
)
"""Says what the sign of the gap of test 2 means."""

VOTED_SOURCES = (
    "Gouvernement français",
    "Commission européenne (base des programmes de stabilité)",
    "Assemblée nationale",
)
"""Who publishes the plans, then the budget laws that the first chart compares with them."""
OUTTURN_SOURCES = (
    "Gouvernement français",
    "Sénat",
    "Commission européenne (AMECO et base des programmes de stabilité)",
)
"""Who publishes the plans, then the outturn of the two other charts."""
FILE = "regle-a-engagements"
"""The name of the file of the rule, which holds the values of its charts."""
#: The source of the plans that the Commission's database gives, not the programme itself.
DATABASE_SOURCE = "scp-database"
#: The month of the first and of the last stability programme with two growth scenarios. Eight
#: programmes have two (`docs/methods.md` lists them); in each one the plan of the mart is the
#: figure of the lower growth.
FIRST_TWO_SCENARIOS = datetime.date(1998, 12, 1)
LAST_TWO_SCENARIOS = datetime.date(2007, 11, 1)


def marts(test: BudgetTest) -> tuple[MartRef, ...]:
    """Return the marts that the section reads: the same for the two tests."""
    return (DEVIATIONS,)


def month_of(day: datetime.date) -> str:
    """Return a month after « de », elided before a vowel: « d’avril 2024 », « de mai 2024 »."""
    month = MONTHS[day.month - 1]
    return f"{'d’' if month[0] in 'ao' else 'de '}{month} {day.year}"


def short_name(row: dict[Hashable, Any]) -> str:
    """Return the short name of the document of a plan, with its date as the source gives it.

    Only the date of a law has a day: the date of the other documents is a month.
    """
    kind, day = row["commitment_type"], row["document_date"]
    if kind == "programming_law":
        return f"{DOCUMENT_NAMES[kind]} du {long_date(day)}"
    report = str(row["document"]).startswith(PROGRESS_REPORT)
    return f"{'rapport d’avancement' if report else DOCUMENT_NAMES[kind]} {month_of(day)}"


def computed(records: Records) -> Records:
    """Return the rows that have a deviation."""
    return [row for row in records if none_if_missing(row["deviation"]) is not None]


def years_without(records: Records, reason: str) -> list[int]:
    """Return the target years whose deviation is missing for one reason."""
    return sorted({row["target_year"] for row in records if row["no_deviation_reason"] == reason})


def gap_chart(
    records: Records, concept: Concept, decimals: int, ends: tuple[float, float] = (0, 0)
) -> Drawing:
    """Return the bars of the deviation of each target year.

    A year with no deviation has no value, which is not a bar of zero.
    """
    return gap_bars(
        [(row["target_year"], none_if_missing(row["deviation"])) for row in records],
        concept,
        unit="Points de PIB",
        decimals=decimals,
        ends=ends,
        computed=True,
    )


def table_of(
    records: Records, year_title: str, compared: Column, planned: str, caption: str | None = None
) -> Table:
    """Return the deviation, its two values and the document of the plan, one row per year.

    A table with a caption stands apart from its chart, because charts side by side leave no width
    for the column of the documents.
    """
    rows = []
    for row in records:
        deviation = none_if_missing(row["deviation"])
        rows.append(
            Row(
                str(row["target_year"]),
                (
                    NOT_COMPUTABLE if deviation is None else deviation,
                    none_if_missing(row["compared_value"]),
                    row["planned_value"],
                    short_name(row),
                ),
            )
        )
    return Table(
        year_title,
        (
            Column("Écart (points de PIB)", compared.decimals),
            compared,
            Column(planned, 1),
            Column("Document du plan et sa date", phrase=True),
        ),
        years_in_order(rows),
        caption,
    )


def extremes(records: Records, decimals: int) -> str:
    """Return the sentence on the lowest and the highest deviation, with their years."""
    lowest = min(records, key=lambda row: row["deviation"])
    highest = max(records, key=lambda row: row["deviation"])
    return (
        f"Le plus bas est de {points(lowest['deviation'], decimals)} en "
        f"{lowest['target_year']}, le plus haut de {points(highest['deviation'], decimals)} en "
        f"{highest['target_year']}."
    )


def deviations_reading(records: Records, decimals: int, meaning: Meaning) -> Reading:
    """Return the reading of the deviations that a chart draws, with the decimals of its table."""
    gaps = ((row["target_year"], none_if_missing(row["deviation"])) for row in records)
    return gap_reading(gaps, lambda value: points(value, decimals), meaning)


def plan_paragraph(records: Records) -> Paragraph:
    """Say which document gives the plan of a year, and that a plan can be old."""
    oldest = max(
        records,
        key=lambda row: (
            12 * row["target_year"] - 12 * row["document_date"].year - row["document_date"].month
        ),
    )
    return Paragraph(
        "Le plan pris comme référence pour une année est le dernier programme de stabilité, plan à "
        "moyen terme (ou son rapport d’avancement) ou loi de programmation qui donne ce chiffre "
        "pour cette année dans les tables du site et qui est daté d’avant le 1er octobre de "
        "l’année précédente. Ce n’est pas le dernier plan publié : un document plus récent peut "
        "reprendre les chiffres du projet de budget, et le budget serait alors comparé à "
        "lui-même. Les deux pages de cohérence prennent le même plan. Un plan "
        f"peut être ancien (pour {oldest['target_year']}, {short_name(oldest)})."
    )


def mixed_years(records: Records) -> list[tuple[int, Records]]:
    """Return the years whose balance and debt have their plan in two different programmes."""
    plans: dict[int, dict[str, Any]] = {}
    for row in records:
        if row["indicator"] in (BALANCE, DEBT):
            plans.setdefault(row["target_year"], {})[row["indicator"]] = row
    return [
        (year, [rows[BALANCE], rows[DEBT]])
        for year, rows in plans.items()
        if len(rows) == 2 and rows[BALANCE]["planned_source_id"] != rows[DEBT]["planned_source_id"]
    ]


def origin_paragraphs(records: Records) -> tuple[Paragraph, ...]:
    """Say where the plans come from when it is not the programme itself, and which are mixed.

    A section whose rows have no such plan does not say the sentence. The years come from the
    rows; the two months of the programmes with two scenarios are constants.
    """
    mixed = mixed_years(records)
    split = {year for year, _ in mixed}
    database = sorted(
        {
            row["target_year"]
            for row in records
            if row["planned_source_id"] == DATABASE_SOURCE and row["target_year"] not in split
        }
    )
    scenarios = any(
        row["commitment_type"] == "stability_programme"
        and FIRST_TWO_SCENARIOS <= row["document_date"] <= LAST_TWO_SCENARIOS
        for row in records
    )
    paragraphs = []
    if database:
        paragraphs.append(
            Paragraph(
                f"Les plans de {year_list(database)} sont lus dans une base de données de la "
                "Commission européenne, et non dans les programmes eux-mêmes."
            )
        )
    for year, rows in mixed:
        named = [
            month_of(row["document_date"])
            + (
                " (lu dans la base de la Commission)"
                if row["planned_source_id"] == DATABASE_SOURCE
                else ""
            )
            for row in rows
        ]
        paragraphs.append(
            Paragraph(
                f"Pour {year}, le solde et la dette viennent de deux programmes : celui "
                f"{named[0]} pour le solde, celui {named[1]} pour la dette."
            )
        )
    if scenarios:
        first, last = (
            f"{MONTHS[day.month - 1]} {day.year}"
            for day in (FIRST_TWO_SCENARIOS, LAST_TWO_SCENARIOS)
        )
        paragraphs.append(
            Paragraph(
                f"Plusieurs programmes de stabilité, de {first} à {last}, donnent deux "
                "scénarios de croissance : le plan est alors celui de la croissance la plus faible."
            )
        )
    return tuple(paragraphs)


def net_expenditure_paragraph(records: Records, missing: str) -> tuple[Paragraph, ...]:
    """Say that the net primary expenditure of a plan has no value to compare it with.

    Args:
        records: The rows of the test.
        missing: The value that no table holds, for example « valeur votée ».
    """
    rows = [row for row in records if row["no_deviation_reason"] == REASON_NOT_IN_TABLES]
    if not rows:
        return ()
    names = ", ".join(dict.fromkeys(short_name(row) for row in rows))
    return (
        Paragraph(
            "Pour la croissance de la dépense primaire nette, que des plans prévoient aussi "
            f"({names}), la règle est ",
            Strong("non calculable"),
            f" : aucune table du site n’a de {missing} de cet indicateur.",
        ),
    )


def not_computed_paragraph(balance: Records) -> Paragraph:
    """Say which budgets have no voted balance, and that this is not a gap of zero."""
    years = years_without(balance, REASON_NO_VOTED_VALUE)
    return Paragraph(
        Strong("Non calculable"),
        f" pour {year_list(years)} : aucun article liminaire ne donne le solde voté de ces "
        "budgets. Le graphique écrit « n. c. » à leur place et le tableau « non calculable » : "
        "ce n’est pas un écart de zéro.",
    )


def zero_paragraph() -> Paragraph:
    """Say what a year with no bar is: a gap of zero, which is a result and not a missing value."""
    return Paragraph(
        "Une année sans barre et sans « n. c. » a un écart de zéro : le solde voté est celui du "
        "plan, au dixième de point près."
    )


def debt_paragraph() -> Paragraph:
    """Say why the plan of the debt is not compared with a voted budget."""
    return Paragraph(
        "Pour la dette publique, la règle est ",
        Strong("non calculable"),
        ". La dette d’une année contient les déficits de toutes les années d’avant : son écart au "
        "plan ne mesure pas le budget que la loi vote. La page ",
        EXECUTION_PAGE,
        " montre l’écart de la dette sur ce qui s’est passé.",
    )


def about_paragraph() -> Paragraph:
    """Say what rule A is, which the fold of its id holds."""
    return Paragraph(
        "La règle A est la première des trois règles que le site applique au budget voté et à son "
        "exécution. Elle compare ce que l’État a annoncé dans un plan à ce qui a été voté, ou à ce "
        "qui s’est passé. L’écart dit de combien, et non pourquoi."
    )


def gap_summary(balance: Records, drawing: Chart, answer: str) -> Summary:
    """Return the answer and the drawing of the gap to the plan, for the folder of the page.

    The last gap has the words that it has under the title of the chart: the sign of a balance does
    not say by itself whether the deficit is larger.
    """
    (last,) = drawing.readings
    return Summary(
        answer,
        (
            small_bars(
                [(row["target_year"], none_if_missing(row["deviation"])) for row in balance],
                "balance",
                "Voté moins prévu",
                unit="points de PIB",
                system=WORLD,
                computed=True,
                last=f"{last.figure} {last.beside}",
            ),
        ),
        exhibits=(drawing,),
    )


def voted_part(records: Records) -> Part:
    """Return the part of test 2: the voted balance against the plan."""
    balance = [row for row in records if row["indicator"] == BALANCE]
    voted = computed(balance)
    last = voted[-1]
    signs = [round(row["deviation"], 1) for row in voted]
    drawing = chart(
        "regle-a-solde",
        VOTED_TITLE,
        gap_chart(balance, "balance", 1),
        system=WORLD,
        sources=VOTED_SOURCES,
        readings=(deviations_reading(balance, 1, VOTED_MEANING),),
        file=FILE,
        table=table_of(
            balance,
            "Année du budget",
            Column("Solde voté (points de PIB)", 1),
            "Solde prévu (points de PIB)",
        ),
    )
    answer = (
        f"Pour {last['target_year']}, en comptabilité nationale, le budget voté prévoit "
        f"{balance_in_points(last['compared_value'])} (ensemble des administrations publiques). "
        f"Le plan pris comme référence, {short_name(last)}, prévoyait "
        f"{balance_in_points(last['planned_value'])}."
    )
    absent = years_without(balance, REASON_NO_VOTED_VALUE)
    return Part(
        VOTED_HEADING,
        (
            drawing,
            Paragraph(
                "Depuis 2014, chaque loi de finances initiale donne, dans son article liminaire, "
                "le solde public (ensemble des administrations publiques) qu’elle prévoit. Le "
                "site le compare au solde du plan pris comme référence. L’écart est le solde "
                "voté moins le solde prévu, en points de PIB : sous zéro, le déficit voté est "
                "plus élevé que prévu ; au-dessus de zéro, il est plus faible (",
                Cite(drawing),
                ").",
            ),
            Paragraph(
                f"Pour {last['target_year']}, le solde public voté est de "
                f"{points(last['compared_value'])}, et le plan ({short_name(last)}) prévoyait "
                f"{points(last['planned_value'])} : l’écart est de {points(last['deviation'])}. "
                f"L’écart est sous zéro pour {sum(sign < 0 for sign in signs)} des {len(voted)} "
                f"budgets de {voted[0]['target_year']} à {last['target_year']}. "
                f"{extremes(voted, 1)}"
            ),
        ),
        (
            Fold(
                FOLD_LINE,
                (
                    about_paragraph(),
                    *origin_paragraphs(voted),
                    debt_paragraph(),
                    *net_expenditure_paragraph(records, "valeur votée"),
                ),
                id=FOLD_ID,
            ),
        ),
        (
            Caveat("Qu’est-ce que le plan pris comme référence ?", (plan_paragraph(voted),)),
            *(
                (
                    Caveat(
                        "Pourquoi certaines années ne sont-elles pas calculables ?",
                        (
                            not_computed_paragraph(balance),
                            *((zero_paragraph(),) if 0 in signs else ()),
                        ),
                    ),
                )
                if absent
                else ()
            ),
        ),
        gap_summary(balance, drawing, answer),
    )


def outturn_table(rows: Records, measure: Measure) -> Table:
    """Return the table of one indicator, with all its target years."""
    years = [row["target_year"] for row in rows]
    return table_of(
        rows,
        "Année",
        Column(f"{measure.observed} ({measure.unit})", 2),
        f"{measure.planned} ({measure.unit})",
        f"{measure.compared}, de {min(years)} à {max(years)} ({WORLD})",
    )


def outturn_chart(
    rows: Records, measure: Measure, table: Table, ends: tuple[float, float]
) -> Chart:
    """Return the chart of one indicator, on the scale that the two charts share."""
    return chart(
        measure.exhibit,
        measure.caption,
        gap_chart(rows, measure.concept, 2, ends),
        system=WORLD,
        sources=OUTTURN_SOURCES,
        readings=(deviations_reading(rows, 2, measure.meaning),),
        file=FILE,
        table=table,
    )


def outturn_paragraph(rows: Records, measure: Measure) -> Paragraph:
    """Say the last closed year of one indicator, then the lowest and the highest deviations."""
    closed = computed(rows)
    last = closed[-1]
    below = sum(row["deviation"] < 0 for row in closed)
    return Paragraph(
        f"En {last['target_year']}, {measure.subject} est de "
        f"{number(last['compared_value'], 2)} {measure.unit}, et le plan ({short_name(last)}) "
        f"prévoyait {number(last['planned_value'], 1)} {measure.unit} : l’écart est de "
        f"{points(last['deviation'], 2)}. L’écart est sous zéro pour {below} des {len(closed)} "
        f"années de {closed[0]['target_year']} à {last['target_year']}. {extremes(closed, 2)}"
    )


def release_paragraph(records: Records) -> Paragraph:
    """Say which AMECO release gives the outturn, and why its date matters."""
    dates = " et du ".join(
        long_date(day) for day in sorted({row["outturn_release_date"] for row in records})
    )
    return Paragraph(
        "Les valeurs observées viennent de la ",
        AMECO,
        f", publication du {dates}, et non de la première estimation de chaque année. La date "
        "compte : une publication plus récente peut réviser une année passée, et l’écart de cette "
        "année change alors sans que le plan ait changé.",
    )


def executed_part(records: Records) -> Part:
    """Return the part of test 3: the outturn of the balance and of the debt against the plan."""
    balance, debt = (
        [row for row in records if row["indicator"] == indicator] for indicator in (BALANCE, DEBT)
    )
    every = [row["deviation"] for row in (*computed(balance), *computed(debt))]
    ends = (min(0, *every), max(0, *every))
    balance_table = outturn_table(balance, MEASURES[BALANCE])
    debt_table = outturn_table(debt, MEASURES[DEBT])
    balance_chart = outturn_chart(balance, MEASURES[BALANCE], balance_table, ends)
    debt_chart = outturn_chart(debt, MEASURES[DEBT], debt_table, ends)
    waiting = years_without(records, REASON_NO_OUTTURN)
    closed = computed(records)
    return Part(
        EXECUTED_HEADING,
        (
            ChartRow((balance_chart, debt_chart)),
            Paragraph(
                "Le site compare le solde public et la dette publique (ensemble des "
                "administrations publiques) à ce que le plan pris comme référence prévoyait. "
                "L’écart est la valeur observée moins la valeur du plan, en points de PIB, sur "
                "la même échelle dans les deux graphiques. Son signe se lit de façon opposée : "
                "pour le solde, au-dessus de zéro, le déficit est plus faible que prévu (",
                Cite(balance_chart),
                ") ; pour la dette, au-dessus de zéro, la dette est plus élevée que prévu (",
                Cite(debt_chart),
                ").",
            ),
            outturn_paragraph(balance, MEASURES[BALANCE]),
            balance_table,
            outturn_paragraph(debt, MEASURES[DEBT]),
            debt_table,
            *(
                (
                    Paragraph(
                        Strong("Non calculable"),
                        f" pour {year_list(waiting)} : les données AMECO du site n’ont pas encore "
                        "de valeur observée. Les tableaux donnent le plan.",
                    ),
                )
                if waiting
                else ()
            ),
        ),
        (
            Fold(
                FOLD_LINE,
                (
                    about_paragraph(),
                    *origin_paragraphs(closed),
                    release_paragraph(closed),
                    Paragraph(
                        "L’écart de la dette contient aussi ceux des années d’avant : il n’est "
                        "pas le résultat d’un seul budget. Les deux écarts contiennent aussi les "
                        "changements des comptes nationaux depuis le plan, car le plan suit les "
                        "définitions de son époque et la valeur observée celles d’aujourd’hui.",
                    ),
                    *net_expenditure_paragraph(records, "valeur observée"),
                ),
                id=FOLD_ID,
            ),
        ),
        (Caveat("Qu’est-ce que le plan pris comme référence ?", (plan_paragraph(closed),)),),
    )


def rows_of(mart: Mart, test: BudgetTest) -> pd.DataFrame:
    """Return the rows of one test, by target year and indicator."""
    rows = mart.rows[mart.rows["test"] == TEST_NUMBERS[test]]
    return rows.sort_values(["target_year", "indicator"], ignore_index=True)


def part(marts: Marts, test: BudgetTest) -> Part:
    """Return the part of the rule for one test."""
    mart = marts[DEVIATIONS]
    if mart is None:
        heading = VOTED_HEADING if test is BudgetTest.VOTED_BUDGET else EXECUTED_HEADING
        return not_published(heading, Fold(FOLD_LINE, (), id=FOLD_ID))
    make = voted_part if test is BudgetTest.VOTED_BUDGET else executed_part
    return make(rows_of(mart, test).to_dict("records"))


def downloads(marts: Marts, test: BudgetTest) -> tuple[Download, ...]:
    """Return the file of the section: the rows of the test, once the mart is published."""
    mart = marts.get(DEVIATIONS)
    if mart is None:
        return ()
    return (
        Download(
            FILE,
            "Plans de l’État face au budget voté"
            if test is BudgetTest.VOTED_BUDGET
            else "Plans de l’État face à l’exécution",
            rows_of(mart, test),
            (DEVIATIONS,),
        ),
    )
