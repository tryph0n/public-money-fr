"""The fixture mart of the flows of the budget général: two years to draw and one that is not."""

from decimal import Decimal
from pathlib import Path

import pandas as pd

from projects.public_finance import budget_flows as bf
from projects.public_finance import revenue_balance as rb
from projects.public_finance.totals_check import PSR_LINES, TAX_TOTAL
from tests.marts_support import write_marts
from tests.revenue_marts_support import euros
from tests.sources_support import OPEN

LOCAL, EUROPE = PSR_LINES
#: Billions, by year: the inflows, then the outflows, as (kind, label, amount). Each year has the
#: same total on its two sides and no amount of the other year. School education reaches 10 billion
#: in 2024 only; Justice, Culture and Overseas never do, and Overseas has no spending in 2024. Each
#: balance of the special accounts and of the annex budgets changes its side.
FLOWS = {
    2024: (
        (
            (bf.KIND_TAX, TAX_TOTAL, "7.50"),
            (bf.KIND_NON_TAX, rb.NON_TAX_TOTAL, "5.20"),
            (bf.KIND_FONDS, rb.FONDS_LABEL, "1.30"),
            (bf.KIND_BUDGET_BALANCE, rb.BALANCE, "46.00"),
            (bf.KIND_SPECIAL_ACCOUNTS, bf.SPECIAL_ACCOUNTS_BALANCE, "0.04"),
        ),
        (
            (bf.KIND_ANNEX_BUDGETS, bf.ANNEX_BUDGETS_BALANCE, "1.04"),
            (bf.KIND_FAMILY, "Culture", "3.00"),
            (bf.KIND_FAMILY, "Defence", "9.00"),
            (bf.KIND_FAMILY, "Justice", "4.00"),
            (bf.KIND_FAMILY, "School education", "12.00"),
            (bf.KIND_LEVY, LOCAL, "20.00"),
            (bf.KIND_LEVY, EUROPE, "11.00"),
        ),
    ),
    2025: (
        (
            (bf.KIND_TAX, TAX_TOTAL, "52.00"),
            (bf.KIND_NON_TAX, rb.NON_TAX_TOTAL, "6.40"),
            (bf.KIND_FONDS, rb.FONDS_LABEL, "2.10"),
            (bf.KIND_BUDGET_BALANCE, rb.BALANCE, "31.00"),
            (bf.KIND_ANNEX_BUDGETS, bf.ANNEX_BUDGETS_BALANCE, "0.50"),
        ),
        (
            (bf.KIND_SPECIAL_ACCOUNTS, bf.SPECIAL_ACCOUNTS_BALANCE, "2.30"),
            (bf.KIND_FAMILY, "Culture", "3.60"),
            (bf.KIND_FAMILY, "Defence", "30.00"),
            (bf.KIND_FAMILY, "Justice", "4.40"),
            (bf.KIND_FAMILY, "Overseas", "2.20"),
            (bf.KIND_FAMILY, "School education", "8.50"),
            (bf.KIND_LEVY, LOCAL, "25.00"),
            (bf.KIND_LEVY, EUROPE, "16.00"),
        ),
    ),
}
#: The reason of a year with no flow, and its gap in euros.
NOT_DRAWN = {2026: (bf.REASON_NOT_BALANCED, Decimal(-7_500_000))}


def frame(source_id: str = OPEN) -> pd.DataFrame:
    """Return the rows of the mart, with the last year not balanced by 7.5 million euros."""
    rows = [
        (
            year,
            label if into else bf.BUDGET_NODE,
            bf.BUDGET_NODE if into else label,
            kind,
            euros(amount),
            None,
            None,
        )
        for year, sides in FLOWS.items()
        for into, side in zip((True, False), sides, strict=True)
        for kind, label, amount in side
    ]
    rows += [
        (year, None, None, None, None, reason, gap) for year, (reason, gap) in NOT_DRAWN.items()
    ]
    columns = [c for c in bf.SCHEMA.columns if c != "source_id"]
    return pd.DataFrame(rows, columns=columns).assign(source_id=source_id).astype({"year": "int16"})


def publish(folder: Path, source_id: str = OPEN) -> None:
    """Write the fixture mart into `<folder>/finance/`.

    Args:
        folder: The folder of the marts.
        source_id: The source id of every row: the open source of the fixture manifest, or an id
            of the real manifest for a build of the whole site.
    """
    write_marts(folder, bf.builders(), {bf.TABLE: frame(source_id)}, {bf.TABLE: [source_id]})
