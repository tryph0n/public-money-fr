from web.model import Content, Marts, MethodPage, Page
from web.pages.budget_tests import VOTED_ORDER, rule_marts, rules_content
from web.pages.rules import BudgetTest


def content(marts: Marts) -> Content:
    return rules_content(marts, BudgetTest.VOTED_BUDGET, VOTED_ORDER)


PAGE = Page(
    path="budget-vote.html",
    title="Cohérence du budget voté",
    heading="Le budget voté est-il cohérent avec les finances publiques ?",
    folder="vote",
    content=content,
    marts=rule_marts(BudgetTest.VOTED_BUDGET),
    method=MethodPage.VOTED_BUDGET,
)
