from web.model import Content, Marts, MethodPage, Page
from web.pages.construction import under_construction


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            under_construction(
                "Elle montrera ce que l’État possède, ce qu’il doit et les intérêts qu’il paie."
            ),
        ),
    )


PAGE = Page(
    path="ce-que-l-etat-possede-et-doit.html",
    title="Ce que l’État possède et doit",
    content=content,
    method=MethodPage.COMMON_RULES,
)
