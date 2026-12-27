"""Tests of the page of general government: what its charts hold and how it builds."""

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.tables.writer import TableMetadata
from tests.general_government_support import mart_rows
from web.marts import NOT_PUBLISHED
from web.model import Chart
from web.pages.administrations_publiques import MART, PAGE, SUB_SECTORS, content


@pytest.fixture
def mart() -> Mart:
    metadata = TableMetadata("general_government", ("test",), "2026-01-01", "0" * 40)
    return Mart("finance", "general_government", mart_rows(), metadata)


def charts(mart: Mart) -> dict[str, Chart]:
    built = content({MART: mart})
    blocks = [block for section in built.sections for block in section.blocks]
    return {block.title.split(" (")[0]: block for block in blocks if isinstance(block, Chart)}


def layers_with(chart: Chart, style: str) -> list[dict[str, object]]:
    return [layer for layer in chart.spec["layer"] if layer["mark"].get("style") == style]


def test_the_forecast_years_are_a_layer_of_their_own_that_joins_the_last_outturn(
    mart: Mart,
) -> None:
    deficit = charts(mart)["Solde public de chaque année"]

    outturn, forecast = (
        layers_with(deficit, "line.balance.outturn"),
        layers_with(deficit, "line.balance.forecast"),
    )

    data = deficit.spec["datasets"]
    years = {
        kind: sorted(row["year"] for row in data[layer[0]["data"]["name"]])
        for kind, layer in (("outturn", outturn), ("forecast", forecast))
    }
    assert years == {"outturn": [1978, 1979, 1980, 1981, 1982], "forecast": [1982, 1983]}


def test_the_stack_holds_the_three_sub_sectors_and_not_the_state_or_the_odac(mart: Mart) -> None:
    built = charts(mart)

    stack = built["Solde public des trois sous-secteurs"]
    state_chart = built["Solde de l’État et des ODAC"]

    stacked = {row["sector"] for rows in stack.spec["datasets"].values() for row in rows}
    assert stacked == set(SUB_SECTORS.values())
    assert [column.header for column in state_chart.table.columns] == ["État (Md€)", "ODAC (Md€)"]
    assert state_chart.table.rows[0].values == (-1.0, -1.0)


def test_a_missing_mart_gives_the_message_and_no_key_figure_or_download() -> None:
    built = content({MART: None})

    assert built.blocks == (NOT_PUBLISHED,)
    assert (built.key_figures, built.key_points, built.downloads, built.sections) == (
        (),
        (),
        (),
        (),
    )
    assert PAGE.marts == (MART,)


def test_two_rows_for_one_year_of_a_series_stop_the_build(mart: Mart) -> None:
    duplicated = pd.concat([mart.rows, mart.rows.iloc[[0]]], ignore_index=True)
    twice = Mart(mart.dataset, mart.table, duplicated, mart.metadata)

    with pytest.raises(ValueError, match="several rows"):
        content({MART: twice})
