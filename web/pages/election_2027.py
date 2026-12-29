from web.model import Content, Marts, Page, Question
from web.pages.construction import under_construction

QUESTION = Question(
    "Comment les chiffres avancés par les candidats se comparent-ils aux comptes publiés de la "
    "France ?"
)


def content(marts: Marts) -> Content:
    return Content(question=QUESTION, blocks=(under_construction(),))


PAGE = Page(
    path="election-2027.html",
    title="Élection 2027",
    content=content,
    description=(
        "En construction : les chiffres avancés par les candidats, comparés aux comptes publiés de "
        "la France."
    ),
)
