from core.publish.hub import files_url, repo_id
from web.model import Code, Content, Link, LinkLine, Marts, Page, Paragraph

DATASETS = (repo_id("core"), repo_id("finance"))


def _names(datasets: tuple[str, ...]) -> list[str | Code]:
    """Returns the dataset names as code, joined as "a, b et c"."""
    parts: list[str | Code] = []
    for index, dataset in enumerate(datasets):
        if index:
            parts.append(" et " if index == len(datasets) - 1 else ", ")
        parts.append(Code(dataset))
    return parts


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            Paragraph(
                "Les données viennent de sources publiques, en accès libre. "
                "Chaque page indiquera ses sources et sa méthode, avec un téléchargement des "
                "données affichées."
            ),
            Paragraph(
                "Les tables publiées sont dans les jeux de données ",
                *_names(DATASETS),
                " sur Hugging Face. La liste des fichiers de chacun montre ce qu'il contient "
                "à ce jour.",
            ),
            *(
                LinkLine(Link(f"Liste des fichiers de {dataset}", files_url(dataset)))
                for dataset in DATASETS
            ),
        ),
    )


PAGE = Page(
    path="a-propos-des-donnees.html",
    menu_label="À propos des données",
    title="À propos des données",
    content=content,
)
