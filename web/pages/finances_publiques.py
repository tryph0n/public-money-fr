from web.model import Note, Page, Paragraph

PAGE = Page(
    path="finances-publiques.html",
    menu_label="Finances publiques",
    title="Finances publiques",
    blocks=(
        Paragraph(
            "Question : comment se comparent ce qu'annoncent les gouvernements successifs, ce "
            "que vote le Parlement et ce que l'État dépense et encaisse ? Et avec l'état des "
            "finances de l'État à ce moment ? Cette page comparera le budget voté et "
            "l'exécution."
        ),
        Note("Cette page est en construction. Elle n'affiche pas encore de données."),
    ),
)
