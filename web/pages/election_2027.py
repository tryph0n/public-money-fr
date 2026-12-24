from web.model import Note, Page, Paragraph

PAGE = Page(
    path="election-2027.html",
    menu_label="Élection 2027",
    title="Élection 2027",
    blocks=(
        Paragraph(
            "Question : comment les chiffres avancés par les candidats se comparent-ils aux "
            "comptes publiés de la France ?"
        ),
        Note("Cette page est en construction. Elle n'affiche pas encore de données."),
    ),
)
