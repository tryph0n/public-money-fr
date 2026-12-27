from web.model import Content, Marts, MethodPage, Page
from web.pages.construction import under_construction


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            under_construction(
                "Elle comparera les recettes que le budget voté prévoyait et ce que l’État a "
                "encaissé, puis montrera le solde budgétaire de l’État."
            ),
        ),
    )


PAGE = Page(
    path="recettes-et-solde.html",
    title="Recettes et solde",
    content=content,
    method=MethodPage.VOTE_AND_EXECUTION,
)
