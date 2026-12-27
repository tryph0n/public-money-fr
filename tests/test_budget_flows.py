"""Tests of the mart of the flows of the budget général (project 2, dataset `finance`)."""

from collections.abc import Callable
from decimal import Decimal

import pandas as pd
import pytest

from projects.public_finance import budget_flows as bf
from projects.public_finance import revenue_balance as rb
from projects.public_finance.totals_check import PSR_LINES, TAX_TOTAL

NODE = bf.BUDGET_NODE
SCHOOL = "School education"
DEFENCE = "Defence"
REFUNDS = "Tax refunds and relief"


def m(millions: str) -> Decimal:
    """Return an amount written in millions as euros."""
    return Decimal(millions) * 1_000_000


def flow(label: str, millions: str) -> bf.Flow:
    return bf.Flow(bf.KIND_TAX, label, m(millions), "file")


def text_rows(year: int, amounts: dict[str, str]) -> list[dict[str, object]]:
    return [
        {
            "year": year,
            "legislative_text": "Exécution",
            "line_label": label,
            "amount_eur": m(amount),
            "source_id": "texts",
        }
        for label, amount in amounts.items()
    ]


def spending_row(year: int, code: str, millions: str, **changes: str) -> dict[str, object]:
    return {
        "year": year,
        "budget_part": "BG",
        "programme_code": code,
        "stage": "executed",
        "credit_type": "CP",
        "amount_eur": m(millions),
        "source_id": f"execution-{year}",
    } | changes


def families(year: int) -> list[dict[str, object]]:
    return [
        {"year": year, "budget_part": "BG", "programme_code": code, "mission_family": family}
        for code, family in (
            ("100", SCHOOL),
            ("101", SCHOOL),
            ("102", DEFENCE),
            ("103", "Unallocated credits"),
            ("201", REFUNDS),
        )
    ] + [{"year": year, "budget_part": "BG", "programme_code": "200", "mission_family": REFUNDS}]


#: 2022: the revenue is also net of the local refunds (6, added back to the taxes); 2023: it is
#: not (the line is 5 and nothing is added). The deficit is the balance with its sign reversed;
#: the special accounts are above zero in 2022 and below in 2023, the annex budgets the other
#: way round. Programme 200 (50 and 60) is not in the spending, programme 201 is.
TEXTS = {
    2022: {
        TAX_TOTAL: "300",
        rb.NON_TAX_TOTAL: "20",
        rb.FONDS_LABEL: "10",
        bf.LOCAL_REFUNDS_LABEL: "6",
        rb.BALANCE: "-100",
        bf.SPECIAL_ACCOUNTS_BALANCE: "5",
        bf.ANNEX_BUDGETS_BALANCE: "-2",
        PSR_LINES[0]: "40",
        PSR_LINES[1]: "20",
    },
    2023: {
        TAX_TOTAL: "400",
        rb.NON_TAX_TOTAL: "30",
        rb.FONDS_LABEL: "10",
        bf.LOCAL_REFUNDS_LABEL: "5",
        rb.BALANCE: "-150",
        bf.SPECIAL_ACCOUNTS_BALANCE: "-10",
        bf.ANNEX_BUDGETS_BALANCE: "1",
        PSR_LINES[0]: "70",
        PSR_LINES[1]: "30",
    },
}
SPENDING = {
    2022: {"100": "200", "101": "50", "102": "123", "201": "6", "200": "50"},
    2023: {"100": "300", "101": "0", "102": "176", "103": "0", "201": "5", "200": "60"},
}


def inputs(
    spending: dict[int, dict[str, str]] | None = None,
    texts: dict[int, dict[str, str]] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    years = texts or TEXTS
    lines = spending or SPENDING
    text_frame = pd.DataFrame(
        [row for year, amounts in years.items() for row in text_rows(year, amounts)]
    )
    spending_frame = pd.DataFrame(
        [
            spending_row(year, code, amount)
            for year, by_code in lines.items()
            for code, amount in by_code.items()
        ]
        + [
            spending_row(2023, "700", "77", budget_part="CAS"),
            spending_row(2023, "100", "88", stage="voted"),
            spending_row(2023, "100", "99", credit_type="AE"),
        ]
    )
    nomenclature = pd.DataFrame(families(2022) + families(2023))
    return text_frame, spending_frame, nomenclature


def flows_of(frame: pd.DataFrame, year: int) -> dict[tuple[str, str, str], Decimal]:
    rows = frame[frame["year"] == year]
    return {
        (r["flow_kind"], r["from_label"], r["to_label"]): r["amount_eur"]
        for r in rows.to_dict("records")
    }


@pytest.mark.parametrize(
    ("inflows", "outflows", "expected"),
    [
        pytest.param(
            [flow("a", "100")], [flow("b", "105")], (None, None), id="off-by-exactly-the-tolerance"
        ),
        pytest.param(
            [flow("a", "105")],
            [flow("b", "100")],
            (None, None),
            id="inflows-above-by-exactly-the-tolerance",
        ),
        pytest.param(
            [flow("a", "100")],
            [flow("b", "105.01")],
            (bf.REASON_NOT_BALANCED, m("-5.01")),
            id="off-by-more-than-the-tolerance",
        ),
        pytest.param([], [flow("b", "100")], (bf.REASON_LINE_MISSING, None), id="no-revenue-line"),
        pytest.param(
            [flow("a", "100"), bf.Flow(bf.KIND_TAX, "c", None, "file")],
            [flow("b", "100")],
            (bf.REASON_LINE_MISSING, None),
            id="a-line-without-amount",
        ),
        pytest.param(
            [flow("a", "100"), flow("c", "-1")],
            [flow("b", "99")],
            (bf.REASON_NEGATIVE, None),
            id="a-negative-flow-that-balances",
        ),
    ],
)
def test_the_balance_check_gives_no_reason_only_up_to_the_tolerance(
    inflows: list[bf.Flow],
    outflows: list[bf.Flow],
    expected: tuple[str | None, Decimal | None],
) -> None:
    assert bf.check_balance(inflows, outflows) == expected


def test_a_year_before_2023_and_a_year_from_2023_balance_under_one_refund_convention() -> None:
    frame = bf.flow_rows(*inputs())
    bf.SCHEMA.validate(frame)

    assert frame["reason"].isna().all()
    assert flows_of(frame, 2022) == {
        (bf.KIND_TAX, TAX_TOTAL, NODE): m("306"),
        (bf.KIND_NON_TAX, rb.NON_TAX_TOTAL, NODE): m("20"),
        (bf.KIND_FONDS, rb.FONDS_LABEL, NODE): m("10"),
        (bf.KIND_BUDGET_BALANCE, rb.BALANCE, NODE): m("100"),
        (bf.KIND_SPECIAL_ACCOUNTS, bf.SPECIAL_ACCOUNTS_BALANCE, NODE): m("5"),
        (bf.KIND_ANNEX_BUDGETS, NODE, bf.ANNEX_BUDGETS_BALANCE): m("2"),
        (bf.KIND_FAMILY, NODE, DEFENCE): m("123"),
        (bf.KIND_FAMILY, NODE, REFUNDS): m("6"),
        (bf.KIND_FAMILY, NODE, SCHOOL): m("250"),
        (bf.KIND_LEVY, NODE, PSR_LINES[0]): m("40"),
        (bf.KIND_LEVY, NODE, PSR_LINES[1]): m("20"),
    }
    assert flows_of(frame, 2023) == {
        (bf.KIND_TAX, TAX_TOTAL, NODE): m("400"),
        (bf.KIND_NON_TAX, rb.NON_TAX_TOTAL, NODE): m("30"),
        (bf.KIND_FONDS, rb.FONDS_LABEL, NODE): m("10"),
        (bf.KIND_BUDGET_BALANCE, rb.BALANCE, NODE): m("150"),
        (bf.KIND_ANNEX_BUDGETS, bf.ANNEX_BUDGETS_BALANCE, NODE): m("1"),
        (bf.KIND_SPECIAL_ACCOUNTS, NODE, bf.SPECIAL_ACCOUNTS_BALANCE): m("10"),
        (bf.KIND_FAMILY, NODE, DEFENCE): m("176"),
        (bf.KIND_FAMILY, NODE, REFUNDS): m("5"),
        (bf.KIND_FAMILY, NODE, SCHOOL): m("300"),
        (bf.KIND_LEVY, NODE, PSR_LINES[0]): m("70"),
        (bf.KIND_LEVY, NODE, PSR_LINES[1]): m("30"),
    }


def test_each_flow_keeps_the_source_of_its_own_table() -> None:
    frame = bf.flow_rows(*inputs())

    rows = frame[frame["year"] == 2023].set_index(["from_label", "to_label"])
    assert rows.loc[(TAX_TOTAL, NODE), "source_id"] == "texts"
    assert rows.loc[(NODE, SCHOOL), "source_id"] == "execution-2023"


def without(year: int, label: str) -> dict[int, dict[str, str]]:
    return {
        y: {k: v for k, v in a.items() if not (y == year and k == label)} for y, a in TEXTS.items()
    }


def spending_with(year: int, code: str, millions: str) -> dict[int, dict[str, str]]:
    return {y: dict(s) | ({code: millions} if y == year else {}) for y, s in SPENDING.items()}


@pytest.mark.parametrize(
    ("make", "year", "reason", "gap"),
    [
        pytest.param(
            lambda: inputs(spending=spending_with(2023, "100", "306")),
            2023,
            bf.REASON_NOT_BALANCED,
            m("-6"),
            id="gap-above-the-tolerance",
        ),
        pytest.param(
            lambda: inputs(texts=without(2023, rb.FONDS_LABEL)),
            2023,
            bf.REASON_LINE_MISSING,
            None,
            id="a-revenue-line-missing-is-not-zero",
        ),
        pytest.param(
            lambda: inputs(texts=without(2022, bf.LOCAL_REFUNDS_LABEL)),
            2022,
            bf.REASON_LINE_MISSING,
            None,
            id="the-local-refunds-line-missing-before-2023",
        ),
        pytest.param(
            lambda: inputs(spending={2022: SPENDING[2022]}),
            2023,
            bf.REASON_NO_SPENDING,
            None,
            id="no-executed-spending",
        ),
    ],
)
def test_a_year_that_cannot_be_drawn_has_one_row_with_its_reason_and_the_other_year_keeps_its_flows(
    make: Callable[[], tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]],
    year: int,
    reason: str,
    gap: Decimal | None,
) -> None:
    frame = bf.flow_rows(*make())
    bf.SCHEMA.validate(frame)

    rows = frame[frame["year"] == year]
    row = rows.iloc[0]
    assert len(rows) == 1
    assert row["reason"] == reason
    assert row[["from_label", "to_label", "flow_kind", "amount_eur"]].isna().all()
    assert row["gap_eur"] == gap if gap is not None else pd.isna(row["gap_eur"])
    assert row["source_id"] == "texts"
    other = 2022 if year == 2023 else 2023
    assert (bf.KIND_FAMILY, NODE, SCHOOL) in flows_of(frame, other)


def test_a_programme_with_no_mission_family_stops_the_build_with_its_year_and_code() -> None:
    texts, spending, nomenclature = inputs()
    nomenclature = nomenclature[
        ~((nomenclature["year"] == 2023) & (nomenclature["programme_code"] == "102"))
    ]

    with pytest.raises(ValueError, match=r"\(2023, '102'\)"):
        bf.flow_rows(texts, spending, nomenclature)
