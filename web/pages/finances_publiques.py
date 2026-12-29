"""The page « Vue d’ensemble »: what the State had, what the budget voted and what it spent.

It reads one mart of the dataset `finance` (`projects/public_finance/three_way.py`): for each year,
what the State had (its net revenue minus the levies on revenue, plus the fonds de concours), the
net spending of the initial finance law (« budget voté ») and the net spending of the execution.
The two other marts only complete a sentence: the budget balance of the year and the fonds de
concours collected. A mart that is not published leaves its part with a message and the rest of the
page standing.
"""

from dataclasses import replace
from typing import Any

import pandas as pd

from core.publish.mart import Mart
from web.amounts import billions, deficit_or_surplus, in_md, md, more_or_less
from web.chart_look import Concept, Stage
from web.chart_plot import Plot, Rows, text_width
from web.charts import chart, fill, look
from web.marts import latest_with, mart_blocks, none_if_missing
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
    Link,
    MartRef,
    Marts,
    MethodPage,
    Option,
    Page,
    PageLink,
    Paragraph,
    Question,
    Reading,
    Row,
    Section,
    Select,
    Summary,
    Table,
)
from web.pages import (
    budget_execute,
    budget_vote,
    ce_que_l_etat_possede_et_doit,
    depenses,
    recettes_et_solde,
)
from web.readings import since_break
from web.small_chart import small_bars
from web.state_budget import (
    BREAK,
    FONDS,
    FONDS_EXPLAINED,
    GENERAL_BUDGET,
    SITUATION_SOURCES,
    TEXT_NAMES,
    TOTAL_NAMES,
    WORLD,
    doubtful_totals,
)
from web.typography import list_of, number, period

DATASET = "finance"
THREE_WAY = MartRef(
    DATASET,
    "state_budget_three_way",
    ("year", "series", "amount_eur", "is_marked", "lines_sum_eur", "gap_eur"),
)
BALANCE = MartRef(DATASET, "budget_balance_years", ("year", "executed_eur"))
FONDS_REVENUE = MartRef(DATASET, "revenue_vote_execution", ("year", "line_label", "executed_eur"))

HAD, DECIDED, DONE = "had", "decided", "done"
NAMES = {HAD: "Avait", DECIDED: "Budget voté", DONE: "Dépensé"}
LONG_NAMES = {HAD: "Ce que l’État avait", DECIDED: "Budget voté", DONE: "Dépensé"}
SHAPES = {HAD: "circle", DECIDED: "triangle-up", DONE: "square"}
SERIES_OF_VIEW = {
    "three": (HAD, DECIDED, DONE),
    "had_decided": (HAD, DECIDED),
    "decided_done": (DECIDED, DONE),
    "had_done": (HAD, DONE),
}
VIEW = Select(
    "view",
    "Voir",
    (
        Option("three", "Les trois montants"),
        Option("had_decided", "Ce que l’État avait et le budget voté"),
        Option("decided_done", "Le budget voté et ce que l’État a dépensé"),
        Option("had_done", "Ce que l’État avait et ce qu’il a dépensé"),
    ),
    chosen="three",
)
LAW_URL = "https://www.assemblee-nationale.fr/dyn/16/textes/l16t0223_texte-adopte-seance.pdf"
RAW_FILE = "Ce que l’État avait, le budget voté et ce que l’État a dépensé, chaque année"
VIEW_FILE = "Les montants de la vue choisie, chaque année"
SERIES_NAMES = (HAD, DECIDED, DONE)
TOTAL_WORDS = {
    HAD: ("« Avait »", "« Avait »"),
    DECIDED: ("voté", "votés"),
    DONE: ("dépensé", "dépensés"),
}
QUESTION = Question("Que dépense l’État, et avec quel argent ?")


def wide(mart: Mart) -> pd.DataFrame:
    """Return one row for each year, with a column for each series and one for each mark.

    The columns `had`, `decided` and `done` are in euros, `None` where the source lacks the amount;
    `marked_<series>` is true for a total that differs from the sum of its lines, and
    `blind_<series>` for a total that the source gives with no lines to add up.
    """
    rows = mart.rows.copy()
    rows["year"] = rows["year"].astype(int)
    rows["unverifiable"] = rows["amount_eur"].notna() & rows["lines_sum_eur"].isna()
    amounts = rows.pivot(index="year", columns="series", values="amount_eur")
    marks = rows.pivot(index="year", columns="series", values="is_marked").add_prefix("marked_")
    blind = rows.pivot(index="year", columns="series", values="unverifiable").add_prefix("blind_")
    return amounts.join(marks).join(blind).reset_index().sort_values("year")


def chart_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Return the amounts to draw: one row for each view, year and series that the view shows.

    The column `marked` is true for a total that differs from the sum of its lines.
    """
    pieces = []
    for view, series in SERIES_OF_VIEW.items():
        for name in series:
            kept = frame[["year", name, f"marked_{name}"]].dropna(subset=[name])
            pieces.append(
                pd.DataFrame(
                    {
                        "view": view,
                        "year": kept["year"],
                        "series": name,
                        "name": NAMES[name],
                        "amount": [billions(v) for v in kept[name]],
                        "marked": kept[f"marked_{name}"].eq(True),
                    }
                )
            )
    return pd.concat(pieces, ignore_index=True)


def view_reading(frame: pd.DataFrame, view: str) -> Reading:
    """Return the reading of a view: the spending, or the vote when the view has no spending."""
    series = DONE if DONE in SERIES_OF_VIEW[view] else DECIDED
    values = zip(frame["year"], frame[series], strict=True)
    found = since_break(values, in_md, BREAK, NAMES[series].lower())
    return replace(found, keys={VIEW.name: view})


def records(rows: pd.DataFrame) -> Rows:
    """Return the rows of a mark: the ring draws the column `marked`."""
    kept = rows.drop(columns="marked").to_dict("records")
    return [{str(name): value for name, value in row.items()} for row in kept]


def drawn_chart(frame: pd.DataFrame, table: Table) -> Chart:
    """Return the chart of the series of the chosen view, with their names and the break.

    The three series differ by their shape, their line and their name, so a reader who sees no
    colour tells them apart. The names start at the first year: the one of the executed spending
    is over its line and the one of the vote, the two others are under theirs. A ring in ink
    surrounds each total that differs from the sum of its lines.
    """
    every = chart_rows(frame).rename(columns={"year": "x", "amount": "v"})
    years = range(int(every["x"].min()), int(every["x"].max()) + 1)
    plot = Plot(
        years,
        0,
        float(every["v"].max()),
        "Milliards d’euros",
        controls=(VIEW,),
        head=(BREAK,),
        broken=BREAK,
    )
    lines = {HAD: look("revenue"), DECIDED: look("spending", "voted"), DONE: look("spending")}
    marks = {HAD: fill("revenue"), DECIDED: fill("spending", "voted"), DONE: fill("spending")}
    layers: list[Any] = []
    names: list[dict[str, Any]] = []
    for name in SERIES_NAMES:
        rows = records(every[every["series"] == name])
        own = plot.rows(rows)
        layers.append(own.mark_line(**lines[name]).encode(x=plot.x, y=plot.y()))
        layers.append(
            own.mark_point(shape=SHAPES[name], size=60, **marks[name]).encode(x=plot.x, y=plot.y())
        )
        beside = every[every["series"].isin([HAD] if name == HAD else [DECIDED, DONE])]
        levels = [beside.loc[beside["x"] == year, "v"].tolist() for year in years]
        width = text_width(NAMES[name])
        up = name == DONE
        text = {"t": NAMES[name], "w": width, "up": up, "c": plot.over(levels, 0, width, up=up)}
        views = [view for view, shown in SERIES_OF_VIEW.items() if rows and name in shown]
        names += [{VIEW.name: view, "x": years[0], **text} for view in views]
    layers.append(plot.values(names, "name"))
    if every["marked"].any():
        ringed = plot.rows(records(every[every["marked"]]))
        layers.append(ringed.mark_point(shape="circle", size=260).encode(x=plot.x, y=plot.y()))
    return chart(
        "trois-montants",
        "Ce que l’État avait, le budget voté et ce que l’État a dépensé, par année",
        plot.drawing(layers),
        (VIEW,),
        table,
        system=GENERAL_BUDGET,
        sources=SITUATION_SOURCES,
        readings=tuple(view_reading(frame, view) for view in SERIES_OF_VIEW),
        file="trois-montants-vue",
    )


def verdict(row: dict[Any, Any]) -> str:
    """Return the series of a year whose total differs from its lines, else the reason or no."""
    found = [NAMES[name].lower() for name in SERIES_NAMES if row[f"marked_{name}"] is True]
    if found:
        return ", ".join(found)
    return "pas vérifiable" if any(row[f"blind_{name}"] is True for name in SERIES_NAMES) else "non"


def chart_table(frame: pd.DataFrame) -> Table:
    """Return the values of the chart: one row for each year, the three series together."""
    return Table(
        "Année",
        (
            *(Column(f"{LONG_NAMES[name]} (Md€)", 1) for name in SERIES_NAMES),
            Column("Total publié à vérifier"),
        ),
        tuple(
            Row(
                str(r["year"]),
                (billions(r[HAD]), billions(r[DECIDED]), billions(r[DONE]), verdict(r)),
            )
            for r in frame.to_dict("records")
        ),
    )


def row_name(row: dict[Any, Any]) -> str:
    """Return the name of a doubtful total, with the words of « Recettes et solde budgétaire »."""
    spending = TOTAL_NAMES["Total dépenses nettes du budget général"]
    what = {
        HAD: f"{TEXT_NAMES['Exécution']} : ce que l’État avait, calculé avec les "
        f"{TOTAL_NAMES['Total prélèvements sur recettes']}",
        DECIDED: f"{TEXT_NAMES['LFI']} : {spending}",
        DONE: f"{TEXT_NAMES['Exécution']} : {spending}",
    }
    return f"{row['year']}, {what[row['series']]}"


def marked_table(mart: Mart) -> Table | None:
    """Return the totals that differ from the sum of their lines, or `None` when none does."""
    marked = mart.rows[mart.rows["is_marked"]].sort_values(["year", "series"])
    if marked.empty:
        return None
    return doubtful_totals(
        (row_name(r), r["amount_eur"], r["lines_sum_eur"], r["gap_eur"])
        for r in marked.to_dict("records")
    )


def marked_part(table: Table | None) -> tuple[Block, ...]:
    """Return the table of the doubtful totals, as published, with the sum of their lines."""
    if table is None:
        return (
            Paragraph("Chaque total publié retombe sur la somme de ses lignes, à un euro près."),
        )
    marked = len(table.rows)
    return (
        Paragraph(
            f"Pour {marked} {'montant' if marked == 1 else 'montants'}, le total que "
            "la source publie s’écarte de la somme de ses lignes de plus d’un euro. Le "
            "graphique et les tableaux de la page montrent le total tel que la source le "
            "publie, et le tableau ci-dessous donne la somme de ses lignes à côté. Nous ne "
            "corrigeons aucun des deux."
        ),
        table,
    )


def ring_sentence(mart: Mart, table: Table | None) -> tuple[Block, ...]:
    """Return the sentences that name the ringed points of the chart, none when no total is marked.

    A reader who sees no ring finds the same facts here: one sentence for each series, with its
    years and the sums of its lines. The source publishes the two spending totals. It does not
    publish what the State had, which the mart computes with the total of the levies, so the
    sentence of that series names the levies.
    """
    marked = mart.rows[mart.rows["is_marked"]].sort_values("year")
    if marked.empty or table is None:
        return ()
    sentences = []
    for name in SERIES_NAMES:
        own = marked[marked["series"] == name]
        if own.empty:
            continue
        when = period([int(y) for y in own["year"]])
        sums = list_of([f"{md(v)} Md€" for v in own["lines_sum_eur"]])
        if name == HAD:
            sentences.append(
                f"{when}, le total des {TOTAL_NAMES['Total prélèvements sur recettes']}, qui sert "
                f"à calculer « {NAMES[name]} », ne retombe pas sur la somme de ses lignes ; avec "
                f"cette somme, « {NAMES[name]} » serait de {sums}."
            )
        else:
            sentences.append(
                f"{when}, le total « {NAMES[name]} » que la source publie ne retombe pas sur la "
                f"somme de ses lignes, qui donne {sums}."
            )
    return (
        Paragraph(
            f"{' '.join(sentences)} Les points entourés reposent sur le total publié (",
            Cite(table),
            ").",
        ),
    )


def uncheckable_sentence(mart: Mart) -> tuple[Block, ...]:
    """Return one sentence for each series that has a total with no lines in the source, if any."""
    rows = mart.rows
    blind = rows[rows["amount_eur"].notna() & rows["lines_sum_eur"].isna()]
    sentences = []
    for name in SERIES_NAMES:
        years = sorted({int(y) for y in blind[blind["series"] == name]["year"]})
        if not years:
            continue
        many = len(years) > 1
        sentences.append(
            f"{'Les totaux' if many else 'Le total'} {TOTAL_WORDS[name][many]} de "
            f"{list_of([str(y) for y in years])} "
            f"{'ne sont pas vérifiables' if many else 'n’est pas vérifiable'} : la source ne "
            f"donne pas {'leurs' if many else 'ses'} lignes."
        )
    return (Paragraph(" ".join(sentences)),) if sentences else ()


def three_blocks(mart: Mart, table: Table | None) -> tuple[Chart, tuple[Block, ...]]:
    """Return the chart of the three amounts and the blocks that explain what it draws."""
    frame = wide(mart)
    drawn = drawn_chart(frame, chart_table(frame))
    return drawn, (
        Paragraph(
            f"Les trois montants sont en euros de chaque année, dans la {WORLD}, pour le budget "
            "général. Les dépenses sont les dépenses nettes du budget général.",
            JsOnly(" Le choix « Voir » montre deux des trois montants, ou les trois."),
        ),
        Paragraph(
            "Les montants nets sont diminués des remboursements et dégrèvements d’impôts de "
            "l’État (l’argent rendu aux contribuables et les impôts annulés). "
            f"Jusqu’en {BREAK.year - 1}, ils l’étaient aussi de ceux des impôts locaux ; depuis "
            f"{BREAK.year}, ils ne le sont plus, selon la source. Le trait vertical marque cette "
            f"rupture : comparer {BREAK.year - 1} et {BREAK.year} traverse un changement de "
            "mesure."
        ),
        *ring_sentence(mart, table),
        drawn,
        *uncheckable_sentence(mart),
    )


def what_net_spending_holds() -> tuple[Block, ...]:
    """Return the paragraphs on the debt: the interest is in net spending, the principal is not."""
    return (
        Paragraph(
            "Les dépenses nettes du budget général contiennent les intérêts de la dette de l’État "
            "(la ligne « Charges de la dette de l’Etat »). Elles ne contiennent pas le "
            "remboursement du capital de la dette, sauf pour le programme 369, « Amortissement de "
            "la dette de l’État liée à la covid-19 »."
        ),
        Paragraph(
            "Dans la loi de finances pour 2024 (",
            Link("loi n° 2023-1322 du 29 décembre 2023, texte adopté n° 223", LAW_URL),
            "), le remboursement de la dette à moyen et long termes, "
            f"{number(155.3, 1)} Md€, est à part, dans le tableau de financement de l’article "
            "166. Dans la même loi, le programme 369 compte "
            f"{number(6.474951599, 1)} Md€ de crédits de paiement (ce que l’État peut payer "
            "dans l’année).",
        ),
    )


def other_pages() -> Paragraph:
    """Return the links to the pages that go with this one."""
    pages = (
        recettes_et_solde.PAGE,
        depenses.PAGE,
        budget_vote.PAGE,
        budget_execute.PAGE,
        ce_que_l_etat_possede_et_doit.PAGE,
    )
    parts: list[Inline] = ["Voir aussi : "]
    for place, page in enumerate(pages):
        parts += [PageLink(page.title, page.path), ", " if place < len(pages) - 2 else " et "]
    return Paragraph(*parts[:-1], ".")


def one_value(mart: Mart | None, column: str, **where: object) -> float | None:
    """Return the value of the column in the first row that matches, in euros, or `None`."""
    if mart is None:
        return None
    rows = mart.rows
    for name, value in where.items():
        rows = rows[rows[name] == value]
    value = none_if_missing(rows.iloc[0][column]) if len(rows) else None
    return None if value is None else float(value)


def last_amounts(frame: pd.DataFrame) -> tuple[int, dict[str, float]] | None:
    """Return the last year that has the three amounts, with them in euros, or `None`."""
    latest = latest_with(frame, HAD, DECIDED, DONE)
    if latest is None:
        return None
    return int(latest["year"]), {name: float(latest[name]) for name in SERIES_NAMES}


def summary(mart: Mart, drawn: Chart) -> Summary | None:
    """Return the answer and the three drawings of the page, on one scale, or `None`.

    The folder links the table of the chart, which gives the values of the three.
    """
    frame = wide(mart)
    if (last := last_amounts(frame)) is None:
        return None
    year, amounts = last
    marked = mart.rows[mart.rows["is_marked"]]
    highest = float(pd.concat([mart.rows["amount_eur"], marked["lines_sum_eur"]]).max()) / 1e9
    forms: tuple[tuple[str, Concept, Stage], ...] = (
        (HAD, "revenue", "outturn"),
        (DECIDED, "spending", "voted"),
        (DONE, "spending", "outturn"),
    )
    return Summary(
        f"En {year}, au budget général (comptabilité budgétaire), l’État a dépensé "
        f"{md(amounts[DONE])} Md€ et avait {md(amounts[HAD])} Md€, sans compter l’argent emprunté. "
        f"Le Parlement avait voté {md(amounts[DECIDED])} Md€.",
        tuple(
            small_bars(
                [(y, billions(v)) for y, v in zip(frame["year"], frame[name], strict=True)],
                concept,
                LONG_NAMES[name],
                unit="Md€ de chaque année",
                system=GENERAL_BUDGET,
                stage=stage,
                broken=BREAK,
                sums=[
                    (row["year"], billions(row["lines_sum_eur"]))
                    for row in marked[marked["series"] == name].to_dict("records")
                ],
                ends=(0, highest),
                last=f"{md(amounts[name])} Md€ en {year}",
            )
            for name, concept, stage in forms
        ),
        exhibits=(drawn,),
    )


def key_texts(
    marts: Marts, frame: pd.DataFrame, drawn: Chart
) -> tuple[tuple[KeyFigure, ...], tuple[KeyPoint, ...], tuple[Fact, ...]]:
    """Return the key figures, points and facts of the last year that has the three amounts."""
    if (last := last_amounts(frame)) is None:
        return (), (), ()
    year, amounts = last
    had, decided, done = (amounts[name] for name in SERIES_NAMES)
    figures = (
        KeyFigure(
            had / 1e9,
            1,
            "Md€",
            Paragraph(
                f"Ce que l’État avait en {year}, en milliards d’euros (Md€) : ses recettes nettes "
                "encaissées, moins ce qu’il reverse aux collectivités territoriales et à l’Union "
                "européenne (les prélèvements sur les recettes), plus les "
                f"{FONDS_EXPLAINED}. Ce montant ne compte ni l’argent emprunté, ni les recettes "
                "des comptes spéciaux et des budgets annexes (",
                Cite(drawn),
                ").",
            ),
        ),
        KeyFigure(
            decided / 1e9,
            1,
            "Md€",
            Paragraph(
                f"Le budget voté de {year} : les dépenses nettes du budget général que la loi de "
                "finances initiale autorisait. Il ne compte pas le budget rectifié en cours "
                "d’année (",
                Cite(drawn),
                ").",
            ),
        ),
        KeyFigure(
            done / 1e9,
            1,
            "Md€",
            Paragraph(
                f"Ce que l’État a dépensé en {year} : les dépenses nettes du budget général "
                "exécutées (",
                Cite(drawn),
                ").",
            ),
        ),
    )
    spent: list[Inline] = [
        f"En {year}, l’État a dépensé {md(done)} Md€, {md(abs(done - had))} Md€ "
        f"{more_or_less(done - had)} que les {md(had)} Md€ qu’il avait (",
        Cite(drawn),
        ").",
    ]
    if (balance := one_value(marts[BALANCE], "executed_eur", year=year)) is not None:
        spent += [
            f" Ce n’est pas le solde budgétaire de {year}, {deficit_or_surplus(balance)} : "
            "il compte aussi "
            "les comptes spéciaux et les budgets annexes (",
            PageLink(recettes_et_solde.PAGE.title, recettes_et_solde.PAGE.path),
            ").",
        ]
    fonds = one_value(marts[FONDS_REVENUE], "executed_eur", year=year, line_label=FONDS)
    in_fonds = f" En {year}, l’État en a encaissé {md(fonds)} Md€." if fonds else ""
    points = (
        KeyPoint(*spent),
        KeyPoint(
            f"En {year}, l’État a dépensé {md(abs(done - decided))} Md€ "
            f"{more_or_less(done - decided)} que le budget voté (",
            Cite(drawn),
            "). Cet écart ne mesure pas un dépassement : les dépenses exécutées contiennent ce "
            "que paient les fonds de concours et les attributions de produits, et le budget voté "
            f"ne le contient pas.{in_fonds}",
        ),
        KeyPoint(
            f"Les montants d’avant {BREAK.year} et ceux à partir de {BREAK.year} ne se comparent "
            "pas directement : la source change ce qu’elle retranche, les remboursements d’impôts "
            "locaux (",
            Cite(drawn),
            ").",
        ),
    )
    return figures, points, (Fact("Dernière année avec les trois montants", str(year)),)


def downloads(marts: Marts) -> tuple[Download, ...]:
    """Return the file of the mart, and the file of the view that the reader chooses."""
    if (mart := marts[THREE_WAY]) is None:
        return ()
    by_view = pd.concat(
        [
            mart.rows[mart.rows["series"].isin(series)].assign(view=view)
            for view, series in SERIES_OF_VIEW.items()
        ],
        ignore_index=True,
    )
    return (
        Download("trois-montants", RAW_FILE, mart.rows, (THREE_WAY,)),
        Download("trois-montants-vue", VIEW_FILE, by_view, (THREE_WAY,), (Filter(VIEW),)),
    )


def content(marts: Marts) -> Content:
    figures: tuple[KeyFigure, ...] = ()
    points: tuple[KeyPoint, ...] = ()
    facts: tuple[Fact, ...] = ()
    first: tuple[Block, ...] = mart_blocks(marts, lambda mart: (), THREE_WAY)
    table: Table | None = None
    told: Summary | None = None
    if (mart := marts[THREE_WAY]) is not None:
        table = marked_table(mart)
        drawn, first = three_blocks(mart, table)
        figures, points, facts = key_texts(marts, wide(mart), drawn)
        told = summary(mart, drawn)
    return Content(
        key_figures=figures,
        key_points=points,
        facts=facts,
        sections=(
            Section("Ce que l’État avait, ce qui a été voté, ce qui a été dépensé", first),
            Section("Ce que contiennent les dépenses nettes", what_net_spending_holds()),
            Section(
                "Les totaux de la source qui ne tombent pas juste",
                mart_blocks(marts, lambda mart: marked_part(table), THREE_WAY),
            ),
            Section("Pour aller plus loin", (other_pages(),)),
        ),
        downloads=downloads(marts),
        summary=told,
    )


PAGE = Page(
    path="finances-publiques.html",
    title="Vue d’ensemble",
    heading=QUESTION.text,
    folder="overview",
    content=content,
    marts=(THREE_WAY, BALANCE, FONDS_REVENUE),
    method=MethodPage.COMMON_RULES,
)
