"""Rule B of tests 2 and 3, the arithmetic of the debt: its section on both pages."""

from web.model import Block, MartRef, Marts
from web.pages.rules import BudgetTest

HEADING = "Règle B : l’arithmétique de la dette"
MARTS: tuple[MartRef, ...] = ()


def blocks(marts: Marts, test: BudgetTest) -> tuple[Block, ...]:
    """Return the content of the section for one test; none yet."""
    return ()
