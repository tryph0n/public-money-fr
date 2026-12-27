"""The fixture marts of the page « Finances publiques »: three years with distinct amounts."""

from decimal import Decimal
from pathlib import Path

import pandas as pd

from projects.public_finance import revenue_balance as rb
from projects.public_finance import three_way as tw
from tests import revenue_marts_support as revenue
from tests.marts_support import write_marts
from tests.sources_support import OPEN

PAGE_TABLES = {tw.TABLE, "budget_balance_years", "revenue_vote_execution"}
#: Billions: (year, had, decided, done, lines of the done total, or None when the total holds).
YEARS = (
    (2022, "320.00", "370.00", None, None),
    (2023, "330.00", "380.00", "390.00", None),
    (2024, "340.00", "400.00", "420.00", "395.00"),
    (2025, "310.00", "420.00", "425.00", None),
)


#: The totals that the source gives with no lines to add up, as the voted total of 2015.
NO_LINES = {(2023, tw.DECIDED)}


def three_way_frame(source_id: str) -> pd.DataFrame:
    """Return the rows of `state_budget_three_way`: the done total of 2024 differs from its lines.

    2022 has no executed spending, so the last year with the three amounts is 2025, and the lowest
    and highest of each amount are not in that year.
    """
    rows = []
    for year, had, decided, done, lines in YEARS:
        for series, value in ((tw.HAD, had), (tw.DECIDED, decided), (tw.DONE, done)):
            amount = None if value is None else revenue.euros(value)
            marked = series == tw.DONE and lines is not None
            lines_sum = revenue.euros(lines) if marked else amount
            if (year, series) in NO_LINES:
                lines_sum = None
            rows.append(
                {
                    "year": year,
                    "series": series,
                    "amount_eur": amount,
                    "is_marked": marked,
                    "lines_sum_eur": lines_sum,
                    "gap_eur": None if amount is None or lines_sum is None else amount - lines_sum,
                    "source_id": source_id,
                }
            )
    return pd.DataFrame(rows).astype({"year": "int16"})


def frames(source_id: str) -> dict[str, pd.DataFrame]:
    """Return the three tables that the page reads, with the fonds de concours of 2025."""
    others = revenue.frames({t: source_id for t in revenue.SOURCES})
    fonds = others["revenue_vote_execution"]
    extra = pd.DataFrame(
        [
            {
                "year": 2025,
                "line_label": rb.FONDS_LABEL,
                "voted_eur": Decimal(0),
                "executed_eur": revenue.euros("7.00"),
                "gap_eur": None,
                "gap_pct": None,
                "no_gap_reason": rb.REASON_NO_FORECAST,
                "source_id": source_id,
            }
        ]
    )
    return {
        **others,
        "revenue_vote_execution": pd.concat([fonds, extra], ignore_index=True).astype(
            {"gap_pct": "float64"}
        ),
        tw.TABLE: three_way_frame(source_id),
    }


def publish(folder: Path, tables: set[str] = PAGE_TABLES, source_id: str = OPEN) -> None:
    """Write the fixture marts of `tables` (by default the three that the page reads) into `folder`.

    Args:
        folder: The folder of the marts.
        tables: The tables to write.
        source_id: The source id of every row: the open source of the fixture manifest, or an id
            of the real manifest for a build of the whole site.
    """
    typed = {
        table: frame.astype({"year": "int16"}) if "year" in frame else frame
        for table, frame in frames(source_id).items()
    }
    sources = {table: sorted(set(f.filter(like="source_id").stack())) for table, f in typed.items()}
    write_marts(folder, [*rb.builders(), *tw.builders()], typed, sources, tables)
