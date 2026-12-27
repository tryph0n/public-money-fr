"""One module per rule of tests 2 and 3 (`docs/test_2_voted_budget.md`, `docs/test_3_execution.md`).

Each module gives the section of its rule for both pages, which `web.pages.budget_tests` puts
together, so a change of one rule touches one file:

- `HEADING`: the heading of the section;
- `MARTS`: the marts that the section reads;
- `blocks(marts, test)`: the content under the heading for one test; none while the rule shows
  nothing, and the page then leaves out the heading.
"""

from enum import Enum


class BudgetTest(Enum):
    """The test whose page shows a rule: the rules read the voted budget or what happened."""

    VOTED_BUDGET = 2
    EXECUTION = 3
