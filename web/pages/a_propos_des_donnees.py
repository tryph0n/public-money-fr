from web.model import Code, Link, LinkLine, Page, Paragraph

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
            Code("sam-bot/public-money-core"),
            " sur Hugging Face. La liste des fichiers montre ce qu'il contient à ce jour.",
        ),
        LinkLine(
            Link(
                "Liste des fichiers du jeu de données",
                "https://huggingface.co/datasets/sam-bot/public-money-core/tree/main",
            )
        ),
    ),
)
