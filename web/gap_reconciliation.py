"""Why two pages give two gaps between the vote and the spending of the same year.

The page « Vue d’ensemble » counts the net spending of the general budget, which leaves out the
refunds and tax reliefs of State taxes (programme 200). The page « Dépenses » adds the amounts of
every programme, so it counts them. This module checks that the published amounts of a year say so
and gives the amounts; each page writes its own side. Plain functions: no HTML, no mart read.
"""

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from web import voted_executed as ve

TOLERANCE = Decimal(1)
"""The euros that the amounts of the two pages may differ by, because the sources round some."""


@dataclass(frozen=True)
class Reconciliation:
    """The amounts of a year on the two pages, and the refunds that separate them.

    Attributes:
        net_voted: The budget voted on the page « Vue d’ensemble ».
        net_executed: The spending on the page « Vue d’ensemble ».
        gross_voted: The budget voted on the page « Dépenses ».
        gross_executed: The spending on the page « Dépenses ».
        refunds_voted: The vote of programme 200.
        refunds_executed: The execution of programme 200.
    """

    net_voted: Decimal
    net_executed: Decimal
    gross_voted: Decimal
    gross_executed: Decimal
    refunds_voted: Decimal
    refunds_executed: Decimal

    @property
    def net_gap(self) -> Decimal:
        """The gap of the year on the page « Vue d’ensemble »."""
        return self.net_executed - self.net_voted

    @property
    def gross_gap(self) -> Decimal:
        """The gap of the year on the page « Dépenses »."""
        return self.gross_executed - self.gross_voted

    @property
    def refunds_gap(self) -> Decimal:
        """The gap of programme 200, which the page « Dépenses » has more than the other one."""
        return self.refunds_executed - self.refunds_voted


def _net(net: pd.DataFrame, year: int, series: str) -> Decimal | None:
    """Return the net amount of a series in a year, or None when the mart has none."""
    values = net.loc[(net["year"] == year) & (net["series"] == series), "amount_eur"]
    return values.iloc[0] if len(values) else None


def reconcile(year: int, net: pd.DataFrame, programmes: pd.DataFrame) -> Reconciliation | None:
    """Return the amounts of a year on the two pages, or None where the refunds do not explain them.

    The result exists only when the net amount is the sum of the programmes of the general budget
    minus programme 200, for the vote and for the spending. Until 2022 the net amounts also leave
    out programme 201, so those years give None.

    Args:
        year: The year to compare.
        net: The rows of the mart `state_budget_three_way`.
        programmes: The rows of the mart `spending_voted_executed_programme`.
    """
    net, rows = ve.prepare(net), ve.prepare(programmes)
    general = rows[(rows["year"] == year) & (rows["budget_part"] == "BG")]
    net_voted, net_executed = _net(net, year, "decided"), _net(net, year, "done")
    gross_voted, gross_executed = ve.sum_of(general["voted"]), ve.sum_of(general["executed"])
    refunds_voted, refunds_executed = (
        ve.refunded(rows, year, stage, (ve.STATE_REFUNDS,)) for stage in ("voted", "executed")
    )
    if (
        net_voted is None
        or net_executed is None
        or gross_voted is None
        or gross_executed is None
        or refunds_voted is None
        or refunds_executed is None
        or abs(gross_voted - refunds_voted - net_voted) > TOLERANCE
        or abs(gross_executed - refunds_executed - net_executed) > TOLERANCE
    ):
        return None
    return Reconciliation(
        net_voted, net_executed, gross_voted, gross_executed, refunds_voted, refunds_executed
    )
