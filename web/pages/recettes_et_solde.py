"""The page « Recettes et solde »: what the State collected, and its budget balance.

Each part reads its own mart of the dataset `finance` (`projects/public_finance/revenue_balance.py`)
and says what the figure is not: the revenue holds neither the levies on revenue nor the fonds de
concours, and the balance is not net revenue minus net spending. A mart that is not published
leaves its part with a message and the rest of the page standing.

The values of `no_gap_reason` and the labels of the lines are the ones that the marts publish, so
`tests/test_page_recettes_et_solde.py` checks them against the builder of the marts.
"""

from collections.abc import Callable
from typing import Any

import altair as alt
import pandas as pd
from altair.typing import ChartType

from core.publish.mart import Mart
from web.charts import chart, chosen, fill, look
from web.marts import mart_blocks, none_if_missing
from web.model import (
    Block,
    Chart,
    Cite,
    Column,
    Content,
    Download,
    Fact,
    Filter,
    KeyFigure,
    KeyPoint,
    MartRef,
    Marts,
    MethodPage,
    Option,
    Page,
    Paragraph,
    Question,
    Row,
    Section,
    Select,
    Table,
)
from web.typography import MONTHS, number

DATASET = "finance"
CHECK = MartRef(
    DATASET,
    "legislative_totals_check",
    (
        "year",
        "legislative_text",
        "total_label",
        "total_eur",
        "lines_sum_eur",
        "gap_eur",
        "is_marked",
    ),
)
REVENUE = MartRef(
    DATASET,
    "revenue_vote_execution",
    ("year", "line_label", "voted_eur", "executed_eur", "gap_eur", "gap_pct", "no_gap_reason"),
)
SECTIONS = MartRef(
    DATASET,
    "revenue_sections_vote_execution",
    (
        "year",
        "hierarchy_level",
        "category",
        "line_label",
        "voted_eur",
        "collected_eur",
        "gap_eur",
        "gap_pct",
        "no_gap_reason",
    ),
)
BALANCE_YEARS = MartRef(
    DATASET, "budget_balance_years", ("year", "voted_eur", "executed_eur", "gap_eur")
)
BALANCE_MONTHS = MartRef(
    DATASET,
    "budget_balance_months",
    ("year", "month", "balance_from_january_eur", "balance_of_month_eur"),
)

QUESTION = Question("Qu’est-ce que l’État a encaissé, et que manquait-il à la fin de l’année ?")
WORLD = "comptabilité budgétaire de l’État"
NET_REVENUE = "Total recettes nettes du budget général"
FONDS = "Fonds de concours et attribution de produits"
TAX_TOTAL = "Total recettes fiscales"
BREAK_YEAR = 2023
VOTED_NAME = "Budget voté"
EXECUTED_NAME = "Encaissé"
BALANCE_EXECUTED_NAME = "Exécuté"
SHORT_MONTHS = (
    "janv.",
    "févr.",
    "mars",
    "avr.",
    "mai",
    "juin",
    "juil.",
    "août",
    "sept.",
    "oct.",
    "nov.",
    "déc.",
)
REASON_FONDS_TOTAL = "fonds_de_concours_total_only"
REASON_LINE_18 = "line_18_voted_not_in_file"
REASON_NO_FORECAST = "finance_law_gave_no_forecast"
TEXT_NAMES = {
    "LFI": "budget voté",
    "Exécution": "budget exécuté",
    "Dernière LFR/LFG": "dernière loi rectificative ou de gestion",
}
TOTAL_NAMES = {
    "Total dépenses nettes du budget général": "dépenses nettes du budget général",
    "Total prélèvements sur recettes": "prélèvements sur les recettes",
    "Total recettes fiscales": "recettes fiscales",
}
FONDS_EXPLAINED = "fonds de concours (argent versé à l’État pour un usage précis)"
LEVEL_TOTAL = 4


def billions(value: Any) -> float | None:
    """Return an amount of euros in billions, or `None` when the mart gives no value."""
    value = none_if_missing(value)
    return None if value is None else float(value) / 1e9


def styled(properties: dict[str, str]) -> dict[str, Any]:
    """Return the properties of a look as `dict[str, Any]`, which the mark methods of Altair accept.

    `web.chart_look` types them as `dict[str, str]`, and the stubs of Altair refuse that type for
    every keyword of a mark.
    """
    return dict(properties)


def md(value: Any, decimals: int = 1) -> str:
    """Return an amount of euros as a number of billions, for a sentence."""
    return number(float(value) / 1e9, decimals)


def more_or_less(value: Any) -> str:
    """Return « de plus » for a gap of 0 or more and « de moins » for a negative one."""
    return "de plus" if float(value) >= 0 else "de moins"


def signed(value: Any) -> str:
    """Return a balance in words: « un déficit de 124,2 Md€ », « un excédent de … » or « nul »."""
    if float(value) == 0:
        return "un solde nul"
    word = "un déficit" if float(value) < 0 else "un excédent"
    return f"{word} de {md(abs(float(value)))} Md€"


def balance_meaning(balance: float) -> str:
    """Return what a balance is, in words, for the sentence of the key figure."""
    if balance < 0:
        return "un déficit : ce montant manquait pour couvrir ses dépenses"
    if balance > 0:
        return "un excédent : ce montant restait une fois ses dépenses couvertes"
    return "un solde nul"


def five_years(years: list[int]) -> list[int]:
    """Return up to five of the years, with both ends, so that the labels fit at 390 px."""
    if len(years) <= 5:
        return years
    return sorted({years[round(index * (len(years) - 1) / 4)] for index in range(5)})


def low_and_high(rows: pd.DataFrame, column: str) -> tuple[dict[Any, Any], dict[Any, Any]]:
    """Return the rows with the lowest and the highest amount of a column, by year."""
    kept = rows.dropna(subset=[column]).sort_values("year").to_dict("records")
    return min(kept, key=lambda r: float(r[column])), max(kept, key=lambda r: float(r[column]))


def run(
    marts: Marts, ref: MartRef, make: Callable[[Mart], tuple[Any, tuple[Block, ...]]]
) -> tuple[Any, tuple[Block, ...]]:
    """Return what `make` gives for the mart (the exhibit to cite, the blocks), or a message.

    The exhibit is `None` while the mart is not published: a key point that cites it is then left
    out.
    """
    cited: list[Any] = []

    def blocks(mart: Mart) -> tuple[Block, ...]:
        exhibit, blocks_ = make(mart)
        cited.append(exhibit)
        return blocks_

    found = mart_blocks(marts, blocks, ref)
    return (cited[0] if cited else None), found


def stage_bars(
    rows: pd.DataFrame, concept: Any, names: tuple[str, str], voted: str, other: str
) -> ChartType:
    """Return the bars of a year: the voted amount in outline next to the other one, filled.

    Args:
        rows: One row for each year, with `year` and the two amounts in euros.
        concept: The concept of the look of the chart (`web.chart_look`).
        names: The names of the two stages, voted first, which the table of the chart repeats.
        voted: The column of the voted amount.
        other: The column of the executed or collected amount.
    """
    long = pd.concat(
        [
            pd.DataFrame(
                {
                    "year": rows["year"].astype(int),
                    "stage": name,
                    "amount": [billions(value) for value in rows[column]],
                }
            ).dropna(subset=["amount"])
            for column, name in ((voted, names[0]), (other, names[1]))
        ],
        ignore_index=True,
    )
    encodings: dict[str, Any] = {
        "x": alt.X(
            "year:O",
            title="Année",
            axis=alt.Axis(labelAngle=0, values=five_years(sorted(long["year"].unique().tolist()))),
        ),
        "xOffset": alt.XOffset("stage:N", sort=list(names), title="Étape"),
        "y": alt.Y("amount:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
    }
    outline = alt.Chart(long[long.stage == names[0]]).mark_bar(**styled(fill(concept, "voted")))
    plain = alt.Chart(long[long.stage == names[1]]).mark_bar(**styled(fill(concept)))
    return alt.layer(outline.encode(**encodings), plain.encode(**encodings))


def revenue_part(mart: Mart) -> tuple[Chart, tuple[Block, ...]]:
    """Return the net revenue of each year, voted and collected, with its break and the fonds."""
    rows = mart.rows
    net = rows[rows.line_label == NET_REVENUE].sort_values("year").to_dict("records")
    bars = stage_bars(
        pd.DataFrame(net), "revenue", (VOTED_NAME, EXECUTED_NAME), "voted_eur", "executed_eur"
    )
    # bandPosition 0 puts the rule at the start of the band of the year, between 2022 and 2023.
    rupture = (
        alt.Chart(pd.DataFrame({"year": [BREAK_YEAR]}))
        .mark_rule()
        .encode(x=alt.X("year:O", bandPosition=0))
    )
    table = Table(
        "Année",
        (
            Column("Encaissé (Md€)", 1),
            Column("Budget voté (Md€)", 1),
            Column("Écart : encaissé moins voté (Md€)", 1),
            Column("Impôts locaux déduits"),
        ),
        tuple(
            Row(
                str(r["year"]),
                (
                    billions(r["executed_eur"]),
                    billions(r["voted_eur"]),
                    billions(r["gap_eur"]),
                    "oui" if r["year"] < BREAK_YEAR else "non",
                ),
            )
            for r in net
        ),
    )
    title = (
        "Recettes nettes de l’État par année : budget voté (contour) et encaissé (plein), "
        f"{WORLD}. Le trait vertical marque la rupture de {BREAK_YEAR}"
    )
    drawn = chart("recettes", title, alt.layer(bars, rupture, width="container"), (), table)
    blocks: list[Block] = [
        Paragraph(
            "Les recettes nettes de l’État sont ses recettes fiscales et non fiscales, après "
            "les remboursements et dégrèvements d’impôts de l’État. Elles ne comptent ni les "
            "prélèvements sur les recettes au profit des collectivités territoriales et de "
            f"l’Union européenne, ni les {FONDS_EXPLAINED}. Le budget voté est la prévision de "
            "la loi de finances initiale ; l’encaissé est ce que l’État a reçu. Sur le graphique, "
            "le contour est le budget voté et le plein est l’encaissé."
        ),
        Paragraph(
            "Rupture de série. Jusqu’en 2022, les recettes nettes sont aussi diminuées des "
            "remboursements et dégrèvements d’impôts locaux ; depuis 2023, elles ne le sont "
            "plus, selon la source. Comparer 2022 et 2023 traverse donc un changement de "
            "mesure, que le trait vertical du graphique et la dernière colonne du tableau "
            "marquent."
        ),
        drawn,
        *fonds_blocks(rows),
    ]
    return drawn, tuple(blocks)


def years_named(years: pd.Series) -> str:
    """Return « En 2022 » for one year and « De 2013 à 2023 » for several."""
    first, last = int(years.min()), int(years.max())
    return f"En {first}" if first == last else f"De {first} à {last}"


def fonds_blocks(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Return the table of the fonds de concours of each year, and why some years have no gap."""
    fonds = rows[rows.line_label == FONDS].sort_values("year")
    if fonds.empty:
        return ()
    table = Table(
        "Année",
        (
            Column("Encaissé (Md€)", 2),
            Column("Budget voté (Md€)", 2),
            Column("Écart : encaissé moins voté (Md€)", 2),
        ),
        tuple(
            Row(
                str(r["year"]),
                (
                    billions(r["executed_eur"]),
                    None if r["no_gap_reason"] == REASON_NO_FORECAST else billions(r["voted_eur"]),
                    billions(r["gap_eur"]),
                ),
            )
            for r in fonds.to_dict("records")
        ),
        caption=f"Fonds de concours et attribution de produits, par année, {WORLD}",
    )
    silent = fonds[fonds.no_gap_reason == REASON_NO_FORECAST]["year"]
    if silent.empty:
        return (table,)
    return (
        table,
        Paragraph(
            f"{years_named(silent)}, la loi de finances initiale ne donne aucune "
            "prévision pour les fonds de concours : la case « pas de valeur » du budget voté "
            "veut dire qu’il n’y a pas de prévision, pas que le budget voté en prévoyait zéro. "
            "Sans prévision, il n’y a pas d’écart non plus."
        ),
    )


def sections_part(mart: Mart) -> tuple[Table, tuple[Block, ...]]:
    """Return the sections of the latest year with both stages, and why some have no gap."""
    rows = mart.rows
    year = int(rows["year"].max())
    shown = rows[rows["year"] == year].sort_values("hierarchy_level", kind="stable")
    records = shown.to_dict("records")
    table = Table(
        "Ligne",
        (
            Column("Encaissé (Md€)", 2),
            Column("Budget voté (Md€)", 2),
            Column("Écart : encaissé moins voté (Md€)", 2),
            Column("Écart (% du budget voté)", 1),
        ),
        tuple(
            Row(
                r["line_label"],
                (
                    billions(r["collected_eur"]),
                    billions(r["voted_eur"]),
                    billions(r["gap_eur"]),
                    none_if_missing(r["gap_pct"]),
                ),
                total=r["hierarchy_level"] == LEVEL_TOTAL,
            )
            for r in records
        ),
        caption=f"Recettes de {year}, ligne par ligne, budget voté et encaissé, {WORLD}",
    )
    reasons = set(rows["no_gap_reason"].dropna())
    blocks: list[Block] = [
        Paragraph(
            "Les libellés des lignes sont ceux de la source, que nous ne corrigeons pas. Les "
            "prélèvements sur les recettes sont négatifs dans ce tableau, comme dans la "
            "source. Les lignes de la fin, sous un double trait, sont les totaux de chaque "
            "catégorie."
        )
    ]
    if REASON_LINE_18 in reasons:
        blocks.append(
            Paragraph(
                "Pas d’écart sur la ligne 17, sur la ligne qui la suit dans la source et sur le "
                "total des recettes fiscales : la source donne la ligne 18 (autres "
                "remboursements et dégrèvements d’impôts d’État) dans une ligne à part, qu’elle "
                "range sous le libellé « 17 - … (total) (total) », celui d’un second total de "
                "la section 17, avec un budget voté de zéro. Le budget voté de la section 17 et du "
                "total est donc plus haut que celui de la loi de finances, et ces lignes ne se "
                "comparent pas à l’encaissé."
            )
        )
    if REASON_FONDS_TOTAL in reasons:
        blocks.append(
            Paragraph(
                f"Pas d’écart non plus sur les lignes des {FONDS_EXPLAINED} : la source range "
                "leur budget voté sur une ligne dont le libellé est celui des prélèvements sur "
                "les recettes de l’État, « Prélèvements sur les recettes de l’État (total) », "
                "et leur encaissé sur les lignes 51 et 55. Seuls les totaux se comparent, sur "
                "la ligne de total des fonds de concours."
            )
        )
    blocks.append(table)
    return table, tuple(blocks)


def check_part(mart: Mart) -> tuple[Table | None, tuple[Block, ...]]:
    """Return the totals whose lines do not add up, and how many totals the source lets us check."""
    rows = mart.rows
    detailed = int(rows["lines_sum_eur"].notna().sum())
    intro = Paragraph(
        "Les lois de finances et leurs comptes donnent des totaux et leurs lignes. Pour "
        f"{detailed} totaux sur {len(rows)}, la source donne les lignes : nous les additionnons et "
        "nous comparons la somme au total publié. Pour les autres, la source ne donne pas toutes "
        "les lignes : il n’y a pas de somme, donc pas de comparaison."
    )
    marked = rows[rows["is_marked"]].sort_values(["year", "legislative_text", "total_label"])
    if marked.empty:
        return None, (
            intro,
            Paragraph("Chaque somme additionnée retombe sur son total, à un euro près."),
        )
    table = Table(
        "Total",
        (
            Column("Total publié (Md€)", 2),
            Column("Somme des lignes (Md€)", 2),
            Column("Écart : somme moins total (Md€)", 2),
        ),
        tuple(
            Row(
                f"{r['year']}, {TEXT_NAMES.get(r['legislative_text'], r['legislative_text'])} : "
                f"{TOTAL_NAMES.get(r['total_label'], r['total_label'])}",
                (billions(r["total_eur"]), billions(r["lines_sum_eur"]), billions(r["gap_eur"])),
            )
            for r in marked.to_dict("records")
        ),
        caption="Totaux dont la somme des lignes ne retombe pas sur le total publié",
    )
    small, large = low_and_high(marked.assign(size=marked["gap_eur"].abs()), "size")
    reason = Paragraph(
        f"Pour {len(marked)} totaux, la somme des lignes s’écarte du total publié de plus d’un "
        f"euro : l’écart est de {md(abs(float(small['gap_eur'])), 2)} Md€ au plus petit "
        f"({small['year']}) et de {md(abs(float(large['gap_eur'])), 2)} Md€ au plus grand "
        f"({large['year']}). Nous montrons les deux nombres tels que la source les publie, sans "
        "choisir lequel est juste et sans en chercher la cause."
    )
    return table, (intro, reason, table)


def balance_years_part(mart: Mart) -> tuple[Chart, tuple[Block, ...]]:
    """Return the balance of each year, voted and executed, with what it holds."""
    rows = mart.rows.sort_values("year")
    bars = stage_bars(
        rows, "balance", (VOTED_NAME, BALANCE_EXECUTED_NAME), "voted_eur", "executed_eur"
    )
    table = Table(
        "Année",
        (
            Column("Exécuté (Md€)", 1),
            Column("Budget voté (Md€)", 1),
            Column("Écart : exécuté moins voté (Md€)", 1),
        ),
        tuple(
            Row(
                str(r["year"]),
                (billions(r["executed_eur"]), billions(r["voted_eur"]), billions(r["gap_eur"])),
            )
            for r in rows.to_dict("records")
        ),
    )
    title = (
        "Solde budgétaire de l’État par année : budget voté (contour) et exécuté (plein), "
        f"{WORLD}, négatif pour un déficit"
    )
    drawn = chart("solde-annuel", title, bars.properties(width="container"), (), table)
    return drawn, (
        Paragraph(
            "Le solde budgétaire de l’État est négatif quand l’État a dépensé plus qu’il n’a "
            "encaissé : c’est un déficit. Ce n’est pas les recettes nettes moins les dépenses "
            "nettes du budget général : il compte aussi les comptes spéciaux et les budgets "
            "annexes, que les recettes nettes de la partie précédente ne comptent pas. Les "
            "comptes spéciaux sont des comptes à part, dont les recettes servent un usage précis "
            "ou qui font des prêts ; les budgets annexes sont les budgets à part de certains "
            "services de l’État. Sur le graphique, le contour est le budget voté et le plein "
            "est l’exécuté."
        ),
        drawn,
    )


def month_rows(mart: Mart) -> pd.DataFrame:
    """Return the monthly balances in billions, one row for each year and month."""
    rows = mart.rows.sort_values(["year", "month"]).reset_index(drop=True)
    return pd.DataFrame(
        {
            "year": rows["year"].astype(int),
            "month": rows["month"].astype(int),
            "name": [SHORT_MONTHS[m - 1] for m in rows["month"]],
            "from_january": [billions(v) for v in rows["balance_from_january_eur"]],
            "of_month": [billions(v) for v in rows["balance_of_month_eur"]],
        }
    )


def year_control(mart: Mart) -> Select:
    """Return the control of the year of the monthly charts, on the latest year."""
    years = sorted({int(year) for year in mart.rows["year"]})
    return Select("year", "Année", tuple(Option(y, str(y)) for y in years), chosen=years[-1])


def month_table(drawn: pd.DataFrame, column: str, header: str) -> Table:
    """Return the table of one monthly series: the last published month of each year.

    A table of every month is 166 rows, twice, and makes a page of 25,000 px on a phone; the CSV
    file of the page gives every month.
    """
    last = drawn.sort_values(["year", "month"]).groupby("year").tail(1)
    return Table(
        "Dernier mois publié de l’année",
        (Column(header, 1),),
        tuple(
            Row(f"{MONTHS[r['month'] - 1]} {r['year']}", (r[column],))
            for r in last.to_dict("records")
        ),
    )


def months_part(mart: Mart) -> tuple[tuple[Chart, Select], tuple[Block, ...]]:
    """Return the two monthly charts, the total from January and the flow of each month.

    Returns:
        The first chart and the control of the year that both read, then the blocks.
    """
    drawn = month_rows(mart)
    year = year_control(mart)
    x = alt.X("name:O", title="Mois", scale=alt.Scale(domain=list(SHORT_MONTHS)))
    total_line = (
        alt.Chart(drawn, width="container")
        .mark_line(**styled(look("balance")))
        .encode(
            x=x,
            y=alt.Y("from_january:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
        )
        .transform_filter(alt.datum.year == chosen(year))
    )
    flow_bars = (
        alt.Chart(drawn, width="container")
        .mark_bar(**styled(fill("balance")))
        .encode(
            x=x,
            y=alt.Y("of_month:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
        )
        .transform_filter(alt.datum.year == chosen(year))
    )
    total = chart(
        "solde-depuis-janvier",
        f"Solde budgétaire de l’État, total depuis le 1er janvier, mois par mois, {WORLD}",
        total_line,
        (year,),
        month_table(drawn, "from_january", "Total depuis le 1er janvier (Md€)"),
    )
    flow = chart(
        "solde-du-mois",
        f"Solde budgétaire de l’État de chaque mois pris seul, {WORLD}",
        flow_bars,
        (year,),
        month_table(drawn, "of_month", "Solde du mois seul (Md€)"),
    )
    last = drawn.iloc[-1]
    blocks: list[Block] = [
        Paragraph(
            "Deux séries, à ne pas mélanger. Le total depuis le 1er janvier s’accumule : "
            "celui de décembre est le solde de l’année. Le solde d’un mois est celui de ce "
            "mois seul : les douze mois s’additionnent au total de décembre, mais deux totaux "
            "depuis janvier ne s’additionnent pas. Sous chaque graphique, le tableau donne le "
            "dernier mois publié de chaque année ; le fichier CSV « Solde budgétaire de chaque "
            "mois » les donne tous."
        ),
        total,
        flow,
    ]
    if last["month"] < len(MONTHS):
        blocks.append(
            Paragraph(
                f"L’année {last['year']} n’est pas finie : le dernier mois publié est "
                f"{MONTHS[last['month'] - 1]}, et les graphiques s’arrêtent là."
            )
        )
    return (total, year), tuple(blocks)


def downloads(marts: Marts, year: Select | None) -> tuple[Download, ...]:
    """Return one file for each published mart that the page reads."""
    made = []
    for name, title, ref in (
        ("totaux-verifies", "Totaux de la loi de finances et somme de leurs lignes", CHECK),
        ("recettes", "Recettes de chaque année, budget voté et encaissé", REVENUE),
        ("recettes-par-ligne", "Recettes par ligne, budget voté et encaissé", SECTIONS),
        ("solde-annuel", "Solde budgétaire de chaque année", BALANCE_YEARS),
    ):
        if (mart := marts[ref]) is not None:
            made.append(Download(name, title, mart.rows, (ref,)))
    if (months := marts[BALANCE_MONTHS]) is not None and year is not None:
        made.append(
            Download(
                "solde-mensuel",
                "Solde budgétaire de chaque mois",
                months.rows,
                (BALANCE_MONTHS,),
                (Filter(year),),
            )
        )
    return tuple(made)


def latest_with(rows: pd.DataFrame, *columns: str) -> dict[Any, Any] | None:
    """Return the latest row that has a value in each column, or `None`."""
    kept = rows.dropna(subset=list(columns)).sort_values("year")
    return None if kept.empty else kept.to_dict("records")[-1]


def revenue_range(rows: pd.DataFrame) -> str:
    """Return the lowest and highest net revenue since the break, or "" for fewer than 2 years."""
    since = rows[rows["year"] >= BREAK_YEAR].dropna(subset=["executed_eur"])
    if len(since) < 2:
        return ""
    low, high = low_and_high(since, "executed_eur")
    return (
        f" Depuis {int(since['year'].min())}, première année de la mesure actuelle des recettes "
        f"nettes, le plus bas est {md(low['executed_eur'])} Md€ en {low['year']} et le plus haut "
        f"{md(high['executed_eur'])} Md€ en {high['year']}."
    )


def balance_range(rows: pd.DataFrame) -> str:
    """Return the lowest and the highest executed balance of the series, with their years."""
    kept = rows.dropna(subset=["executed_eur"])
    if len(kept) < 2:
        return ""
    low, high = low_and_high(kept, "executed_eur")
    return (
        f" Depuis {int(kept['year'].min())}, le solde le plus bas est "
        f"{signed(low['executed_eur'])} en {low['year']} et le plus haut "
        f"{signed(high['executed_eur'])} en {high['year']}."
    )


def key_texts(
    marts: Marts, revenue: Chart | None, years: Chart | None, months: Mart | None
) -> tuple[tuple[KeyFigure, ...], tuple[KeyPoint, ...], tuple[Fact, ...]]:
    """Return the key figures, the key points and the facts of the marts that are published.

    The points answer the question of the page. What belongs to one table or one chart (the two
    monthly series, the totals that do not add up) is written beside it, not here.
    """
    figures: list[KeyFigure] = []
    points: list[KeyPoint] = []
    facts: list[Fact] = []
    if (mart := marts[REVENUE]) is not None and revenue is not None:
        rows = mart.rows[mart.rows.line_label == NET_REVENUE]
        if (latest := latest_with(rows, "executed_eur")) is not None:
            figures.append(
                KeyFigure(
                    float(latest["executed_eur"]) / 1e9,
                    1,
                    "Md€",
                    Paragraph(
                        f"Les recettes nettes encaissées par l’État en {latest['year']}, en "
                        "milliards d’euros (Md€) : l’argent "
                        "reçu, impôts et autres recettes, après déduction des impôts remboursés "
                        f"ou annulés, selon la {WORLD}, qui compte ce qui est encaissé et payé "
                        "dans l’année (",
                        Cite(revenue),
                        ").",
                    ),
                )
            )
            facts.append(Fact("Dernière année de recettes", str(latest["year"])))
        if (both := latest_with(rows, "voted_eur", "executed_eur")) is not None:
            gap = float(both["gap_eur"])
            points.append(
                KeyPoint(
                    f"En {both['year']}, l’État a encaissé {md(both['executed_eur'])} Md€ de "
                    f"recettes nettes, soit {md(abs(gap))} Md€ {more_or_less(gap)} que le budget "
                    "voté, la prévision de recettes adoptée par le Parlement avec la loi de "
                    f"finances initiale de l’année, un écart de "
                    f"{number(abs(float(both['gap_pct'])), 1)} % (",
                    Cite(revenue),
                    "). Cet écart n’est ni une faute ni une prévision : c’est la différence "
                    f"entre ce qui était voté et ce qui a été encaissé.{revenue_range(rows)}",
                )
            )
        points.append(
            KeyPoint(
                f"Les recettes d’avant {BREAK_YEAR} et celles d’après ne se comparent pas "
                "directement : la source change ce qu’elle retranche, les remboursements d’impôts "
                "locaux (",
                Cite(revenue),
                ").",
            )
        )
    if (mart := marts[BALANCE_YEARS]) is not None and years is not None:
        if (latest := latest_with(mart.rows, "executed_eur")) is not None:
            balance = float(latest["executed_eur"])
            figures.append(
                KeyFigure(
                    abs(balance) / 1e9,
                    1,
                    "Md€",
                    Paragraph(
                        "Le solde budgétaire de l’État est ce qu’il a encaissé moins ce qu’il a "
                        "payé dans l’année, tous ses budgets compris : à la fin de "
                        f"{latest['year']}, c’est {balance_meaning(balance)}, selon la {WORLD} (",
                        Cite(years),
                        ").",
                    ),
                )
            )
        if (both := latest_with(mart.rows, "voted_eur", "executed_eur")) is not None:
            points.append(
                KeyPoint(
                    f"Le solde budgétaire exécuté de {both['year']} est "
                    f"{signed(both['executed_eur'])}, contre {signed(both['voted_eur'])} au "
                    "budget voté (",
                    Cite(years),
                    "). Il compte aussi les comptes spéciaux, des comptes à part dont les "
                    "recettes servent un usage précis ou qui font des prêts, et les budgets "
                    f"annexes, ceux de certains services de l’État.{balance_range(mart.rows)}",
                )
            )
    if months is not None:
        last = months.rows.sort_values(["year", "month"]).to_dict("records")[-1]
        facts.append(Fact("Dernier mois du solde", f"{MONTHS[last['month'] - 1]} {last['year']}"))
    return tuple(figures), tuple(points), tuple(facts)


def content(marts: Marts) -> Content:
    revenue, revenue_blocks = run(marts, REVENUE, revenue_part)
    _, section_blocks = run(marts, SECTIONS, sections_part)
    years, year_blocks = run(marts, BALANCE_YEARS, balance_years_part)
    months, month_blocks = run(marts, BALANCE_MONTHS, months_part)
    total, year = months if months is not None else (None, None)
    check, check_blocks = run(marts, CHECK, check_part)
    figures, points, facts = key_texts(marts, revenue, years, marts[BALANCE_MONTHS])
    by_line = marts[SECTIONS]
    detail = (
        f"Le détail de {int(by_line.rows['year'].max())}, ligne par ligne"
        if by_line is not None
        else "Le détail d’une année, ligne par ligne"
    )
    return Content(
        question=QUESTION,
        key_figures=figures,
        key_points=points,
        facts=facts,
        sections=(
            Section("Ce que l’État a encaissé", revenue_blocks),
            Section(detail, section_blocks),
            Section("Le solde budgétaire de l’État", (*year_blocks, *month_blocks)),
            Section("Les totaux de la source qui ne tombent pas juste", check_blocks),
        ),
        downloads=downloads(marts, year),
    )


PAGE = Page(
    path="recettes-et-solde.html",
    title="Recettes et solde",
    content=content,
    marts=(CHECK, REVENUE, SECTIONS, BALANCE_YEARS, BALANCE_MONTHS),
    method=MethodPage.VOTE_AND_EXECUTION,
)
