"""Builder of the mart of the flows of the budget général: where a year's money came from and went.

The mart `budget_flows` gives, for each executed year that has revenue lines, the flows of the
chart « D’où vient l’argent et où il va »: every inflow goes to one node, the budget général, and
every outflow leaves it, because a revenue is not earmarked to a mission (LOLF, article 6;
`docs/test_1_vote_and_execution.md`, section "Flow chart from the revenue to the missions").

- Inflows: the taxes and the non-tax revenue (net of the refunds of State taxes), the fonds de
  concours, the deficit (`Solde budgétaire` with its sign reversed) and each balance of the
  special accounts and of the annex budgets that is above zero.
- Outflows: the executed payment credits of the budget général by mission family, without
  programme 200 (the refunds of State taxes, which the revenue is already net of), the two levies
  on revenue and each balance below zero.
- Refund convention: the refunds of local taxes (programme 201) are an outflow in every year.
  Until 2022 the net revenue of the source is also net of them, so for these years the line
  `Remboursements et dégrèvements d'impôts locaux` is added back to the taxes; from 2023 it is
  not, and nothing is added.
- A year whose inflows and outflows differ by more than `TOLERANCE_EUR`, or that lacks an input,
  has one row with no flow and a `reason`; the page writes the message from it.

The mart holds the names of the source or of the nomenclature, no colour, place or text of the
page, and never a zero for an amount that the source leaves out.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from core.sources.manifest import Source
from core.tables.build import Builder, TableRef
from core.tables.schemas import euros_amount
from projects.public_finance import revenue_balance as rb
from projects.public_finance.mart_limits import five_more_years
from projects.public_finance.totals_check import PSR_LINES, TAX_TOTAL

TABLE = "budget_flows"
SPENDING_LINES = TableRef("core", "state_budget_lines")
NOMENCLATURE = TableRef("core", "nomenclature")
#: The sources of the executed payment credits of 2013 to 2025 in `state_budget_lines`, one for
#: each year. In `nomenclature`, the same files give the mission family of each programme that has
#: such a credit, because an execution file comes first in the merge of a year.
SPENDING_SOURCES = (
    "execution-2013",
    "execution-2014",
    "plr-2015-execution",
    "execution-2016",
    "execution-2017",
    "execution-2018-msn",
    "execution-2019",
    "execution-2020",
    "rap-synthese-2021",
    "rap-synthese-2022",
    "execution-2023",
    "plrg-2024-execution",
    "execution-2025",
)

BUDGET_NODE = "Budget général"
#: A year is shown when its inflows and outflows differ by at most this, in euros
#: (`docs/test_1_vote_and_execution.md`, "Tolerance": the largest gap of 2013 to 2025 is 3.07
#: million, and every flow that is not zero is at least 7.5 million, but one).
TOLERANCE_EUR = Decimal(5_000_000)
#: Programme of the refunds of State taxes, which the revenue is net of.
STATE_REFUNDS_PROGRAMME = "200"
LOCAL_REFUNDS_LABEL = "Remboursements et dégrèvements d'impôts locaux"
#: Last year whose net revenue is also net of the refunds of local taxes
#: (`docs/revenue_sources.md`).
LAST_YEAR_NET_OF_LOCAL_REFUNDS = 2022
SPECIAL_ACCOUNTS_BALANCE = "Solde des comptes spéciaux"
ANNEX_BUDGETS_BALANCE = "Solde des Budgets annexes"
#: Lines of `legislative_texts` (text `Exécution`) that the flows read, besides the refunds of
#: local taxes.
TEXT_LABELS = (
    TAX_TOTAL,
    rb.NON_TAX_TOTAL,
    rb.FONDS_LABEL,
    rb.BALANCE,
    SPECIAL_ACCOUNTS_BALANCE,
    ANNEX_BUDGETS_BALANCE,
    *PSR_LINES,
    LOCAL_REFUNDS_LABEL,
)

KIND_TAX = "tax_revenue"
KIND_NON_TAX = "non_tax_revenue"
KIND_FONDS = "fonds_de_concours"
KIND_BUDGET_BALANCE = "budget_balance"
KIND_SPECIAL_ACCOUNTS = "special_accounts_balance"
KIND_ANNEX_BUDGETS = "annex_budgets_balance"
KIND_FAMILY = "mission_family"
KIND_LEVY = "levy_on_revenue"
#: What a flow is, so that a page or a query does not compare the labels of the source.
KINDS = (
    KIND_TAX,
    KIND_NON_TAX,
    KIND_FONDS,
    KIND_BUDGET_BALANCE,
    KIND_SPECIAL_ACCOUNTS,
    KIND_ANNEX_BUDGETS,
    KIND_FAMILY,
    KIND_LEVY,
)

REASON_LINE_MISSING = "text_line_missing"
REASON_NO_SPENDING = "spending_missing"
REASON_NEGATIVE = "negative_flow"
REASON_NOT_BALANCED = "not_balanced"
REASONS = (REASON_LINE_MISSING, REASON_NO_SPENDING, REASON_NEGATIVE, REASON_NOT_BALANCED)

SCHEMA = pa.DataFrameSchema(
    {
        "year": rb.YEAR_COLUMN,
        "from_label": pa.Column(
            "string",
            nullable=True,
            description="Origin of the flow: for an inflow the label of its line in "
            f"`legislative_texts` (a revenue, the deficit or a balance above zero), for an outflow "
            f"`{BUDGET_NODE}`. Missing when the year has no flow.",
        ),
        "to_label": pa.Column(
            "string",
            nullable=True,
            description=f"End of the flow: `{BUDGET_NODE}` for an inflow, else a mission family "
            "of `nomenclature` or the label of a line of `legislative_texts` (a levy on revenue, a "
            "balance below zero). Missing when the year has no flow.",
        ),
        "flow_kind": pa.Column(
            "string",
            nullable=True,
            checks=pa.Check.isin(list(KINDS)),
            description=f"What the flow is: `{KIND_TAX}`, `{KIND_NON_TAX}`, `{KIND_FONDS}`, "
            f"`{KIND_BUDGET_BALANCE}` (an inflow is the deficit, an outflow a surplus), "
            f"`{KIND_SPECIAL_ACCOUNTS}`, `{KIND_ANNEX_BUDGETS}`, `{KIND_FAMILY}` or "
            f"`{KIND_LEVY}`. Missing when the year has no flow.",
        ),
        "amount_eur": euros_amount(
            "Amount of the flow in euros, above zero. The taxes (`Total recettes fiscales`) "
            "include, until 2022, the refunds of local taxes added back, so that the refunds of "
            "State taxes alone are out of the revenue and of the spending. The deficit is "
            "`Solde budgétaire` with its sign reversed, under its label; a balance of the special "
            "accounts or the annex budgets is an inflow when above zero, else an outflow. A "
            "mission family is the executed payment credits of the budget général without "
            "programme 200. Missing when the year has no flow.",
            nullable=True,
        ),
        "reason": pa.Column(
            "string",
            nullable=True,
            checks=pa.Check.isin(list(REASONS)),
            description="Why the year has no flow: "
            f"`{REASON_LINE_MISSING}` (a line of `legislative_texts` that the flows need is "
            f"missing), `{REASON_NO_SPENDING}` (no executed payment credit of the budget "
            f"général), `{REASON_NEGATIVE}` (a flow is below zero, which a chart cannot draw) or "
            f"`{REASON_NOT_BALANCED}` (the inflows and outflows differ by more than "
            f"{TOLERANCE_EUR:,} euros). Missing when the year has flows.",
        ),
        "gap_eur": euros_amount(
            f"With `{REASON_NOT_BALANCED}`: the inflows minus the outflows, in euros. Missing "
            "for any other row.",
            nullable=True,
        ),
        "source_id": pa.Column(
            "string",
            description="Manifest id of the source file of the amount: the execution file of the "
            "year for a mission family, the file of `legislative_texts` for any other flow and for "
            "a year with no flow.",
        ),
    },
    strict=True,
    checks=[
        pa.Check(
            lambda frame: (frame["reason"].isna() == frame["amount_eur"].notna()).all(),
            name="a year has flows or a reason, not both",
        ),
        pa.Check(
            lambda frame: (
                frame[["from_label", "to_label", "flow_kind"]]
                .notna()
                .eq(frame["reason"].isna(), axis=0)
                .all(axis=None)
            ),
            name="a row has an origin, an end and a kind when it has a flow",
        ),
    ],
    name=TABLE,
)
KEY = ("year", "from_label", "to_label")


@dataclass(frozen=True)
class Flow:
    """One flow towards or from the budget général: the label that names it and its amount.

    A None amount is a line that the source does not give, which is not zero.
    """

    kind: str
    label: str
    amount: Decimal | None
    source_id: str


def check_balance(inflows: list[Flow], outflows: list[Flow]) -> tuple[str | None, Decimal | None]:
    """Check that the inflows equal the outflows within `TOLERANCE_EUR`.

    Args:
        inflows: The inflows of one year.
        outflows: The outflows of one year.

    Returns:
        The reason why the year cannot be drawn, None if it can, and the inflows minus the
        outflows when the reason is `not_balanced`, else None. A missing amount, or no inflow, is
        `text_line_missing`; a negative amount is `negative_flow`. A gap of exactly the
        tolerance balances.
    """
    flows = [*inflows, *outflows]
    if not inflows or any(flow.amount is None for flow in flows):
        return REASON_LINE_MISSING, None
    if any(flow.amount is not None and flow.amount < 0 for flow in flows):
        return REASON_NEGATIVE, None
    gap = sum((flow.amount for flow in inflows if flow.amount is not None), Decimal(0)) - sum(
        (flow.amount for flow in outflows if flow.amount is not None), Decimal(0)
    )
    return (REASON_NOT_BALANCED, gap) if abs(gap) > TOLERANCE_EUR else (None, None)


def _plus(first: Decimal | None, second: Decimal | None) -> Decimal | None:
    return None if first is None or second is None else first + second


def _balance(kind: str, label: str, amount: Decimal | None, source_id: str) -> tuple[Flow, bool]:
    """Give a balance as a flow and whether it is an inflow (above zero or missing)."""
    if amount is None:
        return Flow(kind, label, None, source_id), True
    return Flow(kind, label, abs(amount), source_id), amount >= 0


def year_flows(
    year: int,
    lines: Mapping[str, tuple[Decimal | None, str]],
    families: Mapping[str, tuple[Decimal, str]],
) -> tuple[list[Flow], list[Flow]]:
    """Return the inflows and the outflows of one year.

    Args:
        year: The year.
        lines: The executed amount and the source id of each line of `TEXT_LABELS` that the
            year gives; a line that it does not give is absent.
        families: The executed payment credits of the budget général without programme 200, by
            mission family, with the source id.

    Returns:
        The inflows and the outflows, a line that the year lacks as a flow with no amount. The
        order is the one of the chart: the revenue as published, then the families.
    """

    def line(label: str, sign: int = 1) -> tuple[Decimal | None, str]:
        amount, source_id = lines.get(label, (None, ""))
        return (None if amount is None else sign * amount), source_id

    tax, tax_source = line(TAX_TOTAL)
    if year <= LAST_YEAR_NET_OF_LOCAL_REFUNDS:
        tax = _plus(tax, line(LOCAL_REFUNDS_LABEL)[0])
    inflows = [Flow(KIND_TAX, TAX_TOTAL, tax, tax_source)]
    outflows: list[Flow] = []
    for kind, label in ((KIND_NON_TAX, rb.NON_TAX_TOTAL), (KIND_FONDS, rb.FONDS_LABEL)):
        inflows.append(Flow(kind, label, *line(label)))
    for kind, label, sign in (
        (KIND_BUDGET_BALANCE, rb.BALANCE, -1),
        (KIND_SPECIAL_ACCOUNTS, SPECIAL_ACCOUNTS_BALANCE, 1),
        (KIND_ANNEX_BUDGETS, ANNEX_BUDGETS_BALANCE, 1),
    ):
        flow, is_inflow = _balance(kind, label, *line(label, sign))
        (inflows if is_inflow else outflows).append(flow)
    outflows.extend(Flow(KIND_FAMILY, family, *families[family]) for family in sorted(families))
    outflows.extend(Flow(KIND_LEVY, label, *line(label)) for label in PSR_LINES)
    return inflows, outflows


def family_totals(
    spending: pd.DataFrame, nomenclature: pd.DataFrame, years: Collection[int]
) -> dict[int, dict[str, tuple[Decimal, str]]]:
    """Sum the executed payment credits of the budget général by year and mission family.

    Args:
        spending: The frame of `state_budget_lines`.
        nomenclature: The frame of `nomenclature`.
        years: The years to sum; the others are left out.

    Returns:
        For each year, the family, the sum without programme 200 and the source id.

    Raises:
        ValueError: If a programme of a year has no mission family in `nomenclature` (its
            amount would leave the chart), or the rows of one family come from several files.
    """
    kept = spending[
        (spending["budget_part"] == "BG")
        & (spending["stage"] == "executed")
        & (spending["credit_type"] == "CP")
        & (spending["programme_code"] != STATE_REFUNDS_PROGRAMME)
        & spending["year"].isin(years)
    ]
    own = nomenclature[nomenclature["budget_part"] == "BG"]
    family_of = {
        (int(r["year"]), r["programme_code"]): r["mission_family"] for r in own.to_dict("records")
    }
    sums: dict[tuple[int, str], Decimal] = {}
    sources: dict[tuple[int, str], set[str]] = {}
    lost = []
    for row in kept.to_dict("records"):
        year, code = int(row["year"]), row["programme_code"]
        family = family_of.get((year, code))
        if family is None or pd.isna(family):
            lost.append((year, code))
            continue
        key = (year, family)
        sums[key] = sums.get(key, Decimal(0)) + row["amount_eur"]
        sources.setdefault(key, set()).add(row["source_id"])
    if lost:
        raise ValueError(
            "state_budget_lines has executed spending of programmes with no mission family in "
            f"nomenclature (year, programme): {sorted(set(lost))}"
        )
    result: dict[int, dict[str, tuple[Decimal, str]]] = {}
    for (year, family), total in sums.items():
        result.setdefault(year, {})[family] = (total, rb.one_source(*sources[(year, family)]))
    return result


def flow_rows(
    texts: pd.DataFrame, spending: pd.DataFrame, nomenclature: pd.DataFrame
) -> pd.DataFrame:
    """Return the rows of `budget_flows`.

    Args:
        texts: The frame of `legislative_texts`.
        spending: The frame of `state_budget_lines`.
        nomenclature: The frame of `nomenclature`.

    Returns:
        For each year with an executed revenue line, its flows if it balances (a flow of 0 is
        left out), else one row with a reason. Sorted by year, then the inflows before the
        outflows, each in the order of `year_flows`.

    Raises:
        ValueError: If a programme has no mission family, or two rows give one line of a year.
    """
    executed: dict[int, dict[str, tuple[Decimal | None, str]]] = {}
    for row in rb.vote_against_execution(texts, TEXT_LABELS):
        if row["executed_eur"] is not None:
            executed.setdefault(row["year"], {})[row["line_label"]] = (
                row["executed_eur"],
                row["source_id"],
            )
    families = family_totals(spending, nomenclature, executed)
    rows: list[dict[str, object]] = []
    for year in sorted(executed):
        lines = executed[year]
        inflows, outflows = year_flows(year, lines, families.get(year, {}))
        reason, gap = check_balance(inflows, outflows)
        if year not in families:
            reason, gap = REASON_NO_SPENDING, None
        if reason is not None:
            source_id = rb.one_source(*(source for _, source in lines.values()))
            rows.append(_row(year, None, None, None, None, source_id, reason, gap))
            continue
        for flow in inflows:
            if flow.amount:
                rows.append(_flow_row(year, flow.label, BUDGET_NODE, flow))
        for flow in outflows:
            if flow.amount:
                rows.append(_flow_row(year, BUDGET_NODE, flow.label, flow))
    frame = pd.DataFrame(rows, columns=list(SCHEMA.columns))
    return frame.astype({"year": "int16"})


def _row(
    year: int,
    origin: str | None,
    end: str | None,
    kind: str | None,
    amount: Decimal | None,
    source_id: str,
    reason: str | None = None,
    gap: Decimal | None = None,
) -> dict[str, object]:
    return {
        "year": year,
        "from_label": origin,
        "to_label": end,
        "flow_kind": kind,
        "amount_eur": amount,
        "reason": reason,
        "gap_eur": gap,
        "source_id": source_id,
    }


def _flow_row(year: int, origin: str, end: str, flow: Flow) -> dict[str, object]:
    return _row(year, origin, end, flow.kind, flow.amount, flow.source_id)


def builders() -> list[Builder]:
    """Return the builder of the mart (entry point of the package)."""

    def assemble(
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
    ) -> pd.DataFrame:
        return flow_rows(tables[rb.TEXTS], tables[SPENDING_LINES], tables[NOMENCLATURE])

    return [
        Builder(
            TABLE,
            rb.DATASET,
            (),
            assemble,
            schema=SCHEMA,
            key=KEY,
            max_rows=five_more_years(501, per_year=41),
            reads=(rb.TEXTS, SPENDING_LINES, NOMENCLATURE),
            uses_sources={SPENDING_LINES: SPENDING_SOURCES, NOMENCLATURE: SPENDING_SOURCES},
        )
    ]
