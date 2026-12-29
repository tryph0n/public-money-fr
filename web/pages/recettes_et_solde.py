"""The page « Recettes et solde budgétaire »: what the State collected, and its budget balance.

Each part reads its own mart of the dataset `finance` (`projects/public_finance/revenue_balance.py`)
and says what the figure is not: the net revenue still holds the levies on revenue that the State
pays to the local authorities and the European Union, and not the fonds de concours, and the balance
is not net revenue minus net spending. A mart that is not published leaves its part with a message
and the rest of the page standing.

The last part, the chart of the flows, is in `web/pages/budget_flows.py`.

The values of `no_gap_reason` and the labels of the lines are the ones that the marts publish, so
`tests/test_page_recettes_et_solde.py` checks them against the builder of the marts.
"""

import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any, cast

import altair as alt
import pandas as pd
from altair.typing import ChartType

from core.publish.mart import Mart
from web.amounts import billions, deficit_or_surplus, in_md, md, more_or_less
from web.charts import Drawing, break_rule, chart, chosen, fill, five_years, look, stages
from web.marts import NOT_PUBLISHED, latest_with, mart_blocks, none_if_missing
from web.model import (
    Block,
    Chart,
    Cite,
    Column,
    Content,
    Download,
    Fact,
    Filter,
    Inline,
    JsOnly,
    KeyFigure,
    KeyPoint,
    MartRef,
    Marts,
    MethodPage,
    Option,
    Page,
    Paragraph,
    Reading,
    Row,
    Section,
    Select,
    Table,
)
from web.pages import budget_flows
from web.readings import Dated, balance_reading, by_year, since_break
from web.state_budget import (
    BREAK,
    BREAK_NOTE,
    FONDS,
    FONDS_EXPLAINED,
    SITUATION_SOURCES,
    TEXT_NAMES,
    TOTAL_NAMES,
    WORLD,
    doubtful_totals,
)
from web.typography import MONTHS, number, period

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
        "line_code",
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

REVENUE_HEADING = "Ce que l’État a encaissé"
CHECK_HEADING = "Les totaux de la source qui ne tombent pas juste"
NET_REVENUE = "Total recettes nettes du budget général"
NET_SPENDING = "Total dépenses nettes du budget général"
TAX_TOTAL = "Total recettes fiscales"
LEVIES = "Total prélèvements sur recettes"
TAX_SECTION_TOTAL = "Recettes fiscales (total)"
BALANCE_FROM = budget_flows.ANNEX_BALANCE_FROM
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
REASON_NO_FORECAST = "forecast_not_in_file"
LEVEL_TOTAL = 4


def balance_meaning(balance: float) -> str:
    """Return what a balance is, in words, for the sentence of the key figure."""
    if balance < 0:
        return "un déficit : ce montant manquait pour couvrir ses dépenses"
    if balance > 0:
        return "un excédent : ce montant restait une fois ses dépenses couvertes"
    return "un solde nul"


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
            axis=alt.Axis(
                labelAngle=0, values=five_years(int(long["year"].min()), int(long["year"].max()))
            ),
        ),
        "xOffset": alt.XOffset("stage:N", sort=list(names), title="Étape"),
        "y": alt.Y("amount:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
    }
    outline = alt.Chart(long[long.stage == names[0]]).mark_bar(**fill(concept, "voted"))
    plain = alt.Chart(long[long.stage == names[1]]).mark_bar(**fill(concept))
    return alt.layer(outline.encode(**encodings), plain.encode(**encodings))


def levies_in_words(rows: pd.DataFrame, year: Any) -> str:
    """Return « (les prélèvements sur les recettes, 69,0 Md€ en 2025) », or "" with no amount."""
    kept = rows[(rows.line_label == LEVIES) & (rows.year == year)].dropna(subset=["executed_eur"])
    if kept.empty:
        return ""
    amount = md(kept.iloc[0]["executed_eur"])
    return f" (les prélèvements sur les recettes, {amount} Md€ en {year})"


def revenue_part(mart: Mart) -> tuple[Chart, tuple[Block, ...]]:
    """Return the net revenue of each year, voted and collected, with its break and the fonds."""
    rows = mart.rows
    net = rows[rows.line_label == NET_REVENUE].sort_values("year").to_dict("records")
    bars = stage_bars(
        pd.DataFrame(net), "revenue", (VOTED_NAME, EXECUTED_NAME), "voted_eur", "executed_eur"
    )
    table = Table(
        "Année",
        (
            Column("Encaissé (Md€)", 1),
            Column("Budget voté (Md€)", 1),
            Column("Écart : encaissé moins voté (Md€)", 1),
            Column("Impôts locaux remboursés déduits"),
        ),
        tuple(
            Row(
                str(r["year"]),
                (
                    billions(r["executed_eur"]),
                    billions(r["voted_eur"]),
                    billions(r["gap_eur"]),
                    "oui" if r["year"] < BREAK.year else "non",
                ),
            )
            for r in net
        ),
    )
    collected = [(r["year"], r["executed_eur"]) for r in net]
    drawn = chart(
        "recettes",
        "Recettes nettes de l’État par année",
        Drawing(alt.layer(bars, break_rule(BREAK.year), width="container"), broken=BREAK),
        table=table,
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=(since_break(collected, in_md, BREAK, EXECUTED_NAME.lower()),),
        key=stages("revenue", VOTED_NAME, EXECUTED_NAME),
        file="recettes",
        note=BREAK_NOTE,
    )
    latest = latest_with(pd.DataFrame(net), "executed_eur")
    levies = levies_in_words(rows, latest["year"]) if latest is not None else ""
    blocks: list[Block] = [
        Paragraph(
            "Les recettes nettes de l’État sont ses recettes fiscales et non fiscales, après "
            "les remboursements et dégrèvements d’impôts de l’État. Elles contiennent encore "
            "l’argent que l’État reverse ensuite aux collectivités territoriales et à l’Union "
            f"européenne{levies}. Elles ne comptent pas les {FONDS_EXPLAINED}. Le budget voté "
            "est la prévision de la loi de finances initiale ; l’encaissé est ce que l’État a "
            "reçu."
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
    silent = sorted(int(y) for y in fonds[fonds.no_gap_reason == REASON_NO_FORECAST]["year"])
    if not silent:
        return (table,)
    return (
        Paragraph(
            f"{period(silent)}, le fichier de la Direction générale des Finances publiques "
            "donne 0 pour le budget voté des fonds de concours. Nous ne lisons pas ce 0 comme "
            "une prévision : la case « pas de valeur » du tableau veut dire que nous n’avons "
            "pas de prévision à comparer, et il n’y a donc pas d’écart."
        ),
        table,
    )


def section_order(records: list[dict[Any, Any]]) -> list[dict[Any, Any]]:
    """Return the lines by code, then the totals of the categories in the order of their lines.

    The mart is sorted by category name, which opens the table on the fonds de concours. A line
    with no code (the voted amount of the fonds de concours) follows the last line of its category.
    """
    first: dict[str, float] = {}
    last: dict[str, float] = {}
    for r in records:
        if r["hierarchy_level"] != LEVEL_TOTAL and not pd.isna(r["line_code"]):
            code = float(r["line_code"])
            first[r["category"]] = min(first.get(r["category"], math.inf), code)
            last[r["category"]] = max(last.get(r["category"], -math.inf), code)

    def place(r: dict[Any, Any]) -> tuple[bool, float]:
        if r["hierarchy_level"] == LEVEL_TOTAL:
            return True, first.get(r["category"].removesuffix(" (total)"), math.inf)
        if pd.isna(r["line_code"]):
            return False, last.get(r["category"], math.inf) + 0.5
        return False, float(r["line_code"])

    return sorted(records, key=place)


def tax_total_gap(rows: pd.DataFrame, law: Mart | None, year: int) -> str:
    """Return the sentence on the voted tax total of the table and of the law, or "".

    Args:
        rows: The rows of the sections of `year`.
        law: The mart of the revenue of each year, which holds the tax total of the law.
        year: The year of the table.
    """
    total = rows[(rows.hierarchy_level == LEVEL_TOTAL) & (rows.line_label == TAX_SECTION_TOTAL)]
    voted = law.rows[(law.rows.line_label == TAX_TOTAL) & (law.rows.year == year)] if law else None
    if total.empty or voted is None or voted.empty:
        return ""
    ours, theirs = float(total.iloc[0]["voted_eur"]), float(voted.iloc[0]["voted_eur"])
    gap = float(voted.iloc[0]["gap_eur"])
    return (
        f" Pour le total, il est de {md(ours, 2)} Md€ dans ce tableau et de {md(theirs, 2)} Md€ "
        f"dans la loi de finances, soit {md(ours - theirs, 2)} Md€ de plus ; calculé sur le "
        f"budget voté de la loi, l’encaissé du total des recettes fiscales est de "
        f"{md(abs(gap), 2)} Md€ {more_or_less(gap)} que le voté (fichier « {REVENUE_FILE} »)."
    )


REVENUE_FILE = "Recettes de chaque année, budget voté et encaissé"
MONTHS_FILE = "Solde budgétaire de chaque mois, toutes les années"


def coverage(years: list[int], every: list[int]) -> str:
    """Return which years have a line by line detail, and why the others have only totals."""
    named = " et ".join(str(y) for y in years)
    if not every:
        return f"Le détail par ligne n’existe ici que pour {named}."
    others = f" de {every[0]} à {every[-1]}" if len(every) > 1 else ""
    if len(years) > 1:
        return (
            f"Le détail par ligne n’existe ici que pour les années {named}. Pour les autres "
            f"années{others}, cette page ne montre que les totaux."
        )
    reason = (
        " En 2023, le fichier ne dit pas que l’encaissé est net des remboursements d’impôts, "
        "et nous n’en faisons donc pas de tableau ligne par ligne."
        if 2023 not in years and 2023 in every
        else ""
    )
    return (
        f"Le détail par ligne n’existe ici que pour {named} : c’est la seule année pour laquelle "
        "nous avons, ligne par ligne, un budget voté et un encaissé net des remboursements "
        f"d’impôts de l’État, comme les totaux. Pour les autres années{others}, cette "
        f"page ne montre que les totaux.{reason}"
    )


def sections_part(mart: Mart, law: Mart | None) -> tuple[Table, tuple[Block, ...]]:
    """Return the sections of the latest year with both stages, and why some have no gap."""
    rows = mart.rows
    year = int(rows["year"].max())
    shown = rows[rows["year"] == year]
    records = section_order(shown.to_dict("records"))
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
    years = sorted({int(y) for y in rows["year"]})
    every = sorted({int(y) for y in law.rows["year"]}) if law is not None else []
    blocks: list[Block] = [
        Paragraph(
            "Les libellés des lignes sont ceux de la source, que nous ne corrigeons pas. Les "
            "prélèvements sur les recettes sont négatifs dans ce tableau, comme dans la "
            "source ; le pourcentage de l’écart se calcule sur la valeur absolue du budget voté, "
            "il a donc le signe de l’écart. Les lignes de la fin, sous un double trait, sont les "
            "totaux de chaque catégorie."
        ),
        Paragraph(coverage(years, every)),
    ]
    if REASON_LINE_18 in reasons:
        blocks.append(
            Paragraph(
                "Pas d’écart sur la ligne 18 ni sur le total des recettes fiscales : la source "
                "donne la ligne 18 de la loi de finances (autres remboursements et dégrèvements "
                "d’impôts d’État) dans "
                "une ligne à part, qu’elle range sous le libellé « 17 - … (total) (total) », "
                "celui d’un second total de la section 17, avec un budget voté de zéro. Le "
                "budget voté du total est donc plus haut que celui de la loi de finances"
                f".{tax_total_gap(shown, law, year)}"
            )
        )
    if REASON_FONDS_TOTAL in reasons:
        blocks.append(
            Paragraph(
                "Pas d’écart non plus sur les lignes des fonds de concours : la source range "
                "leur budget voté sur une ligne dont le libellé est celui des prélèvements sur "
                "les recettes de l’État, « Prélèvements sur les recettes de l’État (total) », "
                "et leur encaissé sur les lignes 51 et 55. Seuls les totaux se comparent, sur "
                "la ligne de total des fonds de concours."
            )
        )
    blocks.append(table)
    return table, tuple(blocks)


def levies_positive(marked: pd.DataFrame, detail: Table | None) -> tuple[Inline, ...]:
    """Return the sentence on the sign of the levies, when a levy total is in the table.

    Args:
        marked: The totals of the table.
        detail: The table of the lines of a year, where the levies are negative; `None` when it
            is not published.
    """
    if not (marked["total_label"] == LEVIES).any():
        return ()
    positive = (
        " Les prélèvements sur les recettes sont comptés en positif dans ce tableau, comme dans "
        "les totaux de la loi"
    )
    if detail is None:
        return (f"{positive}.",)
    return (f"{positive}, et en négatif dans le détail ligne par ligne (", Cite(detail), ").")


def check_part(mart: Mart, detail: Table | None) -> tuple[Table | None, tuple[Block, ...]]:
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
    table = doubtful_totals(
        (
            f"{r['year']}, {TEXT_NAMES.get(r['legislative_text'], r['legislative_text'])} : "
            f"{TOTAL_NAMES.get(r['total_label'], r['total_label'])}",
            r["total_eur"],
            r["lines_sum_eur"],
            r["gap_eur"],
        )
        for r in marked.to_dict("records")
    )
    small, large = low_and_high(marked.assign(size=marked["gap_eur"].abs()), "size")
    reason = Paragraph(
        f"Pour {len(marked)} totaux, la somme des lignes s’écarte du total publié de plus d’un "
        f"euro : l’écart est de {md(abs(float(small['gap_eur'])), 2)} Md€ au plus petit "
        f"({small['year']}) et de {md(abs(float(large['gap_eur'])), 2)} Md€ au plus grand "
        f"({large['year']}). Nous montrons les deux nombres tels que la source les publie, sans "
        "les corriger.",
        *levies_positive(marked, detail),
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
    executed = by_year(zip(rows["year"], rows["executed_eur"], strict=True))
    drawn = chart(
        "solde-annuel",
        "Solde budgétaire de l’État par année, négatif pour un déficit",
        bars.properties(width="container"),
        table=table,
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=(balance_reading(executed, in_md, subject=BALANCE_EXECUTED_NAME.lower()),),
        key=stages("balance", VOTED_NAME, BALANCE_EXECUTED_NAME),
        file="solde-annuel",
    )
    return drawn, (
        Paragraph(
            "Le solde budgétaire de l’État est négatif quand l’État a dépensé plus qu’il n’a "
            "encaissé : c’est un déficit. Ce n’est pas les recettes nettes moins les dépenses "
            "nettes du budget général : le solde exécuté retire aussi les prélèvements sur les "
            "recettes, et ajoute les fonds de concours, le solde des comptes spéciaux et, depuis "
            f"{BALANCE_FROM}, celui des budgets annexes."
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


def months_readings(
    mart: Mart, year: Select, column: str, date: str, subject: str
) -> tuple[Reading, ...]:
    """Return the reading of the months of each year that a reader can choose.

    Args:
        mart: The mart of the monthly balances.
        year: The control of the year.
        column: The column of the balance, in euros.
        date: The word that dates a value before its month: « fin » for a total, « en » for a flow.
        subject: What the balance is of.
    """
    found = []
    for y, rows in mart.rows.sort_values("month").groupby("year"):
        months: list[Dated] = [
            (f"{date} {MONTHS[month - 1]} {y}", value)
            for month, value in zip(rows["month"], rows[column], strict=True)
        ]
        said = balance_reading(months, in_md, subject=subject)
        found.append(replace(said, keys={year.name: cast(int, y)}))
    return tuple(found)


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
        .mark_line(**look("balance"))
        .encode(
            x=x,
            y=alt.Y("from_january:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
        )
        .transform_filter(alt.datum.year == chosen(year))
    )
    flow_bars = (
        alt.Chart(drawn, width="container")
        .mark_bar(**fill("balance"))
        .encode(
            x=x,
            y=alt.Y("of_month:Q", title="Milliards d’euros", axis=alt.Axis(format=",.0f")),
        )
        .transform_filter(alt.datum.year == chosen(year))
    )
    total = chart(
        "solde-depuis-janvier",
        "Solde budgétaire de l’État, total depuis le 1er janvier, mois par mois",
        total_line,
        (year,),
        month_table(drawn, "from_january", "Total depuis le 1er janvier (Md€)"),
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=months_readings(
            mart, year, "balance_from_january_eur", "fin", "total depuis le 1er janvier"
        ),
        file="solde-mensuel",
    )
    flow = chart(
        "solde-du-mois",
        "Solde budgétaire de l’État de chaque mois pris seul",
        flow_bars,
        (year,),
        month_table(drawn, "of_month", "Solde du mois seul (Md€)"),
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=months_readings(mart, year, "balance_of_month_eur", "en", "solde du mois seul"),
        file="solde-mensuel",
    )
    last = drawn.iloc[-1]
    blocks: list[Block] = [
        Paragraph(
            "Deux séries, à ne pas mélanger. Le total depuis le 1er janvier s’accumule : "
            "celui de décembre est le solde de l’année. Le solde d’un mois est celui de ce "
            "mois seul : les douze mois s’additionnent au total de décembre, mais deux totaux "
            "depuis janvier ne s’additionnent pas.",
            JsOnly(
                " Le choix de l’année, au-dessus du ",
                Cite(total),
                ", vaut aussi pour le ",
                Cite(flow),
                ".",
            ),
            " Sous chaque graphique, le tableau donne le dernier mois publié de chaque année",
            JsOnly(f" ; le fichier CSV « {MONTHS_FILE} » les donne tous"),
            ".",
        ),
        total,
        flow,
    ]
    if last["month"] < len(MONTHS):
        blocks.append(
            Paragraph(
                f"L’année {last['year']} n’est pas complète : le dernier mois publié est "
                f"{MONTHS[last['month'] - 1]}, et les graphiques s’arrêtent là."
            )
        )
    return (total, year), tuple(blocks)


def flows_part(
    mart: Mart, law: Mart | None, check: Mart | None, revenue: Chart | None
) -> tuple[tuple[Select, Section], tuple[Block, ...]]:
    """Return the parts of the flows, with the net revenue and spending that they are compared to.

    A total of the source that its lines do not give (`is_marked`) is left out: the source repeats
    the net spending of an older year in 2019 to 2021.
    """
    net_revenue = None if law is None else law.rows[law.rows["line_label"] == NET_REVENUE]
    net_spending = {}
    if check is not None:
        rows = check.rows
        executed = (rows["legislative_text"] == "Exécution") & (rows["total_label"] == NET_SPENDING)
        totals = rows[executed & ~rows["is_marked"].astype(bool)]
        net_spending = {int(year): v for year, v in zip(totals.year, totals.total_eur, strict=True)}
    return budget_flows.flows_part(mart, net_revenue, net_spending, revenue)


def downloads(marts: Marts, year: Select | None, flow_year: Select | None) -> tuple[Download, ...]:
    """Return one file for each published mart that the page reads.

    Args:
        marts: The marts of the page.
        year: The control of the monthly charts, `None` when they are not there.
        flow_year: The control of the chart of the flows, `None` when it is not there.
    """
    made = []
    for name, title, ref in (
        ("totaux-verifies", "Totaux de la loi de finances et somme de leurs lignes", CHECK),
        ("recettes", REVENUE_FILE, REVENUE),
        ("recettes-par-ligne", "Recettes par ligne, budget voté et encaissé", SECTIONS),
        ("solde-annuel", "Solde budgétaire de chaque année", BALANCE_YEARS),
    ):
        if (mart := marts[ref]) is not None:
            made.append(Download(name, title, mart.rows, (ref,)))
    if (months := marts[BALANCE_MONTHS]) is not None and year is not None:
        made.append(
            Download(
                "solde-mensuel",
                "Solde budgétaire de chaque mois, année choisie",
                months.rows,
                (BALANCE_MONTHS,),
                (Filter(year),),
            )
        )
        made.append(
            Download(
                "solde-mensuel-toutes-annees",
                MONTHS_FILE,
                months.rows,
                (BALANCE_MONTHS,),
            )
        )
    if (flows := marts[budget_flows.FLOWS]) is not None and flow_year is not None:
        made.extend(budget_flows.flow_downloads(flows, flow_year))
    return tuple(made)


def revenue_range(rows: pd.DataFrame) -> str:
    """Return the lowest and highest net revenue since the break, or "" for fewer than 2 years."""
    since = rows[rows["year"] >= BREAK.year].dropna(subset=["executed_eur"])
    if len(since) < 2:
        return ""
    low, high = low_and_high(since, "executed_eur")
    return (
        f" Depuis {int(since['year'].min())}, le plus bas est {md(low['executed_eur'])} Md€ en "
        f"{low['year']} et le plus haut {md(high['executed_eur'])} Md€ en {high['year']}."
    )


def balance_range(rows: pd.DataFrame) -> str:
    """Return the lowest and the highest executed balance of the series, with their years."""
    kept = rows.dropna(subset=["executed_eur"])
    if len(kept) < 2:
        return ""
    low, high = low_and_high(kept, "executed_eur")
    since = f" Depuis {int(kept['year'].min())}, "
    deficit, surplus = float(high["executed_eur"]) < 0, float(low["executed_eur"]) > 0
    if deficit or surplus:
        word, (first, second) = (
            ("le déficit", (low, high)) if deficit else ("l’excédent", (high, low))
        )
        return (
            f"{since}{word} le plus grand est de {md(abs(float(first['executed_eur'])))} Md€, "
            f"en {first['year']}, et le plus petit de {md(abs(float(second['executed_eur'])))} "
            f"Md€, en {second['year']}."
        )
    return (
        f"{since}le solde le plus bas est {deficit_or_surplus(low['executed_eur'])} en "
        f"{low['year']} et le plus haut {deficit_or_surplus(high['executed_eur'])} en "
        f"{high['year']}."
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
                        "ou annulés et avant ce que l’État reverse aux collectivités territoriales "
                        f"et à l’Union européenne, selon la {WORLD}, qui compte ce qui est "
                        "encaissé et payé dans l’année (",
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
                    "). Cet écart ne dit pas qu’il y a eu une faute : c’est la différence entre la "
                    "prévision votée et l’argent encaissé.",
                )
            )
        points.append(
            KeyPoint(
                f"Les recettes d’avant {BREAK.year} et celles d’après ne se comparent pas "
                "directement : la source change ce qu’elle retranche, les remboursements d’impôts "
                "locaux (",
                Cite(revenue),
                f").{revenue_range(rows)}",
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
                    f"{deficit_or_surplus(both['executed_eur'])}, contre "
                    f"{deficit_or_surplus(both['voted_eur'])} au budget voté (",
                    Cite(years),
                    "). Il ne se réduit pas aux recettes nettes moins les dépenses du budget "
                    "général : il retire aussi les prélèvements sur les recettes, ajoute les "
                    f"{FONDS_EXPLAINED}, et compte les comptes spéciaux, des comptes à part dont "
                    "les recettes servent un usage précis ou qui font des prêts, et, depuis "
                    f"{BALANCE_FROM}, les budgets annexes, ceux de certains services de "
                    f"l’État.{balance_range(mart.rows)}",
                )
            )
    if months is not None:
        last = months.rows.sort_values(["year", "month"]).to_dict("records")[-1]
        facts.append(Fact("Dernier mois du solde", f"{MONTHS[last['month'] - 1]} {last['year']}"))
    return tuple(figures), tuple(points), tuple(facts)


def balance_blocks(years: tuple[Block, ...], months: tuple[Block, ...]) -> tuple[Block, ...]:
    """Return the blocks of the balance section, with a message for the part that is missing.

    The common message would stand under a drawn chart when only one of the two marts is there.
    """
    gone = (NOT_PUBLISHED,)
    if years == gone or months == gone:
        if years == months:
            return gone
        what = "de chaque année" if years == gone else "de chaque mois"
        return (
            *(() if years == gone else years),
            Paragraph(f"Le solde {what} n’est pas encore publié."),
            *(() if months == gone else months),
        )
    return (*years, *months)


def content(marts: Marts) -> Content:
    revenue, revenue_blocks = run(marts, REVENUE, revenue_part)
    detail_table, section_blocks = run(
        marts, SECTIONS, lambda mart: sections_part(mart, marts[REVENUE])
    )
    years, year_blocks = run(marts, BALANCE_YEARS, balance_years_part)
    months, month_blocks = run(marts, BALANCE_MONTHS, months_part)
    total, year = months if months is not None else (None, None)
    check, check_blocks = run(marts, CHECK, lambda mart: check_part(mart, detail_table))
    flows, flow_blocks = run(
        marts,
        budget_flows.FLOWS,
        lambda mart: flows_part(mart, marts[REVENUE], marts[CHECK], revenue),
    )
    flow_year, meanings = flows if flows is not None else (None, None)
    figures, points, facts = key_texts(marts, revenue, years, marts[BALANCE_MONTHS])
    by_line = marts[SECTIONS]
    detail = (
        f"Le détail de {int(by_line.rows['year'].max())}, ligne par ligne"
        if by_line is not None
        else "Le détail d’une année, ligne par ligne"
    )
    return Content(
        key_figures=figures,
        key_points=points,
        facts=facts,
        sections=(
            Section(REVENUE_HEADING, revenue_blocks),
            Section(detail, section_blocks),
            Section("Le solde budgétaire de l’État", balance_blocks(year_blocks, month_blocks)),
            Section(CHECK_HEADING, check_blocks),
            Section("D’où vient l’argent et où il va", flow_blocks),
            *(() if meanings is None else (meanings,)),
        ),
        downloads=downloads(marts, year, flow_year),
    )


PAGE = Page(
    path="recettes-et-solde.html",
    title="Recettes et solde budgétaire",
    heading="Combien l’État encaisse-t-il, et que manque-t-il à la fin de l’année ?",
    folder="revenue",
    content=content,
    marts=(CHECK, REVENUE, SECTIONS, BALANCE_YEARS, BALANCE_MONTHS, budget_flows.FLOWS),
    method=MethodPage.VOTE_AND_EXECUTION,
)
