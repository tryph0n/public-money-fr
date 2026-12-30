"""The words and the marks that the rules share, some also with the page on all administrations."""

from collections.abc import Iterable
from typing import Any

from web.amounts import balance_word
from web.chart_forms import YearMark
from web.model import Link, PageLink, Reading
from web.readings import BOTH, Amount, Meaning, by_year, reading
from web.typography import number

WORLD = "comptabilité nationale, administrations publiques"
"""The accounting system of the charts of the rules."""
COMMISSION = "Commission européenne (AMECO)"
"""Who publishes the outturn that a rule compares, as the source line of a chart names it."""
INSEE = "Insee"
"""Who publishes the national accounts of France, as the source line of a chart names it."""

CREDIT_LYONNAIS = YearMark(1995, "1995 : Crédit lyonnais")
"""The year of the defeasance of the Crédit lyonnais (EPFR and CDR), as the charts mark it."""

#: Below this absolute value, French writes « point » in the singular.
PLURAL_FROM = 2


VOTED_PAGE = PageLink("Cohérence du budget voté", "budget-vote.html")
"""The page of the voted budget: `web.pages.budget_vote` has this name and path."""
EXECUTION_PAGE = PageLink("Cohérence de l’exécution", "budget-execute.html")
"""The page of the execution: `web.pages.budget_execute` has this name and path."""

AMECO = Link(
    "base de données AMECO de la Commission européenne",
    "https://economy-finance.ec.europa.eu/economic-research-and-databases/economic-databases/ameco-database_en",
)


SHARE = "%\u00a0du PIB"
"""The unit of a level. The space after the sign does not break: « (% » at the end of the line of a
header does not read as a unit."""


def share_of_gdp(value: float, decimals: int = 1) -> str:
    """Return a level as a share of GDP; a difference between two shares is in `points`."""
    return f"{number(value, decimals)} {SHARE}"


def points(value: float, decimals: int = 1, of: str = "de PIB") -> str:
    """Return an amount in points of something; « point » is singular below 2, as in French.

    Args:
        value: The amount.
        decimals: The decimals of the amount, also the precision of the test for the singular.
        of: What the points are of, after « point » or « points » (« de PIB », « de croissance »).
    """
    unit = "point" if abs(round(value, decimals)) < PLURAL_FROM else "points"
    return f"{number(value, decimals)} {unit} {of}"


def gap_reading(gaps: Iterable[tuple[int, Any]], amount: Amount, meaning: Meaning) -> Reading:
    """Return the reading of the gap of a rule by year, with its highest and its lowest value.

    Args:
        gaps: The years and their gaps.
        amount: Writes a gap with its unit.
        meaning: Gives the words that say what the sign of the last gap means.
    """
    return reading(by_year(gaps), amount, extremes=BOTH, meaning=meaning, computed=True)


def balance_as_share(value: float, decimals: int = 1) -> str:
    """Return a balance with its sign in words: « un déficit de 2,9 % du PIB » or « nul ».

    Args:
        value: The balance in percent of GDP.
        decimals: The decimals of the figure; a balance that they round to zero is « un solde nul ».
    """
    if number(value, decimals) == number(0, decimals):
        return balance_word(0)
    return f"{balance_word(value)} de {share_of_gdp(abs(value), decimals)}"
