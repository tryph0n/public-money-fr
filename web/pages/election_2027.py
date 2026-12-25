from web.model import Page, Question
from web.pages.construction import under_construction

QUESTION = Question(
    "Comment les chiffres avancés par les candidats se comparent-ils aux comptes publiés de la "
    "France ?"
)

PAGE = Page(
    path="election-2027.html",
    menu_label="Élection 2027",
    title="Élection 2027",
    blocks=(QUESTION, under_construction()),
)
