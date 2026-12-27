from web.model import Content, Marts, MethodPage, Page
from web.pages.construction import under_construction


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            under_construction(
                "Elle donnera la liste des écarts qui dépassent des seuils fixes, les mêmes pour "
                "chaque année."
            ),
        ),
    )


PAGE = Page(
    path="ecarts-marquants.html",
    title="Écarts marquants",
    content=content,
    method=MethodPage.COMMON_RULES,
)
