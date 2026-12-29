"""The words that the sections of the rules share."""

import pytest

from web.pages.rules.wording import balance_in_points, points


@pytest.mark.parametrize(
    ("value", "text"),
    [(0.1, "0,1 point de PIB"), (1.96, "2,0 points de PIB"), (-1.5, "−1,5 point de PIB")],
)
def test_a_value_below_two_in_absolute_value_takes_the_singular(value: float, text: str) -> None:
    assert points(value) == text


@pytest.mark.parametrize(
    ("value", "decimals", "text"),
    [
        (-2.87, 2, "un déficit de 2,87 points de PIB"),
        (0.10, 2, "un excédent de 0,10 point de PIB"),
        (0.04, 1, "un solde nul"),
    ],
    ids=["deficit", "surplus", "rounds-to-zero"],
)
def test_a_balance_is_said_with_its_sign_in_words(value: float, decimals: int, text: str) -> None:
    assert balance_in_points(value, decimals) == text
