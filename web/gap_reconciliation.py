"""Why two pages give two gaps between the vote and the spending of the same year.

The page « Finances publiques » counts the net spending of the general budget, which leaves out the
refunds and tax reliefs of State taxes (programme 200). The page « Dépenses : voté et exécuté »
adds the amounts of every programme, so it counts them. The two gaps differ by the gap of that one
programme. This module checks that the published amounts say so, and writes the sentence that each
page gives next to its gap. Plain functions: no HTML, no mart read.
"""

from dataclasses import dataclass
from decimal import Decimal

import pandas as pd

from web import voted_executed as ve
from web.amounts import amount_text, more_or_less
from web.model import Inline, MartRef, PageLink

STATE_REFUNDS = "200"
"""The programme of the refunds and tax reliefs of State taxes."""

NET = MartRef("finance", "state_budget_three_way", ("year", "series", "amount_eur"))
"""The net amounts, for a page that does not read the mart of the page « Finances publiques »."""
GROSS = MartRef(
    "finance",
    "spending_voted_executed_programme",
    ("year", "budget_part", "programme_code", "voted", "executed"),
)
"""The amounts of each programme, for a page that does not read the mart of the page
« Dépenses : voté et exécuté »."""


@dataclass(frozen=True)
class Reconciliation:
    """The two gaps of a year and what separates them.

    Attributes:
        year: The year.
        net_gap: Net spending executed minus voted, as the page « Finances publiques » gives it.
        gross_gap: The same for the sum of every programme of the general budget, as the page
            « Dépenses : voté et exécuté » gives it.
        refunds_voted: The vote of programme 200.
        refunds_executed: The execution of programme 200.
    """

    year: int
    net_gap: Decimal
    gross_gap: Decimal
    refunds_voted: Decimal
    refunds_executed: Decimal

    @property
    def refunds_gap(self) -> Decimal:
        """The gap of programme 200, which is what the gross gap has more than the net gap."""
        return self.refunds_executed - self.refunds_voted


def _single(values: pd.Series) -> Decimal | None:
    """Return the only value of a series, or None when it holds none or several."""
    return values.iloc[0] if len(values) == 1 else None


def reconcile(year: int, net: pd.DataFrame, gross: pd.DataFrame) -> Reconciliation | None:
    """Return the reconciliation of a year, or None where the published amounts do not allow it.

    Args:
        year: The year of the two sentences.
        net: The rows of the mart `state_budget_three_way`.
        gross: The rows of the mart `spending_voted_executed_programme`.

    The result exists only when, for the voted amounts and the executed amounts, the net amount is
    the sum of the programmes of the general budget minus programme 200, to the cent. Until 2022 the
    net amounts also leave out programme 201, so there the two pages stay as they are.
    """
    prepared = ve.prepare(net)
    of_year = prepared[prepared["year"] == year]
    net_voted, net_executed = (
        _single(of_year.loc[of_year["series"] == series, "amount_eur"])
        for series in ("decided", "done")
    )
    general = ve.prepare(gross)
    general = general[(general["year"] == year) & (general["budget_part"] == "BG")]
    refunds = general[general["programme_code"] == STATE_REFUNDS]
    gross_voted, gross_executed = ve.sum_of(general["voted"]), ve.sum_of(general["executed"])
    voted, executed = _single(refunds["voted"]), _single(refunds["executed"])
    if (
        net_voted is None
        or net_executed is None
        or gross_voted is None
        or gross_executed is None
        or voted is None
        or executed is None
    ):
        return None
    if net_voted != gross_voted - voted or net_executed != gross_executed - executed:
        return None
    return Reconciliation(
        year, net_executed - net_voted, gross_executed - gross_voted, voted, executed
    )


def _gap(amount: Decimal) -> str:
    """Return an amount of a gap in words: « 4,4 Md€ de moins »."""
    return f"{amount_text(abs(amount))} {more_or_less(amount)}"


def _refunds(found: Reconciliation) -> str:
    """Return what the refunds were, and how far from the vote."""
    return (
        f"{amount_text(found.refunds_executed)} dépensés pour "
        f"{amount_text(found.refunds_voted)} votés, soit {_gap(found.refunds_gap)}"
    )


def on_net_page(found: Reconciliation, other: PageLink) -> tuple[Inline, ...]:
    """Return the sentences for the page that leaves the refunds out, next to its gap."""
    return (
        " La page « ",
        other,
        f" » donne, pour {found.year}, {_gap(found.gross_gap)} que le vote. Elle compte aussi les "
        f"remboursements et dégrèvements d’impôts de l’État (programme 200) : {_refunds(found)}. "
        f"Sans eux, l’écart devient {_gap(found.net_gap)}.",
    )


def on_gross_page(found: Reconciliation, other: PageLink) -> tuple[Inline, ...]:
    """Return the sentences for the page that counts the refunds, next to its gap."""
    return (
        "La page « ",
        other,
        f" » donne, pour {found.year}, {_gap(found.net_gap)} que le vote, parce qu’elle ne compte "
        "pas les remboursements et dégrèvements d’impôts de l’État (programme 200). Ils "
        f"représentent {_refunds(found)} : sans eux, l’écart de {_gap(found.gross_gap)} "
        f"devient un écart de {_gap(found.net_gap)}.",
    )
