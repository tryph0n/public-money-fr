"""The page « Finances publiques »: what the State had, what the budget voted and what it spent.

It reads one mart of the dataset `finance` (`projects/public_finance/three_way.py`): for each year,
what the State had (its net revenue minus the levies on revenue, plus the fonds de concours), the
net spending of the initial finance law (« budget voté ») and the net spending of the execution.
The two other marts only complete a sentence: the budget balance of the year and the fonds de
concours collected. A mart that is not published leaves its part with a message and the rest of the
page standing.

The page reuses helpers of `web.pages.recettes_et_solde` (amounts in billions, the break rule, the
words of the doubtful totals): they belong in a shared module of `web/`, and that move is left to
a ticket of its own.
"""

from typing import Any

import altair as alt
import pandas as pd

from core.publish.mart import Mart
from projects.public_finance.totals_check import PSR_TOTAL, SPENDING_TOTAL
from web.charts import chart, chosen, fill, label, look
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
    Inline,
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
    Row,
    Section,
    Select,
    Table,
)
from web.pages import (
    budget_execute,
    budget_vote,
    ce_que_l_etat_possede_et_doit,
    depenses,
    recettes_et_solde,
)
from web.pages.recettes_et_solde import (
    BREAK_YEAR,
    FONDS,
    FONDS_EXPLAINED,
    TEXT_NAMES,
    TOTAL_NAMES,
    WORLD,
    billions,
    break_rule,
    five_years,
    latest_with,
    md,
    more_or_less,
    signed,
    styled,
)
from web.typography import number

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
LABEL_SHIFT = {HAD: 18, DECIDED: 18, DONE: -8}
QUESTION = Question(
    "Comment se comparent ce qu’annoncent les gouvernements successifs, ce que vote le Parlement "
    "et ce que l’État dépense et encaisse ? Et avec l’état des finances de l’État à ce moment ?"
)


def wide(mart: Mart) -> pd.DataFrame:
    """Return one row for each year, with a column for each series and one for each mark.

    The columns `had`, `decided` and `done` are in euros, `None` where the source lacks the amount;
    `marked_<series>` is true for a total that differs from the sum of its lines.
    """
    rows = mart.rows.copy()
    rows["year"] = rows["year"].astype(int)
    amounts = rows.pivot(index="year", columns="series", values="amount_eur")
    marks = rows.pivot(index="year", columns="series", values="is_marked").add_prefix("marked_")
    return amounts.join(marks).reset_index().sort_values("year")


def chart_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Return the amounts to draw: one row for each view, year and series that the view shows."""
    pieces = []
    for view, series in SERIES_OF_VIEW.items():
        for name in series:
            kept = frame[["year", name]].dropna()
            pieces.append(
                pd.DataFrame(
                    {
                        "view": view,
                        "year": kept["year"],
                        "series": name,
                        "name": NAMES[name],
                        "amount": [billions(v) for v in kept[name]],
                    }
                )
            )
    return pd.concat(pieces, ignore_index=True)


def drawn_chart(frame: pd.DataFrame, table: Table) -> Chart:
    """Return the chart of the series of the chosen view, with their end labels and the break.

    The three series differ by their shape, their line and the name at their end, so a reader who
    sees no colour tells them apart. The two spending series end at nearly the same height, so
    the label of the voted one sits under its point and the one of the executed one above.
    """
    rows = chart_rows(frame)
    ends = rows.loc[rows.groupby(["view", "series"])["year"].idxmax()]
    top = float(rows["amount"].max())
    x = alt.X(
        "year:O",
        title="Année",
        axis=alt.Axis(labelAngle=0, values=five_years(sorted(rows["year"].unique().tolist()))),
    )
    y = alt.Y(
        "amount:Q",
        title="Milliards d’euros",
        axis=alt.Axis(format=",.0f"),
        scale=alt.Scale(domain=[0, 100 * (int(top // 100) + 1)]),
    )
    shown = alt.datum.view == chosen(VIEW)
    lines = {HAD: look("revenue"), DECIDED: look("spending", "voted"), DONE: look("spending")}
    marks = {HAD: fill("revenue"), DECIDED: fill("spending", "voted"), DONE: fill("spending")}
    layers: list[Any] = []
    for name in (HAD, DECIDED, DONE):
        own = alt.Chart(rows[rows["series"] == name]).encode(x=x, y=y)
        layers.append(own.mark_line(**styled(lines[name])).transform_filter(shown))
        layers.append(
            own.mark_point(shape=SHAPES[name], size=60, **styled(marks[name])).transform_filter(
                shown
            )
        )
        last = alt.Chart(ends[ends["series"] == name]).encode(x=x, y=y, text="name:N")
        tone = styled(label("revenue")) if name == HAD else {}
        layers.append(
            last.mark_text(
                align="right", baseline="middle", dy=LABEL_SHIFT[name], **tone
            ).transform_filter(shown)
        )
    title = (
        "Ce que l’État avait, le budget voté et ce que l’État a dépensé, par année, "
        f"{WORLD}, budget général, en euros de chaque année. Le trait vertical marque la rupture "
        f"de {BREAK_YEAR}"
    )
    return chart(
        "trois-montants",
        title,
        alt.layer(*layers, break_rule(), width="container"),
        (VIEW,),
        table,
    )


def marked_names(row: dict[Any, Any]) -> str:
    """Return the series of a year whose total differs from its lines, or « non »."""
    found = [NAMES[name].lower() for name in (HAD, DECIDED, DONE) if row[f"marked_{name}"] is True]
    return ", ".join(found) if found else "non"


def chart_table(frame: pd.DataFrame) -> Table:
    """Return the values of the chart: one row for each year, the three series together."""
    return Table(
        "Année",
        (
            Column("Ce que l’État avait (Md€)", 1),
            Column("Budget voté (Md€)", 1),
            Column("Dépensé (Md€)", 1),
            Column("Total publié à vérifier"),
        ),
        tuple(
            Row(
                str(r["year"]),
                (billions(r[HAD]), billions(r[DECIDED]), billions(r[DONE]), marked_names(r)),
            )
            for r in frame.to_dict("records")
        ),
    )


def row_name(row: dict[Any, Any]) -> str:
    """Return the name of a doubtful total, with the words of the page « Recettes et solde »."""
    spending = TOTAL_NAMES[SPENDING_TOTAL]
    what = {
        HAD: f"{TEXT_NAMES['Exécution']} : ce que l’État avait, calculé avec les "
        f"{TOTAL_NAMES[PSR_TOTAL]}",
        DECIDED: f"{TEXT_NAMES['LFI']} : {spending}",
        DONE: f"{TEXT_NAMES['Exécution']} : {spending}",
    }
    return f"{row['year']}, {what[row['series']]}"


def marked_part(mart: Mart) -> tuple[Block, ...]:
    """Return the totals that differ from the sum of their lines, as published, with that sum."""
    marked = mart.rows[mart.rows["is_marked"]].sort_values(["year", "series"])
    if marked.empty:
        return (
            Paragraph("Chaque total publié retombe sur la somme de ses lignes, à un euro près."),
        )
    table = Table(
        "Total",
        (
            Column("Total publié (Md€)", 2),
            Column("Somme des lignes (Md€)", 2),
            Column("Écart : total moins somme (Md€)", 2),
        ),
        tuple(
            Row(
                row_name(r),
                (billions(r["amount_eur"]), billions(r["lines_sum_eur"]), billions(r["gap_eur"])),
            )
            for r in marked.to_dict("records")
        ),
        caption="Totaux dont la somme des lignes ne retombe pas sur le total publié",
    )
    return (
        Paragraph(
            f"Pour {len(marked)} {'montant' if len(marked) == 1 else 'montants'}, le total que "
            "la source publie s’écarte de la somme de ses lignes de plus d’un euro. Les "
            "graphiques et les tableaux de la page montrent le total tel que la source le "
            "publie, et le tableau ci-dessous donne la somme de ses lignes à côté. Nous ne "
            "corrigeons aucun des deux."
        ),
        table,
    )


def three_blocks(frame: pd.DataFrame) -> tuple[Chart, tuple[Block, ...]]:
    """Return the chart of the three amounts and the blocks that explain what it draws."""
    drawn = drawn_chart(frame, chart_table(frame))
    return drawn, (
        Paragraph(
            f"Les trois montants sont en euros de chaque année, dans la {WORLD}, pour le budget "
            "général. Les dépenses sont les dépenses nettes du budget général. Le choix « Voir » "
            "montre deux des trois montants, ou les trois."
        ),
        Paragraph(
            "Les trois courbes se distinguent sans la couleur : un rond, un triangle et un carré "
            "marquent les années, le budget voté est tracé plus fin que ce que l’État a dépensé, "
            "et chacune porte son nom à son dernier point. Le trait vertical marque la rupture de "
            f"{BREAK_YEAR} : jusqu’en 2022, les totaux nets sont aussi diminués des remboursements "
            "et dégrèvements d’impôts locaux ; depuis 2023, ils ne le sont plus, selon la source. "
            "Comparer 2022 et 2023 traverse donc un changement de mesure."
        ),
        drawn,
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
            "), la charge de la dette et la trésorerie de l’État, en crédits évaluatifs, est de "
            f"{number(51.375, 1)} Md€ de crédits de paiement et la charge de la dette de SNCF "
            f"Réseau reprise par l’État de {number(0.807, 1)} Md€. L’amortissement de la dette à "
            f"moyen et long termes, {number(155.3, 1)} Md€, figure au tableau de financement de "
            "l’article 166, hors des dépenses. Le programme 369 compte "
            f"{number(6.474951599, 1)} Md€ de crédits de paiement.",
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


def key_texts(
    marts: Marts, frame: pd.DataFrame, drawn: Chart
) -> tuple[tuple[KeyFigure, ...], tuple[KeyPoint, ...], tuple[Fact, ...]]:
    """Return the key figures, points and facts of the last year that has the three amounts."""
    latest = latest_with(frame, HAD, DECIDED, DONE)
    if latest is None:
        return (), (), ()
    year = int(latest["year"])
    had, decided, done = (float(latest[name]) for name in (HAD, DECIDED, DONE))
    figures = (
        KeyFigure(
            had / 1e9,
            1,
            "Md€",
            Paragraph(
                f"Ce que l’État avait en {year}, en milliards d’euros (Md€) : ses recettes nettes "
                "encaissées, moins ce qu’il reverse aux collectivités territoriales et à l’Union "
                "européenne (les prélèvements sur les recettes), plus les "
                f"{FONDS_EXPLAINED} (",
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
                "finances initiale autorisait. Il ne compte pas les lois de finances "
                "rectificatives (",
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
            f" Ce n’est pas le solde budgétaire de {year}, {signed(balance)} : il compte aussi "
            "les comptes spéciaux et les budgets annexes (",
            PageLink(recettes_et_solde.PAGE.title, recettes_et_solde.PAGE.path),
            ").",
        ]
    fonds = one_value(marts[FONDS_REVENUE], "executed_eur", year=year, line_label=FONDS)
    in_fonds = (
        f" Les fonds de concours encaissés en {year} sont de {md(fonds)} Md€." if fonds else ""
    )
    points = (
        KeyPoint(*spent),
        KeyPoint(
            f"En {year}, l’État a dépensé {md(abs(done - decided))} Md€ "
            f"{more_or_less(done - decided)} que le budget voté (",
            Cite(drawn),
            "). Une partie de cet écart n’est pas un dépassement : les dépenses exécutées "
            "contiennent ce que payent les fonds de concours, et le budget voté ne le contient "
            f"pas.{in_fonds}",
        ),
        KeyPoint(
            f"Les montants d’avant {BREAK_YEAR} et ceux d’après ne se comparent pas directement : "
            "la source change ce qu’elle retranche, les remboursements d’impôts locaux (",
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
    if (mart := marts[THREE_WAY]) is not None:
        frame = wide(mart)
        drawn, first = three_blocks(frame)
        figures, points, facts = key_texts(marts, frame, drawn)
    return Content(
        question=QUESTION,
        key_figures=figures,
        key_points=points,
        facts=facts,
        sections=(
            Section("Ce que l’État avait, ce qui a été voté, ce qui a été dépensé", first),
            Section("Ce que contiennent les dépenses nettes", what_net_spending_holds()),
            Section(
                "Les totaux de la source qui ne tombent pas juste",
                mart_blocks(marts, marked_part, THREE_WAY),
            ),
            Section("Pour aller plus loin", (other_pages(),)),
        ),
        downloads=downloads(marts),
    )


PAGE = Page(
    path="finances-publiques.html",
    title="Finances publiques",
    content=content,
    marts=(THREE_WAY, BALANCE, FONDS_REVENUE),
    method=MethodPage.COMMON_RULES,
)
