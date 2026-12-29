from web.model import Content, Marts, MethodPage, Page
from web.pages.budget_tests import rule_marts, rules_content
from web.pages.rules import BudgetTest


def content(marts: Marts) -> Content:
    return rules_content(
        marts,
        BudgetTest.VOTED_BUDGET,
        "Elle comparera le budget voté de chaque année aux engagements publiés par l’État, et les "
        "prévisions de ce budget à ce qui s’est passé.",
    )


PAGE = Page(
    path="budget-vote.html",
    title="Test 2 : le budget voté",
    content=content,
    marts=rule_marts(BudgetTest.VOTED_BUDGET),
    method=MethodPage.VOTED_BUDGET,
    description=(
        "Le budget voté de chaque année, comparé aux engagements publiés par l’État et aux "
        "prévisions de ce budget."
    ),
)
