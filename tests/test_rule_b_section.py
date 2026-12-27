"""The section of rule B on the pages of test 2 and test 3, from a mart of a few years."""

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.tables.writer import TableMetadata
from web.marts import NOT_PUBLISHED
from web.model import Chart, Download, Marts, Paragraph, Strong
from web.pages.rules import BudgetTest
from web.pages.rules.debt_arithmetic import DEBT, blocks, downloads, points

YEARS = [1994, 1995, 1996, 1997]
ADJUSTMENTS = [0.5, 2.82, -0.4, 0.2]


def debt_mart() -> Mart:
    frame = pd.DataFrame(
        {
            "year": YEARS,
            "interest_rate": [0.07, 0.069, 0.064, 0.06],
            "gdp_growth": [0.03, 0.035, 0.027, 0.034],
            "previous_debt_ratio": [41.0, 48.2, 51.6, 57.8],
            "debt_ratio": [48.2, 51.6, 57.8, 60.6],
            "primary_balance": [-2.1, -1.65, -0.28, -0.16],
            "stable_primary_balance": [1.8, 1.72, 2.08, 1.55],
            "gap": [-3.9, -3.38, -2.36, -1.71],
            "stock_flow_adjustment": ADJUSTMENTS,
        }
    )
    metadata = TableMetadata("debt_arithmetic", ("insee-debt-sector",), "2026-12-27", "abc")
    return Mart("finance", "debt_arithmetic", frame, metadata)


def texts(content: tuple[object, ...]) -> str:
    return " ".join(
        part if isinstance(part, str) else getattr(part, "text", "")
        for block in content
        if isinstance(block, Paragraph)
        for part in block.parts
    )


def test_test_3_charts_the_gap_and_says_that_stock_flow_adjustments_are_ignored() -> None:
    shown = blocks({DEBT: debt_mart()}, BudgetTest.EXECUTION)

    drawing = next(block for block in shown if isinstance(block, Chart))
    assert drawing.table is not None
    assert [row.name for row in drawing.table.rows] == ["1994", "1995", "1996", "1997"]
    text = texts(shown)
    assert "La règle ignore les ajustements stock-flux" in text
    assert "l’écart est de −1,71 point de PIB" in text
    assert "2 des 2 années de 1994 à 1995" in text
    assert "jusqu’à 2,8 points de PIB en 1995" in text


def test_test_3_explains_the_break_of_1995_with_the_adjustment_of_that_year() -> None:
    text = texts(blocks({DEBT: debt_mart()}, BudgetTest.EXECUTION))

    assert "En 1995, la dette a augmenté de 2,8 points de PIB de plus que ne l’explique" in text
    assert "EPFR" in text


def test_test_2_says_that_the_rule_is_not_computable_with_or_without_the_mart() -> None:
    with_mart = blocks({DEBT: debt_mart()}, BudgetTest.VOTED_BUDGET)
    without: Marts = {DEBT: None}

    assert blocks(without, BudgetTest.VOTED_BUDGET) == with_mart
    first = with_mart[0]
    assert isinstance(first, Paragraph)
    assert Strong("non calculable") in first.parts
    assert not any(isinstance(block, Chart) for block in with_mart)


def test_test_3_shows_the_message_of_a_mart_not_published() -> None:
    assert blocks({DEBT: None}, BudgetTest.EXECUTION) == (NOT_PUBLISHED,)


def test_only_test_3_with_a_published_mart_gives_the_rows_to_download() -> None:
    marts: Marts = {DEBT: debt_mart()}

    (download,) = downloads(marts, BudgetTest.EXECUTION)

    assert isinstance(download, Download)
    assert list(download.rows["year"]) == YEARS
    assert downloads(marts, BudgetTest.VOTED_BUDGET) == ()
    assert downloads({DEBT: None}, BudgetTest.EXECUTION) == ()


@pytest.mark.parametrize(
    ("value", "text"),
    [(0.1, "0,1 point de PIB"), (1.96, "2,0 points de PIB"), (-1.5, "−1,5 point de PIB")],
)
def test_a_value_below_two_in_absolute_value_takes_the_singular(value: float, text: str) -> None:
    assert points(value) == text
