"""The words that the sections of the rules share."""

from web.typography import number

#: Below this absolute value, French writes « point » in the singular.
PLURAL_FROM = 2


def points(value: float, decimals: int = 1) -> str:
    """Return an amount in points of GDP; « point » is singular below 2, as in French."""
    unit = "point" if abs(round(value, decimals)) < PLURAL_FROM else "points"
    return f"{number(value, decimals)} {unit} de PIB"
