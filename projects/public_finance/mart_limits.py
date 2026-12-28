"""The size limits of the marts of the project, in rows.

A page of the site carries the rows of its marts, so a mart that grows makes a page heavier with no
change of its code. `Builder.max_rows` stops the build before that: each builder of the project
gives the rows of its mart, counted on the tables of 2026-12-28, and the most rows that one year
added in the last six years, and `five_more_years` makes the limit from the two.
"""

#: Years of new data that each mart may take before its limit. Five is long enough that a monthly
#: refresh does not stop on normal data (the sources publish a year at a time, or a month at a
#: time), and short enough that a person looks at the weight of the pages again before the data of
#: a sixth year. A mart whose rows double by mistake is above it at once, except a mart with fewer
#: than five years of rows.
YEARS_OF_GROWTH = 5


def five_more_years(rows: int, *, per_year: int) -> int:
    """Return the size limit of a mart that may take five more years of data.

    Args:
        rows: The rows of the mart on the day of the count.
        per_year: The most rows that one year of data added in the last six years.

    Returns:
        The limit, in rows, for `Builder.max_rows`.
    """
    return rows + YEARS_OF_GROWTH * per_year
