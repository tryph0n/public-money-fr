from web.model import Content, Marts, Page, Question
from web.pages.construction import under_construction

QUESTION = Question(
    "Comment se comparent ce qu'annoncent les gouvernements successifs, ce que vote le Parlement "
    "et ce que l'État dépense et encaisse ? Et avec l'état des finances de l'État à ce moment ?"
)


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            QUESTION,
            under_construction("Cette page comparera le budget voté et l'exécution."),
        ),
    )


PAGE = Page(
    path="finances-publiques.html",
    menu_label="Finances publiques",
    title="Finances publiques",
    content=content,
)
