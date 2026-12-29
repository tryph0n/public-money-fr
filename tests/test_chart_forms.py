"""The years of a chart that have a label.

`tests/test_browser_chart_text.py` proves that the labels of a page have their place.
"""

import pytest

from web.chart_plot import labelled_years


@pytest.mark.parametrize(
    ("first", "last", "least", "expected"),
    [
        (2013, 2025, 1, list(range(2013, 2026))),
        (2013, 2025, 5, [2013, 2019, 2025]),
        (2013, 2026, 5, [2013, 2018, 2026]),
        (2013, 2025, 13, [2013]),
        (2000, 2024, 3, [2000, 2003, 2006, 2009, 2012, 2015, 2018, 2021, 2024]),
        (2000, 2025, 3, [2000, 2010, 2020, 2025]),
        (1978, 2028, 8, [1978, 1990, 2000, 2010, 2020, 2028]),
        (1978, 2028, 14, [1978, 2000, 2028]),
        (2024, 2024, 1, [2024]),
    ],
    ids=[
        "every-year-fits",
        "a-step-that-falls-on-the-last-year",
        "no-such-step",
        "no-room-for-two-labels",
        "25-years-count-from-the-first",
        "26-years-stand-at-the-tens",
        "a-ten-too-close-to-an-end",
        "a-step-of-10-too-small",
        "one-year",
    ],
)
def test_the_labels_are_both_ends_and_years_of_one_step_that_leave_room(
    first: int, last: int, least: int, expected: list[int]
) -> None:
    assert labelled_years(first, last, least) == expected
