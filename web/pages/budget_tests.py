"""What the pages of test 2 and test 3 share: the parts of rules A, B and C, in each order."""

from types import ModuleType

from web.model import BeforeComparing, Content, MartRef, Marts, Section
from web.pages.rules import BudgetTest, commitments, debt_arithmetic, forecast_realism

VOTED_ORDER = (commitments, debt_arithmetic, forecast_realism)
"""The rules of the page of the voted budget: the plan first, then the debt, then the growth."""
EXECUTION_ORDER = (debt_arithmetic, commitments, forecast_realism)
"""The rules of the page of the execution: the debt first, then the plan, then the growth."""


def rule_marts(test: BudgetTest) -> tuple[MartRef, ...]:
    """Return the marts that the three rules read for one test, each once, for `Page.marts`.

    A page names only the marts that its parts read, because it credits the sources of each
    mart it names. Two rules may name the same mart, and the build loads each entry of
    `Page.marts`, also one that is there twice.
    """
    named = (*commitments.marts(test), *debt_arithmetic.marts(test), *forecast_realism.marts(test))
    return tuple(dict.fromkeys(named))


def rules_content(marts: Marts, test: BudgetTest, order: tuple[ModuleType, ...]) -> Content:
    """Return the content of the page of one test: a section for each rule, in the order given.

    The sections hold what a reader looks at first. After the last one come the block « Avant de
    comparer », with the questions of the rules, then the folds of the rules, one of which holds
    the id that each rule had as a section. The files of the rules (`downloads` of each rule
    module) are the downloads of the page, and its summary is the one of the first rule that gives
    one.

    Args:
        marts: The marts of the page.
        test: The test that the page shows.
        order: The modules of the rules, in the order of the page.
    """
    parts = [rule.part(marts, test) for rule in order]
    caveats = tuple(caveat for part in parts for caveat in part.caveats)
    return Content(
        sections=tuple(Section(part.heading, part.blocks) for part in parts),
        closing=(
            *((BeforeComparing(caveats),) if caveats else ()),
            *(fold for part in parts for fold in part.folds),
        ),
        downloads=tuple(file for rule in order for file in rule.downloads(marts, test)),
        summary=next((part.summary for part in parts if part.summary), None),
    )
