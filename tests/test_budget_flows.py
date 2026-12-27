"""Tests of the mart of the flows of the budget général (project 2, dataset `finance`)."""

from decimal import Decimal

import pytest

from core.tables.build import check_builders, load_builders
from projects.public_finance import budget_flows as bf


def m(millions: str) -> Decimal:
    """Return an amount written in millions as euros."""
    return Decimal(millions) * 1_000_000


def flow(label: str, millions: str) -> bf.Flow:
    return bf.Flow(label, m(millions), "file")


@pytest.mark.parametrize(
    ("inflows", "outflows", "expected"),
    [
        pytest.param(
            [flow("a", "100")], [flow("b", "105")], (None, None), id="off-by-exactly-the-tolerance"
        ),
        pytest.param(
            [flow("a", "105")], [flow("b", "100")], (None, None), id="inflows-above-the-tolerance"
        ),
        pytest.param(
            [flow("a", "100")],
            [flow("b", "105.01")],
            (bf.REASON_NOT_BALANCED, m("-5.01")),
            id="off-by-more-than-the-tolerance",
        ),
        pytest.param([], [flow("b", "100")], (bf.REASON_LINE_MISSING, None), id="no-revenue-line"),
        pytest.param(
            [flow("a", "100"), bf.Flow("c", None, "file")],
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


def test_the_flows_builder_is_valid_with_the_other_builders_and_the_manifest() -> None:
    ours = bf.builders()
    others = [b for b in load_builders() if b.ref not in {o.ref for o in ours}]

    check_builders([*others, *ours])
