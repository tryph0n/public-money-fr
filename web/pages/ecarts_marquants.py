"""The page « Écarts marquants »: the entries that the fixed rules select, and their files.

The rules, their thresholds and the words that each entry needs are in `docs/highlights_rules.md`.
The mart `highlights` holds the entries in the order of the page, so this module selects and sorts
nothing. It cannot import `projects`, so it writes the numbers of the rules and their thresholds
again, and `tests/test_page_ecarts_marquants.py` compares them with `highlights_rules`.

Design references, taken from the sources of the page and not from a template:

- The entries read like the numbered observations of a report of the Cour des comptes: the years and
  the subject first, the figures under them, then where to check. They have no rank number, because
  the order is the size of the gap and not a note.
- The first screen names the first entry of each list, and says that it is the first of its list and
  not the largest gap of the budget: some large gaps meet no rule.
"""

from collections.abc import Iterable, Iterator
from pathlib import PurePosixPath
from typing import Any, cast

import pandas as pd

from core.publish.card import CATALOGUE_URL, DOCS_URL
from web.amounts import amount_text, more_or_less
from web.marts import NOT_PUBLISHED
from web.model import (
    Block,
    Content,
    Download,
    Entries,
    Entry,
    Fact,
    Inline,
    KeyFigure,
    Link,
    MartRef,
    Marts,
    MethodPage,
    Page,
    PageLink,
    Paragraph,
    Question,
    Section,
    SectionLink,
    SourceLink,
)
from web.pages import budget_execute, depenses, recettes_et_solde
from web.pages.rules import commitments, debt_arithmetic, forecast_realism
from web.pages.rules.wording import points
from web.state_budget import FONDS_EXPLAINED, TEXT_NAMES
from web.typography import list_of, number

HIGHLIGHTS = MartRef(
    "finance",
    "highlights",
    (
        "rule",
        "first_year",
        "last_year",
        "figures_year",
        "budget_part",
        "programme_code",
        "programme_label",
        "programme_kind",
        "line_label",
        "legislative_text",
        "voted_eur",
        "executed_eur",
        "gap_eur",
        "gap_pct",
        "gap_gdp_points",
        "funds_attached_eur",
        "gap_without_funds_eur",
        "gap_without_funds_pct",
        "commitment_deviation_points",
        "stable_balance_gap_points",
        "growth_error_points",
        "total_eur",
        "lines_sum_eur",
        "page",
        "source_ids",
    ),
)
VOTED_FILES = MartRef(
    "finance",
    "spending_voted_executed_programme",
    ("year", "budget_part", "voted_source_id"),
)

FAR_FROM_VOTE = 1
REVENUE_FAR_FROM_FORECAST = 2
RULES_DISAGREE = 3
TOTAL_UNLIKE_LINES = 4
NO_VOTED_CREDITS = 5
FINDINGS = (FAR_FROM_VOTE, REVENUE_FAR_FROM_FORECAST, RULES_DISAGREE, NO_VOTED_CREDITS)
"""The rules on the budget, in the order of the page. Rule 4 is on the files, in its own block."""

HEADINGS = {
    FAR_FROM_VOTE: "Programmes loin de leur budget voté",
    REVENUE_FAR_FROM_FORECAST: "Recettes loin de la prévision",
    RULES_DISAGREE: "Années où les trois règles ne vont pas dans le même sens",
    NO_VOTED_CREDITS: "Programmes sans crédits au budget voté",
    TOTAL_UNLIKE_LINES: "Anomalies des sources",
}
DISAGREEMENT_POINTS = 0.5
ENTRIES_SHOWN = 10
"""The entries that a long list shows. The others are closed: the lists are sorted by size, so the
main gaps are the first ones, and the page with all its entries is too long for a phone."""
KIND_LABELS = {"loans_and_advances": "prêts et avances", "guarantees": "garanties"}

DETAIL_PAGES = {
    PurePosixPath(page.path).stem: page
    for page in (depenses.PAGE, recettes_et_solde.PAGE, budget_execute.PAGE)
}
DETAIL_SECTIONS = {
    REVENUE_FAR_FROM_FORECAST: (recettes_et_solde.REVENUE_HEADING,),
    RULES_DISAGREE: (
        commitments.HEADING,
        debt_arithmetic.HEADING,
        forecast_realism.HEADING,
    ),
    TOTAL_UNLIKE_LINES: (recettes_et_solde.CHECK_HEADING,),
}
"""The sections of the detail page that show the figures of a rule. The chart of a programme has no
anchor of its own, so rules 1 and 5 link their page."""

RULES_PAGE = Link(
    "règles et seuils, avec leurs raisons (en anglais)", f"{DOCS_URL}highlights_rules.html"
)
COVERAGE_PAGE = Link(
    "couverture et qualité de chaque source (en anglais)", f"{DOCS_URL}_generated/coverage.html"
)
CATALOGUE = Link("catalogue des données", CATALOGUE_URL)

QUESTION = Question("Où le budget de l’État s’est-il éloigné de ce qui était voté ou prévu ?")
TRANSFER = {"337", "217"}
"""Two programmes that `docs/highlights_rules.md` names: the credits voted on one are spent on the
other, so one transfer makes two entries."""


def each(rows: pd.DataFrame) -> Iterator[Any]:
    """Yield the rows with `None` for each value that a rule does not have."""
    clean = rows.astype(object).where(rows.notna(), None)
    return cast(Iterator[Any], clean.itertuples(index=False))


def years(row: Any) -> str:
    """Return the years of an entry: « 2019 à 2022 » or « 2022 »."""
    if row.first_year == row.last_year:
        return str(row.last_year)
    return f"{row.first_year} à {row.last_year}"


def gap(amount: Any) -> str:
    """Return an amount with its sign in words: « 9,2 Md€ de plus »."""
    return f"{amount_text(abs(amount))} {more_or_less(amount)}"


def gap_with_percent(amount: Any, percent: float) -> str:
    """Return a gap in euros with its size in percent, whose sign the words give."""
    return f"{gap(amount)}, soit {number(abs(percent), 1)} %"


def gap_in_points(value: float, of: str = "de PIB") -> str:
    """Return a gap in points with its sign in words: « 1,49 point de PIB de plus »."""
    return f"{points(abs(value), 2, of)} {more_or_less(value)}"


def joined(links: Iterable[Inline]) -> tuple[Inline, ...]:
    """Return the links with commas between them."""
    parts: list[Inline] = []
    for link in links:
        parts += [", ", link] if parts else [link]
    return tuple(parts)


def detail_links(row: Any) -> tuple[Inline, ...]:
    """Return the links to the sections that show the figures of an entry, or to their page."""
    page = DETAIL_PAGES[row.page]
    headings = DETAIL_SECTIONS.get(row.rule)
    if headings is None:
        return (PageLink(page.title, page.path),)
    return joined(PageLink(heading, page.path, heading) for heading in headings)


def links(row: Any, source_ids: Iterable[str]) -> Paragraph:
    """Return the line of links of an entry: the detail, the files and the catalogue."""
    return Paragraph(
        "Détail : ",
        *detail_links(row),
        ". Sources : ",
        *joined(SourceLink(source_id) for source_id in source_ids),
        ". Colonnes : ",
        CATALOGUE,
        ".",
    )


def sources_of(row: Any) -> list[str]:
    """Return the ids of the sources that the mart names for an entry."""
    return str(row.source_ids).split("; ")


def programme_name(row: Any) -> str:
    """Return the code and the published name of the programme."""
    return f"Programme {row.programme_code} : {row.programme_label}"


def far_from_vote(row: Any) -> Entry:
    """Return the entry of a programme far from its vote, with the figures of its last year."""
    without_funds = (
        "non disponible"
        if row.gap_without_funds_eur is None
        else gap_with_percent(row.gap_without_funds_eur, row.gap_without_funds_pct)
    )
    return Entry(
        period=years(row),
        title=programme_name(row),
        label=KIND_LABELS.get(row.programme_kind),
        figures=(
            Fact(f"Voté en {row.figures_year}", amount_text(row.voted_eur)),
            Fact(f"Dépensé en {row.figures_year}", amount_text(row.executed_eur)),
            Fact("Écart avec le vote", gap_with_percent(row.gap_eur, row.gap_pct)),
            Fact("Écart sans les fonds de concours", without_funds),
        ),
        links=links(row, sources_of(row)),
    )


def without_vote(row: Any, voted_files: dict[tuple[int, str], str]) -> Entry:
    """Return the entry of a programme with no credits in the voted budget.

    The mart names the file of the spending only when the voted file has no row for the programme.
    The reader needs the voted file too, to see that the programme is not in it.

    Args:
        row: The entry.
        voted_files: The source of the voted budget by year and budget part (`voted_files_of`).
    """
    source_ids = sources_of(row)
    voted = voted_files.get((row.figures_year, row.budget_part))
    if voted is not None and voted not in source_ids:
        source_ids.append(voted)
    voted_in = (
        f"Voté en {row.last_year}" if row.first_year == row.last_year else f"Voté de {years(row)}"
    )
    return Entry(
        period=years(row),
        title=programme_name(row),
        label=KIND_LABELS.get(row.programme_kind),
        figures=(
            Fact(voted_in, "aucun crédit"),
            Fact(f"Dépensé en {row.figures_year}", amount_text(row.executed_eur)),
            Fact("Écart en pourcentage", "non calculable, car aucun crédit n’était voté"),
        ),
        note=Paragraph("Cette liste ne montre pas des dépenses faites sans autorisation."),
        links=links(row, source_ids),
    )


def far_from_forecast(row: Any) -> Entry:
    """Return the entry of a revenue line, or of the total, far from its forecast."""
    share = (
        ()
        if row.gap_gdp_points is None
        else (Fact("Écart rapporté au PIB", gap_in_points(row.gap_gdp_points)),)
    )
    return Entry(
        period=years(row),
        title=row.line_label,
        figures=(
            Fact("Prévu au budget voté", amount_text(row.voted_eur)),
            Fact("Encaissé", amount_text(row.executed_eur)),
            Fact("Écart avec la prévision", gap_with_percent(row.gap_eur, row.gap_pct)),
            *share,
        ),
        links=links(row, sources_of(row)),
    )


def rules_apart(row: Any) -> Entry:
    """Return the entry of a year whose three rules disagree, with the figures on each side."""
    gaps = {
        "solde public (A)": row.commitment_deviation_points,
        "solde primaire (B)": row.stable_balance_gap_points,
        "croissance (C)": row.growth_error_points,
    }
    above = list_of([name for name, value in gaps.items() if value > DISAGREEMENT_POINTS])
    below = list_of([name for name, value in gaps.items() if value < -DISAGREEMENT_POINTS])
    return Entry(
        period=years(row),
        title=f"Au-dessus de la référence : {above} ; au-dessous : {below}",
        figures=(
            Fact(
                "Règle A : solde public, par rapport au plan",
                gap_in_points(row.commitment_deviation_points),
            ),
            Fact(
                "Règle B : solde primaire, par rapport à celui qui stabiliserait la dette",
                gap_in_points(row.stable_balance_gap_points),
            ),
            Fact(
                "Règle C : croissance, par rapport à la prévision",
                gap_in_points(row.growth_error_points, "de croissance"),
            ),
        ),
        links=links(row, sources_of(row)),
    )


def total_unlike_lines(row: Any) -> Entry:
    """Return the entry of a published total that is not the sum of its lines."""
    return Entry(
        period=years(row),
        title=f"{row.line_label} ({TEXT_NAMES[row.legislative_text]})",
        figures=(
            Fact("Total publié", amount_text(row.total_eur)),
            Fact("Somme de ses lignes", amount_text(row.lines_sum_eur)),
            Fact("Écart du total avec la somme", gap(row.gap_eur)),
        ),
        links=links(row, sources_of(row)),
    )


def voted_files_of(rows: pd.DataFrame) -> dict[tuple[int, str], str]:
    """Return the source of the voted budget of each year and budget part that has only one.

    With two sources, the page could not say which one leaves the programme out, so it names none.
    """
    voted = rows.dropna(subset=["voted_source_id"])
    found = voted.groupby(["year", "budget_part"])["voted_source_id"].unique()
    alone = found[found.str.len() == 1].str[0]
    return cast(dict[tuple[int, str], str], alone.to_dict())


def counted(rows: pd.DataFrame, name: str = "entrée") -> str:
    """Return the number of rows with its name, in the plural from 2."""
    return f"{len(rows)} {name}{'s' if len(rows) > 1 else ''}"


def intro() -> tuple[Block, ...]:
    """Say what the lists are, what they are not, and how to read an entry."""
    return (
        Paragraph(
            "Des règles fixes font ces listes : personne ne choisit une entrée à la main. Un écart "
            "n’est pas une faute, et la page ne dit pas d’où il vient."
        ),
        Paragraph(
            "Le texte avant chaque liste donne sa règle et son seuil. Les seuils sont un choix "
            "du projet, car aucune loi ni aucune norme n’en fixe pour cet usage : ",
            RULES_PAGE,
            ". Un grand écart qui ne remplit aucune de ces règles n’est donc pas ici.",
        ),
        Paragraph(
            "Chaque liste va du plus grand écart au plus petit, pour l’année que montre l’entrée. "
            "« Md€ » veut dire milliards d’euros, et « M€ » millions d’euros."
        ),
    )


def vote_blocks(rows: pd.DataFrame, no_vote: Section) -> tuple[Block, ...]:
    """Return the list of rule 1 with its threshold and its limits."""
    transfer = (
        " Les crédits votés pour le programme 337 ont été dépensés par le programme 217 : ce "
        "transfert fait deux entrées."
        if set(rows["programme_code"]) >= TRANSFER
        else ""
    )
    return (
        Paragraph(
            f"{counted(rows)}. Un programme regroupe les crédits d’un ministère pour un ensemble "
            "cohérent d’actions. Il est dans cette liste quand ses crédits de paiement (ce que "
            "l’État peut payer dans l’année) dépensés s’écartent des crédits votés de plus de 10 % "
            "et de plus de 100 M€, chaque année pendant au moins trois années de suite. Une entrée "
            "donne les montants de la dernière de ces années, et la liste suit l’écart de cette "
            "année. L’écart peut changer de sens d’une année à l’autre. Les montants votés de 2015 "
            "viennent du fichier du budget de l’année suivante."
        ),
        Paragraph(
            f"L’écart « sans les fonds de concours » retire les {FONDS_EXPLAINED}, que le budget "
            "voté ne contient pas. Les fichiers donnent ce montant depuis 2023 ; avant, il est "
            "« non disponible »."
        ),
        Paragraph(
            "Les deux réserves de l’État (programmes 551 et 552) n’y sont pas, car leurs crédits "
            "sont faits pour être répartis entre les autres programmes. Les crédits des programmes "
            "marqués « prêts et avances » ou « garanties » ne mesurent pas un service qui coûte "
            "plus ou moins que son vote." + transfer + " Un programme sans crédits votés est dans "
            "une autre liste : ",
            SectionLink("programmes sans crédits au budget voté", no_vote),
            ".",
        ),
        Entries(tuple(far_from_vote(row) for row in each(rows)), first=ENTRIES_SHOWN),
    )


def revenue_blocks(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Return the list of rule 2 with its threshold."""
    return (
        Paragraph(
            f"{counted(rows)}. La liste compare, pour chaque année depuis 2013, les recettes que "
            "le budget voté prévoyait et celles que l’État a encaissées. Le total des recettes "
            "nettes (après les remboursements et dégrèvements d’impôts) y est quand son écart "
            "dépasse 0,5 point de PIB. Six lignes de recettes y sont aussi quand leur écart "
            "dépasse 10 % : l’impôt sur le revenu, l’impôt sur les sociétés, la TVA, la taxe sur "
            "les produits énergétiques, l’ensemble des autres impôts et l’ensemble des recettes "
            "non fiscales. Une même année peut donc avoir plusieurs entrées, et l’écart du total "
            "contient ceux de ses lignes."
        ),
        Entries(tuple(far_from_forecast(row) for row in each(rows)), first=ENTRIES_SHOWN),
    )


def rules_blocks(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Return the list of rule 3 with the three figures in words and the threshold."""
    page = budget_execute.PAGE
    return (
        Paragraph(
            f"{counted(rows, 'année')}. La page « ",
            PageLink(page.title, page.path),
            " » compare chaque année à trois références. La règle A compare le solde public "
            "(ensemble des administrations publiques) au plan que l’État avait publié. La règle B "
            "compare le solde primaire (solde hors intérêts) à celui qui stabiliserait la dette. "
            "La règle C compare la croissance à la prévision du projet de budget.",
        ),
        Paragraph(
            "Une année est dans cette liste quand un des trois écarts est à plus de 0,5 point "
            "au-dessus de sa référence, et un autre à plus de 0,5 point au-dessous. « De plus » "
            "veut dire un déficit plus petit que dans le plan (A), un solde primaire au-dessus de "
            "celui qui stabiliserait la dette (B) ou plus de croissance que prévu (C). Les "
            "écarts A et B sont en points de PIB, et C en points de croissance. L’ordre suit la "
            "distance entre le plus haut et le plus bas des trois."
        ),
        Entries(tuple(rules_apart(row) for row in each(rows))),
    )


def no_vote_blocks(
    rows: pd.DataFrame, voted_files: dict[tuple[int, str], str]
) -> tuple[Block, ...]:
    """Return the list of rule 5 with its threshold and its exclusions."""
    return (
        Paragraph(
            f"{counted(rows)}. Un programme est dans cette liste quand l’État y a dépensé plus de "
            "100 M€ de crédits de paiement dans l’année, alors que le budget voté de cette année "
            "ne lui donnait aucun crédit. Les crédits dépensés ont été ouverts en cours d’année ou "
            "reportés de l’année précédente. Une seule année suffit. Quand plusieurs années se "
            "suivent, l’entrée donne la dépense de l’année où le programme a dépensé le plus, et "
            "la liste suit cette dépense."
        ),
        Paragraph(
            "Les montants votés de 2010 viennent du fichier du budget de 2011. Dix programmes de "
            "2010, et les comptes d’affectation spéciale et les budgets annexes de 2015, sont "
            "écartés : les fichiers ne donnent pas leur budget voté."
        ),
        Entries(tuple(without_vote(row, voted_files) for row in each(rows)), first=ENTRIES_SHOWN),
    )


def anomaly_blocks(rows: pd.DataFrame) -> tuple[Block, ...]:
    """Return the block of rule 4, which is on the files, with the link to the other limits."""
    return (
        Paragraph(
            f"{counted(rows)}. Cette partie ne porte pas sur le budget mais sur ses fichiers. Un "
            "total publié y est quand il diffère de plus de 1 € de la somme de ses lignes. La page "
            "montre les deux montants et ne corrige aucun des deux. Les autres limites des "
            "fichiers : ",
            COVERAGE_PAGE,
            ".",
        ),
        Entries(tuple(total_unlike_lines(row) for row in each(rows))),
    )


def place(rows: pd.DataFrame, section: Section) -> tuple[Inline, ...]:
    """Return the sentence that gives the place of the first entry in its list, and its link."""
    of = "la seule entrée" if len(rows) == 1 else f"la première des {len(rows)} entrées"
    return (f"C’est {of} de la liste ", SectionLink(section.heading, section), ".")


def first_vote_gap(row: Any) -> tuple[Any, str]:
    """Return the gap of a programme with its vote, and the sentence that says what it is."""
    return row.gap_eur, (
        f"Le programme « {row.programme_label} » a dépensé ce montant "
        f"{more_or_less(row.gap_eur)} que ses crédits votés en {row.figures_year}. "
    )


def first_revenue_gap(row: Any) -> tuple[Any, str]:
    """Return the gap of a revenue with its forecast, and the sentence that says what it is."""
    return row.gap_eur, (
        f"« {row.line_label} » : l’État a encaissé ce montant {more_or_less(row.gap_eur)} que "
        f"prévu en {row.figures_year}. "
    )


def first_spending_without_vote(row: Any) -> tuple[Any, str]:
    """Return the spending of a programme with no vote, and the sentence that says what it is."""
    return row.executed_eur, (
        f"Le programme « {row.programme_label} » a dépensé ce montant en {row.figures_year}, sans "
        "crédit au budget voté. "
    )


FIRST_ENTRIES = {
    FAR_FROM_VOTE: first_vote_gap,
    REVENUE_FAR_FROM_FORECAST: first_revenue_gap,
    NO_VOTED_CREDITS: first_spending_without_vote,
}


def years_apart(rows: pd.DataFrame, section: Section) -> KeyFigure:
    """Return the number of years whose three rules disagree, with the years."""
    found = [str(year) for year in sorted(rows["figures_year"])]
    limit = f"plus de {number(DISAGREEMENT_POINTS, 1)} point"
    return KeyFigure(
        len(found),
        0,
        "année" if len(found) == 1 else "années",
        Paragraph(
            f"En {list_of(found)}, un des trois chiffres (solde public, solde primaire, "
            f"croissance) est à {limit} au-dessus de sa référence, et un autre à {limit} "
            "au-dessous : ",
            SectionLink(section.heading, section),
            ".",
        ),
    )


def key_figures(rows: dict[int, pd.DataFrame], lists: dict[int, Section]) -> tuple[KeyFigure, ...]:
    """Return the first entry of each list on the budget; a list with no entry gives nothing."""
    figures = []
    for rule in FINDINGS:
        found, section = rows[rule], lists[rule]
        if found.empty:
            continue
        if rule == RULES_DISAGREE:
            figures.append(years_apart(found, section))
            continue
        amount, sentence = FIRST_ENTRIES[rule](next(each(found)))
        figures.append(
            KeyFigure(abs(amount) / 10**9, 1, "Md€", Paragraph(sentence, *place(found, section)))
        )
    return tuple(figures)


def download_frame(rows: pd.DataFrame) -> pd.DataFrame:
    """Return the rows of the file: each entry of the page, with French column names and labels."""
    frame = pd.DataFrame(
        {
            "liste": rows["rule"].map(HEADINGS),
            "premiere_annee": rows["first_year"],
            "derniere_annee": rows["last_year"],
            "annee_des_chiffres": rows["figures_year"],
            "partie": rows["budget_part"],
            "programme": rows["programme_code"],
            "libelle_programme": rows["programme_label"],
            "mention": rows["programme_kind"].map(KIND_LABELS),
            "ligne": rows["line_label"],
            "budget_de_la_ligne": rows["legislative_text"].map(TEXT_NAMES),
            "budget_vote_eur": rows["voted_eur"],
            "budget_execute_eur": rows["executed_eur"],
            "ecart_eur": rows["gap_eur"],
            "ecart_pct": rows["gap_pct"],
            "ecart_points_pib": rows["gap_gdp_points"],
            "fonds_de_concours_eur": rows["funds_attached_eur"],
            "ecart_sans_fonds_eur": rows["gap_without_funds_eur"],
            "ecart_sans_fonds_pct": rows["gap_without_funds_pct"],
            "regle_a_points_pib": rows["commitment_deviation_points"],
            "regle_b_points_pib": rows["stable_balance_gap_points"],
            "regle_c_points_croissance": rows["growth_error_points"],
            "total_publie_eur": rows["total_eur"],
            "somme_des_lignes_eur": rows["lines_sum_eur"],
            "identifiants_des_sources": rows["source_ids"],
        }
    )
    return frame.astype(object).where(frame.notna(), None)


def content(marts: Marts) -> Content:
    """Return the lists of the page, or the message of a mart that is not published yet."""
    highlights, programmes = marts[HIGHLIGHTS], marts[VOTED_FILES]
    if highlights is None or programmes is None:
        return Content(question=QUESTION, blocks=(*intro(), NOT_PUBLISHED))
    rows = {rule: highlights.rows[highlights.rows["rule"] == rule] for rule in HEADINGS}
    blocks = {
        REVENUE_FAR_FROM_FORECAST: revenue_blocks(rows[REVENUE_FAR_FROM_FORECAST]),
        RULES_DISAGREE: rules_blocks(rows[RULES_DISAGREE]),
        NO_VOTED_CREDITS: no_vote_blocks(rows[NO_VOTED_CREDITS], voted_files_of(programmes.rows)),
        TOTAL_UNLIKE_LINES: anomaly_blocks(rows[TOTAL_UNLIKE_LINES]),
    }
    lists = {rule: Section(HEADINGS[rule], found) for rule, found in blocks.items()}
    lists[FAR_FROM_VOTE] = Section(
        HEADINGS[FAR_FROM_VOTE], vote_blocks(rows[FAR_FROM_VOTE], lists[NO_VOTED_CREDITS])
    )
    return Content(
        question=QUESTION,
        blocks=intro(),
        sections=tuple(lists[rule] for rule in HEADINGS),
        key_figures=key_figures(rows, lists),
        facts=(
            Fact("Entrées des quatre listes", str(sum(len(rows[rule]) for rule in FINDINGS))),
            Fact("Anomalies des sources, à part", str(len(rows[TOTAL_UNLIKE_LINES]))),
        ),
        downloads=(
            Download(
                "ecarts-marquants",
                "Écarts marquants et anomalies des sources",
                download_frame(highlights.rows),
                (HIGHLIGHTS,),
            ),
        ),
    )


PAGE = Page(
    path="ecarts-marquants.html",
    title="Écarts marquants",
    content=content,
    marts=(HIGHLIGHTS, VOTED_FILES),
    method=MethodPage.HIGHLIGHTS,
)
