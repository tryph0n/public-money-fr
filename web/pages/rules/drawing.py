"""The bars of a gap by year, which the chart of each rule draws with a zero line."""

import altair as alt
import pandas as pd
from altair.typing import ChartType

from web.chart_look import Concept
from web.charts import fill, zero_line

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
        alt.Chart(rows).mark_bar(**fill(concept)).encode(x=years, y=alt.Y(f"{gap}:Q", title=title))
    )
    return bars, zero_line()
