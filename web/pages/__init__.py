"""One module per page, each giving `PAGE`, and what several pages share.

`PAGE` holds the path, the title, the marts that the page reads and the function that makes its
content from them (`web.model.PageFunction` says how). The docstring of `web` says what a page may
import, and `web.catalog` puts each page in the menu.

The other modules give no page: `construction`, the paragraph of a page that shows no data yet;
`rules`, one module for each of rules A, B and C; and `budget_tests`, which puts the three rules
together for the pages of test 2 and test 3.
"""
