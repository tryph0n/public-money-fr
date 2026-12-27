"""The section « D’où vient l’argent et où il va » of the page « Recettes et solde ».

It draws one year of the mart `budget_flows` (`projects/public_finance/budget_flows.py`): every
inflow goes to the budget général and every outflow leaves it. The mart names a flow by its kind and
by the labels of the source; the French names, the order, the colours, the texts and the table are
here, and `web.flow_chart` draws the bands.

`tests/test_page_budget_flows.py` checks the kinds, the reasons and the labels against the builder.
"""

from collections.abc import Callable, Mapping
from typing import Any, NamedTuple

import pandas as pd

from core.publish.mart import Mart
from web.amounts import md
from web.charts import Concept, chart
from web.flow_chart import flow_chart
from web.flow_layout import Flow
from web.model import (
    Block,
    Chart,
    Cite,
    Column,
    Download,
    Filter,
    MartRef,
    Option,
    Paragraph,
    Row,
    Select,
    Table,
)
from web.state_budget import FONDS_EXPLAINED, MISSION_NAMES, WORLD
from web.typography import number, period

FLOWS = MartRef(
    "finance",
    "budget_flows",
    ("year", "from_label", "to_label", "flow_kind", "amount_eur", "reason", "gap_eur"),
)
BUDGET = "Budget général"
OTHERS = "Autres missions"
OWN_BAND_FROM = 10
"""The amount, in billions of euros, that gives a mission a band of its own in each year when it
reaches it in one year of the mart. The 15 missions that do are the ones that a phone has room for;
one list for all the years keeps the order and the names when the reader changes the year."""


class Name(NamedTuple):
    """What the reader sees for a kind of flow, on one side of the budget."""

    text: str
    tone: Concept


INFLOWS = {
    "tax_revenue": Name("Impôts et taxes", "revenue"),
    "non_tax_revenue": Name("Recettes non fiscales", "revenue"),
    "fonds_de_concours": Name("Fonds de concours et attributions de produits", "revenue"),
    "special_accounts_balance": Name("Excédent des comptes spéciaux", "balance"),
    "annex_budgets_balance": Name("Excédent des budgets annexes", "balance"),
    "budget_balance": Name("Déficit budgétaire de l’État", "balance"),
}
"""The inflows, in their order from the top: what is a revenue, the balances, then the deficit."""
LEVIES = {
    "PSR au profit des collectivités territoriales": Name(
        "Prélèvement au profit des collectivités territoriales", "revenue"
    ),
    "PSR au profit de l'Union européenne": Name(
        "Prélèvement au profit de l’Union européenne", "revenue"
    ),
}
"""The two levies by their label in the mart, which gives them one kind. They keep the colour of a
revenue: the State passes on a part of what it collects."""
OUTFLOW_BALANCES = {
    "special_accounts_balance": Name("Déficit des comptes spéciaux", "balance"),
    "annex_budgets_balance": Name("Déficit des budgets annexes", "balance"),
    "budget_balance": Name("Excédent budgétaire de l’État", "balance"),
}
"""The outflows that come after the missions and the levies, in their order."""


class Line(NamedTuple):
    """One flow of a year, as the drawing and the table read it.

    `inside` holds the missions of the band « Autres missions », and is empty for another flow.
    """

    name: Name
    amount: Any
    inflow: bool
    inside: tuple[tuple[str, Any], ...] = ()


def own_bands(rows: pd.DataFrame) -> list[str]:
    """Return the mission families that have a band in each year, the largest over the years first.

    A mission has its own band when it reaches `OWN_BAND_FROM` in one year of the mart.
    """
    amounts = rows[rows["flow_kind"] == "mission_family"].groupby("to_label")["amount_eur"]
    largest = amounts.max()
    total = amounts.sum().sort_values(ascending=False)
    return [str(f) for f in total.index if float(largest[f]) >= OWN_BAND_FROM * 1e9]


def lines_of_year(rows: pd.DataFrame, named: list[str]) -> list[Line]:
    """Return the flows of a year in the order of the drawing: the inflows, then the outflows.

    Args:
        rows: The rows of the year in the mart.
        named: The mission families that have a band of their own, in their order.
    """
    into = rows["to_label"] == BUDGET
    inflows = rows[into].set_index("flow_kind")["amount_eur"].to_dict()
    outflows = rows[~into]
    balances = outflows.set_index("flow_kind")["amount_eur"].to_dict()
    levies = outflows.set_index("to_label")["amount_eur"].to_dict()
    missions = outflows[outflows["flow_kind"] == "mission_family"]
    amounts = missions.set_index("to_label")["amount_eur"].sort_values(ascending=False).to_dict()
    others = tuple((MISSION_NAMES[str(f)], v) for f, v in amounts.items() if f not in named)
    together = Line(Name(OTHERS, "spending"), sum(v for _, v in others), False, others)
    return [
        *(Line(name, inflows[kind], True) for kind, name in INFLOWS.items() if kind in inflows),
        *(
            Line(Name(MISSION_NAMES[family], "spending"), amounts[family], False)
            for family in named
            if family in amounts
        ),
        *([together] if others else []),
        *(Line(name, levies[label], False) for label, name in LEVIES.items() if label in levies),
        *(
            Line(name, balances[kind], False)
            for kind, name in OUTFLOW_BALANCES.items()
            if kind in balances
        ),
    ]


def in_billions(amount: Any) -> str:
    """Return an amount with its unit, with a second decimal under 0.1 billion."""
    return f"{md(amount, 1 if float(amount) >= 1e8 else 2)} Md€"


def not_balanced(gap: Any) -> str:
    """Return why a year that does not balance has no chart, with its gap."""
    size = number(abs(float(gap)) / 1e6, 1)
    more, less = ("entrées", "sorties") if float(gap) > 0 else ("sorties", "entrées")
    return (
        f"les deux côtés devraient être égaux, et les {more} dépassent les {less} de {size} "
        "millions d’euros"
    )


REASONS: dict[str, Callable[[Any], str]] = {
    "text_line_missing": lambda _: (
        "il manque dans le fichier de la source un des montants à montrer, par exemple une "
        "recette ou un prélèvement"
    ),
    "spending_missing": lambda _: (
        "nous n’avons pas les dépenses exécutées du budget général de cette année"
    ),
    "negative_flow": lambda _: (
        "un des montants est négatif, et une bande ne peut pas montrer un montant négatif"
    ),
    "not_balanced": not_balanced,
}
"""Why a year has no chart, from the reason and the gap of its row in the mart."""


def message(row: Mapping[Any, Any]) -> str:
    """Return the sentence that stands in place of the chart of a year with no flow."""
    return f"Pas de graphique pour {row['year']} : {REASONS[row['reason']](row['gap_eur'])}."


def table_of(years: Mapping[int, list[Line]], messages: Mapping[int, str]) -> Table:
    """Return the flows of each year, the latest year first, with the two totals.

    The missions of the band « Autres missions » follow it, each one named « dont … ».
    """
    rows: list[Row] = []

    def add(year: int, name: str, side: str | None, amount: Any, total: bool = False) -> None:
        millions = None if amount is None else float(amount) / 1e6
        rows.append(Row(name, (side, str(year), millions), total, {"flow_year": year}))

    for year in sorted({*years, *messages}, reverse=True):
        if year in messages:
            add(year, messages[year], None, None)
            continue
        for inflow, side in ((True, "entrée"), (False, "sortie")):
            lines = [line for line in years[year] if line.inflow == inflow]
            for line in lines:
                add(year, line.name.text, side, line.amount)
                for name, amount in line.inside:
                    add(year, f"dont {name}", side, amount)
            add(year, f"Total des {side}s", side, sum(line.amount for line in lines), total=True)
    return Table(
        "Flux",
        (Column("Sens"), Column("Année"), Column("Montant (millions d’euros)", 0)),
        tuple(rows),
    )


def two_tax_amounts(flows: pd.DataFrame, taxes: pd.DataFrame, revenue: Chart) -> tuple[Block, ...]:
    """Return why the taxes of the chart are above the ones in the net revenue of the page.

    Args:
        flows: The rows of the mart of the flows.
        taxes: The tax revenue of each year in the source, `year` and `executed_eur`.
        revenue: The chart of the net revenue, which holds the lower amount.
    """
    both = flows[flows["flow_kind"] == "tax_revenue"].merge(taxes, on="year").sort_values("year")
    gap = both["amount_eur"].astype(float) - both["executed_eur"].astype(float)
    # Both amounts come from one line of the source, so a gap is a real one from the first euro.
    apart = both[gap.abs() >= 1]
    if apart.empty:
        return ()
    last = apart.iloc[-1]
    here, there = float(last["amount_eur"]), float(last["executed_eur"])
    years = [int(year) for year in apart["year"]]
    equal = both[both["year"] > last["year"]]
    after = (
        f" À partir de {equal.iloc[0]['year']}, les deux montants sont égaux." if len(equal) else ""
    )
    return (
        Paragraph(
            f"Deux montants pour les impôts et taxes de {last['year']} sur cette page : {md(here)} "
            f"Md€ dans ce graphique, {md(there)} Md€ dans les recettes nettes (",
            Cite(revenue),
            f"). {period(years)}, la source a déjà retiré des recettes les remboursements d’impôts "
            f"locaux, soit {md(here - there)} Md€ en {last['year']} ; ici, nous les y remettons, "
            f"parce qu’ils sont aussi dans les sorties.{after}",
        ),
    )


def flows_part(
    mart: Mart, taxes: pd.DataFrame | None, revenue: Chart | None
) -> tuple[Select, tuple[Block, ...]]:
    """Return the control of the year, and the blocks of the section.

    Args:
        mart: The mart of the flows.
        taxes: The tax revenue of each year in the source, or `None` when it is not published.
        revenue: The chart of the net revenue of the page, or `None` when it is not there.
    """
    rows = mart.rows
    named = own_bands(rows)
    drawn = rows[rows["reason"].isna()]
    years = {int(str(y)): lines_of_year(of_year, named) for y, of_year in drawn.groupby("year")}
    messages = {
        int(row["year"]): message(row) for row in rows[rows["reason"].notna()].to_dict("records")
    }
    options = tuple(Option(y, str(y)) for y in sorted({*years, *messages}))
    year = Select("flow_year", "Année du graphique", options, chosen=max(years))
    flows = {
        y: [
            Flow(
                f"{line.name.text} : {in_billions(line.amount)}",
                float(line.amount) / 1e9,
                line.inflow,
                line.name.tone,
            )
            for line in lines
        ]
        for y, lines in years.items()
    }
    totals = {y: sum(line.amount for line in lines if line.inflow) for y, lines in years.items()}
    nodes = {y: f"Budget\u00a0général : {in_billions(total)}" for y, total in totals.items()}
    picture = chart(
        "flux-du-budget",
        "D’où vient l’argent du budget général de l’État et où il va, en une année, budget "
        f"exécuté, {WORLD}, en milliards d’euros (Md€)",
        flow_chart(flows, nodes, messages, year),
        (year,),
        table_of(years, messages),
    )
    note = () if taxes is None or revenue is None else two_tax_amounts(rows, taxes, revenue)
    return year, (*reading(named), picture, *definitions(years), *note)


def reading(named: list[str]) -> tuple[Block, ...]:
    """Return what the chart holds, how to read it and what it does not say, before the chart."""
    return (
        Paragraph(
            "Ce graphique suit pendant une année l’argent du budget général, le budget principal "
            "de l’État : d’où il vient, en haut, puis où il va, en bas. Plus une bande est "
            "épaisse, plus le montant est grand ; l’échelle est la même pour toutes les années. "
            "Les montants sont ceux du budget exécuté, c’est-à-dire ce que l’État a encaissé et "
            "dépensé dans l’année, en euros de cette année-là, sans correction de la hausse des "
            "prix."
        ),
        Paragraph(
            "Les deux côtés sont égaux parce que le déficit budgétaire de l’État, ce qui manquait "
            "pour payer toutes les dépenses, est en haut : l’État couvre ce manque en empruntant. "
            "C’est de l’argent qui entre, ce n’est pas une recette. Le graphique ne montre pas "
            "quel impôt paie quelle dépense, parce que les recettes du budget général paient "
            "ensemble ses dépenses : aucun impôt n’y est réservé à une mission."
        ),
        Paragraph(
            "Une mission est un ensemble de dépenses que le Parlement vote pour une même "
            f"politique. Les {len(named)} missions qui ont dépensé au moins {OWN_BAND_FROM} Md€ "
            "dans une des années du graphique ont leur propre bande, même les années où elles ont "
            f"dépensé moins ; la bande « {OTHERS} » réunit les autres, que le tableau donne une "
            "par une. Chaque mission porte son nom le plus récent. Un montant trop petit pour "
            "l’échelle est un trait fin."
        ),
    )


def definitions(years: Mapping[int, list[Line]]) -> tuple[Block, ...]:
    """Return what each flow is that its name does not say, after the chart."""
    gaps = {
        year: abs(sum(line.amount if line.inflow else -line.amount for line in lines))
        for year, lines in years.items()
    }
    widest = max(gaps, key=lambda year: gaps[year])
    return (
        Paragraph(
            "En haut, les recettes non fiscales sont ce que l’État reçoit hors impôts, par exemple "
            f"des dividendes et des amendes. Les {FONDS_EXPLAINED} sont à part, parce que la "
            "source ne les compte pas dans les recettes nettes. En bas, les prélèvements sur les "
            "recettes sont l’argent que l’État encaisse et reverse aux collectivités "
            "territoriales et à l’Union européenne : ils ont la même couleur que les recettes."
        ),
        Paragraph(
            "Les comptes spéciaux et les budgets annexes ont leurs propres recettes et leurs "
            "propres dépenses. Le graphique n’en montre que le solde, qui compte dans le déficit "
            "budgétaire de l’État : un excédent est en haut, un déficit est en bas."
        ),
        Paragraph(
            "Les impôts que l’État a remboursés ou annulés ne sont ni dans les impôts et taxes, ni "
            "dans les dépenses. Les remboursements d’impôts locaux, que l’État paie pour les "
            "collectivités territoriales, sont chaque année dans les dépenses. Les entrées et les "
            "sorties viennent de deux fichiers : dans le tableau, leurs totaux diffèrent d’au plus "
            f"{number(gaps[widest] / 10**6, 1)} millions d’euros, en {widest}."
        ),
    )


def flow_downloads(mart: Mart, year: Select) -> tuple[Download, ...]:
    """Return the files of the section: the flows of the chosen year, and of all the years."""
    rows = mart.rows.rename(columns={"year": year.name})
    return (
        Download(
            "flux-du-budget",
            "Flux du budget général, année choisie",
            rows,
            (FLOWS,),
            (Filter(year),),
        ),
        Download(
            "flux-du-budget-toutes-annees",
            "Flux du budget général, toutes les années",
            mart.rows,
            (FLOWS,),
        ),
    )
