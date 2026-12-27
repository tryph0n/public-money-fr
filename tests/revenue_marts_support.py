"""The fixture marts of the page « Recettes et solde »: small frames, written as the build does."""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd

from core.tables.writer import write_table
from projects.public_finance import revenue_balance as rb

#: Source ids that the real manifest holds, none of a voted file: `test_page_has_no_lfi` fails on
#: a source URL that holds `lfi`.
SOURCES = {
    "legislative_totals_check": "situations-mensuelles-budgetaires-series-longues",
    "revenue_vote_execution": "situations-mensuelles-budgetaires-series-longues",
    "revenue_sections_vote_execution": "plrg-2024-execution",
    "budget_balance_years": "situations-mensuelles-budgetaires-series-longues",
    "budget_balance_months": "situations-mensuelles-budgetaires-series-longues",
}
SPENDING = "Total dépenses nettes du budget général"
TOTAL_17 = "Recettes fiscales (total)"
TOTAL_FONDS = "Fonds de concours et attributions de produits (total)"
TOTAL_LEVIES = "Prélèvements sur les recettes (total)"
LEVY = "31 - Levies (total)"
LINE_17 = "17 - Enregistrement, timbre, autres contributions et taxes indirectes (total)"


def euros(billions: str | None) -> Decimal | None:
    """Return an amount written in billions as euros, as the marts hold them."""
    return None if billions is None else Decimal(billions) * 1_000_000_000


def frames(source_id: Mapping[str, str] | None = None) -> dict[str, pd.DataFrame]:
    """Return the rows of each fixture mart, by table, with the cases that the page tells apart.

    The net revenue has four years, and its lowest, highest and last year since 2023 differ; 2026
    is voted only. The lines of the sections come out of order and one of them is a levy, which has
    a negative voted amount. The
    balance has three years with the same property, all deficits. The months are 2024 in full and
    the first three of 2025. Amounts are in billions in the code and in euros in the frames.

    Args:
        source_id: The source id of each table; the ones of the real manifest by default.
    """
    ids = source_id or SOURCES
    check = [
        (2019, "Exécution", SPENDING, "100.00", "106.00", "-6.00", True),
        (2019, "LFI", rb.PSR_TOTAL, "70.00", "70.00", "0.00", False),
        (2022, "LFI", rb.PSR_TOTAL, "70.00", "74.00", "-4.00", True),
        (2024, "Dernière LFR/LFG", SPENDING, "90.00", None, None, False),
        (2020, "Exécution", SPENDING, "100.00", "153.00", "-53.00", True),
    ]
    net = rb.NET_REVENUE_TOTAL
    revenue = [
        (2022, net, "300.00", "330.00", "30.00", 10.0, None),
        (2023, net, "360.00", "350.00", "-10.00", -2.78, None),
        (2024, net, "370.00", "380.00", "10.00", 2.7, None),
        (2025, net, "365.00", "360.00", "-5.00", -1.37, None),
        (2026, net, "380.00", None, None, None, None),
        (2025, rb.PSR_TOTAL, "70.00", "69.00", "-1.00", -1.43, None),
        (2024, "Total recettes fiscales", "8.00", "6.00", "-2.00", -25.0, None),
        (2022, rb.FONDS_LABEL, "0.00", "7.00", None, None, rb.REASON_NO_FORECAST),
        (2023, rb.FONDS_LABEL, "0.00", "6.00", None, None, rb.REASON_NO_FORECAST),
        (2024, rb.FONDS_LABEL, "6.00", "8.00", "2.00", 33.3, None),
    ]
    sections = [
        (3, "Fonds de concours", "51 - Fonds (total)", "0", "7", None, None, rb.REASON_FONDS),
        (4, "Fonds de concours (total)", TOTAL_FONDS, "0", "7", None, None, rb.REASON_FONDS),
        (3, "Recettes fiscales", LINE_17, "5", "6", None, None, rb.REASON_LINE_18),
        (3, "Prélèvements", LEVY, "-4", "-5", "-1", -25.0, None),
        (4, "Prélèvements (total)", TOTAL_LEVIES, "-4", "-5", "-1", -25.0, None),
        (3, "Recettes fiscales", "11 - Impôt sur le revenu (total)", "10", "9", "-1", -10.0, None),
        (4, TOTAL_17, TOTAL_17, "15", "15", None, None, rb.REASON_LINE_18),
    ]
    months = [(2024, m, f"{-10 * m}.00", "-10.00") for m in range(1, 13)]
    months += [(2025, m, f"{-5 * m}.00", "-5.00") for m in (1, 2, 3)]
    balance = [
        (2023, "-160.00", "-170.00"),
        (2024, "-140.00", "-120.00"),
        (2025, "-140.00", "-150.00"),
    ]
    return {
        "legislative_totals_check": pd.DataFrame(
            [
                {"year": y, "legislative_text": t, "total_label": label, "total_eur": euros(total),
                 "lines_sum_eur": euros(lines), "gap_eur": euros(gap), "is_marked": marked,
                 "source_id": ids["legislative_totals_check"]}
                for y, t, label, total, lines, gap, marked in check
            ]
        ),
        "revenue_vote_execution": pd.DataFrame(
            [
                {"year": y, "line_label": label, "voted_eur": euros(v), "executed_eur": euros(e),
                 "gap_eur": euros(g), "gap_pct": pct, "no_gap_reason": reason,
                 "source_id": ids["revenue_vote_execution"]}
                for y, label, v, e, g, pct, reason in revenue
            ]
        ),
        "revenue_sections_vote_execution": pd.DataFrame(
            [
                {"year": 2024, "hierarchy_level": level, "category": category, "line_label": label,
                 "line_code": label[:2] if level == 3 else None,
                 "voted_eur": euros(v), "collected_eur": euros(c),
                 "gap_eur": euros(gap), "gap_pct": pct, "no_gap_reason": reason,
                 "voted_source_id": ids["revenue_sections_vote_execution"],
                 "collected_source_id": ids["revenue_sections_vote_execution"]}
                for level, category, label, v, c, gap, pct, reason in sections
            ]
        ),
        "budget_balance_years": pd.DataFrame(
            [
                {"year": y, "voted_eur": euros(v), "executed_eur": euros(e),
                 "gap_eur": euros(str(Decimal(e) - Decimal(v))),
                 "source_id": ids["budget_balance_years"]}
                for y, v, e in balance
            ]
        ),
        "budget_balance_months": pd.DataFrame(
            [
                {"year": y, "month": m, "balance_from_january_eur": euros(total),
                 "balance_of_month_eur": euros(flow), "source_id": ids["budget_balance_months"]}
                for y, m, total, flow in months
            ]
        ),
    }  # fmt: skip


def publish(
    folder: Path,
    tables: set[str] | None = None,
    *,
    source_id: Mapping[str, str] | None = None,
    replaced: Mapping[str, pd.DataFrame] | None = None,
) -> None:
    """Write the fixture marts of `tables` (all by default) into `<folder>/finance/`.

    Args:
        folder: The folder of the marts.
        tables: The tables to write.
        source_id: The source id of each table, when it is not one of the real manifest.
        replaced: A frame to write in place of the fixture one, by table.
    """
    (folder / "finance").mkdir(parents=True, exist_ok=True)
    rows = {**frames(source_id), **(replaced or {})}
    for builder in rb.builders():
        if tables is not None and builder.table not in tables:
            continue
        frame = rows[builder.table].astype(
            {c: t for c, t in (("year", "int16"), ("month", "int8"), ("hierarchy_level", "int8"))
             if c in rows[builder.table]}
        )  # fmt: skip
        sources = sorted(set(frame.filter(like="source_id").stack()))
        write_table(
            frame,
            builder.table,
            folder / "finance" / f"{builder.table}.parquet",
            sources,
            schema=builder.schema,
            key=builder.key,
        )
