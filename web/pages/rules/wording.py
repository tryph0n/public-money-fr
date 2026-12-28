"""The words that the sections of the rules share."""

from web.model import Link
from web.typography import number

#: Below this absolute value, French writes « point » in the singular.
PLURAL_FROM = 2


AMECO = Link(
    "base de données AMECO de la Commission européenne",
    "https://economy-finance.ec.europa.eu/economic-research-and-databases/economic-databases/ameco-database_en",
)


def points(value: float, decimals: int = 1, of: str = "de PIB") -> str:
    """Return an amount in points of something; « point » is singular below 2, as in French.

    Args:
        value: The amount.
        decimals: The decimals of the amount, also the precision of the test for the singular.
        of: What the points are of, after « point » or « points » (« de PIB », « de croissance »).
    """
    unit = "point" if abs(round(value, decimals)) < PLURAL_FROM else "points"
    return f"{number(value, decimals)} {unit} {of}"
