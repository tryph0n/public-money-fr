from web.model import Content, Marts, MethodPage, Page
from web.pages.construction import under_construction


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            under_construction(
                "Elle comparera, pour chaque mission de l’État, le budget voté et ce qui a été "
                "dépensé."
            ),
        ),
    )


PAGE = Page(
    path="depenses.html",
    title="Dépenses : voté et exécuté",
    content=content,
    method=MethodPage.VOTE_AND_EXECUTION,
)
