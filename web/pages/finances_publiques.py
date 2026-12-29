"""The page « Vue d’ensemble »: what the State had, what the budget voted and what it spent.

It reads one mart of the dataset `finance` (`projects/public_finance/three_way.py`): for each year,
what the State had (its net revenue minus the levies on revenue, plus the fonds de concours), the
net spending of the initial finance law (« budget voté ») and the net spending of the execution.
Three charts on one scale answer the three questions, and the values are in one table that a fold
holds. The other marts only complete a sentence: the budget balance of the year, the fonds de
concours collected and the programmes of the spending, whose refunds explain why the page
« Dépenses » gives a larger total. A mart that is not published leaves its part with a message and
the rest of the page standing.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pandas as pd

from core.publish.mart import Mart
from web import voted_executed as ve
from web.amounts import billions, deficit_or_surplus, in_md, md, more_or_less
from web.chart_forms import year_bars
from web.chart_look import Concept, Stage
from web.charts import chart
from web.layout import section_id
from web.marts import latest_with, mart_blocks, none_if_missing
from web.model import (
    BeforeComparing,
    Block,
    Caveat,
    Chart,
    ChartRow,
    Cite,
    Column,
    Content,
    Download,
    Fold,
    Inline,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    PageLink,
    Paragraph,
    Question,
    Reading,
    Row,
    Section,
    Summary,
    Table,
)
from web.pages import depenses, recettes_et_solde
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
SERIES_NAMES = (HAD, DECIDED, DONE)
LAW_URL = "https://www.assemblee-nationale.fr/dyn/16/textes/l16t0223_texte-adopte-seance.pdf"
RAW_FILE_START = "Ce que l’État avait, le budget voté et ce que l’État a dépensé"
RAW_FILE = f"{RAW_FILE_START}, chaque année"
TOTAL_WORDS = {
    HAD: ("« Avait »", "« Avait »"),
    DECIDED: ("voté", "votés"),
    DONE: ("dépensé", "dépensés"),
}
QUESTION = Question("Que dépense l’État, et avec quel argent ?")
FORMS: tuple[tuple[str, Concept, Stage], ...] = (
    (HAD, "revenue", "outturn"),
    (DECIDED, "spending", "voted"),
    (DONE, "spending", "outturn"),
)
"""The series with what each draws: revenue, spending of the vote (an outline), spending."""
TITLES = {
    HAD: "Combien l’État avait-il ?",
    DECIDED: "Combien le Parlement a-t-il voté ?",
    DONE: "Combien l’État a-t-il dépensé ?",
}
CHART_NAMES = {
    HAD: "trois-montants-avait",
    DECIDED: "trois-montants-vote",
    DONE: "trois-montants-depense",
}
SAME_SUM = "même montant"
NO_SUM = "pas vérifiable"
NO_AMOUNT = "pas de montant"
MARGIN = 1.0
"""The euros that a published total may differ from the sum of its lines or from another total."""
REFUNDS_TOLERANCE = 1e6
"""The euros that the total of « Dépenses » less its State refunds may miss this page by."""


def wide(mart: Mart) -> pd.DataFrame:
    """Return one row for each year, with a column for each series and one for each mark.

    The columns `had`, `decided` and `done` are in euros, `None` where the source lacks the amount;
    `marked_<series>` is true for a total that differs from the sum of its lines,
    `blind_<series>` for a total that the source gives with no lines to add up, and
    `lines_<series>` is the sum of those lines.
    """
    rows = mart.rows.copy()
    rows["year"] = rows["year"].astype(int)
    rows["unverifiable"] = rows["amount_eur"].notna() & rows["lines_sum_eur"].isna()

    def pivot(values: str, prefix: str = "") -> pd.DataFrame:
        found = rows.pivot(index="year", columns="series", values=values)
        return found.reindex(columns=list(SERIES_NAMES)).add_prefix(prefix)

    amounts = pivot("amount_eur")
    marks, blind, lines = (
        pivot("is_marked", "marked_"),
        pivot("unverifiable", "blind_"),
        pivot("lines_sum_eur", "lines_"),
    )
    return amounts.join(marks).join(blind).join(lines).reset_index().sort_values("year")


def values_of(frame: pd.DataFrame, name: str) -> list[tuple[int, float | None]]:
    """Return the years of a series with their amounts in billions of euros."""
    return [(int(y), billions(v)) for y, v in zip(frame["year"], frame[name], strict=True)]


def sums_of(frame: pd.DataFrame, name: str) -> list[tuple[int, float | None]]:
    """Return the sum of the lines of the years whose published total differs from it."""
    marked = frame[frame[f"marked_{name}"].eq(True)]
    return [
        (int(y), billions(v)) for y, v in zip(marked["year"], marked[f"lines_{name}"], strict=True)
    ]


def highest(mart: Mart) -> float:
    """Return the highest amount of the three series, or of the sum of their lines, in billions."""
    marked = mart.rows[mart.rows["is_marked"]]
    return float(pd.concat([mart.rows["amount_eur"], marked["lines_sum_eur"]]).max()) / 1e9


def last_amounts(frame: pd.DataFrame) -> tuple[int, dict[str, float]] | None:
    """Return the last year that has the three amounts, with them in euros, or `None`."""
    latest = latest_with(frame, HAD, DECIDED, DONE)
    if latest is None:
        return None
    return int(latest["year"]), {name: float(latest[name]) for name in SERIES_NAMES}


def table_of(frame: pd.DataFrame) -> Table:
    """Return the values of the three charts: one row for each year, the newest year first.

    The fourth amount is the sum of the lines of the spending, as text: a number for a total that
    differs from it, « même montant », or the reason why nothing can be compared.
    """

    def lines_text(row: dict[Any, Any]) -> str:
        if none_if_missing(row[DONE]) is None:
            return NO_AMOUNT
        if row[f"blind_{DONE}"] is True:
            return NO_SUM
        if row[f"marked_{DONE}"] is True:
            return md(row[f"lines_{DONE}"], 2)
        return SAME_SUM

    years = frame.sort_values("year", ascending=False).to_dict("records")
    first, last = int(frame["year"].min()), int(frame["year"].max())
    return Table(
        "Année",
        (
            Column("Ce que l’État avait (Md€)", 1),
            Column("Budget voté (Md€)", 1),
            Column("Dépensé : total publié (Md€)", 1),
            Column("Dépensé : somme des lignes (Md€)"),
        ),
        tuple(
            Row(
                str(r["year"]),
                (billions(r[HAD]), billions(r[DECIDED]), billions(r[DONE]), lines_text(r)),
            )
            for r in years
        ),
        caption=f"{RAW_FILE_START}, de {first} à {last}",
        broken=BREAK,
        row_name="année",
    )


def readings_of(frame: pd.DataFrame) -> dict[str, Reading]:
    """Return the reading of each series, with what its figure leaves out."""
    ends = {
        HAD: "sans compter l’argent emprunté",
        DECIDED: "dans la loi de finances initiale",
        DONE: "dans le total publié",
    }
    found = {}
    for name in SERIES_NAMES:
        reading = since_break(zip(frame["year"], frame[name], strict=True), in_md, BREAK)
        found[name] = replace(reading, beside=f"{reading.beside}, {ends[name]}")
    return found


def charts_of(mart: Mart, table: Table) -> ChartRow:
    """Return the three charts, one for each question, on one scale and with one table."""
    frame = wide(mart)
    top = highest(mart)
    read = readings_of(frame)
    return ChartRow(
        tuple(
            chart(
                CHART_NAMES[series],
                TITLES[series],
                year_bars(
                    values_of(frame, series),
                    concept,
                    unit="Md€",
                    stage=stage,
                    broken=BREAK,
                    sums=sums_of(frame, series),
                    top=top,
                ),
                table=table,
                system=GENERAL_BUDGET,
                sources=SITUATION_SOURCES,
                readings=(read[series],),
                file="trois-montants",
            )
            for series, concept, stage in FORMS
        )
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
    return f"{row['year']}, {what[str(row['series'])]}"


def marked_table(mart: Mart) -> Table | None:
    """Return the totals that differ from the sum of their lines, or `None` when none does."""
    marked = mart.rows[mart.rows["is_marked"]].sort_values(["year", "series"])
    if marked.empty:
        return None
    return doubtful_totals(
        (row_name(r), r["amount_eur"], r["lines_sum_eur"], r["gap_eur"])
        for r in marked.to_dict("records")
    )


def marked_years(mart: Mart) -> list[int]:
    """Return the years with a total that differs from the sum of its lines."""
    return sorted({int(y) for y in mart.rows.loc[mart.rows["is_marked"], "year"]})


def where_it_comes_from(frame: pd.DataFrame) -> list[str]:
    """Return a sentence for each marked spending total taken from the year before.

    The match is computed from the neighbours in the data: the same sentence on another data
    would be false, and a page does not type it.
    """
    sentences = []
    by_year = frame.set_index("year")
    for year in by_year.index[by_year[f"marked_{DONE}"].eq(True)]:
        if year - 1 not in by_year.index:
            continue
        before, total = by_year.loc[year - 1], float(by_year.loc[year, DONE])
        if abs(total - float(before[DONE])) <= MARGIN:
            sentences.append(f"Le total publié pour {year} est celui de {year - 1}.")
        elif (lines := none_if_missing(before[f"lines_{DONE}"])) is not None and (
            abs(total - float(lines)) <= MARGIN
        ):
            sentences.append(
                f"Le total publié pour {year} est égal à la somme des lignes de {year - 1}."
            )
    return sentences


def sum_sentences(mart: Mart, table: Table | None, frame: pd.DataFrame) -> tuple[Paragraph, ...]:
    """Return what a reader who sees no mark finds: each series with its years and its sums."""
    marked = mart.rows[mart.rows["is_marked"]].sort_values("year")
    if marked.empty or table is None:
        return ()
    sentences = []
    for name in SERIES_NAMES:
        own = marked[marked["series"] == name]
        if own.empty:
            continue
        when = period([int(y) for y in own["year"]])
        sums = list_of([f"{md(v, 2)} Md€" for v in own["lines_sum_eur"]])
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
    sentences += where_it_comes_from(frame)
    return (
        Paragraph(
            f"{' '.join(sentences)} Les graphiques montrent le total publié, avec un trait à la "
            "somme de ses lignes (",
            Cite(table),
            ").",
        ),
    )


def uncheckable_sentence(mart: Mart) -> str:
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
    return " ".join(sentences)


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


def one_value(mart: Mart | None, column: str, **where: object) -> float | None:
    """Return the value of the column in the first row that matches, in euros, or `None`."""
    if mart is None:
        return None
    rows = mart.rows
    for name, value in where.items():
        rows = rows[rows[name] == value]
    value = none_if_missing(rows.iloc[0][column]) if len(rows) else None
    return None if value is None else float(value)


def balance_caveat(marts: Marts, year: int, had: float, done: float) -> Caveat:
    """Return the answer to « is the gap between spending and what the State had the deficit? »."""
    parts: list[Inline] = [
        f"Non. Les {md(abs(done - had))} Md€ d’écart entre ce que l’État a dépensé et ce qu’il "
        f"avait en {year} ne sont pas le solde budgétaire de {year}"
    ]
    balance = one_value(marts[BALANCE], "executed_eur", year=year)
    parts.append(f", {deficit_or_surplus(balance)}" if balance is not None else "")
    parts += [
        " : le solde compte aussi les comptes spéciaux et les budgets annexes (",
        PageLink(recettes_et_solde.PAGE.title, recettes_et_solde.PAGE.path),
        "). Ce que l’État avait ne compte pas l’argent emprunté.",
    ]
    return Caveat(f"{md(done)} moins {md(had)} : est-ce le déficit ?", (Paragraph(*parts),))


def refunds_caveat() -> Caveat:
    """Return the answer to « can the years before and after the break be compared? »."""
    return Caveat(
        f"Peut-on comparer {BREAK.year - 1} et {BREAK.year} ?",
        (
            Paragraph(
                "Les montants nets sont diminués des remboursements et dégrèvements d’impôts de "
                "l’État (l’argent rendu aux contribuables et les impôts annulés). "
                f"Jusqu’en {BREAK.year - 1}, ils l’étaient aussi de ceux des impôts locaux ; "
                f"depuis {BREAK.year}, ils ne le sont plus, selon la source. Le trait vertical "
                f"marque cette rupture : comparer {BREAK.year - 1} et {BREAK.year} traverse un "
                "changement de mesure."
            ),
        ),
    )


def totals_caveat(mart: Mart, table: Table | None, frame: pd.DataFrame) -> tuple[Caveat, ...]:
    """Return the question on the totals that miss their lines, none when each one adds up."""
    if table is None:
        return ()
    years = marked_years(mart)
    when = period(years).lower()
    return (
        Caveat(
            f"Pourquoi deux totaux {when} ?",
            sum_sentences(mart, table, frame),
        ),
    )


def refunds_fold(marts: Marts, year: int, decided: float, done: float) -> Fold | None:
    """Return why the page « Dépenses » gives other totals and a gap of the other sign, or `None`.

    The spending of the general budget on that page less the programme 200 (the refunds and rebates
    of State taxes) is this page's total: the fold exists only when it holds for the executed
    amounts, and its paragraph on the gap only when it holds for the voted ones too (until 2022 the
    net amounts also leave out the programme 201).

    Args:
        marts: The marts of the page.
        year: The year of the figures.
        decided: The budget voted of the year, in euros.
        done: The spending of the year, in euros.
    """
    if (programmes := marts[depenses.PROGRAMMES]) is None:
        return None
    rows = ve.prepare(programmes.rows)
    general = rows[(rows["year"] == year) & (rows["budget_part"] == "BG")]

    def amount(stage: str, code: str | None = None) -> Decimal:
        kept = general if code is None else general[general["programme_code"] == code]
        return sum((v for v in kept[stage] if v is not None), Decimal(0))

    whole, state, local = amount("executed"), amount("executed", "200"), amount("executed", "201")
    if not state or abs(float(whole - state) - done) > REFUNDS_TOLERANCE:
        return None
    blocks: list[Block] = [
        Paragraph(
            f"La page « {depenses.PAGE.title} » compte tous les programmes du budget général : "
            f"{md(whole)} Md€ en {year}. Cette page laisse de côté les remboursements et "
            f"dégrèvements d’impôts de l’État (programme 200), {md(state)} Md€ : "
            f"{md(whole)} − {md(state)} = {md(done)} Md€."
        )
    ]
    voted, state_voted = amount("voted"), amount("voted", "200")
    if abs(float(voted - state_voted) - decided) <= REFUNDS_TOLERANCE:
        gap, state_gap = whole - voted, state - state_voted
        blocks.append(
            Paragraph(
                f"La page « {depenses.PAGE.title} » donne, pour {year}, {md(abs(gap))} Md€ "
                f"{more_or_less(gap)} que le vote. Elle compte aussi les remboursements et "
                f"dégrèvements d’impôts de l’État (programme 200) : {md(state)} Md€ dépensés pour "
                f"{md(state_voted)} Md€ votés, soit {md(abs(state_gap))} Md€ "
                f"{more_or_less(state_gap)}. Sans eux, l’écart devient "
                f"{md(abs(done - decided))} Md€ {more_or_less(done - decided)} (",
                PageLink(depenses.PAGE.title, depenses.PAGE.path),
                ").",
            )
        )
    if local and year >= BREAK.year:
        blocks.append(
            Paragraph(
                f"Le programme 201, les remboursements et dégrèvements d’impôts locaux, "
                f"{md(local)} Md€ en {year}, est dans les deux totaux depuis {BREAK.year}."
            )
        )
    return Fold(
        f"La page « {depenses.PAGE.title} » donne {md(whole)} Md€ pour {year}, et cette page "
        f"{md(done)} Md€ : la différence est {md(state)} Md€ de remboursements "
        "et dégrèvements d’impôts de l’État (programme 200)",
        tuple(blocks),
    )


def vote_fold(marts: Marts, year: int, decided: float, done: float) -> Fold:
    """Return why spending above the vote is not an overrun, with the fonds de concours."""
    fonds = one_value(marts[FONDS_REVENUE], "executed_eur", year=year, line_label=FONDS)
    in_fonds = f" En {year}, l’État en a encaissé {md(fonds)} Md€." if fonds else ""
    return Fold(
        "Dépenser plus que le budget voté n’est pas un dépassement",
        (
            Paragraph(
                f"En {year}, l’État a dépensé {md(abs(done - decided))} Md€ "
                f"{more_or_less(done - decided)} que le budget voté. Cet écart ne mesure pas un "
                "dépassement : les dépenses exécutées contiennent ce que paient les fonds de "
                "concours et les attributions de produits, et le budget voté ne le contient "
                f"pas.{in_fonds}"
            ),
            Paragraph(
                "Le budget voté est celui de la loi de finances initiale : il ne compte pas le "
                "budget rectifié en cours d’année."
            ),
        ),
    )


def had_fold(year: int) -> Fold:
    """Return what « ce que l’État avait » is made of."""
    return Fold(
        "« Ce que l’État avait » : ses recettes nettes et les fonds de concours, sans l’argent "
        "emprunté",
        (
            Paragraph(
                f"Ce que l’État avait en {year}, en milliards d’euros (Md€) : ses recettes nettes "
                "encaissées, moins ce qu’il reverse aux collectivités territoriales et à l’Union "
                "européenne (les prélèvements sur les recettes), plus les "
                f"{FONDS_EXPLAINED}. Ce montant ne compte ni l’argent emprunté, ni les recettes "
                "des comptes spéciaux et des budgets annexes."
            ),
        ),
    )


def totals_fold(mart: Mart, table: Table | None) -> Fold | None:
    """Return the fold of the totals that miss their lines, with their table."""
    if table is None:
        return None
    marked = table.rows
    count = len(marked)
    marked_rows = mart.rows[mart.rows["is_marked"]].sort_values(["year", "series"])
    gaps = list_of([f"{md(abs(float(gap)), 2)} Md€" for gap in marked_rows["gap_eur"]])
    return Fold(
        f"{count} {'total' if count == 1 else 'totaux'} de la source ne tombe"
        f"{'' if count == 1 else 'nt'} pas juste : écart{'' if count == 1 else 's'} de {gaps}",
        (
            Paragraph(
                f"Pour {count} {'montant' if count == 1 else 'montants'}, le total que la source "
                "publie s’écarte de la somme de ses lignes de plus d’un euro. Les graphiques et "
                "le tableau de la page montrent le total tel que la source le publie, et le "
                "tableau ci-dessous donne la somme de ses lignes à côté. Nous ne corrigeons "
                "aucun des deux."
            ),
            table,
        ),
        id=section_id("Les totaux de la source qui ne tombent pas juste"),
    )


def summary(mart: Mart, drawn: Chart) -> Summary | None:
    """Return the answer and the three drawings of the page, on one scale, or `None`.

    The folder links the table of the chart, which gives the values of the three.
    """
    frame = wide(mart)
    if (last := last_amounts(frame)) is None:
        return None
    year, amounts = last
    top = highest(mart)
    return Summary(
        f"En {year}, au budget général (comptabilité budgétaire), l’État a dépensé "
        f"{md(amounts[DONE])} Md€ et avait {md(amounts[HAD])} Md€, sans compter l’argent emprunté. "
        f"Le Parlement avait voté {md(amounts[DECIDED])} Md€.",
        tuple(
            small_bars(
                values_of(frame, name),
                concept,
                LONG_NAMES[name],
                unit="Md€ de chaque année",
                system=GENERAL_BUDGET,
                stage=stage,
                broken=BREAK,
                sums=sums_of(frame, name),
                ends=(0, top),
                last=f"{md(amounts[name])} Md€ en {year}",
            )
            for name, concept, stage in FORMS
        ),
        exhibits=(drawn,),
    )


def downloads(marts: Marts) -> tuple[Download, ...]:
    """Return the file of the mart: the three charts draw from it."""
    if (mart := marts[THREE_WAY]) is None:
        return ()
    return (Download("trois-montants", RAW_FILE, mart.rows, (THREE_WAY,)),)


def blocks_of_page(marts: Marts, mart: Mart) -> tuple[tuple[Block, ...], Summary | None]:
    """Return the blocks of the only section and the summary, from the mart of the three amounts."""
    frame = wide(mart)
    table = table_of(frame)
    row = charts_of(mart, table)
    marked = marked_table(mart)
    blocks: list[Block] = [row]
    folds: list[Fold | None] = [
        Fold(f"Le tableau, de {int(frame['year'].min())} à {int(frame['year'].max())}", (table,))
    ]
    caveats = [refunds_caveat(), *totals_caveat(mart, marked, frame)]
    if (last := last_amounts(frame)) is not None:
        year, amounts = last
        caveats.insert(0, balance_caveat(marts, year, amounts[HAD], amounts[DONE]))
        folds += [
            refunds_fold(marts, year, amounts[DECIDED], amounts[DONE]),
            vote_fold(marts, year, amounts[DECIDED], amounts[DONE]),
            had_fold(year),
        ]
    folds.append(
        Fold(
            "Ce que contiennent les dépenses nettes : les intérêts de la dette, pas son "
            "remboursement",
            what_net_spending_holds(),
            id=section_id("Ce que contiennent les dépenses nettes"),
        )
    )
    if blind := uncheckable_sentence(mart):
        folds.append(
            Fold(
                blind,
                (Paragraph("La page montre ce total tel que la source le publie."),),
            )
        )
    folds.append(totals_fold(mart, marked))
    blocks.append(BeforeComparing(tuple(caveats[:3])))
    blocks += [fold for fold in folds if fold is not None]
    return tuple(blocks), summary(mart, row.charts[-1])


def content(marts: Marts) -> Content:
    told: Summary | None = None
    blocks: tuple[Block, ...] = mart_blocks(marts, lambda mart: (), THREE_WAY)
    if (mart := marts[THREE_WAY]) is not None:
        blocks, told = blocks_of_page(marts, mart)
    return Content(
        sections=(Section("Ce que l’État avait, ce qui a été voté, ce qui a été dépensé", blocks),),
        downloads=downloads(marts),
        summary=told,
    )


PAGE = Page(
    path="finances-publiques.html",
    title="Vue d’ensemble",
    heading=QUESTION.text,
    folder="overview",
    content=content,
    marts=(THREE_WAY, BALANCE, FONDS_REVENUE, depenses.PROGRAMMES),
    method=MethodPage.COMMON_RULES,
)
