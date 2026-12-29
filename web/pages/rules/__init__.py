"""One module per rule of tests 2 and 3 (`docs/test_2_voted_budget.md`, `docs/test_3_execution.md`).

Each module gives the section of its rule for both pages, which `web.pages.budget_tests` puts
together, so a change of one rule touches one file:

- `part(marts, test)`: the `Part` of the rule for one test, its section, its folds and its
  questions for « Avant de comparer ». While its mart is not published, the section says so;
- `marts(test)`: the marts that the section reads for one test; none when the page of that test
  reads no mart, because a page credits the sources of each mart that it names;
- `downloads(marts, test)`: the CSV files of the rule for one test, a `Download` each. A rule that
  shows a chart or a table gives its files here, and a page of the two tests changes no shared
  file for it.
"""

from dataclasses import dataclass, replace
from enum import Enum

from web.marts import NOT_PUBLISHED
from web.model import Block, Caveat, Fold, Summary


class BudgetTest(Enum):
    """The test whose page shows a rule: the rules read the voted budget or what happened."""

    VOTED_BUDGET = 2
    EXECUTION = 3


@dataclass(frozen=True)
class Part:
    """What one rule shows on the page of one test.

    A page puts the visible content of each rule in a section, then « Avant de comparer » and the
    folds after its last section, as the order of a page asks.

    Attributes:
        heading: The heading of the section, a plain title: the letter of the rule is in its fold.
        blocks: The content of the section: its sentences and its charts.
        folds: The folds of the rule. One of them holds the id that the section of the rule had
            before, because other sites link it.
        caveats: The questions that the rule adds to « Avant de comparer ».
        summary: What the folder of the page tells, when the first chart of the page is the
            rule's.
    """

    heading: str
    blocks: tuple[Block, ...]
    folds: tuple[Fold, ...] = ()
    caveats: tuple[Caveat, ...] = ()
    summary: Summary | None = None


def not_published(heading: str, fold: Fold) -> Part:
    """Return the part of a rule whose mart is not published: the message, and its fold of old."""
    return Part(heading, (NOT_PUBLISHED,), (replace(fold, blocks=(NOT_PUBLISHED,)),))
