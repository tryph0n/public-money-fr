"""One module per page, each giving `PAGE`, and what several pages share.

`PAGE` holds the path, the title (its name in the tabs), the heading (its question, for a page of a
project), the folder colour, the marts that the page reads and the function that makes its content
from them (`web.model.PageFunction` says how). The docstring of `web` says what a page may import,
`projects` lists the pages of each project in the order of its tabs, and `web.catalog` puts each
project and page in the header.

The other modules give no page: `projects`, the list just said; `construction`, the paragraph of a
page that shows no data yet; `rules`, one module for each of rules A, B and C; and `budget_tests`,
which puts the parts of the three rules together for the pages of test 2 and test 3.
"""
