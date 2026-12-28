"""Amounts of euros as a page writes them, in a table or in a sentence."""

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


def deficit_or_surplus(value: Any) -> str:
    """Return a balance in words: « un déficit de 124,2 Md€ », « un excédent de … » or « nul »."""
    if float(value) == 0:
        return "un solde nul"
    word = "un déficit" if float(value) < 0 else "un excédent"
    return f"{word} de {md(abs(float(value)))} Md€"
