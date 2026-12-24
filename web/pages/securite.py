from web.model import Note, Page, Paragraph

PAGE = Page(
    path="securite.html",
    menu_label="Sécurité",
    title="Sécurité",
    blocks=(
        Paragraph(
            "Question : comment les moyens que l'État donne à la sécurité se comparent-ils aux "
            "engagements qu'il a publiés ? Quelles données publiées peuvent montrer une "
            "évolution de la délinquance ou du sentiment d'insécurité, et quelles sont leurs "
            "limites ?"
        ),
        Note("Cette page est en construction. Elle n'affiche pas encore de données."),
    ),
)
