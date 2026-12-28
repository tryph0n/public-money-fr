"""The bars of a gap by year, which the chart of each rule draws with a zero line."""

from typing import Any, cast

import altair as alt
import pandas as pd
from altair.typing import ChartType

from web.chart_look import Concept
from web.charts import fill, threshold

CHART_HEIGHT = 300


def gap_layers(
    rows: pd.DataFrame, gap: str, concept: Concept, years: alt.X, title: str
) -> tuple[ChartType, ChartType]:
    """Return the bars of the gap of each year and the zero line, the first layers of a chart.

    Args:
        rows: The rows drawn.
        gap: The column of the gap.
        concept: What the gap is of: it gives the bars their colour.
        years: The x axis, with the years.
        title: The title of the y axis, with the unit.
    """
    bars = (
        alt.Chart(rows)
        .mark_bar(**cast(dict[str, Any], fill(concept)))
        .encode(x=years, y=alt.Y(f"{gap}:Q", title=title))
    )
    zero = (
        alt.Chart(pd.DataFrame({"zero": [0]}))
        .mark_rule(**cast(dict[str, Any], threshold()))
        .encode(y="zero:Q")
    )
    return bars, zero
