"""The look of a chart: what a page names, what the themes hold, and what a spec may not hold."""

import json
import re
from typing import Any

import altair as alt
import pytest
from altair.typing import ChartType

from tests.look_support import look_chart
from web.charts import CHART_THEMES, chart, label, look, themes_script, threshold

SOLID_OR_DASHED = {
    "outturn": (2.5, None),
    "voted": (1.5, None),
    "announced": (1.5, None),
    "forecast": (2, [5, 4]),
}


def styles_of(spec: Any) -> list[str]:
    """Return the style that each line mark of a layered spec names."""
    return [layer["mark"]["style"] for layer in spec["layer"] if layer["mark"]["type"] == "line"]


def test_each_stage_of_the_fixture_chart_draws_its_width_and_dash_in_both_themes() -> None:
    names = styles_of(look_chart().spec)
    assert len(names) == 8
    for config in CHART_THEMES.values():
        drawn = {
            name.split(".")[1]: (
                config["style"][name]["strokeWidth"],
                config["style"][name].get("strokeDash"),
            )
            for name in names
        }
        assert drawn == SOLID_OR_DASHED
        assert min(width for width, _ in drawn.values()) >= 1.5


def test_a_stage_keeps_its_tone_of_the_concept_and_the_laws_take_the_greys() -> None:
    light = CHART_THEMES["light"]["style"]
    assert light["debt.outturn"]["color"] == light["debt.forecast"]["color"]
    assert light["debt.outturn"]["color"] != CHART_THEMES["dark"]["style"]["debt.outturn"]["color"]
    assert len({light[f"announced-{rank}.announced"]["color"] for rank in range(3)}) == 3


def sizes_of(node: Any, path: str = "") -> dict[str, float]:
    """Return each font size of a config, by its path."""
    found: dict[str, float] = {}
    if isinstance(node, dict):
        for key, part in node.items():
            if key.lower().endswith("fontsize"):
                found[f"{path}.{key}"] = part
            else:
                found |= sizes_of(part, f"{path}.{key}")
    return found


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_each_text_of_a_chart_is_14_px_or_more_in_the_sans_stack(mode: str) -> None:
    config = CHART_THEMES[mode]
    sizes = sizes_of(config)
    assert {"axis", "legend", "header", "title", "text"} <= {key.split(".")[1] for key in sizes}
    assert {key for key in sizes if "label" in key.lower()} >= {
        ".axis.labelFontSize",
        ".legend.labelFontSize",
        ".header.labelFontSize",
    }
    assert [key for key, size in sizes.items() if size < 14] == []
    assert config["font"].startswith('"PMF Sans"')
    assert all(
        config[part]["labelFont" if part != "title" else "font"] == config["font"]
        for part in ("axis", "legend", "header", "title")
    )


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_the_config_and_its_marks_are_hidden_from_screen_readers(mode: str) -> None:
    config = CHART_THEMES[mode]
    assert config["aria"] is False
    assert config["mark"]["aria"] is False


def test_the_spec_and_the_data_block_of_a_chart_hold_no_colour_so_a_theme_is_the_config_only() -> (
    None
):
    block = look_chart()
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
    ("concept", "stage", "rank", "style"),
    [
        ("debt", "outturn", None, "debt.outturn"),
        ("balance", "voted", None, "balance.voted"),
        ("revenue", "forecast", None, "revenue.forecast"),
        ("announced", "announced", 0, "announced-0.announced"),
        ("announced", "forecast", 2, "announced-2.forecast"),
    ],
)
def test_look_gives_the_style_of_a_concept_at_a_stage(
    concept: str, stage: str, rank: int | None, style: str
) -> None:
    assert look(concept, stage, rank=rank) == {"style": style}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("concept", "stage", "rank", "message"),
    [
        ("dette", "outturn", None, "no concept 'dette'"),
        ("debt", "executed", None, "no stage 'executed'"),
        ("debt", "announced", None, "does not go with the concept debt"),
        ("announced", "outturn", 1, "does not go with the concept announced"),
        ("announced", "announced", None, "rank from 0"),
        ("announced", "announced", 3, "rank from 0"),
        ("debt", "outturn", 1, "only the laws"),
    ],
    ids=[
        "unknown-concept",
        "unknown-stage",
        "announced-stage-of-another-concept",
        "laws-at-outturn",
        "law-without-rank",
        "rank-out-of-range",
        "rank-of-another-concept",
    ],
)
def test_look_refuses_a_name_that_does_not_exist_or_does_not_go_together(
    concept: str, stage: str, rank: int | None, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        look(concept, stage, rank=rank)  # type: ignore[arg-type]


def test_a_label_takes_a_tone_that_may_colour_text_and_refuses_the_others() -> None:
    assert label("debt") == {"style": "debt.label"}
    assert label("announced", rank=1) == {"style": "announced-1.label"}
    for concept, rank in (("spending", None), ("announced", 0)):
        with pytest.raises(ValueError, match="draws lines, not text"):
            label(concept, rank=rank)  # type: ignore[arg-type]


BARS = alt.Chart(alt.Data(values=[{"a": 1}])).encode(x="a:Q")


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        (BARS.mark_bar().encode(tooltip="a:Q"), "no hover tooltip"),
        (BARS.mark_bar(tooltip=True), "no hover tooltip"),
        (BARS.mark_line(color="red"), "gives its own color"),
        (BARS.mark_line(strokeWidth=1, strokeDash=[1, 1]), "strokeWidth, strokeDash"),
        (BARS.mark_line(style="debt.outurn"), "style 'debt.outurn' does not exist"),
        (BARS.mark_line(style=[*look("debt")["style"], "x"]), "does not exist"),
        (BARS.mark_line().configure_axis(labelColor="red"), "gives no config"),
    ],
    ids=[
        "tooltip-channel",
        "tooltip-property",
        "colour",
        "width-and-dash",
        "typo-in-style",
        "unknown-style-in-a-list",
        "config",
    ],
)
def test_a_chart_that_asks_for_a_tooltip_or_its_own_look_is_refused(
    spec: ChartType, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        chart("essai", "Essai", spec)


def test_a_chart_with_a_field_named_tooltip_in_its_rows_or_the_known_styles_is_accepted() -> None:
    rows = alt.Data(values=[{"tooltip": 1, "a": 2}])
    spec = alt.Chart(rows).mark_line(**look("debt", "voted")).encode(x="tooltip:Q", y="a:Q")
    assert chart("essai", "Essai", spec).spec["mark"]["style"] == "debt.voted"
    assert (
        chart("seuil", "Seuil", BARS.mark_rule(**threshold())).spec["mark"]["style"] == "threshold"
    )
