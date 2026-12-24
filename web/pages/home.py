from web.model import Page, PageLink, Paragraph, Section

PAGE = Page(
    path="index.html",
    menu_label="Accueil",
    title="Argent public",
    heading="Argent public de la France",
    blocks=(
        Paragraph(
            "Trois projets de données ouvertes sur l'argent public. "
            "Chacun répond à une question. Le site est en construction : "
            "les pages des projets sont encore vides."
        ),
    ),
    sections=(
        Section(
            "Finances publiques",
            (
                Paragraph(
                    "Comment se comparent ce qu'annoncent les gouvernements successifs, ce que "
                    "vote le Parlement et ce que l'État dépense et encaisse ? Et avec l'état des "
                    "finances de l'État à ce moment ?"
                ),
            ),
        ),
        Section(
            "Sécurité",
            (
                Paragraph(
                    "Comment les moyens que l'État donne à la sécurité se comparent-ils aux "
                    "engagements qu'il a publiés ? Quelles données publiées peuvent montrer une "
                    "évolution de la délinquance ou du sentiment d'insécurité, et quelles sont "
                    "leurs limites ?"
                ),
            ),
        ),
        Section(
            "Élection 2027",
            (
                Paragraph(
                    "Comment les chiffres avancés par les candidats se comparent-ils aux comptes "
                    "publiés de la France ?"
                ),
            ),
        ),
    ),
    closing=(
        Paragraph(
            "Voir aussi la page « ",
            PageLink("À propos des données", "a-propos-des-donnees.html"),
            " ».",
        ),
    ),
)
