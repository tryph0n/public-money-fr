"""The look of the fixture charts in a browser: what is drawn, in each theme, and what is said."""

from pathlib import Path

import altair as alt
import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import (
    MARKS,
    Browsing,
    browsing,
    undrawn_charts,
    wait_for_charts,
)
from tests.look_support import (
    FILLS_CAPTION,
    LINES_CAPTION,
    LOOKS,
    fills_chart,
    lines_chart,
    panels_chart,
)
from web.charts import chart
from web.model import Content, Site
from web.model import Page as SitePage
from web.theme import COLOURS, THEME_KEY, TONES
from web.writer import write_site

STAGES = {
    "outturn": ("2.5", None),
    "voted": ("1.5", None),
    "announced": ("1.5", None),
    "forecast": ("2", "5,4"),
}
"""The width and the dash of each stage, as the drawing writes them."""
SURFACES = (
    "({svg: document.querySelector('.chart svg').style.backgroundColor,"
    " page: getComputedStyle(document.body).backgroundColor})"
)
TEXTS = """
() => [...document.querySelectorAll('.chart svg text')].map((text) => ({
  role: text.closest('[class*="role-"]').getAttribute('class').match(/role-([a-z-]+)/)[1],
  size: parseFloat(getComputedStyle(text).fontSize),
  font: getComputedStyle(text).fontFamily,
}))
"""
ROWS = alt.Data(values=[{"nom": "abc"[i], "valeur": i, "ecart": i - 1} for i in range(3)])
BARS = alt.Chart(ROWS).mark_bar().encode(x="nom:N", y="valeur:Q")
COLOURED = {
    "nominal": BARS.encode(color="nom:N"),
    "ordinal": BARS.encode(color="nom:O"),
    "quantitatif": BARS.encode(color="valeur:Q"),
    "ecart": BARS.encode(color=alt.Color("ecart:Q", scale=alt.Scale(domainMid=0))),
    "carte-de-chaleur": alt.Chart(ROWS).mark_rect().encode(x="nom:N", color="valeur:Q"),
}
"""One chart for each range of colours that Vega-Lite takes for a field."""
SIZED = alt.layer(
    BARS.mark_rule().encode(strokeWidth="valeur:Q"),
    BARS.mark_text().encode(text="nom:N", size="valeur:Q"),
)


@pytest.fixture(scope="module")
def look_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("browser-look")
    look = SitePage("look.html", title="Essai", content=lambda _: Content())
    neutral = SitePage("neutral.html", title="Gris", content=lambda _: Content())
    contents = {
        "look.html": Content(blocks=(lines_chart(), fills_chart(), panels_chart())),
        "neutral.html": Content(
            blocks=(
                chart("sans-champ", "sans-champ", BARS),
                *(chart(name, name, spec) for name, spec in COLOURED.items()),
                chart("tailles", "tailles", SIZED),
            )
        ),
    }
    write_site(Site(look, (neutral,)), contents, folder)
    return folder


def open_look(seen: Browsing, path: str = "look.html") -> Page:
    page = seen.open(path)
    wait_for_charts(page)
    return page


def drawn(page: Page, caption: str, mark: str) -> list[tuple[str | None, ...]]:
    """Return the fill, the stroke, the width and the dash of the marks of a type in a chart."""
    marks = page.locator("figure.chart", has_text=caption).evaluate(
        f"""(chart, mark) => [...chart.querySelectorAll('{MARKS}')]
          .filter((shape) => shape.parentNode.classList.contains(`mark-${{mark}}`))
          .map((shape) => ['fill', 'stroke', 'stroke-width', 'stroke-dasharray']
            .map((name) => shape.getAttribute(name))
            .map((value) => ['none', 'transparent'].includes(value) ? null : value))""",
        mark,
    )
    return [tuple(mark) for mark in marks]


def tone(theme: str, concept: str, rank: int | None) -> str:
    return str(getattr(TONES[concept if rank is None else f"{concept}-{rank}"], theme))


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_each_mark_is_drawn_in_the_tone_of_its_concept_with_the_line_of_its_stage(
    browser: Browser, look_site: Path, theme: str
) -> None:
    ink = getattr(COLOURS["ink"], theme)
    with browsing(browser, look_site, color_scheme=theme) as seen:
        page = open_look(seen)
        lines = drawn(page, LINES_CAPTION, "line")
        labels = drawn(page, LINES_CAPTION, "text")
        rules = drawn(page, LINES_CAPTION, "rule")
        fills = drawn(page, FILLS_CAPTION, "rect")
    assert lines == [
        (None, tone(theme, concept, rank), *STAGES[stage]) for _, concept, stage, rank in LOOKS
    ]
    assert fills == [
        (tone(theme, concept, rank), None, None, None)
        if stage == "outturn"
        else (None, tone(theme, concept, rank), *STAGES[stage])
        for _, concept, stage, rank in LOOKS
    ]
    assert [fill for fill, *_ in labels] == [
        ink if concept == "spending" or rank == 0 else tone(theme, concept, rank)
        for _, concept, _, rank in LOOKS
    ]
    threshold, plain = (None, ink, "1.5", "2,3"), (None, ink, "1.5", None)
    assert rules == [threshold, plain]


def spread(colour: str) -> int:
    """Return how far a colour (`#rrggbb` or `rgb(r, g, b)`) is from a grey: 0 is a pure grey."""
    if colour.startswith("#"):
        channels = [int(colour[i : i + 2], 16) for i in (1, 3, 5)]
    else:
        channels = [int(part) for part in colour.removeprefix("rgb(").rstrip(")").split(",")]
    return max(channels) - min(channels)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_a_mark_with_no_look_is_in_ink_and_a_colour_read_from_a_field_is_a_grey(
    browser: Browser, look_site: Path, theme: str
) -> None:
    with browsing(browser, look_site, color_scheme=theme) as seen:
        page = open_look(seen, "neutral.html")
        plain = {fill for fill, *_ in drawn(page, "sans-champ", "rect")}
        fills = {name: {str(mark[0]) for mark in drawn(page, name, "rect")} for name in COLOURED}
    assert plain == {getattr(COLOURS["ink"], theme)}
    assert {name: len(colours) for name, colours in fills.items()} == dict.fromkeys(COLOURED, 3)
    assert [(name, c) for name, colours in fills.items() for c in colours if spread(c) > 25] == []


def test_a_width_or_a_text_size_read_from_a_field_starts_at_the_least_that_reads(
    browser: Browser, look_site: Path
) -> None:
    with browsing(browser, look_site) as seen:
        page = open_look(seen, "neutral.html")
        widths = [mark[2] for mark in drawn(page, "tailles", "rule")]
        sizes = page.locator("figure.chart", has_text="tailles").evaluate(
            f"(chart) => [...chart.querySelectorAll('{MARKS}')]"
            ".filter((mark) => mark.textContent).map((mark) => getComputedStyle(mark).fontSize)"
        )
    assert (widths[0], sizes[0]) == ("1.5", "14px")


def test_each_text_of_a_chart_is_drawn_at_14_px_or_more_in_the_sans_stack(
    browser: Browser, look_site: Path
) -> None:
    with browsing(browser, look_site) as seen:
        texts = open_look(seen).evaluate(TEXTS)
    assert {text["role"] for text in texts} == {
        "axis-label",
        "axis-title",
        "legend-label",
        "legend-title",
        "mark",
        "title-text",
        "title-subtitle",
    }
    assert [t for t in texts if t["size"] < 14 or not t["font"].startswith('"PMF Sans"')] == []


def test_the_fixture_charts_are_found_drawn(browser: Browser, look_site: Path) -> None:
    """The marks of a layer and of a facet have a group with another name than those of one view."""
    with browsing(browser, look_site) as seen:
        assert undrawn_charts(seen.open("look.html")) == []


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_chart_is_drawn_on_the_surface_of_the_theme_in_force_at_load(
    browser: Browser, look_site: Path, color_scheme: str
) -> None:
    with browsing(browser, look_site, color_scheme=color_scheme) as seen:
        page = open_look(seen)
        assert page.evaluate(SURFACES)["svg"] == page.evaluate(SURFACES)["page"]


@pytest.mark.parametrize("stored", ["light", "dark"])
def test_a_stored_theme_choice_wins_over_the_system_theme_for_the_chart(
    browser: Browser, look_site: Path, stored: str
) -> None:
    other = "dark" if stored == "light" else "light"
    with browsing(browser, look_site, color_scheme=other) as seen:
        seen.context.add_init_script(f"localStorage.setItem('{THEME_KEY}', '{stored}')")
        page = open_look(seen)
        surfaces = page.evaluate(SURFACES)
        assert surfaces["svg"] == surfaces["page"]
        with browsing(browser, look_site, color_scheme=stored) as reference:
            assert open_look(reference).evaluate(SURFACES) == surfaces
