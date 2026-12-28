"""Amounts of euros as billions, for a table or a sentence of a page."""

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


def more_or_less(value: Any) -> str:
    """Return « de plus » for a gap of 0 or more and « de moins » for a negative one."""
    return "de plus" if float(value) >= 0 else "de moins"


def deficit_or_surplus(value: Any) -> str:
    """Return a balance in words: « un déficit de 124,2 Md€ », « un excédent de … » or « nul »."""
    if float(value) == 0:
        return "un solde nul"
    word = "un déficit" if float(value) < 0 else "un excédent"
    return f"{word} de {md(abs(float(value)))} Md€"
