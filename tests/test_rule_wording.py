"""The words that the sections of the rules share."""

import pytest

from web.pages.rules.wording import points


@pytest.mark.parametrize(
    ("value", "text"),
    [(0.1, "0,1 point de PIB"), (1.96, "2,0 points de PIB"), (-1.5, "−1,5 point de PIB")],
)
def test_a_value_below_two_in_absolute_value_takes_the_singular(value: float, text: str) -> None:
    assert points(value) == text
