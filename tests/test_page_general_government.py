"""Tests of the page of general government: what its charts and texts hold and how it builds."""

from typing import Any

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.tables.writer import TableMetadata
from tests.general_government_support import line, mart_rows
from web.marts import NOT_PUBLISHED
from web.model import Block, Chart, Link, Paragraph, Strong
from web.pages.administrations_publiques import MART, content, five_years


def make_mart(rows: pd.DataFrame) -> Mart:
    metadata = TableMetadata("general_government", ("test",), "2026-01-01", "0" * 40)
    return Mart("finance", "general_government", rows, metadata)


@pytest.fixture
def mart() -> Mart:
    return make_mart(mart_rows())


def blocks(mart: Mart) -> list[Block]:
    built = content({MART: mart})
    return [block for section in built.sections for block in section.blocks]


def charts(mart: Mart) -> dict[str, Chart]:
    return {block.title.split(" (")[0]: block for block in blocks(mart) if isinstance(block, Chart)}


def row_of(chart: Chart, year: int) -> tuple[object, ...]:
    """Return the values of the row of the table that is named after `year`."""
    (row,) = [row for row in chart.table.rows if row.name == str(year)]
    return row.values


def text_of(paragraph: Paragraph) -> str:
    return "".join(
        part.text if isinstance(part, Link | Strong) else str(part) for part in paragraph.parts
    )


def mark_type(layer: dict[str, Any]) -> str:
    mark = layer["mark"]
    return mark if isinstance(mark, str) else str(mark["type"])


def layer_values(chart: Chart, kind: str) -> list[list[float]]:
    """Return, for each layer of a mark type, the values of its data in the order of the layers."""
    return [
        [row["value"] for row in chart.spec["datasets"][layer["data"]["name"]]]
        for layer in chart.spec["layer"]
        if mark_type(layer) == kind
    ]


def test_each_table_opens_on_the_newest_year_while_the_chart_keeps_its_order(mart: Mart) -> None:
    for chart in charts(mart).values():
        years = [row.name for row in chart.table.rows]
        assert years == sorted(years, reverse=True)
        for layer in chart.spec["layer"]:
            if mark_type(layer) == "line":
                drawn = [row["year"] for row in chart.spec["datasets"][layer["data"]["name"]]]
                assert drawn == sorted(drawn), "the chart is not reversed"


def test_the_forecast_years_are_a_layer_of_their_own_that_joins_the_last_outturn(
    mart: Mart,
) -> None:
    deficit = charts(mart)["Solde public de chaque année"]

    layers = {
        style: [layer for layer in deficit.spec["layer"] if layer["mark"].get("style") == style]
        for style in ("line.balance.outturn", "line.balance.forecast")
    }

    data = deficit.spec["datasets"]
    years = {
        style: [row["year"] for row in data[layer[0]["data"]["name"]]]
        for style, layer in layers.items()
    }
    assert years == {
        "line.balance.outturn": [1993, 1994, 1995, 1996, 1997],
        "line.balance.forecast": [1997, 1998],
    }


def test_the_stack_has_the_three_sub_sectors_and_the_table_leads_with_the_total(
    mart: Mart,
) -> None:
    stack = charts(mart)["Solde public des trois sous-secteurs"]

    bars = next(layer for layer in stack.spec["layer"] if mark_type(layer) == "bar")

    rows = stack.spec["datasets"][bars["data"]["name"]]
    assert {(row["sector"], row["value"]) for row in rows} == {
        ("Administrations centrales", -1.0),
        ("Administrations locales", -0.5),
        ("Administrations de sécurité sociale", -0.25),
        ("Administrations de sécurité sociale", 0.25),
    }
    assert [column.header for column in stack.table.columns] == [
        "Ensemble des administrations publiques (points de PIB)",
        "Administrations centrales (points de PIB)",
        "Administrations locales (points de PIB)",
        "Administrations de sécurité sociale (points de PIB)",
    ]
    assert row_of(stack, 1993) == (-2.0, -1.0, -0.5, -0.25)


def test_the_state_and_odac_charts_draw_their_own_lines_and_never_central_government(
    mart: Mart,
) -> None:
    built = charts(mart)

    balance = built["Solde de l’État et des ODAC"]
    debt = built["Dette de l’État et des ODAC au sens de Maastricht"]

    # The State is the first line and the ODAC the second; central government (-2.0 and 30.0)
    # is no line.
    assert layer_values(balance, "line") == [
        [-3.0] * 5,
        pytest.approx([1.0, 1.1, -2.0, 1.2, 1.4]),
    ]
    assert layer_values(debt, "line") == [
        pytest.approx([20.0] * 5),
        pytest.approx([4.0, 5.0, 9.0, 9.5, 9.8]),
    ]
    for chart, at_the_end, first_row in (
        (balance, {"État": -3.0, "ODAC": 1.4}, (-3.0, 1.0)),
        (debt, {"État": 20.0, "ODAC": 9.8}, (20.0, 4.0)),
    ):
        labels = {
            row["text"]: row["value"]
            for layer in chart.spec["layer"]
            if mark_type(layer) == "text"
            for row in chart.spec["datasets"][layer["data"]["name"]]
            if "value" in row
        }
        assert labels == pytest.approx(at_the_end)
        assert row_of(chart, 1993) == pytest.approx(first_row)


def test_the_two_amounts_of_1995_come_from_the_mart_and_from_the_cited_source(
    mart: Mart,
) -> None:
    notes = [
        text_of(block)
        for block in blocks(mart)
        if isinstance(block, Paragraph) and "milliards de francs" in text_of(block)
    ]

    assert len(notes) == 1
    text = notes[0]
    assert (
        "passe de 5,0 à 9,0 milliards d’euros, soit 4,0 de plus, pour un déficit des ODAC de 2,0"
        in text
    )
    assert "186 milliards de francs fin 1995, soit 28,4 milliards d’euros" in text


@pytest.mark.parametrize(
    ("deficit", "debt", "figures", "debt_point", "deficit_point"),
    [
        pytest.param(
            (-2.0, -4.0, -3.5, -1.0, -6.0),
            (40.0, 30.0, 50.0, 45.0, 42.0),
            [(6.0, 1997, "déficit"), (42.0, 1997, "dette")],
            "la plus basse à 30,0 % du PIB en 1994, la plus haute à 50,0 % du PIB en 1995 et, "
            "pour la dernière année constatée, à 42,0 % du PIB en 1997",
            "dans 3 des 5 années constatées de 1993 à 1997",
            id="deficit in the last year, forecast year ignored",
        ),
        pytest.param(
            (-2.0, -4.0, -3.5, -1.0, 1.0),
            (40.0, 30.0, 50.0, 45.0, 42.0),
            [(42.0, 1997, "dette")],
            "la plus basse à 30,0 % du PIB en 1994",
            "dans 2 des 5 années constatées",
            id="surplus in the last year has no deficit figure",
        ),
        pytest.param(
            (-3.0046, -3.06, -2.96, -1.0, 1.0),
            (40.0, 30.0, 50.0, 45.0, 70.0),
            [(70.0, 1997, "dette")],
            "la plus haute à 70,0 % du PIB en 1997, dernière année constatée",
            "dans 1 des 5 années constatées",
            id="a value shown as -3,0 is not under -3, and the highest year is the last",
        ),
    ],
)
def test_the_key_figures_and_points_read_the_last_outturn_year_and_the_extremes(
    deficit: tuple[float, ...],
    debt: tuple[float, ...],
    figures: list[tuple[float, int, str]],
    debt_point: str,
    deficit_point: str,
) -> None:
    built = content({MART: make_mart(mart_rows(deficit, debt))})

    assert [
        (figure.value, int(text_of(figure.sentence)[-5:-1]), word)
        for figure in built.key_figures
        for word in ("déficit", "dette")
        if word in text_of(figure.sentence)
    ] == figures
    points = ["".join(str(part) for part in point.parts) for point in built.key_points]
    assert deficit_point in points[0]
    assert debt_point in points[1]


def test_five_years_hold_both_ends_and_are_distinct() -> None:
    assert five_years(1978, 2025) == [1978, 1990, 2002, 2013, 2025]
    assert five_years(2000, 2001) == [2000, 2001]


def test_a_missing_mart_gives_the_message_and_no_key_figure_or_download() -> None:
    built = content({MART: None})

    assert built.blocks == (NOT_PUBLISHED,)
    assert (built.key_figures, built.key_points, built.downloads, built.sections) == (
        (),
        (),
        (),
        (),
    )


def test_two_rows_for_one_year_of_a_series_stop_the_build(mart: Mart) -> None:
    duplicated = pd.concat([mart.rows, mart.rows.iloc[[0]]], ignore_index=True)
    twice = Mart(mart.dataset, mart.table, duplicated, mart.metadata)

    with pytest.raises(ValueError, match="several rows"):
        content({MART: twice})


def test_the_note_on_the_sources_gives_the_2025_deficit_of_the_mart_next_to_the_earlier_one() -> (
    None
):
    rows = pd.concat(
        [mart_rows(), pd.DataFrame([line(2025, "net_lending", "S13", "eur", -151.592e9)])],
        ignore_index=True,
    )

    built = content({MART: make_mart(rows)})

    assert "en mai 2026, contre 151,6 ici" in text_of(built.blocks[1])
    assert "en mai 2026." in text_of(content({MART: make_mart(mart_rows())}).blocks[1])
