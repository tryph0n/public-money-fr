"""The fixture marts of the whole site, small enough to read: each mart that a page names."""

from pathlib import Path

from projects.public_finance import three_way
from tests.budget_flows_marts_support import publish as publish_flows
from tests.commitment_marts_support import publish as publish_commitments
from tests.debt_arithmetic_marts_support import publish as publish_debt_arithmetic
from tests.general_government_support import write_fixture_mart
from tests.growth_forecasts_marts_support import publish as publish_growth_forecasts
from tests.highlights_marts_support import publish as publish_highlights
from tests.revenue_marts_support import publish
from tests.state_stock_marts_support import publish as publish_state_stock
from tests.three_way_marts_support import publish as publish_three_way
from tests.voted_executed_support import publish as publish_spending


def publish_site_marts(folder: Path) -> None:
    """Write each fixture mart at `<folder>/<dataset>/<table>.parquet`, as the build does."""
    publish(folder)
    publish_state_stock(folder)
    source = "situations-mensuelles-budgetaires-series-longues"
    publish_three_way(folder, {three_way.TABLE}, source_id=source)
    publish_flows(folder, source_id=source)
    publish_spending(folder, source_id=source)
    write_fixture_mart(folder)
    publish_debt_arithmetic(folder)
    publish_commitments(folder)
    publish_growth_forecasts(folder)
    publish_highlights(folder)
