"""The French words of the CSV files against the codes that the mart builders can write."""

from collections.abc import Collection

import pytest

from projects.public_finance import (
    assets_and_debt,
    budget_flows,
    commitment_deviations,
    gaps,
    general_government,
    highlights_rules,
    revenue_balance,
    spending_voted_executed,
    staff_voted_executed,
    three_way,
)
from projects.public_finance.totals_check import PSR_LINES
from web.file_columns import file_column


@pytest.mark.parametrize(
    ("table", "column", "codes"),
    [
        ("spending_voted_executed_programme", "no_gap_reason", gaps.REASONS),
        ("spending_voted_executed_programme", "voted_basis", spending_voted_executed._BASES),
        ("spending_voted_executed_programme", "executed_basis", spending_voted_executed._BASES),
        ("staff_voted_executed", "no_gap_reason", staff_voted_executed.REASON_CODES),
        (
            "highlights",
            "programme_kind",
            (highlights_rules.LOANS_AND_ADVANCES, highlights_rules.GUARANTEES),
        ),
        ("state_budget_three_way", "series", three_way.SERIES),
        (
            "revenue_vote_execution",
            "no_gap_reason",
            (revenue_balance.REASON_NO_FORECAST, revenue_balance.REASON_LINES_DIFFER),
        ),
        (
            "revenue_sections_vote_execution",
            "no_gap_reason",
            revenue_balance.SECTION_REASONS,
        ),
        ("budget_flows", "flow_kind", budget_flows.KINDS),
        ("budget_flows", "reason", budget_flows.REASONS),
        (
            "budget_flows",
            "to_label",
            (
                budget_flows.BUDGET_NODE,
                revenue_balance.BALANCE,
                budget_flows.SPECIAL_ACCOUNTS_BALANCE,
                budget_flows.ANNEX_BUDGETS_BALANCE,
                *PSR_LINES,
            ),
        ),
        ("state_balance_totals", "section", assets_and_debt.TOTALS),
        ("general_government", "indicator", general_government.INDICATORS),
        ("general_government", "sector", general_government.SECTORS),
        ("general_government", "unit", general_government.UNITS),
        (
            "commitment_deviations",
            "test",
            (commitment_deviations.VOTED_BUDGET, commitment_deviations.EXECUTION),
        ),
        ("commitment_deviations", "indicator", commitment_deviations.UNITS),
        ("commitment_deviations", "unit", commitment_deviations.UNITS.values()),
        ("commitment_deviations", "commitment_type", commitment_deviations.PLAN_TYPES),
        ("commitment_deviations", "no_deviation_reason", commitment_deviations.REASONS),
    ],
)
def test_the_files_have_words_for_each_code_that_a_builder_can_write(
    table: str, column: str, codes: Collection[str | int]
) -> None:
    found = file_column([table], column)

    assert found is not None and found.words is not None
    assert set(codes) <= set(found.words)
