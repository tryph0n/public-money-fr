"""The look of the fixture charts in a browser: what is drawn, in each theme, and what is said."""

from pathlib import Path
from typing import Any

import altair as alt
import pytest
from playwright.sync_api import Browser, Page, Route, ViewportSize

from tests.browser_support import (
    BASE_URL,
    MARKS,
    Browsing,
    axe_violations,
    browsing,
    undrawn_charts,
    wait_for_charts,
)
from tests.look_support import (
    FILLS_CAPTION,
    LINES_CAPTION,
    LOOKS,
    PANELS_CAPTION,
    TRUNK_CAPTION,
    fills_chart,
    lines_chart,
    panels_chart,
    trunk_chart,
)
from tests.site_support import completed
from web.charts import chart, fill
from web.model import Content, Section, Site
from web.model import Page as SitePage
from web.theme import COLOURS, FILLS, TONES
from web.writer import write_site

PHONE: ViewportSize = {"width": 390, "height": 800}
WIDE: ViewportSize = {"width": 1280, "height": 900}
WIDEST_DRAWING: ViewportSize = {"width": 1170, "height": 900}
"""The page where a drawing is the widest: from 1180 px, the words of a chart stand beside it."""
CAPTIONS = [LINES_CAPTION, FILLS_CAPTION, PANELS_CAPTION, TRUNK_CAPTION]
STAGES = {
    "outturn": ("3", None),
    "voted": ("1.5", None),
    "forecast": ("3", "6,5"),
}
"""The width and the dash of the line of each stage, as the drawing writes them."""
TEXTS = """
() => [...document.querySelectorAll('.chart svg text')].map((text) => ({
  role: text.closest('[class*="role-"]').getAttribute('class').match(/role-([a-z-]+)/)[1],
  size: parseFloat(getComputedStyle(text).fontSize),
  font: getComputedStyle(text).fontFamily,
}))
"""
DRAW_THE_FIRST_CHART = """
() => vegaEmbed(
  document.createElement('div'),
  JSON.parse(document.querySelector('.chart script').textContent).spec,
).then(() => null)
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

SMALL_MARKS = alt.layer(
    *(
        alt.Chart(ROWS, mark=alt.MarkDef(type=mark, **fill("spending"))).encode(
            x="nom:N", y="valeur:Q"
        )
        for mark in ("point", "circle", "square", "tick")
    )
)


@pytest.fixture(scope="module")
def look_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("browser-look")
    look = SitePage("look.html", title="Essai", content=lambda _: Content())
    neutral = SitePage("neutral.html", title="Gris", content=lambda _: Content())
    forms = (lines_chart(), fills_chart(), panels_chart(), trunk_chart())
    contents = {
        "look.html": Content(sections=(Section("Les formes", forms),)),
        "neutral.html": Content(
            blocks=(
                chart("sans-champ", "sans-champ", BARS),
                *(chart(name, name, spec) for name, spec in COLOURED.items()),
                chart("tailles", "tailles", SIZED),
                chart("petites-marques", "petites-marques", SMALL_MARKS),
            )
        ),
    }
    write_site(Site(look, (neutral,)), {k: completed(v) for k, v in contents.items()}, folder)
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


def tone(theme: str, concept: str) -> str:
    return str(getattr(TONES[concept], theme))


def filled(theme: str, concept: str) -> tuple[str | None, ...]:
    """Return the fill, the stroke, the width and the dash of a filled mark at the stage outturn.

    The revenue has its own inside and an outline of 1 px in its tone, because the inside alone is
    1.73:1 on the light sheet.
    """
    if concept in FILLS:
        return (str(getattr(FILLS[concept], theme)), tone(theme, concept), "1", None)
    return (tone(theme, concept), None, None, None)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_each_mark_is_drawn_in_the_tone_of_its_concept_with_the_form_of_its_stage(
    browser: Browser, look_site: Path, theme: str
) -> None:
    ink, ink_2 = getattr(COLOURS["ink"], theme), getattr(COLOURS["ink-2"], theme)
    with browsing(browser, look_site, color_scheme=theme) as seen:
        page = open_look(seen)
        *lines, second, others = drawn(page, LINES_CAPTION, "line")
        labels = drawn(page, LINES_CAPTION, "text")
        rules = drawn(page, LINES_CAPTION, "rule")
        fills = drawn(page, FILLS_CAPTION, "rect")
    assert lines == [(None, tone(theme, concept), *STAGES[stage]) for _, concept, stage in LOOKS]
    assert fills == [
        filled(theme, concept) if stage == "outturn" else (None, tone(theme, concept), "1.5", None)
        for _, concept, stage in LOOKS
    ]
    assert [second[2:], others[2:]] == [("1.8", None), ("1.2", None)]
    assert [fill for fill, *_ in labels] == [ink] * len(LOOKS)
    threshold, broken = (None, ink_2, "1.4", "2,3"), (None, ink, "1.4", "5,5")
    assert rules == [threshold, broken, (None, ink, "1.5", None)]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_trunk_its_text_and_the_value_of_a_bar_are_drawn_in_their_colours_and_weight(
    browser: Browser, look_site: Path, theme: str
) -> None:
    with browsing(browser, look_site, color_scheme=theme) as seen:
        page = open_look(seen)
        rects = drawn(page, TRUNK_CAPTION, "rect")
        texts = page.locator("figure.chart", has_text=TRUNK_CAPTION).evaluate(
            f"""(chart) => [...chart.querySelectorAll('{MARKS}')]
              .filter((shape) => shape.parentNode.classList.contains('mark-text'))
              .map((shape) => [shape.textContent, shape.getAttribute('fill'),
                getComputedStyle(shape).fontWeight])"""
        )
    trunk, sheet, ink = (getattr(COLOURS[name], theme) for name in ("trunk", "surface", "ink"))
    assert rects == [(trunk, None, None, None), filled(theme, "spending")]
    assert texts == [["Tronc", sheet, "400"], ["6", ink, "700"]]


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
    assert [(name, c) for name, colours in fills.items() for c in colours if spread(c) > 30] == []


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
    assert (widths[0], sizes[0]) == ("1.5", "14.5px")


def test_a_point_a_circle_a_square_and_a_tick_have_their_full_tone(
    browser: Browser, look_site: Path
) -> None:
    with browsing(browser, look_site) as seen:
        page = open_look(seen, "neutral.html")
        opacities = page.locator("figure.chart", has_text="petites-marques").evaluate(
            f"(chart) => [...chart.querySelectorAll('{MARKS}')]"
            ".map((mark) => getComputedStyle(mark).opacity)"
        )
    assert opacities == ["1"] * 12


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
    assert [t for t in texts if t["size"] < 14 or not t["font"].startswith('"Rethink Sans"')] == []


def accessible(page: Page) -> list[dict[str, Any]]:
    """Return the role, the name and the focus of each node of the accessibility tree of Chrome.

    `aria_snapshot` of Playwright computes a tree of its own, which names a figure by its caption;
    the tree of Chrome does not, and it is the one that a screen reader gets.
    """
    session = page.context.new_cdp_session(page)
    nodes = session.send("Accessibility.getFullAXTree")["nodes"]
    return [
        {
            "role": node["role"]["value"],
            "name": node.get("name", {}).get("value", ""),
            "focusable": any(p["name"] == "focusable" for p in node.get("properties", [])),
        }
        for node in nodes
        if not node["ignored"]
    ]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_a_chart_has_its_caption_as_name_and_no_node_for_what_it_draws_and_no_axe_violation(
    browser: Browser, look_site: Path, theme: str
) -> None:
    with browsing(browser, look_site, color_scheme=theme, viewport=WIDE) as seen:
        page = open_look(seen)
        nodes = accessible(page)
        texts = set(page.locator(".chart svg text").all_text_contents())
        table_texts = set(page.locator(".chart table *").all_text_contents())
        assert page.locator(".chart [title]:not(details)").count() == 0
        assert axe_violations(page) == []
    assert [node["name"] for node in nodes if node["role"] == "figure"] == CAPTIONS
    assert {"Dette, voté", "Secteur"} <= texts
    assert [node for node in nodes if node["name"] in texts - table_texts] == []
    assert [n for n in nodes if n["role"] == "image" or n["role"].startswith("graphics")] == []


def test_a_drawing_is_a_stop_of_the_keyboard_with_its_name_only_while_it_scrolls(
    browser: Browser, look_site: Path
) -> None:
    stops = ".chart-wrapper[tabindex]"
    with browsing(browser, look_site, viewport=PHONE) as seen:
        page = open_look(seen)
        page.wait_for_selector(stops)
        groups = [n["name"] for n in accessible(page) if n["role"] == "group" and n["focusable"]]
        assert groups == [CAPTIONS[2]]
        assert axe_violations(page) == []
        page.set_viewport_size(WIDEST_DRAWING)
        page.wait_for_selector(stops, state="detached")


def test_the_fixture_charts_are_found_drawn(browser: Browser, look_site: Path) -> None:
    """The marks of a layer and of a facet have a group with another name than those of one view."""
    with browsing(browser, look_site) as seen:
        assert undrawn_charts(seen.open("look.html")) == []


def test_a_chart_waits_for_its_font_for_3_s_at_most(browser: Browser, look_site: Path) -> None:
    """The first chart, drawn by hand after the script of the site, tells that a drawing had time.

    The fonts get no answer until the end of the test, and the clock of the page moves only when
    the test moves it. The held requests are then answered, so no task of the browser stays
    pending and is destroyed during another test (`asyncio` logs « Task was destroyed »).
    """
    held: list[Route] = []
    with browsing(browser, look_site) as seen:
        seen.context.route("**/*.woff2", held.append)
        page = seen.context.new_page()
        page.clock.install(time=0)
        page.clock.pause_at(1000)
        page.goto(BASE_URL + "look.html", wait_until="domcontentloaded")
        page.clock.run_for(2999)
        page.evaluate(DRAW_THE_FIRST_CHART)
        assert page.locator(".chart svg").count() == 0
        page.clock.run_for(1)
        wait_for_charts(page)
        assert undrawn_charts(page) == []
        for route in held:
            route.fallback()
