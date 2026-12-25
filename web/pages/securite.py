from web.model import Page, Question
from web.pages.construction import under_construction

QUESTION = Question(
    "Comment les moyens que l'État donne à la sécurité se comparent-ils aux engagements qu'il a "
    "publiés ? Quelles données publiées peuvent montrer une évolution de la délinquance ou du "
    "sentiment d'insécurité, et quelles sont leurs limites ?"
)

PAGE = Page(
    path="securite.html",
    menu_label="Sécurité",
    title="Sécurité",
    blocks=(QUESTION, under_construction()),
)
