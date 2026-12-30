"""Amounts of euros as a page writes them, in a table or in a sentence."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from web.marts import none_if_missing
from web.typography import number


def billions(value: Any) -> float | None:
    """Return an amount of euros in billions, or `None` when the mart gives no value."""
    value = none_if_missing(value)
    return None if value is None else float(value) / 1e9


def md(value: Any, decimals: int = 1) -> str:
    """Return an amount of euros as a number of billions, for a sentence."""
    return number(float(value) / 1e9, decimals)


def in_md(value: Any, decimals: int = 1) -> str:
    """Return an amount of euros in billions with its unit: « 441,2 Md€ »."""
    return f"{md(value, decimals)} Md€"


def amount_text(amount: Decimal) -> str:
    """Return an amount in euros with the unit that fits its size: Md€, M€ or €."""
    size = abs(amount)
    if size >= 10**9:
        return f"{number(amount / 10**9, 1)} Md€"
    if size >= 10**6:
        return f"{number(amount / 10**6, 1)} M€"
    return f"{number(amount, 0)} €"


def more_or_less(value: Any) -> str:
    """Return « de plus » for a gap of 0 or more and « de moins » for a negative one."""
    return "de plus" if float(value) >= 0 else "de moins"


def by_sign(below: str, above: str, level: str) -> Callable[[Any], str]:
    """Return the function that says in words what a value below, above or equal to zero is."""

    def words(value: Any) -> str:
        if float(value) == 0:
            return level
        return below if float(value) < 0 else above

    return words


balance_word = by_sign("un déficit", "un excédent", "un solde nul")
"""Says what a balance is."""


def deficit_or_surplus(value: Any) -> str:
    """Return a balance in words: « un déficit de 124,2 Md€ », « un excédent de … » or « nul »."""
    word = balance_word(value)
    return word if float(value) == 0 else f"{word} de {in_md(abs(float(value)))}"
