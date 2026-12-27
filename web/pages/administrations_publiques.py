from web.model import Content, Marts, MethodPage, Page
from web.pages.construction import under_construction


def content(marts: Marts) -> Content:
    return Content(
        blocks=(
            under_construction(
                "Elle montrera le solde public et la dette publique (ensemble des administrations "
                "publiques : l’État, les collectivités locales et la Sécurité sociale)."
            ),
        ),
    )


PAGE = Page(
    path="administrations-publiques.html",
    title="Administrations publiques",
    content=content,
    method=MethodPage.COMMON_RULES,
)
