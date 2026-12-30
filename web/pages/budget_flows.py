"""The flows of the State budget on « Recettes et solde budgétaire »: their chart and its words.

The section « D’où vient l’argent et où il va » holds the chart, then a fold with its table and a
fold with the words that they use, so that a reader meets the chart first.

It draws one year of the mart `budget_flows` (`projects/public_finance/budget_flows.py`): every
inflow goes to the budget général and every outflow leaves it. The mart names a flow by its kind and
by the labels of the source; the French names, the order, the colours, the texts and the table are
here, and `web.flow_chart` draws the bands.

`tests/test_page_budget_flows.py` checks the kinds, the reasons and the labels against the builder.
"""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any, NamedTuple

import pandas as pd

from core.publish.mart import Mart
from web.amounts import in_md, md
from web.charts import Concept, chart
from web.flow_chart import THINNEST_END, drawn_true_from, flow_chart
from web.flow_layout import Flow
from web.layout import section_id
from web.model import (
    Block,
    Chart,
    Cite,
    Column,
    Download,
    Filter,
    Fold,
    KeyItem,
    MartRef,
    Option,
    Paragraph,
    Reading,
    Row,
    Select,
    Table,
)
from web.readings import ranking
from web.state_budget import FONDS_EXPLAINED, GENERAL_BUDGET, MISSION_NAMES
from web.typography import list_of, number, period

FLOWS = MartRef(
    "finance",
    "budget_flows",
    ("year", "from_label", "to_label", "flow_kind", "amount_eur", "reason", "gap_eur"),
)
FLOW_SOURCES = ("DGFiP", "Direction du budget")
"""Who publishes the revenue and the balances, then the spending by mission."""
BUDGET = "Budget général"
OTHERS = "Autres missions"
DEFINITIONS_ID = section_id("Les mots du graphique des entrées et des sorties")
"""The id of the fold of the words: a section of that heading held them before."""
ANNEX_BALANCE_FROM = 2017
"""The first year in which the source gives a balance of the annex budgets: it gives 0 before
(`state_monthly`, line « Solde des Budgets annexes », December 2013 to December 2016)."""
OWN_BAND_FROM = 10
"""The amount, in billions of euros, that gives a mission a band of its own when it reaches it in
one year of the mart, in each year in which it spent something. The 15 missions that do are the
ones whose names fit beside the trunk; one list for all the years keeps the order and the names when
the reader changes the year."""

FLOW_NAMES = {
    **MISSION_NAMES,
    "Tax refunds and relief": "Remboursements et dégrèvements d’impôts locaux",
}
"""The names of the missions in the chart, which leaves out the refunds of State taxes that the
mission « Remboursements et dégrèvements » also holds."""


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
        "Prélèvement sur les recettes au profit des collectivités territoriales", "revenue"
    ),
    "PSR au profit de l'Union européenne": Name(
        "Prélèvement sur les recettes au profit de l’Union européenne", "revenue"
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
    """Return the mission families that have a band of their own, the largest over the years first.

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

    Raises:
        ValueError: If a flow of the mart has no name here, so that no amount is lost in silence.
    """
    into = rows["to_label"] == BUDGET
    inflows = rows[into].set_index("flow_kind")["amount_eur"].to_dict()
    outflows = rows[~into]
    balances = outflows.set_index("flow_kind")["amount_eur"].to_dict()
    levies = outflows.set_index("to_label")["amount_eur"].to_dict()
    missions = outflows[outflows["flow_kind"] == "mission_family"]
    amounts = missions.set_index("to_label")["amount_eur"].sort_values(ascending=False).to_dict()
    others = tuple((FLOW_NAMES[str(f)], v) for f, v in amounts.items() if f not in named)
    together = Line(Name(OTHERS, "spending"), sum(v for _, v in others), False, others)
    lines = [
        *(Line(name, inflows[kind], True) for kind, name in INFLOWS.items() if kind in inflows),
        *(
            Line(Name(FLOW_NAMES[family], "spending"), amounts[family], False)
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
    if sum(line.amount for line in lines) != rows["amount_eur"].sum():
        raise ValueError(f"budget_flows, {rows['year'].iloc[0]}: a flow has no name in the page")
    return lines


def in_billions(amount: Any) -> str:
    """Return an amount with its unit, with a second decimal under 0.1 billion."""
    return in_md(amount, 1 if float(amount) >= 1e8 else 2)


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


def year_reading(year: int, lines: list[Line]) -> Reading:
    """Return the total of a year, the same on the two sides, and the largest flow of each side."""
    inflows, outflows = (
        [(line.name.text, line.amount) for line in lines if line.inflow == side]
        for side in (True, False)
    )
    return ranking(
        f"en {year}",
        ("total des entrées, égal à celui des sorties", sum(amount for _, amount in inflows)),
        {"entrée la plus grande": inflows, "sortie la plus grande": outflows},
        in_billions,
    )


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
        caption="Entrées et sorties du budget général de l’État, en millions d’euros",
    )


def beyond_net_spending(year: int, lines: list[Line], net_spending: Any) -> str:
    """Return why the total of a year is above the net spending of the budget général, or "".

    The site gives the net spending under the same name as the node, so a reader can compare the
    two. The sentence is there only when the outflows that it names are the whole difference.

    Args:
        year: The year of the lines.
        lines: The flows of the year.
        net_spending: The net spending of the year in the source, in euros.
    """
    total = sum(line.amount for line in lines if line.inflow)
    others = [line for line in lines if not line.inflow and line.name.tone != "spending"]
    gap = float(total) - float(net_spending) - float(sum(line.amount for line in others))
    # Half of the last digit that the sentence shows.
    if not others or abs(gap) >= 0.05e9:
        return ""
    levies = {name.text for name in LEVIES.values()}
    balances = [line.name.text for line in others if line.name.text not in levies]
    named = [
        *(["les prélèvements sur les recettes"] if len(balances) < len(others) else []),
        *(f"{'l’' if text[0] == 'E' else 'le '}{text[0].lower()}{text[1:]}" for text in balances),
    ]
    return (
        f"Le total de {year}, {md(total)} Md€, dépasse les dépenses nettes du budget général "
        f"({md(net_spending)} Md€), parce qu’il compte aussi {list_of(named)}. "
    )


def two_net_revenues(
    flows: pd.DataFrame, net_revenue: pd.DataFrame, revenue: Chart
) -> tuple[Block, ...]:
    """Return why the revenue of the chart is above the net revenue of the page in some years.

    Args:
        flows: The rows of the mart of the flows.
        net_revenue: The net revenue of each year in the source, `year` and `executed_eur`.
        revenue: The chart of the net revenue.
    """
    ours = flows[flows["flow_kind"].isin(["tax_revenue", "non_tax_revenue"])]
    here = ours.groupby("year", as_index=False)["amount_eur"].sum()
    both = here.merge(net_revenue, on="year").sort_values("year")
    gap = both["amount_eur"].astype(float) - both["executed_eur"].astype(float)
    # The amounts come from lines of one file, so a gap is a real one from the first euro.
    apart = both[gap.abs() >= 1]
    if apart.empty:
        return ()
    last = apart.iloc[-1]
    years = [int(year) for year in apart["year"]]
    equal = both[both["year"] > last["year"]]
    after = (
        f" À partir de {equal.iloc[0]['year']}, les deux montants sont égaux." if len(equal) else ""
    )
    return (
        Paragraph(
            f"En {last['year']}, les impôts et taxes et les recettes non fiscales de ce graphique "
            f"font ensemble {md(last['amount_eur'])} Md€, contre {md(last['executed_eur'])} Md€ de "
            "recettes nettes dans le ",
            Cite(revenue),
            f". {period(years)}, la source a déjà retiré des recettes les remboursements d’impôts "
            f"locaux, soit {md(gap[last.name])} Md€ en {last['year']} ; ici, nous les y remettons, "
            f"parce qu’ils sont aussi dans les sorties.{after}",
        ),
    )


def flows_part(
    mart: Mart,
    net_revenue: pd.DataFrame | None,
    net_spending: Mapping[int, Any],
    revenue: Chart | None,
) -> tuple[Select, tuple[Block, ...]]:
    """Return the control of the year and the blocks of the section.

    The text before the chart is short, so that a reader on a phone meets the chart soon.

    Args:
        mart: The mart of the flows.
        net_revenue: The net revenue of each year in the source, or `None` when it is not published.
        net_spending: The net spending of the budget général by year, for the years that have it.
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
    last = max(years)
    year = Select("flow_year", "Année du graphique", options, chosen=last)
    flows = {
        y: [
            Flow(
                line.name.text,
                in_billions(line.amount),
                float(line.amount) / 1e9,
                line.inflow,
                line.name.tone,
            )
            for line in lines
        ]
        for y, lines in years.items()
    }
    totals = {y: sum(line.amount for line in lines if line.inflow) for y, lines in years.items()}
    table = table_of(years, messages)
    picture = chart(
        "flux-du-budget",
        "D’où vient l’argent du budget général de l’État et où il va, en une année",
        flow_chart(
            flows,
            {y: ("Budget", "général", f"en {y}", in_md(total)) for y, total in totals.items()},
            {
                y: (f"Entrées en {y} : {in_md(total)}", f"Sorties en {y} : {in_md(total)}")
                for y, total in totals.items()
            },
            messages,
            year,
        ),
        (year,),
        table,
        system=GENERAL_BUDGET,
        sources=FLOW_SOURCES,
        readings=tuple(
            replace(
                year_reading(y, years[y]) if y in years else Reading(messages[y]),
                keys={year.name: y},
            )
            for y in sorted({*years, *messages})
        ),
        key=(
            KeyItem("Recettes, et leur part reversée", "revenue", "outturn"),
            KeyItem("Déficits et excédents", "balance", "outturn"),
            KeyItem("Dépenses, par mission", "spending", "outturn"),
        ),
        file="flux-du-budget",
        note=how_to_read(*drawn_true_from(flows)),
    )
    beyond = (
        beyond_net_spending(last, years[last], net_spending[last]) if last in net_spending else ""
    )
    compared = (
        ()
        if net_revenue is None or revenue is None
        else two_net_revenues(rows, net_revenue, revenue)
    )
    return year, (
        Paragraph(
            "Une année du budget général, le budget principal de l’État : d’où vient l’argent, "
            "puis où il va. L’ensemble des recettes du budget général paie l’ensemble de ses "
            "dépenses : aucun impôt n’y est réservé à une mission."
        ),
        picture,
        Fold("Le tableau, avec chaque mission", (table,)),
        Fold(
            "Les mots de ce graphique",
            (*definitions(len(named)), Paragraph(beyond + two_files(years)), *compared),
            id=DEFINITIONS_ID,
        ),
    )


def how_to_read(beside_trunk: float, in_lists: float) -> str:
    """Return how to read the bands, and which ones are larger than their amount.

    Args:
        beside_trunk: The least amount whose band has its true height, in billions of euros.
        in_lists: The same for a bar of the lists of a narrow screen.
    """
    return (
        "Plus une bande est grande, plus le montant est grand ; l’échelle est la même chaque "
        "année. Un déficit est du côté des entrées : c’est ce qui manquait pour payer toutes les "
        "dépenses. L’État le couvre en empruntant ou en puisant dans sa trésorerie ; ce n’est pas "
        f"une recette. Le bout d’une bande a au moins {THINNEST_END} pixels : un montant de moins "
        f"de {number(beside_trunk, 0)} Md€ environ ({number(in_lists, 0)} Md€ sur un petit écran) "
        "est dessiné plus grand, pour rester visible."
    )


def definitions(own: int) -> tuple[Paragraph, ...]:
    """Return what each band holds that its name does not say, and what the chart does not say.

    Args:
        own: The number of missions that have a band of their own.
    """
    return (
        Paragraph(
            "Les montants sont ceux du budget exécuté, c’est-à-dire ce que l’État a encaissé et "
            "dépensé dans l’année, en euros de cette année-là, sans correction de la hausse des "
            "prix. Aucune ligne ne relie une entrée à une sortie : le graphique ne montre pas "
            "quelle entrée paie quelle sortie."
        ),
        Paragraph(
            "Une mission est un ensemble de dépenses que le Parlement vote pour une même "
            f"politique. Les {own} missions qui ont dépensé au moins {OWN_BAND_FROM} Md€ dans une "
            "des années du graphique ont leur propre bande, même les années où elles ont dépensé "
            "moins, sauf si elles n’ont rien dépensé dans l’année. Elles ont le même ordre chaque "
            "année, celui de leur dépense totale sur toutes les années du graphique, de la plus "
            "grande à la plus petite. La bande "
            f"« {OTHERS} » réunit les autres missions, que le tableau donne une par une. Chaque "
            "mission porte son nom le plus récent, et des missions réunies depuis forment une "
            "seule bande dans toutes les années."
        ),
        Paragraph(
            "Parmi les entrées, les impôts et taxes sont les recettes fiscales, et les recettes "
            "non fiscales sont ce que l’État reçoit hors impôts, par exemple des dividendes et des "
            f"amendes. Les {FONDS_EXPLAINED} sont à part, parce que la source ne les compte pas "
            "dans les recettes nettes. La loi les réserve à certaines dépenses : c’est une "
            "exception à la règle selon laquelle l’ensemble des recettes paie l’ensemble des "
            "dépenses."
        ),
        Paragraph(
            "Parmi les sorties, la mission "
            f"« {MISSION_NAMES['State financial commitments']} » paie surtout "
            "les intérêts de la dette de l’État. Les prélèvements sur les recettes sont l’argent "
            "que l’État encaisse et reverse aux collectivités territoriales et à l’Union "
            "européenne : ce ne sont pas des dépenses de l’État, et ils ont la même couleur que "
            "les recettes."
        ),
        Paragraph(
            "Les impôts de l’État qui ont été remboursés ou annulés ne sont ni dans les impôts et "
            "taxes, ni dans les dépenses. De la mission « Remboursements et dégrèvements », le "
            "graphique ne garde donc que les remboursements et dégrèvements d’impôts locaux, qui "
            "sont chaque année dans les dépenses : l’État y prend à sa charge des impôts locaux "
            "que des contribuables n’ont pas à payer, ou n’ont pas payés."
        ),
        Paragraph(
            "Les comptes spéciaux et les budgets annexes ont leurs propres recettes et leurs "
            "propres dépenses. Le graphique n’en montre que le solde, qui compte dans le déficit "
            "budgétaire de l’État : un excédent est une entrée, un déficit est une sortie. Avant "
            f"{ANNEX_BALANCE_FROM}, la source donne 0 pour le solde des budgets annexes."
        ),
    )


def two_files(years: Mapping[int, list[Line]]) -> str:
    """Return why the two totals of a year differ in the table, with the largest gap."""
    gaps = {
        year: abs(sum(line.amount if line.inflow else -line.amount for line in lines))
        for year, lines in years.items()
    }
    widest = max(gaps, key=lambda year: gaps[year])
    return (
        "Les entrées et les sorties viennent de deux fichiers : dans le tableau, leurs totaux "
        f"diffèrent d’au plus {number(gaps[widest] / 10**6, 1)} millions d’euros, en {widest}."
    )


def flow_downloads(mart: Mart, year: Select) -> tuple[Download, ...]:
    """Return the files of the section: the flows of the chosen year, and of all the years."""
    return (
        Download(
            "flux-du-budget",
            "Flux du budget général, année choisie",
            mart.rows,
            (FLOWS,),
            (Filter(year, column="year"),),
        ),
        Download(
            "flux-du-budget-toutes-annees",
            "Flux du budget général, toutes les années",
            mart.rows,
            (FLOWS,),
        ),
    )
