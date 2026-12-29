from web.model import Content, Marts, MethodPage, Page
from web.pages.budget_tests import rule_marts, rules_content
from web.pages.rules import BudgetTest


def content(marts: Marts) -> Content:
    return rules_content(
        marts,
        BudgetTest.EXECUTION,
        "Elle comparera les comptes publics de chaque année aux engagements publiés par l’État et "
        "aux prévisions du budget.",
    )


PAGE = Page(
    path="budget-execute.html",
    title="Test 3 : l’exécution",
    content=content,
    marts=rule_marts(BudgetTest.EXECUTION),
    method=MethodPage.EXECUTION,
    description=(
        "Les comptes publics de chaque année, comparés aux engagements publiés par l’État et aux "
        "prévisions du budget."
    ),
)
