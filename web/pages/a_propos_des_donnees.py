"""The page « À propos des données »: how the work is done, the raw data, and their limits."""

from core.publish.card import CATALOGUE_URL, REPOSITORY_URL
from core.publish.hub import files_url, repo_id
from core.sources.manifest import load_manifest
from web.model import (
    Code,
    Content,
    Fold,
    Link,
    LinkLine,
    Marts,
    Page,
    PageLink,
    Paragraph,
    Section,
    SectionLink,
    Strong,
)
from web.pages import recettes_et_solde
from web.pages.data_limits import PROJECT_LIMITS, SOURCE_LIMITS, docs, limit_fold

DATASETS = (repo_id("core"), repo_id("finance"))
METHOD_HEADING = "Comment le travail est fait"
RAW_DATA_HEADING = "Les données brutes"
COVERAGE_PAGE = docs("couverture des données", "_generated/coverage.html")
IN_ENGLISH = "Les pages de documentation liées dans cette partie sont en anglais."

KINDS = {
    "records": (
        "Des tableaux du portail data.economie.gouv.fr donnent le budget voté, les dépenses et les "
        "emplois.",
        "La Direction du budget y publie le budget voté, des projets de budget, les dépenses et "
        "les emplois de plusieurs années, et des listes de missions et de programmes.",
    ),
    "attachments": (
        "Des fichiers du portail data.economie.gouv.fr donnent le budget d’autres années, les "
        "recettes et ce que l’État possède et doit.",
        "La Direction du budget y publie le budget voté, les projets de budget, les dépenses et "
        "les emplois d’autres années. La Direction générale des Finances publiques y publie les "
        "dépenses et les recettes des dernières années, la situation du budget chaque mois, et ce "
        "que l’État possède et doit.",
    ),
    "data_gouv": (
        "Des fichiers du portail data.gouv.fr donnent les dépenses de quelques années.",
        "Les ministères économiques et financiers publient ces fichiers seulement sur ce portail. "
        "L’un d’eux donne aussi les emplois.",
    ),
    "archive": (
        "La base AMECO de la Commission européenne donne le PIB, le solde public et la dette "
        "publique.",
        "Elle donne la richesse produite en France (le PIB), le solde (recettes moins dépenses) et "
        "la dette de toutes les administrations publiques (État, collectivités locales, sécurité "
        "sociale), avec des prévisions.",
    ),
    "url_file": (
        "L’Insee et Eurostat donnent des séries sur la dette et sur le taux de marché.",
        "L’Insee donne la dette publique nette (la dette moins une partie de ce que les "
        "administrations possèdent) et la dette négociable de l’État (ses emprunts sous forme de "
        "titres), dont les chiffres viennent de l’Agence France Trésor. Eurostat donne le taux de "
        "marché à long terme, le prix d’un nouvel emprunt de l’État.",
    ),
    "manual": (
        "Des lois, des rapports et quelques fichiers sont récupérés à la main.",
        "Ce sont surtout des textes : les lois publiées par l’Assemblée nationale et le Sénat, les "
        "programmes de stabilité et les rapports économiques du Gouvernement. Il y a aussi des "
        "fichiers de la Direction du budget, de l’Insee et de la Commission européenne.",
    ),
}
"""What the sources of the published tables hold, by the kind of access of their manifest entry."""

METHOD = Section(
    METHOD_HEADING,
    (
        Paragraph(IN_ENGLISH),
        Paragraph(
            Strong("1. Récupérer. "),
            "Un logiciel récupère les fichiers chez leurs producteurs, sauf ceux qu’une personne "
            "récupère à la main. Il garde l’empreinte de chacun, un code qui change si le fichier "
            "change (",
            docs("récupération", "methods.html#fetch"),
            ").",
        ),
        Paragraph(
            Strong("2. Lire. "),
            "Le logiciel lit les montants tels qu’ils sont écrits, au centime près (",
            docs("lecture", "methods.html#parse"),
            ").",
        ),
        Paragraph(
            Strong("3. Harmoniser. "),
            "Les fichiers changent de forme d’une année à l’autre. Le logiciel les met dans des "
            "tables communes (",
            docs("tables du budget", "state_budget_model.html"),
            "). L’État range ses dépenses par mission (une grande politique), puis par programme "
            "(une partie de cette politique). Une page liste ",
            docs("leurs changements", "nomenclature_changes.html"),
            ".",
        ),
        Paragraph(
            Strong("4. Vérifier les totaux. "),
            "Le projet compare des totaux à des chiffres publiés, par exemple ceux des lois. Si "
            "l’écart est trop grand, il le note et garde les montants du fichier (",
            docs("lecture et totaux", "methods.html#parse"),
            "). Les totaux d’un fichier qui ne sont pas la somme de leurs lignes sont sur la page ",
            PageLink(
                recettes_et_solde.PAGE.title,
                recettes_et_solde.PAGE.path,
                recettes_et_solde.CHECK_HEADING,
            ),
            ".",
        ),
        Paragraph(
            Strong("5. Publier. "),
            "Les tables sont publiées avec leurs sources, les licences et les changements faits "
            "par le projet (",
            docs("publication", "develop.html#publishing"),
            ").",
        ),
        Paragraph(
            Strong("Autres contrôles. "),
            "Avant de publier, le logiciel cherche les lignes en double et les colonnes fausses (",
            docs("contrôles", "methods.html#check"),
            "). La page de la ",
            COVERAGE_PAGE,
            " dit pourquoi une année est vide.",
        ),
        Paragraph(
            Strong("Mises à jour. "),
            "Une mise à jour est prévue le premier jour de chaque mois. Si des données déjà lues "
            "ont changé chez leur producteur, les jeux de données qui les utilisent attendent "
            "qu’une personne ait relu leur date de mise à jour. Les fichiers récupérés à la "
            "main ne changent que si une personne les récupère de nouveau (",
            docs("mise à jour", "develop.html#monthly-refresh"),
            ").",
        ),
    ),
)


def _names(datasets: tuple[str, ...]) -> list[str | Code]:
    """Returns the dataset names as code, joined as "a, b et c"."""
    parts: list[str | Code] = []
    for index, dataset in enumerate(datasets):
        if index:
            parts.append(" et " if index == len(datasets) - 1 else ", ")
        parts.append(Code(dataset))
    return parts


def content(marts: Marts) -> Content:
    manifest = load_manifest()
    raw_data = Section(
        RAW_DATA_HEADING,
        (
            Paragraph(
                "Le ",
                Link("catalogue des données", CATALOGUE_URL),
                " décrit chaque source : son producteur, ses années, ses défauts, et la date de "
                "mise à jour donnée par le producteur, avec l’endroit où elle a été lue. "
                f"{IN_ENGLISH}",
            ),
            *(Fold(line, (Paragraph(text),)) for line, text in KINDS.values()),
            Paragraph(
                Strong("Les limites des fichiers. "),
                "Seul le producteur d’un fichier peut le corriger. La page de la ",
                COVERAGE_PAGE,
                " liste les autres cases vides, avec leur raison.",
            ),
            *(limit_fold(limit, manifest) for limit in SOURCE_LIMITS),
        ),
    )
    project = Section(
        "Les limites du travail",
        (
            Paragraph(
                "Ces limites viennent des règles du projet. Chacun peut les discuter sur le ",
                Link("dépôt public", REPOSITORY_URL),
                ". Les limites qui viennent des fichiers sont dans la partie « ",
                SectionLink(RAW_DATA_HEADING, raw_data),
                f" ». {IN_ENGLISH}",
            ),
            *(limit_fold(limit, manifest) for limit in PROJECT_LIMITS),
        ),
    )
    return Content(
        blocks=(
            Paragraph(
                "Les données viennent de sources publiques, en accès libre. Cette page dit ",
                SectionLink("comment le travail est fait", METHOD),
                ", ce que contiennent ",
                SectionLink("les données brutes", raw_data),
                ", et ",
                SectionLink("les limites du travail", project),
                ".",
            ),
            Paragraph(
                "Les tables publiées sont dans les jeux de données ",
                *_names(DATASETS),
                " sur Hugging Face. La liste des fichiers de chacun montre ce qu’il contient "
                "à ce jour.",
            ),
            *(
                LinkLine(Link(f"Liste des fichiers de {dataset}", files_url(dataset)))
                for dataset in DATASETS
            ),
        ),
        sections=(METHOD, raw_data, project),
    )


PAGE = Page(
    path="a-propos-des-donnees.html",
    title="À propos des données",
    content=content,
    description="Comment ce site est fait, d’où viennent ses données, et leurs limites.",
)
