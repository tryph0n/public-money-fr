"""Builders of the four marts of the page "Patrimoine et dettes de l'État" (dataset `finance`).

Each mart selects one series of a shared table of the same build (`Builder.reads`) and keeps the
`source_id` of its rows, so a figure of the page traces to a published table:

- `state_balance_totals`: the three totals of the balance sheet of the State (general accounting),
  from `state_balance_sheet`, by year and section.
- `state_negotiable_debt`: the monthly stock of negotiable debt of the State, from `macro_fr`
  (`state_debt`, sector `state`, euros). The sector `state` in euros also holds the yearly
  `gross_debt` and `net_lending` of Insee, so the series is chosen by its indicator.
- `state_debt_interest`: the payment credits (CP) executed on programme 117 « Charge de la dette
  et trésorerie de l'État », in budget accounting, from `state_budget_lines`.
- `long_term_rate_monthly`: the monthly long-term bond yield of France (`long_term_rate`) from
  `macro_fr`, from January 2006, the first year of the page. `macro_fr` keeps the series from 1980.

A month or a year that a series does not give has no row: a row with a gap would read as zero.
"""

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.parse.numbers import to_euros
from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.schemas import euros_amount, frame_check, text
from projects.public_finance.budget_flows import SPENDING_SOURCES
from projects.public_finance.mart_limits import five_more_years

DATASET = "finance"
BALANCE_SHEET = TableRef("core", "state_balance_sheet")
MACRO = TableRef("core", "macro_fr")
BUDGET_LINES = TableRef("core", "state_budget_lines")

#: The total of each section of the balance sheet, as the producer labels it. The labels of other
#: lines repeat in one year and section (`Total trésorerie`, `COMPTES DE RÉGULARISATION`).
TOTALS = {
    "assets": "TOTAL ACTIF (I)",
    "liabilities": "TOTAL PASSIF (hors situation nette) (II)",
    "net_position": "SITUATION NETTE (III = I - II)",
}
#: Programme « Charge de la dette et trésorerie de l'État » of the mission « Engagements
#: financiers de l'État » (`core/sources/rows/rap-synthese-2022/label_frame.jsonl`).
INTEREST_PROGRAMME = "117"
FIRST_RATE_YEAR = 2006
BALANCE_SHEET_ID = "state-balance-sheet"
DEBT_ID = "insee-state-debt"
EUROSTAT_RATE_ID = "eurostat-long-term-rate"
#: The sources of `state_budget_lines` that the executed payment credits of programme 117 come
#: from, one for each year, 2010 to 2025: the three files before the ones of the flows of the
#: budget, then those (`budget_flows.SPENDING_SOURCES`, the one list that a new year changes). The
#: other sources of the table (the voted stage, the bills) give no number to `state_debt_interest`;
#: `build` stops if one of them did.
INTEREST_SOURCES = (
    "execution-2010-bg-cp",
    "execution-2011-bg-cp",
    "execution-2012-cp",
    *SPENDING_SOURCES,
)

_YEAR = pa.Column("int16", description="Year.")
_MONTH = pa.Column("int8", pa.Check.in_range(1, 12), description="Month, 1 to 12.")
_SOURCE_ID = text("Manifest id of the source file of the row.")


BALANCE_TOTALS_SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "section": text(
            "Section of the balance sheet: assets, liabilities or net_position.",
            allowed=tuple(TOTALS),
        ),
        "line_label": text("Label of the total, as published."),
        "amount_eur": euros_amount(
            "Amount at 31 December, in euros (not billions); may be negative."
        ),
        "source_id": _SOURCE_ID,
    },
    strict=True,
    name="state_balance_totals",
    checks=[
        frame_check(
            "net_position_is_assets_minus_liabilities",
            ("year", "section", "amount_eur"),
            lambda frame: (
                frame.pivot(index="year", columns="section", values="amount_eur")
                .apply(
                    lambda row: row["assets"] - row["liabilities"] == row["net_position"], axis=1
                )
                .all()
            ),
        )
    ],
)
BALANCE_TOTALS_KEY = ("year", "section")

NEGOTIABLE_DEBT_SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "month": _MONTH,
        "amount_eur": euros_amount(
            "Negotiable debt of the State at the end of the month, in euros (not millions); for "
            "the securities indexed to inflation, it includes the rise of the capital accrued so "
            "far."
        ),
        "source_id": _SOURCE_ID,
    },
    strict=True,
    name="state_negotiable_debt",
)
NEGOTIABLE_DEBT_KEY = ("year", "month")

INTEREST_SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "amount_eur": euros_amount(
            "Payment credits (CP) executed in the year on programme 117, budget accounting of the "
            "State, in euros (not billions)."
        ),
        "source_id": _SOURCE_ID,
    },
    strict=True,
    name="state_debt_interest",
)
INTEREST_KEY = ("year",)

RATE_SCHEMA = pa.DataFrameSchema(
    {
        "year": _YEAR,
        "month": _MONTH,
        "rate_pct": pa.Column(
            "float64",
            description="Monthly long-term government bond yield of France (Maastricht "
            "criterion), in per cent: the price of a new loan, not the rate on the whole debt.",
        ),
        "source_id": _SOURCE_ID,
    },
    strict=True,
    name="long_term_rate_monthly",
)
RATE_KEY = ("year", "month")


def _one_source(rows: pd.DataFrame, where: str) -> pd.Series:
    """Return the source id of each year of `rows`; refuse a year that has several."""
    by_year = rows.groupby("year")["source_id"]
    several = by_year.nunique().loc[lambda counts: counts > 1]
    if not several.empty:
        raise ValueError(f"{where}: several source ids for the years {several.index.tolist()}")
    return by_year.first()


def balance_totals(sheet: pd.DataFrame) -> pd.DataFrame:
    """Return the three totals of the balance sheet of each year.

    Args:
        sheet: The frame of `state_balance_sheet`.

    Returns:
        The rows of `state_balance_totals`, sorted by year and section.

    Raises:
        ValueError: If a year has no total, or two, for a section: the label of a total is
            looked up in its section, and other labels repeat in one section and year.
    """
    balance = sheet[sheet["statement"] == "balance_sheet"]
    wanted = pd.Series(TOTALS, name="line_label").rename_axis("section").reset_index()
    rows = balance.merge(wanted, on=["section", "line_label"])
    counts = rows.groupby(["year", "section"]).size()
    years = sorted(int(year) for year in balance["year"].unique())
    expected = pd.MultiIndex.from_product([years, list(TOTALS)], names=["year", "section"])
    wrong = counts.reindex(expected, fill_value=0).loc[lambda found: found != 1]
    if not wrong.empty:
        raise ValueError(
            "state_balance_totals: each year needs one total for each section; found "
            f"{ {key: int(count) for key, count in wrong.items()} }"
        )
    columns = ["year", "section", "line_label", "amount_eur", "source_id"]
    return rows[columns].sort_values(["year", "section"]).reset_index(drop=True)


def monthly_series(macro: pd.DataFrame, indicator: str, *, state: bool) -> pd.DataFrame:
    """Return the monthly rows of one indicator of `macro_fr`, with no repeat.

    Args:
        macro: The frame of `macro_fr`.
        indicator: The project name of the series.
        state: True for the series of sector `state` in euros, False for the series of no sector
            in per cent.

    Returns:
        The rows `year`, `month`, `value` and `source_id`, sorted by month.

    Raises:
        ValueError: If a month has several rows.
    """
    kept = macro[macro["indicator"] == indicator]
    if state:
        kept = kept[(kept["sector"] == "state") & (kept["unit"] == "eur")]
    else:
        kept = kept[kept["sector"].isna() & (kept["unit"] == "pct")]
    kept = kept[kept["month"].notna() & ~kept["is_forecast"]]
    repeated = kept.loc[kept.duplicated(["year", "month"]), ["year", "month"]]
    if not repeated.empty:
        raise ValueError(
            f"macro_fr gives several {indicator} rows for {repeated.to_dict('records')}"
        )
    kept = kept.astype({"month": "int8"})
    return (
        kept[["year", "month", "value", "source_id"]]
        .sort_values(["year", "month"])
        .reset_index(drop=True)
    )


def negotiable_debt(macro: pd.DataFrame) -> pd.DataFrame:
    """Return the monthly negotiable debt of the State, from `macro_fr` (`state_debt`).

    `macro_fr` holds the amount as a `float64`, the type of its `value` column that also holds
    rates. The amount is read back as the exact decimal that the float writes (`repr`), and
    refused when it is not a whole number of cents, so that no rounding is hidden.

    Raises:
        AmountError: If an amount has more than 2 decimals or more than 16 digits before the point.
    """
    rows = monthly_series(macro, "state_debt", state=True)
    exact = [
        to_euros([Decimal(repr(float(value)))], source_id)[0]
        for value, source_id in zip(rows["value"], rows["source_id"], strict=True)
    ]
    rows["amount_eur"] = pd.Series(exact, index=rows.index, dtype=object)
    return rows.drop(columns="value")[["year", "month", "amount_eur", "source_id"]]


def long_term_rate(macro: pd.DataFrame) -> pd.DataFrame:
    """Return the monthly long-term rate from January `FIRST_RATE_YEAR`, from `macro_fr`."""
    rows = monthly_series(macro, "long_term_rate", state=False)
    rows = rows[rows["year"] >= FIRST_RATE_YEAR]
    return rows.rename(columns={"value": "rate_pct"}).reset_index(drop=True)


def interest_charge(lines: pd.DataFrame) -> pd.DataFrame:
    """Return the executed payment credits of programme 117 for each year.

    Args:
        lines: The frame of `state_budget_lines`.

    Returns:
        The rows of `state_debt_interest`: the sum over the title groups of the rows of the
        general budget, programme 117, stage `executed`, credit type `CP`. A year with no such
        row has no row.

    Raises:
        ValueError: If the rows of a year come from several sources.
    """
    rows = lines[
        (lines["budget_part"] == "BG")
        & (lines["programme_code"] == INTEREST_PROGRAMME)
        & (lines["stage"] == "executed")
        & (lines["credit_type"] == "CP")
    ]
    sources = _one_source(rows, "state_debt_interest")
    total = rows.groupby("year")["amount_eur"].agg(sum)
    frame = pd.DataFrame({"amount_eur": total, "source_id": sources}).reset_index()
    return frame.sort_values("year").reset_index(drop=True)


def assemble_balance_totals(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `state_balance_totals` (`Builder.build`)."""
    return balance_totals(tables[BALANCE_SHEET])


def assemble_negotiable_debt(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `state_negotiable_debt` (`Builder.build`)."""
    return negotiable_debt(tables[MACRO])


def assemble_interest(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `state_debt_interest` (`Builder.build`)."""
    return interest_charge(tables[BUDGET_LINES])


def assemble_rate(
    files: Mapping[str, list[Path]],
    sources: Mapping[str, Source],
    tables: Mapping[TableRef, pd.DataFrame],
) -> pd.DataFrame:
    """Build `long_term_rate_monthly` (`Builder.build`)."""
    return long_term_rate(tables[MACRO])


def builders() -> list[Builder]:
    """Return the builders of the four marts (entry point of the package)."""
    return [
        Builder(
            "state_balance_totals",
            DATASET,
            (),
            assemble_balance_totals,
            schema=BALANCE_TOTALS_SCHEMA,
            key=BALANCE_TOTALS_KEY,
            max_rows=five_more_years(57, per_year=3),
            reads=(BALANCE_SHEET,),
            uses_sources={BALANCE_SHEET: (BALANCE_SHEET_ID,)},
        ),
        Builder(
            "state_negotiable_debt",
            DATASET,
            (),
            assemble_negotiable_debt,
            schema=NEGOTIABLE_DEBT_SCHEMA,
            key=NEGOTIABLE_DEBT_KEY,
            max_rows=five_more_years(214, per_year=12),
            reads=(MACRO,),
            uses_sources={MACRO: (DEBT_ID,)},
        ),
        Builder(
            "state_debt_interest",
            DATASET,
            (),
            assemble_interest,
            schema=INTEREST_SCHEMA,
            key=INTEREST_KEY,
            max_rows=five_more_years(16, per_year=1),
            reads=(BUDGET_LINES,),
            uses_sources={BUDGET_LINES: INTEREST_SOURCES},
        ),
        Builder(
            "long_term_rate_monthly",
            DATASET,
            (),
            assemble_rate,
            schema=RATE_SCHEMA,
            key=RATE_KEY,
            max_rows=five_more_years(251, per_year=12),
            changes={
                EUROSTAT_RATE_ID: (
                    f"The rows from January {FIRST_RATE_YEAR} are kept, so that the series "
                    "starts with the first year of the page; the values are not changed."
                )
            },
            reads=(MACRO,),
            uses_sources={MACRO: (EUROSTAT_RATE_ID,)},
        ),
    ]
