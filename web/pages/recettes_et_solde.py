"""The page « Recettes et solde budgétaire »: what the State collected, and its budget balance.

Each chart reads its own mart of the dataset `finance`
(`projects/public_finance/revenue_balance.py`) and stands over the text that a reader needs with it.
What the figures are not is in « Avant de comparer »: the balance is not net revenue minus net
spending, and the net revenue changes its measure in 2023. The tables and the definitions are in
folds at the end. A mart that is not published leaves its part with a message and the rest of the
page standing.

The chart of the flows is in `web/pages/budget_flows.py`.

The values of `no_gap_reason` and the labels of the lines are the ones that the marts publish, so
`tests/test_page_recettes_et_solde.py` checks them against the builder of the marts.
"""

import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any, cast

import pandas as pd

from core.publish.mart import Mart
from web.amounts import balance_word, billions, deficit_or_surplus, in_md, md, more_or_less
from web.chart_forms import stage_bars, year_months
from web.charts import chart, stages
from web.layout import section_id
from web.marts import latest_with, mart_blocks, none_if_missing
from web.model import (
    BeforeComparing,
    Block,
    Caveat,
    Chart,
    Cite,
    Column,
    Content,
    Download,
    Filter,
    Fold,
    Inline,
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
    Summary,
    Table,
)
from web.pages import budget_flows
from web.pages.data_limits import HIGHLIGHTS_PAGE
from web.readings import Dated, balance_reading, by_year, since_break
from web.small_chart import small_bars
from web.state_budget import (
    BREAK,
    FONDS,
    FONDS_EXPLAINED,
    SITUATION_SOURCES,
    TEXT_NAMES,
    TOTAL_NAMES,
    WORLD,
    compared_totals,
    doubtful_totals,
)
from web.typography import MONTHS, number, period, year_list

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
FROM_JANUARY = "balance_from_january_eur"
OF_MONTH = "balance_of_month_eur"
BALANCE_MONTHS = MartRef(
    DATASET, "budget_balance_months", ("year", "month", FROM_JANUARY, OF_MONTH)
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
UNIT = "Milliards d’euros"
REASON_FONDS_TOTAL = "fonds_de_concours_total_only"
REASON_LINE_18 = "line_18_voted_not_in_file"
REASON_NO_FORECAST = "forecast_not_in_file"
LEVEL_TOTAL = 4


def low_and_high(rows: pd.DataFrame, column: str) -> tuple[dict[Any, Any], dict[Any, Any]]:
    """Return the rows with the lowest and the highest amount of a column, by year."""
    kept = rows.dropna(subset=[column]).sort_values("year").to_dict("records")
    return min(kept, key=lambda r: float(r[column])), max(kept, key=lambda r: float(r[column]))


def run(
    marts: Marts, ref: MartRef, make: Callable[[Mart], tuple[Any, tuple[Block, ...]]]
) -> tuple[Any, tuple[Block, ...]]:
    """Return what `make` gives for the mart (the exhibit to cite, the blocks), or a message.

    The exhibit is `None` while the mart is not published: a paragraph that cites it is then left
    out.
    """
    cited: list[Any] = []

    def blocks(mart: Mart) -> tuple[Block, ...]:
        exhibit, blocks_ = make(mart)
        cited.append(exhibit)
        return blocks_

    found = mart_blocks(marts, blocks, ref)
    return (cited[0] if cited else None), found


def levies_of(rows: pd.DataFrame, year: Any) -> str | None:
    """Return the levies on revenue collected in a year with their unit, `None` with no amount."""
    kept = rows[(rows.line_label == LEVIES) & (rows.year == year)].dropna(subset=["executed_eur"])
    return None if kept.empty else in_md(kept.iloc[0]["executed_eur"])


def against_the_vote(said: Reading, rows: pd.DataFrame, words: Callable[[Any], str]) -> Reading:
    """Return a reading whose figure is followed by its gap with the vote, in words.

    Args:
        said: The reading of the collected or executed amounts, whose figure is that of the last
            year with an amount.
        rows: The rows of the series, one for each year.
        words: What follows the figure, from the row of its year.
    """
    last = latest_with(rows, "executed_eur")
    if last is None or pd.isna(last["voted_eur"]):
        return said
    return replace(said, beside=words(last))


def net_rows(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the net revenue of each year, in the order of the years."""
    return rows[rows.line_label == NET_REVENUE].sort_values("year")


def revenue_part(mart: Mart) -> tuple[Chart, tuple[Block, ...]]:
    """Return the net revenue of each year, voted and collected, with its break."""
    net = net_rows(mart.rows)
    records = net.to_dict("records")
    bars = stage_bars(
        [(r["year"], billions(r["voted_eur"]), billions(r["executed_eur"])) for r in records],
        "revenue",
        (VOTED_NAME, EXECUTED_NAME),
        unit=UNIT,
        broken=BREAK,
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
            for r in reversed(records)
        ),
        caption=f"Recettes nettes de l’État par année, {WORLD}",
        broken=BREAK,
        row_name="année",
    )
    collected = [(r["year"], r["executed_eur"]) for r in records]
    drawn = chart(
        "recettes",
        "Recettes nettes de l’État",
        bars,
        table=table,
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=(
            against_the_vote(
                since_break(collected, in_md, BREAK, EXECUTED_NAME.lower()),
                net,
                lambda r: (
                    f"en {r['year']}, {md(abs(float(r['gap_eur'])))} Md€ "
                    f"{more_or_less(r['gap_eur'])} que la prévision votée"
                ),
            ),
        ),
        key=stages("revenue", VOTED_NAME, EXECUTED_NAME),
        file="recettes",
    )
    latest = latest_with(net, "executed_eur")
    levies = levies_of(mart.rows, latest["year"]) if latest is not None else None
    passed_on = f" ({levies} en {latest['year']})" if latest is not None and levies else ""
    return drawn, (
        drawn,
        Paragraph(
            "Les recettes nettes sont les impôts et les autres recettes de l’État, moins les "
            "impôts remboursés ou annulés. Elles contiennent encore l’argent que l’État reverse "
            f"aux collectivités territoriales et à l’Union européenne{passed_on}."
        ),
    )


def net_revenue_fold() -> Fold:
    """Return the fold on what the net revenue holds."""
    return Fold(
        "Ce que contiennent les recettes nettes",
        (
            Paragraph(
                "Les recettes nettes de l’État sont ses recettes fiscales et non fiscales, après "
                "les remboursements et dégrèvements d’impôts de l’État. L’argent reversé aux "
                "collectivités territoriales et à l’Union européenne, les prélèvements sur les "
                f"recettes, y est encore. Elles ne comptent pas les {FONDS_EXPLAINED}."
            ),
            Paragraph(
                "Le budget voté est la prévision de recettes que le Parlement adopte avec le "
                "budget de l’année, avant les rectifications en cours d’année ; l’encaissé est ce "
                "que l’État a reçu."
            ),
        ),
    )


def fonds_fold(rows: pd.DataFrame) -> tuple[Fold, ...]:
    """Return the fold of the fonds de concours, and why some years have no voted amount."""
    fonds = rows[rows.line_label == FONDS].sort_values("year", ascending=False)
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
        row_name="année",
    )
    silent = sorted(int(y) for y in fonds[fonds.no_gap_reason == REASON_NO_FORECAST]["year"])
    if not silent:
        return (Fold("Les fonds de concours de chaque année", (table,)),)
    return (
        Fold(
            "Les fonds de concours, sans budget voté dans la source "
            f"{'pour' if len(silent) == 1 else 'pour les années'} {year_list(silent)}",
            (
                Paragraph(
                    f"{period(silent)}, le fichier de la Direction générale des Finances "
                    "publiques donne 0 pour le budget voté des fonds de concours. Nous ne lisons "
                    "pas ce 0 comme une prévision : la case « pas de valeur » du tableau veut "
                    "dire que nous n’avons pas de prévision à comparer, et il n’y a donc pas "
                    "d’écart."
                ),
                table,
            ),
        ),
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
        Paragraph(
            "La ligne 13 réunit l’impôt sur les sociétés, la contribution sociale sur les "
            "bénéfices des sociétés et la contribution que la Caisse des dépôts et consignations "
            "verse à la place de cet impôt. La page ",
            HIGHLIGHTS_PAGE,
            " compte l’impôt sur les sociétés seul : ses montants sont donc différents.",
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


def check_blocks(mart: Mart, detail: Table | None) -> tuple[Block, ...]:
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
        return (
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
    return intro, reason, table


def balance_years_part(mart: Mart) -> tuple[Chart, tuple[Block, ...]]:
    """Return the balance of each year, voted and executed, with what its sign says."""
    rows = mart.rows.sort_values("year")
    bars = stage_bars(
        [
            (r["year"], billions(r["voted_eur"]), billions(r["executed_eur"]))
            for r in rows.to_dict("records")
        ],
        "balance",
        (VOTED_NAME, BALANCE_EXECUTED_NAME),
        unit=UNIT,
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
            for r in reversed(rows.to_dict("records"))
        ),
        caption=f"Solde budgétaire de l’État par année, négatif pour un déficit, {WORLD}",
        row_name="année",
    )
    executed = by_year(zip(rows["year"], rows["executed_eur"], strict=True))
    drawn = chart(
        "solde-annuel",
        "Solde budgétaire de l’État par année",
        bars,
        table=table,
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=(
            against_the_vote(
                balance_reading(executed, in_md, subject=BALANCE_EXECUTED_NAME.lower()),
                rows,
                lambda r: (
                    f"en {r['year']}, {balance_word(r['executed_eur'])} ; le budget voté prévoyait "
                    f"{deficit_or_surplus(r['voted_eur'])}"
                ),
            ),
        ),
        key=stages("balance", VOTED_NAME, BALANCE_EXECUTED_NAME),
        file="solde-annuel",
    )
    return drawn, (
        drawn,
        Paragraph(
            "Une barre sous zéro est un déficit : l’État a payé plus qu’il n’a encaissé dans "
            "l’année."
        ),
    )


def month_views(months: pd.DataFrame) -> tuple[Select, Select]:
    """Return the controls of the monthly chart: the year, on the latest one, and the view."""
    years = sorted({int(year) for year in months["year"]})
    return (
        Select("year", "Année", tuple(Option(y, str(y)) for y in years), chosen=years[-1]),
        Select(
            "vue",
            "Montrer",
            (Option(FROM_JANUARY, "Depuis janvier"), Option(OF_MONTH, "Chaque mois seul")),
            chosen=FROM_JANUARY,
            view=True,
        ),
    )


def months_table(months: pd.DataFrame, year: Select) -> Table:
    """Return the table of every month, the latest year first, whose rows follow the year."""
    rows = months.sort_values(["year", "month"], ascending=[False, True])
    return Table(
        "Mois",
        (Column("Depuis le 1er janvier (Md€)", 1), Column("Mois seul (Md€)", 1)),
        tuple(
            Row(
                f"{MONTHS[r['month'] - 1]} {r['year']}",
                (billions(r[FROM_JANUARY]), billions(r[OF_MONTH])),
                keys={year.name: r["year"]},
            )
            for r in rows.to_dict("records")
        ),
        caption=f"Solde budgétaire de l’État, mois par mois, {WORLD}",
        first=len(MONTHS),
        row_name="mois",
    )


def months_readings(months: pd.DataFrame, year: Select, view: Select) -> tuple[Reading, ...]:
    """Return the reading of the months of each year in each view."""
    found = []
    for column, date, subject in (
        (FROM_JANUARY, "fin", "total depuis le 1er janvier"),
        (OF_MONTH, "en", "solde du mois seul"),
    ):
        for y, rows in months.groupby("year"):
            points: list[Dated] = [
                (f"{date} {MONTHS[month - 1]} {y}", value)
                for month, value in zip(rows["month"], rows[column], strict=True)
            ]
            said = balance_reading(points, in_md, subject=subject)
            found.append(replace(said, keys={year.name: cast(int, y), view.name: column}))
    return tuple(found)


def months_part(mart: Mart) -> tuple[tuple[Chart, Select], tuple[Block, ...]]:
    """Return the chart of the months of one year, as a total since January or each month alone.

    Returns:
        The chart and the control of the year, which its table and its file follow, then the blocks.
    """
    months = mart.rows.sort_values(["year", "month"])
    year, view = month_views(months)
    drawing = year_months(
        {
            cast(int, y): [
                (month, billions(total), billions(alone))
                for month, total, alone in zip(
                    rows["month"], rows[FROM_JANUARY], rows[OF_MONTH], strict=True
                )
            ]
            for y, rows in months.groupby("year")
        },
        "balance",
        year,
        view,
        unit=UNIT,
    )
    table = months_table(months, year)
    drawn = chart(
        "solde-mensuel",
        "Solde budgétaire de l’État, mois par mois",
        drawing,
        (year, view),
        table,
        system=WORLD,
        sources=SITUATION_SOURCES,
        readings=months_readings(months, year, view),
        file="solde-mensuel",
    )
    last_year, last_month = (int(months[name].iloc[-1]) for name in ("year", "month"))
    stops = (
        f" L’année {last_year} s’arrête en {MONTHS[last_month - 1]}, dernier mois publié."
        if last_month < len(MONTHS)
        else ""
    )
    return (drawn, year), (
        Paragraph(
            "Le total s’accumule depuis janvier : celui de décembre est le solde de l’année."
            f"{stops}"
        ),
        drawn,
    )


def months_folds(table: Table) -> tuple[Fold, ...]:
    """Return the folds of the monthly chart: its table, and its two series not to mix."""
    return (
        Fold("Le solde de chaque mois, en tableau", (table,)),
        Fold(
            "Le total depuis janvier et le solde d’un mois sont deux séries à ne pas mélanger",
            (
                Paragraph(
                    "Le total depuis le 1er janvier s’accumule : celui de décembre est le solde "
                    "de l’année. Le solde d’un mois est celui de ce mois seul : les douze mois "
                    "s’additionnent au total de décembre, mais deux totaux depuis janvier ne "
                    "s’additionnent pas."
                ),
            ),
        ),
    )


def flows_part(
    mart: Mart, law: Mart | None, check: Mart | None, revenue: Chart | None
) -> tuple[Select, tuple[Block, ...]]:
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
    if (check := marts[CHECK]) is not None:
        made.append(
            Download(
                "totaux-verifies",
                "Totaux de la loi de finances et somme de leurs lignes",
                compared_totals(check.rows),
                (CHECK,),
            )
        )
    for name, title, ref in (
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


def yearly_tables(revenue: Chart | None, balance: Chart | None) -> tuple[Fold, ...]:
    """Return the fold of the tables of the two charts by year, or none when neither is there."""
    tables = tuple(drawn.table for drawn in (revenue, balance) if drawn and drawn.table)
    if not tables:
        return ()
    years = sorted({int(row.name) for table in tables for row in table.rows})
    named = "Les deux tableaux" if len(tables) > 1 else "Le tableau"
    return (Fold(f"{named} par année, de {years[0]} à {years[-1]}", tables),)


def before_comparing(
    marts: Marts, revenue: Chart | None, balance: Chart | None
) -> tuple[BeforeComparing, ...]:
    """Return the questions on the charts by year that are on the page, or no block for none."""
    caveats = []
    if balance is not None:
        caveats.append(
            Caveat(
                "Le solde budgétaire est-il « recettes moins dépenses » ?",
                (
                    Paragraph(
                        "Oui si l’on compte tous les budgets de l’État : c’est ce qu’il a encaissé "
                        "moins ce qu’il a payé dans l’année (",
                        Cite(balance),
                        "). Mais ce n’est pas les recettes nettes moins les dépenses nettes du "
                        "budget général. Le solde retire aussi les prélèvements sur les recettes, "
                        f"et il ajoute les {FONDS_EXPLAINED}. Il compte les comptes spéciaux, des "
                        "comptes à part dont les recettes servent un usage précis ou qui font des "
                        f"prêts, et, depuis {BALANCE_FROM}, les budgets annexes, ceux de certains "
                        "services de l’État.",
                    ),
                ),
            )
        )
    if (mart := marts[REVENUE]) is not None and revenue is not None:
        caveats.append(
            Caveat(
                f"Peut-on comparer {BREAK.year - 1} et {BREAK.year} ?",
                (
                    Paragraph(
                        f"Pas directement pour les recettes nettes. Jusqu’en {BREAK.year - 1}, "
                        "elles sont aussi diminuées des remboursements et dégrèvements d’impôts "
                        f"locaux ; depuis {BREAK.year}, elles ne le sont plus, selon la source. "
                        "Le trait vertical du ",
                        Cite(revenue),
                        " et la dernière colonne de son tableau marquent ce changement de mesure.",
                    ),
                ),
            )
        )
        both = latest_with(net_rows(mart.rows), "voted_eur", "executed_eur")
        if both is not None:
            gap = float(both["gap_pct"])
            caveats.append(
                Caveat(
                    "Un écart avec le vote est-il une faute ?",
                    (
                        Paragraph(
                            "Non : c’est la différence entre une prévision votée et l’argent "
                            f"encaissé. En {both['year']}, les recettes nettes sont "
                            f"{'supérieures' if gap >= 0 else 'inférieures'} de "
                            f"{number(abs(gap), 1)} % à la prévision du budget voté."
                        ),
                    ),
                )
            )
    return (BeforeComparing(tuple(caveats)),) if caveats else ()


def summary(marts: Marts, revenue: Chart | None, balance: Chart | None) -> Summary | None:
    """Return the last revenue and balance with the two series, `None` when one has no amount."""
    collected, executed = marts[REVENUE], marts[BALANCE_YEARS]
    if collected is None or executed is None or revenue is None or balance is None:
        return None
    net, years = net_rows(collected.rows), executed.rows.sort_values("year")
    last, end = latest_with(net, "executed_eur"), latest_with(years, "executed_eur")
    if last is None or end is None:
        return None
    levies = levies_of(collected.rows, last["year"])
    passed_on = (
        f", dont {levies} reversés aux collectivités territoriales et à l’Union européenne"
        if levies
        else ""
    )
    amount, result = in_md(last["executed_eur"]), deficit_or_surplus(end["executed_eur"])
    return Summary(
        f"En {last['year']}, l’État a encaissé {amount} de recettes nettes{passed_on}. "
        f"Son solde budgétaire de {end['year']} est {result} ({WORLD}).",
        (
            small_bars(
                [(y, billions(v)) for y, v in zip(net.year, net.executed_eur, strict=True)],
                "revenue",
                "Recettes nettes",
                unit="Md€ de chaque année",
                system=WORLD,
                broken=BREAK,
                last=f"{amount} en {last['year']}",
            ),
            small_bars(
                [(y, billions(v)) for y, v in zip(years.year, years.executed_eur, strict=True)],
                "balance",
                "Solde budgétaire de l’État",
                unit="Md€ de chaque année",
                system=WORLD,
                last=f"{result} en {end['year']}",
            ),
        ),
        exhibits=(revenue, balance),
    )


def content(marts: Marts) -> Content:
    revenue, revenue_blocks = run(marts, REVENUE, revenue_part)
    balance, balance_blocks = run(marts, BALANCE_YEARS, balance_years_part)
    months, month_blocks = run(marts, BALANCE_MONTHS, months_part)
    by_month, year = months if months is not None else (None, None)
    flow_year, flow_blocks = run(
        marts,
        budget_flows.FLOWS,
        lambda mart: flows_part(mart, marts[REVENUE], marts[CHECK], revenue),
    )
    detail, detail_blocks = run(marts, SECTIONS, lambda mart: sections_part(mart, marts[REVENUE]))
    by_line, collected = marts[SECTIONS], marts[REVENUE]
    of_year = f"de {by_line.rows['year'].max()}" if by_line is not None else "d’une année"
    return Content(
        sections=(
            Section(REVENUE_HEADING, revenue_blocks),
            Section("Le solde budgétaire de l’État", balance_blocks),
            Section("D’où vient l’argent et où il va", flow_blocks),
            Section("Le solde budgétaire de l’État, mois par mois", month_blocks),
        ),
        closing=(
            *before_comparing(marts, revenue, balance),
            *yearly_tables(revenue, balance),
            *(months_folds(by_month.table) if by_month is not None else ()),
            Fold(
                f"Les recettes {of_year}, ligne par ligne",
                detail_blocks,
                id=section_id(f"Le détail {of_year}, ligne par ligne"),
            ),
            *((net_revenue_fold(), *fonds_fold(collected.rows)) if collected is not None else ()),
            Fold(
                CHECK_HEADING,
                mart_blocks(marts, lambda mart: check_blocks(mart, detail), CHECK),
                id=section_id(CHECK_HEADING),
            ),
        ),
        downloads=downloads(marts, year, flow_year),
        summary=summary(marts, revenue, balance),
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
