from web.model import Content, Marts, MethodPage, Page
from web.pages.budget_tests import EXECUTION_ORDER, rule_marts, rules_content
from web.pages.rules import BudgetTest


def content(marts: Marts) -> Content:
    return rules_content(marts, BudgetTest.EXECUTION, EXECUTION_ORDER)


PAGE = Page(
    path="budget-execute.html",
    title="Cohérence de l’exécution",
    heading="L’exécution est-elle cohérente avec les finances publiques ?",
    folder="execution",
    content=content,
    marts=rule_marts(BudgetTest.EXECUTION),
    method=MethodPage.EXECUTION,
)
