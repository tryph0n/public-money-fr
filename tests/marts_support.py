"""The fixture marts of the State stock page: small frames, written as the build writes them."""

from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.tables.writer import write_table
from projects.public_finance import assets_and_debt

#: Source ids of the files of the marts. None is a voted-stage file: `test_page_has_no_lfi` fails
#: on a source URL that holds `lfi`.
SOURCES = {
    "state_balance_totals": ["state-balance-sheet"],
    "state_negotiable_debt": ["insee-state-debt"],
    "state_debt_interest": ["plrg-2024-execution"],
    "long_term_rate_monthly": ["eurostat-long-term-rate"],
}


def frames() -> dict[str, pd.DataFrame]:
    """Return the rows of each fixture mart, by table.

    The balance sheet has two years, the debt two Decembers, the interest two years, and the rate
    January and February 2006.
    """
    totals = [
        (2023, "assets", "TOTAL ACTIF (I)", "1000000000000.00"),
        (2023, "liabilities", "TOTAL PASSIF (II)", "3000000000000.00"),
        (2023, "net_position", "SITUATION NETTE (III)", "-2000000000000.00"),
        (2024, "assets", "TOTAL ACTIF (I)", "1300000000000.00"),
        (2024, "liabilities", "TOTAL PASSIF (II)", "3300000000000.00"),
        (2024, "net_position", "SITUATION NETTE (III)", "-2000000000000.00"),
    ]
    balance = pd.DataFrame(totals, columns=["year", "section", "line_label", "amount_eur"])
    balance["year"] = balance["year"].astype("int16")
    balance["amount_eur"] = balance["amount_eur"].map(Decimal)
    balance["source_id"] = "state-balance-sheet"
    debt = pd.DataFrame(
        {
            "year": pd.array([2023, 2024], dtype="int16"),
            "month": pd.array([12, 12], dtype="int8"),
            "amount_eur": [2500e9, 2600e9],
            "source_id": "insee-state-debt",
        }
    )
    interest = pd.DataFrame(
        {
            "year": pd.array([2020, 2024], dtype="int16"),
            "amount_eur": [Decimal("35000000000.00"), Decimal("49000000000.00")],
            "source_id": "plrg-2024-execution",
        }
    )
    rate = pd.DataFrame(
        {
            "year": pd.array([2006, 2006], dtype="int16"),
            "month": pd.array([1, 2], dtype="int8"),
            "rate_pct": [3.34, 3.51],
            "source_id": "eurostat-long-term-rate",
        }
    )
    return {
        "state_balance_totals": balance,
        "state_negotiable_debt": debt,
        "state_debt_interest": interest,
        "long_term_rate_monthly": rate,
    }


def publish(folder: Path, tables: set[str] | None = None) -> None:
    """Write the fixture marts of `tables` (all by default) into `<folder>/finance/`."""
    (folder / "finance").mkdir(parents=True, exist_ok=True)
    rows = frames()
    for builder in assets_and_debt.builders():
        if tables is None or builder.table in tables:
            write_table(
                rows[builder.table],
                builder.table,
                folder / "finance" / f"{builder.table}.parquet",
                SOURCES[builder.table],
                schema=builder.schema,
                key=builder.key,
                changes=builder.changes,
            )
