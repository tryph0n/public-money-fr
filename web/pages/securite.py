from web.model import Content, Marts, Page, Question
from web.pages.construction import under_construction

QUESTION = Question(
    "Comment les moyens que l’État donne à la sécurité se comparent-ils aux engagements qu’il a "
    "publiés ? Quelles données publiées peuvent montrer une évolution de la délinquance ou du "
    "sentiment d’insécurité, et quelles sont leurs limites ?"
)


def content(marts: Marts) -> Content:
    return Content(question=QUESTION, blocks=(under_construction(),))


PAGE = Page(
    path="securite.html",
    title="Sécurité",
    description=(
        "En construction : les moyens que l’État donne à la sécurité, comparés aux engagements "
        "qu’il a publiés."
    ),
    content=content,
)
