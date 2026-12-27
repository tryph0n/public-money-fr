from web.model import Content, Marts, MethodPage, Page, Question
from web.pages.construction import under_construction

QUESTION = Question(
    "Comment se comparent ce qu’annoncent les gouvernements successifs, ce que vote le Parlement "
    "et ce que l’État dépense et encaisse ? Et avec l’état des finances de l’État à ce moment ?"
)


def content(marts: Marts) -> Content:
    return Content(
        question=QUESTION,
        blocks=(
            under_construction(
                "Elle comparera ce que l’État a encaissé, ce que le budget voté prévoyait de "
                "dépenser et ce que l’État a dépensé."
            ),
        ),
    )


PAGE = Page(
    path="finances-publiques.html",
    title="Finances publiques",
    content=content,
    method=MethodPage.COMMON_RULES,
)
