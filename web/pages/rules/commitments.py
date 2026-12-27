"""Rule A of tests 2 and 3, the commitments: its section on both pages."""

from web.model import Block, Download, MartRef, Marts
from web.pages.rules import BudgetTest

HEADING = "Règle A : les engagements"
MARTS: tuple[MartRef, ...] = ()


def blocks(marts: Marts, test: BudgetTest) -> tuple[Block, ...]:
    """Return the content of the section for one test; none yet."""
    return ()


def downloads(marts: Marts, test: BudgetTest) -> tuple[Download, ...]:
    """Return the files of the section for one test; none yet."""
    return ()
