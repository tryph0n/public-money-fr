from core.publish.hub import dataset_url, repo_id
from web.model import Code, Link, LinkLine, Page, Paragraph

CORE_DATASET = repo_id("core")

PAGE = Page(
    path="a-propos-des-donnees.html",
    menu_label="À propos des données",
    title="À propos des données",
    blocks=(
        Paragraph(
            "Les données viennent de sources publiques, en accès libre. "
            "Chaque page indiquera ses sources et sa méthode, avec un téléchargement des "
            "données affichées."
        ),
        Paragraph(
            "Les tables publiées sont dans le jeu de données ",
            Code(CORE_DATASET),
            " sur Hugging Face. La liste des fichiers montre ce qu'il contient à ce jour.",
        ),
        LinkLine(
            Link(
                "Liste des fichiers du jeu de données",
                f"{dataset_url(CORE_DATASET)}/tree/main",
            )
        ),
    ),
)
