"""One module per rule of tests 2 and 3 (`docs/test_2_voted_budget.md`, `docs/test_3_execution.md`).

Each module gives the section of its rule for both pages, which `web.pages.budget_tests` puts
together, so a change of one rule touches one file:

- `HEADING`: the heading of the section;
- `marts(test)`: the marts that the section reads for one test; none when the page of that test
  reads no mart, because a page credits the sources of each mart that it names;
- `blocks(marts, test)`: the content under the heading for one test; none while the rule shows
  nothing, and the page then leaves out the heading;
- `downloads(marts, test)`: the CSV files of the rule for one test, a `Download` each, with the
  filters of the controls that its blocks show. A rule that shows a chart or a table gives its
  files here, and a page of the two tests changes no shared file for it.
"""

from enum import Enum


class BudgetTest(Enum):
    """The test whose page shows a rule: the rules read the voted budget or what happened."""

    VOTED_BUDGET = 2
    EXECUTION = 3
