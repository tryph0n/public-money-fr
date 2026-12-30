"""The limits of the data and of the work, for the page « À propos des données ».

A gap or an error of a file names the file and its producer, because only the producer can correct
it. A rule of the project says so, because the project can change it. A limit can be both. The
texts are written by hand from the pages that each limit links, so a change of the data that ends a
limit needs a change here. The coverage page lists every other gap: this list does not copy them.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from core.publish.card import DOCS_URL, REPOSITORY_URL, source_page
from core.sources.manifest import Source
from web.model import Code, Fold, Link, PageLink, Paragraph
from web.pages import administrations_publiques
from web.source_names import PRODUCERS, file_name


@dataclass(frozen=True)
class Limit:
    """One limit, and its origin: a source, a decision of the project, or both.

    Attributes:
        line: A whole sentence with no final period, all that a reader of the closed page sees.
        text: What the sentence means for a reader.
        links: The pages that state the limit.
        source_id: The source whose file has the gap or the error, or one that shows it.
        file: A file of this source that has the gap: the only one, or an example.
        decision: What the project does, after « Décision du projet : ».
    """

    line: str
    text: str
    links: tuple[Link | PageLink, ...]
    source_id: str | None = None
    file: str | None = None
    decision: str | None = None


def docs(text: str, page: str) -> Link:
    """Returns the link to a page of the documentation, with the anchor of a heading if any."""
    return Link(text, f"{DOCS_URL}{page}")


HIGHLIGHTS_PAGE = PageLink("Écarts marquants", "ecarts-marquants.html")
"""Written out: `ecarts_marquants` imports pages that import « À propos des données »."""
COVERAGE = "_generated/coverage.html#coverage-note-"
CATALOGUE = "_generated/catalogue/"

SOURCE_LIMITS = (
    Limit(
        "Le budget voté de 2015 est incomplet",
        "Il manque les budgets annexes, ceux de certains services de l’État. Les montants votés de "
        "2015 viennent des fichiers de 2016, et celui des budgets annexes n’a pas de colonne 2015.",
        (
            docs("budgets annexes", f"{COVERAGE}budget-ba-voted-2015-not-loaded"),
            docs("comptes d’affectation spéciale", f"{COVERAGE}budget-cas-2015-not-loaded"),
        ),
        source_id="voted-2016",
        file="LFI2016-T2_HT2-BA-Programme.csv",
        decision="ne pas reprendre non plus les comptes d’affectation spéciale, des comptes à part "
        "dont les recettes servent un usage précis. Il manque un programme dans les colonnes 2015 "
        "de leur fichier.",
    ),
    Limit(
        "Les emplois votés et les emplois réels ne sont pas connus pour toutes les années",
        "Par exemple, les fichiers des dépenses de 2016 ne donnent pas les emplois.",
        (docs("sources des emplois", "staff_sources.html"),),
        source_id="execution-2016",
    ),
    Limit(
        "Les dépenses de 2021 et de 2022 viennent de deux fichiers récupérés à la main",
        "Le site du producteur a renvoyé au logiciel une page sans données à la place des "
        "fichiers.",
        (
            docs("fichier de 2021", f"{CATALOGUE}rap-synthese-2021.html"),
            docs("fichier de 2022", f"{CATALOGUE}rap-synthese-2022.html"),
        ),
        source_id="rap-synthese-2021",
    ),
    Limit(
        "Des montants des budgets annexes de 2021 sont recalculés",
        "Sur certaines lignes du fichier, les dépenses de personnel et les autres dépenses ne "
        "donnent pas le total.",
        (docs("défauts de ce fichier", f"{CATALOGUE}rap-synthese-2021.html#traps"),),
        source_id="rap-synthese-2021",
        decision="garder le total, et en retirer les dépenses de personnel pour avoir les autres.",
    ),
    Limit(
        "Le budget voté de 2023 est calculé",
        "Dans le jeu de données, les colonnes du montant voté contiennent la valeur 4 sur toutes "
        "les lignes.",
        (docs("budget voté de 2023", "state_budget_model.html#voted-2010-2015-and-2023"),),
        source_id="voted-2023-credits",
        decision="additionner le projet de budget et les amendements (les changements votés par "
        "le Parlement) du même jeu de données.",
    ),
    Limit(
        "Quelques montants de 2023 sont arrondis",
        "Plusieurs fichiers de 2023 les écrivent avec six chiffres au plus.",
        (docs("montants de 2023", f"{CATALOGUE}execution-2023.html#traps"),),
        source_id="execution-2023",
        file="Annexe2-Etat_CP-2023.csv",
        decision="garder ces montants.",
    ),
    Limit(
        "Une recette de 2025 est absente",
        "Le fichier affiche un tiret à la place de son montant.",
        (docs("fichier de 2025", f"{CATALOGUE}execution-2025.html#traps"),),
        source_id="execution-2025",
        file="Annexe1-Etat_Recettes 2025.csv",
        decision="ne pas mettre un zéro à la place.",
    ),
    Limit(
        "Quelques totaux publiés sont différents de la somme de leurs lignes",
        "Le même fichier donne ces totaux et leurs lignes.",
        (
            HIGHLIGHTS_PAGE,
            docs("règle", "highlights_rules.html#rule-4-totals-that-differ-from-their-lines"),
        ),
        source_id="situations-mensuelles-budgetaires-series-longues",
        file="textes législatifs open data_2013-2023.csv",
        decision="montrer le total publié et la somme, sans corriger l’un ni l’autre.",
    ),
    Limit(
        "Les programmes et les missions changent d’une année à l’autre",
        "L’État range ses dépenses par mission, puis par programme. Certains apparaissent, "
        "disparaissent ou changent de nom. Certains fichiers, comme celui de 2025, ne donnent pas "
        "le code des missions.",
        (docs("changements de chaque année", "nomenclature_changes.html"),),
        source_id="execution-2025",
        file="Annexe1-Etat_CP-2025.csv",
        decision="prendre le code de 2025 dans le projet de budget de 2025, seulement si le nom de "
        "la mission y est le même. Quelques programmes restent sans code.",
    ),
    Limit(
        "Les dernières années du solde public et de la dette publique sont des prévisions",
        "La Commission européenne publie ensemble les années passées et ses prévisions. Le fichier "
        "du solde public en est un exemple.",
        (PageLink(administrations_publiques.PAGE.title, administrations_publiques.PAGE.path),),
        source_id="ameco-net-lending",
        file="AMECO16.TXT",
        decision="marquer comme prévisions l’année de la mise à jour du fichier et les suivantes.",
    ),
    Limit(
        "La date affichée par un portail peut être fausse",
        "Par exemple, la notice du fichier de 2025 porte une date de 2024.",
        (docs("date de ce fichier", f"{CATALOGUE}execution-2025.html#last-update"),),
        source_id="execution-2025",
        decision="prendre dans ce cas la date des fichiers eux-mêmes.",
    ),
    Limit(
        "Des chiffres de documents sont recopiés à la main",
        "C’est le cas de ceux des programmes de stabilité de 2015 à 2024, des prévisions que la "
        "France a envoyées à l’Union européenne.",
        (docs("saisie d’un document", "typed_rows.html"),),
        source_id="stability-programme-france-2023",
        decision="noter pour chaque chiffre la page du document.",
    ),
)
"""The gaps and the errors of the files, with what the project does when it does something."""

PROJECT_LIMITS = (
    Limit(
        "Le budget voté est celui du premier vote",
        "Les lois votées en cours d’année n’y sont pas. Un écart avec les dépenses peut donc venir "
        "d’une de ces lois.",
        (docs("comparaison des dépenses", "test_1_vote_and_execution.html#spending"),),
        decision="comparer les dépenses à ce premier vote.",
    ),
    Limit(
        "Les recettes détaillées sont celles du budget général, le budget principal de l’État",
        "Les recettes des budgets annexes et des comptes spéciaux n’y sont pas.",
        (docs("recettes", "revenue_sources.html#revenue-that-the-table-does-not-load"),),
        decision="ne pas reprendre les autres fichiers de recettes, et ne comparer une recette "
        "encaissée qu’à une recette votée de même définition.",
    ),
    Limit(
        "Les montants en euros ne tiennent pas compte de la hausse des prix",
        "Ce sont les euros de chaque année. Entre deux années, une partie de la différence peut "
        "venir des prix.",
        (docs("euros de chaque année", "tests_common_rules.html#euros-of-each-year"),),
        decision="ne pas corriger les montants de la hausse des prix.",
    ),
    Limit(
        "Un même mot, comme « déficit », a plusieurs valeurs",
        "Il y a trois comptabilités : celle du budget de l’État, celle de ce que l’État possède et "
        "doit, et celle de toutes les administrations publiques.",
        (
            docs(
                "trois comptabilités",
                "tests_common_rules.html#three-accounting-worlds-never-in-one-chart",
            ),
        ),
        decision="ne jamais mettre deux de ces comptabilités dans un même graphique.",
    ),
    Limit(
        "« Non calculable » ne veut pas dire zéro",
        "Le site l’écrit, avec la raison, quand il manque un des chiffres du calcul.",
        (docs("valeurs absentes", "tests_common_rules.html#missing-values"),),
        decision="ne pas mettre un zéro à la place, parce qu’il montrerait une baisse ou une "
        "hausse qui n’a pas eu lieu.",
    ),
    Limit(
        "Le calcul sur la dette ne suit pas tout ce qui la fait changer",
        "La dette change aussi, par exemple, quand l’État prête de l’argent ou vend une part "
        "d’entreprise.",
        (docs("ce que la règle ignore", "test_3_execution.html#what-the-rule-ignores"),),
        decision="ne pas compter ces mouvements dans ce calcul.",
    ),
    Limit(
        "Les familles de missions sont faites par le projet",
        "Une famille réunit les missions qui se suivent quand l’une change de nom, est coupée en "
        "deux ou est réunie à une autre.",
        (
            docs("familles de missions", "state_budget_model.html#mission-families"),
            Link("liste", f"{REPOSITORY_URL}/blob/main/core/tables/mission_families.csv"),
        ),
        decision="écrire cette liste à la main, dans un fichier public.",
    ),
)
"""The rules of the project that limit what a reader can conclude."""


def limit_fold(limit: Limit, manifest: Mapping[str, Source]) -> Fold:
    """Returns the closed line of a limit, with its text, its origin and its links under it.

    Raises:
        ValueError: If the source of the limit has no French name.
    """
    paragraphs = [Paragraph(limit.text)]
    if limit.source_id is not None:
        source = manifest[limit.source_id]
        name = file_name(limit.source_id)
        if name is None:
            raise ValueError(
                f"a limit names the source {limit.source_id!r}, which has no name: add it to "
                "FILE_NAMES in web/source_names.py"
            )
        file = (" (", Code(limit.file), ")") if limit.file else ()
        producer = PRODUCERS[source.producer]
        paragraphs.append(
            Paragraph("Source : ", Link(name, source_page(source)), *file, f", {producer}.")
        )
    if limit.decision is not None:
        paragraphs.append(Paragraph(f"Décision du projet : {limit.decision}"))
    links = [part for link in limit.links for part in (", ", link)][1:]
    paragraphs.append(Paragraph("En savoir plus : ", *links, "."))
    return Fold(limit.line, tuple(paragraphs))
