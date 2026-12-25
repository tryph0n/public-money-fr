from core.publish.hub import dataset_url, repo_id
from web.model import Code, Link, LinkLine, Page, Paragraph

DATASETS = (repo_id("core"), repo_id("finance"))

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
            "Les tables publiées sont dans les jeux de données ",
            Code(DATASETS[0]),
            " et ",
            Code(DATASETS[1]),
            " sur Hugging Face. La liste des fichiers de chacun montre ce qu'il contient "
            "à ce jour.",
        ),
        *(
            LinkLine(Link(f"Liste des fichiers de {dataset}", f"{dataset_url(dataset)}/tree/main"))
            for dataset in DATASETS
        ),
    ),
)
