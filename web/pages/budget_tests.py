"""What the pages of test 2 and test 3 share: the sections of rules A, B and C, in this order."""

from web.model import Content, MartRef, Marts, Section
from web.pages.construction import under_construction
from web.pages.rules import BudgetTest, commitments, debt_arithmetic, forecast_realism


def rule_marts() -> tuple[MartRef, ...]:
    """Return the marts that the three rules read, each once, for `Page.marts` of both pages.

    Two rules may name the same mart, and the build loads each entry of `Page.marts`, also one that
    is there twice.
    """
    marts = (*commitments.MARTS, *debt_arithmetic.MARTS, *forecast_realism.MARTS)
    return tuple(dict.fromkeys(marts))


def rules_content(marts: Marts, test: BudgetTest, what_it_will_show: str) -> Content:
    """Return the section of each rule for one test.

    A rule with no block has no section, so the page never shows a heading with nothing under it.
    While no rule has a block, the page says that it is in construction. The files of the rules
    (`downloads` of each rule module) are the downloads of the page.

    Args:
        marts: The marts of the page.
        test: The test that the page shows.
        what_it_will_show: The sentence of `under_construction`.
    """
    rules = (
        (commitments.HEADING, commitments.blocks(marts, test)),
        (debt_arithmetic.HEADING, debt_arithmetic.blocks(marts, test)),
        (forecast_realism.HEADING, forecast_realism.blocks(marts, test)),
    )
    sections = tuple(Section(heading, blocks) for heading, blocks in rules if blocks)
    if sections:
        files = (
            *commitments.downloads(marts, test),
            *debt_arithmetic.downloads(marts, test),
            *forecast_realism.downloads(marts, test),
        )
        return Content(sections=sections, downloads=files)
    return Content(blocks=(under_construction(what_it_will_show),))
