"""The look of a chart: what a page names, what the themes hold, and what a spec may not hold."""

import json
import re

import altair as alt
import pytest
from altair.typing import ChartType

from tests.look_support import lines_chart
from web.chart_look import CHART_THEMES, themes_script
from web.charts import chart, fill, label, look


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_config_and_its_marks_are_hidden_from_screen_readers(mode: str) -> None:
    config = CHART_THEMES[mode]
    assert config["aria"] is False
    assert config["mark"]["aria"] is False


def test_the_spec_and_the_data_block_of_a_chart_hold_no_colour_so_a_theme_is_the_config_only() -> (
    None
):
    block = lines_chart()
    text = json.dumps([block.spec, block.options])
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b|rgb|hsl", text) == []
    assert block.options["tooltip"] is False
    assert "config" not in block.options
    assert "config" not in block.spec or set(block.spec["config"]) == {"view"}


def test_the_two_chart_themes_are_one_file_for_the_site() -> None:
    script = themes_script()
    prefix = "window.chartThemes = "
    assert script.startswith(prefix)
    assert json.loads(script.removeprefix(prefix).rstrip(";\n")) == CHART_THEMES


@pytest.mark.parametrize(
    ("concept", "stage", "message"),
    [
        ("dette", "outturn", "no concept 'dette'"),
        ("debt", "executed", "no stage 'executed'"),
    ],
    ids=[
        "unknown-concept",
        "unknown-stage",
    ],
)
def test_look_refuses_a_name_that_does_not_exist(concept: str, stage: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        look(concept, stage)  # type: ignore[arg-type]


def test_a_label_takes_a_role_and_no_concept_so_text_has_no_data_colour() -> None:
    with pytest.raises(ValueError, match="no label role 'debt'"):
        label("debt")  # type: ignore[arg-type]
    for role in ("name", "value", "note", "halo", "on-trunk"):
        assert label(role)["style"] in CHART_THEMES["light"]["style"]  # type: ignore[arg-type]


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_each_concept_has_a_line_and_a_filled_style_at_each_stage(
    mode: str,
) -> None:
    styles = set(CHART_THEMES[mode]["style"])
    expected = {
        f"{kind}.{concept}.{stage}"
        for kind in ("line", "fill")
        for concept in ("debt", "balance", "spending", "revenue", "comparison", "rate", "growth")
        for stage in ("outturn", "voted", "forecast")
    }
    assert expected <= styles


BASE = alt.Chart(alt.Data(values=[{"a": 1}])).encode(x="a:Q")
LINE, BAR = BASE.mark_line(), BASE.mark_bar()
RED = alt.value("red")
TEXT = BASE.mark_text(**label())


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        (BAR.encode(tooltip="a:Q"), "no hover tooltip"),
        (BAR.configure_axis(labelColor="red"), "remove axis, the themes give the look"),
        (BAR.configure_view(stroke="red"), "remove stroke, the themes give the look"),
        (BASE.mark_bar(color="red"), "`color` in bar: remove it.*`fill\\(\\)` on a bar"),
        (BASE.mark_line(point=alt.OverlayMarkDef(fill="red")), "`fill` in point"),
        (BASE.mark_line(strokeDash=[1, 1]), "`strokeDash` in line"),
        (BASE.mark_line(size=9), "`size` in line"),
        (BAR.encode(x=alt.X("a:Q", axis=alt.Axis(labelFontSize=8))), "`labelFontSize` in axis"),
        (BAR.properties(background="red"), "`background` in the chart"),
        (BAR.encode(color=RED), "value on the channel color: remove it"),
        (LINE.encode(strokeWidth=alt.datum(0.5)), "datum on the channel strokeWidth"),
        (LINE.encode(size=alt.value(9)), "value on the channel size"),
        (alt.layer(LINE).encode(size=alt.value(9)), "value on the channel size"),
        (BAR.encode(color=alt.when("datum.a > 0").then(RED)), "value on the channel color"),
        (
            BAR.encode(color=alt.when("datum.a > 0").then(RED).when("datum.a < 0").then(RED)),
            "value on the channel color",
        ),
        (BAR.encode(color=alt.Color("a:N", scale=None)), "scale=None on the channel color"),
        (
            BAR.encode(color=alt.Color("a:N", scale=alt.Scale(range=["red"]))),
            "scale.range on the channel color",
        ),
        (
            BAR.encode(color=alt.Color("a:N", scale=alt.Scale(scheme="blues"))),
            "scale.scheme on the channel color",
        ),
        (BASE.mark_line(style="line.debt.outurn"), "no style 'line.debt.outurn': use `look"),
        (BASE.mark_line(style=[look("debt")["style"], "x"]), "no style 'x'"),
        (BASE.mark_bar(**look("debt", "voted")), "'line.debt.voted' does not fit bar.*`fill"),
        (
            BASE.mark_text(**look("spending")),
            "chart essai: .*'line.spending.outturn' does not fit text",
        ),
        (BASE.mark_text(**fill("debt")), "chart essai: .*'fill.debt.outturn' does not fit text"),
        (BASE.mark_line(**fill("debt")), "'fill.debt.outturn' does not fit line"),
        (TEXT.encode(color="c:N"), "`color` on a text: remove it.*`label\\(\\)`"),
        (alt.layer(TEXT, LINE).encode(color="c:N"), "`color` on a text: remove it"),
        (
            alt.layer(alt.layer(TEXT, LINE), BAR).encode(color="c:N"),
            "`color` on a text: remove it",
        ),
        (TEXT.encode(opacity="c:N"), "`opacity` on a text"),
        (BAR.encode(x=alt.X("a:Q", axis=alt.Axis(style="line.debt.voted"))), "not fit axis"),
    ],
    ids=[
        "tooltip",
        "config",
        "config-of-the-view",
        "colour-of-a-mark",
        "colour-of-a-part-of-a-mark",
        "dash-of-a-mark",
        "width-of-a-line-as-its-size",
        "axis",
        "chart",
        "value-on-a-channel",
        "datum-on-a-channel",
        "size-channel-of-a-line",
        "size-channel-shared-by-layers",
        "value-in-a-condition",
        "value-in-a-list-of-conditions",
        "no-scale",
        "range-of-a-scale",
        "scheme-of-a-scale",
        "unknown-style",
        "unknown-style-in-a-list",
        "style-of-a-line-on-a-bar",
        "style-of-a-line-on-a-text",
        "style-of-a-bar-on-a-text",
        "style-of-a-bar-on-a-line",
        "colour-field-on-a-text",
        "colour-field-shared-with-a-text-layer",
        "colour-field-shared-with-a-nested-text-layer",
        "opacity-field-on-a-text",
        "style-outside-a-mark",
    ],
)
def test_a_chart_that_writes_its_own_look_is_refused_with_what_to_write(
    spec: ChartType, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        chart("essai", "Essai", spec)


def test_a_chart_may_read_a_colour_from_a_field_and_set_what_is_not_the_look() -> None:
    rows = alt.Data(values=[{"color": 1, "tooltip": "a"}])
    colour = alt.Color(
        "tooltip:N", scale=alt.Scale(domain=["a", "b"]), legend=alt.Legend(labelLimit=600)
    )
    bars = (
        alt.Chart(rows)
        .mark_bar(size=12, opacity=0.5, cornerRadius=2)
        .encode(
            x=alt.X("color:Q", axis=alt.Axis(values=[0, 1], labelLimit=600, grid=False)),
            y=alt.Y("tooltip:N", scale=alt.Scale(range=[0, 90])),
            color=colour,
        )
    )
    points = alt.Chart(rows).mark_point(**fill("debt")).encode(x="color:Q", size=alt.value(40))
    spec = alt.layer(bars, points).resolve_scale(color="independent")
    drawn = chart("essai", "Essai", spec).spec["layer"][0]
    assert drawn["encoding"]["color"]["legend"] == {"labelLimit": 600}
