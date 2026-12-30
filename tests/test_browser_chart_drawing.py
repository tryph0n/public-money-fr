"""When the charts of a page are drawn, in which theme, and what a new drawing keeps."""

from pathlib import Path

import altair as alt
import pytest
from playwright.sync_api import Browser, Page, Route, ViewportSize

from tests.browser_support import BASE_URL, browsing, choose_theme, drawing, wait_for_charts
from tests.site_support import completed
from web.charts import chart, chosen
from web.model import Chart, Content, Option, Paragraph, Reading, Select, Site
from web.model import Page as SitePage
from web.theme import COLOURS, THEME_KEY
from web.writer import write_site

PHONE: ViewportSize = {"width": 390, "height": 800}
WIDE: ViewportSize = {"width": 1280, "height": 900}
SHORT: ViewportSize = {"width": 1280, "height": 300}
YEARS = Select("annee", "Année", (Option(2023, "2023"), Option(2024, "2024")), chosen=2024)
ROWS = [{"annee": year, "nom": nom} for year in (2023, 2024) for nom in "abc"[: year - 2021]]
LONG_TEXT = Paragraph("Un texte entre deux graphiques, que le lecteur lit en premier. " * 11)


def names(name: str, width: int) -> Chart:
    """Return a chart that writes the names of the chosen year, two in 2023 and three in 2024."""
    base = alt.Chart(alt.Data(values=ROWS)).transform_filter(alt.datum.annee == chosen(YEARS))
    drawn = base.mark_text().encode(x="nom:N", text="nom:N").properties(width=width)
    return chart(name, f"Le graphique {name}", drawn, (YEARS,))


def tall(name: str) -> Chart:
    drawn = alt.Chart(alt.Data(values=ROWS)).mark_point().encode(x="nom:N", y="annee:Q")
    return chart(name, f"Le graphique {name}", drawn.properties(width="container", height=480))


def with_all_its_parts(name: str) -> Chart:
    """Return a high chart with a title, a sentence and a source of several lines each."""
    base = alt.Chart(alt.Data(values=ROWS)).transform_filter(alt.datum.annee == chosen(YEARS))
    drawn = base.mark_point().encode(x="nom:N", y="annee:Q")
    return chart(
        name,
        "Le graphique qui a un titre long, une année au choix et une remarque sous le dessin",
        drawn.properties(width="container", height=480),
        (YEARS,),
        note="Une remarque sur le dessin, assez longue pour prendre trois lignes sur la feuille, "
        "comme celle du graphique le plus haut du site, qui dit comment lire le dessin.",
        system="comptabilité budgétaire de l’État, budget général",
        sources=("DGFiP", "Direction du budget", "Assemblée nationale"),
        readings=(
            Reading(
                "De 1 018,1 Md€ fin janvier 2009 à 2 921,1 Md€ fin octobre 2026. Valeur la plus "
                "haute : 2 923,8 Md€ fin août 2026.",
                "2 921,1 Md€",
                "fin octobre 2026",
            ),
        ),
    )


def small(name: str) -> Chart:
    """Return a chart that takes much less than the place that the page keeps for it."""
    return chart(name, f"Le graphique {name}", alt.Chart(alt.Data(values=ROWS)).mark_bar())


@pytest.fixture(scope="module")
def drawing_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two charts that read one control, one wider than a phone; a long page; a chart to print."""
    folder = tmp_path_factory.mktemp("browser-drawing")
    pair = SitePage("pair.html", title="Deux", content=lambda _: Content())
    long = SitePage("long.html", title="Longue", content=lambda _: Content())
    full = SitePage("full.html", title="Complète", content=lambda _: Content())
    charts = [tall("0"), small("1"), small("2"), tall("3"), tall("4")]
    contents = {
        "pair.html": Content(blocks=(names("large", 700), names("étroit", 200))),
        "long.html": Content(blocks=tuple(b for item in charts for b in (LONG_TEXT, item))),
        "full.html": Content(blocks=(with_all_its_parts("complet"),)),
    }
    write_site(Site(pair, (long, full)), {k: completed(v) for k, v in contents.items()}, folder)
    return folder


THEMES = """
([light, dark]) => {
  const probe = document.createElement('i');
  const rgb = (colour) => Object.assign(probe.style, {color: colour}).color;
  const names = {[rgb(light)]: 'light', [rgb(dark)]: 'dark'};
  return [...document.querySelectorAll('.chart-view')].map((view) =>
    [...view.querySelectorAll('.chart-wrapper svg')]
      .map((svg) => names[svg.style.backgroundColor]).join());
}
"""
SURFACES = [COLOURS["surface"].light, COLOURS["surface"].dark]


def themes(page: Page) -> list[str]:
    """Return the theme of the drawing of each chart: '' for no drawing, 'dark,dark' for two."""
    return list(page.evaluate(THEMES, SURFACES))


def wait_for_themes(page: Page, expected: list[str]) -> None:
    page.wait_for_function(
        f"([surfaces, want]) => JSON.stringify(({THEMES})(surfaces)) === JSON.stringify(want)",
        arg=[SURFACES, expected],
    )


def wait_for_first_theme(page: Page, expected: str) -> None:
    """Wait for the first chart alone: the others may still be drawn again after a print."""
    page.wait_for_function(
        f"([surfaces, want]) => ({THEMES})(surfaces)[0] === want", arg=[SURFACES, expected]
    )


READER = """
() => ({
  years: document.querySelector('select').value,
  open: [...document.querySelectorAll('.chart-view details')].map((menu) => menu.open),
  scroll: document.querySelector('.chart-wrapper').scrollLeft,
  focus: document.activeElement.className,
})
"""


def readers_of(page: Page, control: str) -> int:
    """Return how many drawings listen to a control: one that is not taken down still does."""
    devtools = page.context.new_cdp_session(page)
    element = devtools.send(
        "Runtime.evaluate", {"expression": f"document.querySelector('{control}')"}
    )["result"]["objectId"]
    found = devtools.send("DOMDebugger.getEventListeners", {"objectId": element})
    return len(found["listeners"])


def test_a_new_drawing_follows_the_system_theme_and_the_switch_and_keeps_what_the_reader_did(
    browser: Browser, drawing_site: Path
) -> None:
    with browsing(browser, drawing_site, viewport=PHONE) as seen:
        page = seen.open("pair.html")
        wait_for_themes(page, ["light", "light"])
        page.select_option("#filtre-annee", "2023")
        page.locator(".chart-view summary").first.click()
        frame = page.locator(".chart-wrapper").first
        frame.focus()
        frame.evaluate("(frame) => { frame.scrollLeft = 60; }")
        first, before = drawing(page), page.evaluate(READER)
        assert before == {
            "years": "2023",
            "open": [True, False],
            "scroll": 60,
            "focus": "chart-wrapper",
        }

        page.emulate_media(color_scheme="dark")
        wait_for_themes(page, ["dark", "dark"])
        assert [len(c["marks"]) for c in drawing(page)] == [2, 2]
        assert page.evaluate(READER) == before

        page.emulate_media(color_scheme="light")
        wait_for_themes(page, ["light", "light"])
        assert drawing(page) == first
        assert page.evaluate(READER) == before

        choose_theme(page, "Sombre")
        wait_for_themes(page, ["dark", "dark"])
        page.select_option("#filtre-annee", "2024")
        assert [len(c["marks"]) for c in drawing(page)] == [3, 3]
        choose_theme(page, "Système")
        wait_for_themes(page, ["light", "light"])
        page.emulate_media(color_scheme="dark")
        wait_for_themes(page, ["dark", "dark"])
        choose_theme(page, "Clair")
        wait_for_themes(page, ["light", "light"])
        assert readers_of(page, "#filtre-annee") == 2
        assert seen.problems == []


def test_under_forced_colours_a_chart_is_drawn_for_the_system_theme_and_not_the_stored_one(
    browser: Browser, drawing_site: Path
) -> None:
    ink = "[...document.querySelectorAll('svg .role-mark text')].map((t) => t.getAttribute('fill'))"
    with browsing(browser, drawing_site, color_scheme="light", forced_colors="active") as seen:
        seen.context.add_init_script(f"localStorage.setItem('{THEME_KEY}', 'dark')")
        page = seen.open("pair.html")
        wait_for_themes(page, ["light", "light"])
        assert set(page.evaluate(ink)) == {COLOURS["ink"].light}

        page.emulate_media(forced_colors="none")
        wait_for_themes(page, ["dark", "dark"])
        page.emulate_media(forced_colors="active")
        wait_for_themes(page, ["light", "light"])


def test_the_last_theme_and_the_last_choice_before_the_first_drawing_win(
    browser: Browser, drawing_site: Path
) -> None:
    """The font gets no answer until the reader has changed the theme and the year."""
    held: list[Route] = []
    with browsing(browser, drawing_site) as seen:
        seen.context.route("**/rethink-sans*", held.append)
        page = seen.context.new_page()
        page.goto(BASE_URL + "pair.html", wait_until="domcontentloaded")
        for theme in ("Sombre", "Clair", "Sombre"):
            choose_theme(page, theme)
        page.select_option("#filtre-annee", "2023")
        assert themes(page) == ["", ""]
        for route in held:
            route.fallback()
        wait_for_charts(page)
        assert themes(page) == ["dark", "dark"]
        assert [len(c["marks"]) for c in drawing(page)] == [2, 2]


HOLD_THE_NEXT_DRAWINGS = """
() => {
  const { vegaEmbed } = window;
  const gate = new Promise((resolve) => { window.release = resolve; });
  window.vegaEmbed = async (...given) => {
    const drawn = await vegaEmbed(...given);
    await gate;
    return drawn;
  };
}
"""


def test_a_theme_and_a_choice_that_change_during_a_drawing_win_and_no_other_drawing_stays(
    browser: Browser, drawing_site: Path
) -> None:
    """A drawing takes no task today, so the test holds the answer of vega-embed."""
    with browsing(browser, drawing_site) as seen:
        page = seen.open("pair.html")
        wait_for_themes(page, ["light", "light"])
        page.evaluate(HOLD_THE_NEXT_DRAWINGS)
        choose_theme(page, "Sombre")
        wait_for_themes(page, ["dark", "dark"])
        choose_theme(page, "Clair")
        page.select_option("#filtre-annee", "2023")
        page.evaluate("release()")
        wait_for_themes(page, ["light", "light"])
        assert [len(c["marks"]) for c in drawing(page)] == [2, 2]
        assert readers_of(page, "#filtre-annee") == 2
        assert seen.problems == []


def heights(page: Page) -> list[float]:
    return list(
        page.evaluate("[...document.querySelectorAll('.chart')].map((chart) => chart.offsetHeight)")
    )


def test_a_chart_far_below_is_drawn_when_a_scroll_brings_it_near_in_its_place_and_the_new_theme(
    browser: Browser, drawing_site: Path
) -> None:
    with browsing(browser, drawing_site, viewport=WIDE) as seen:
        page = seen.open("long.html")
        wait_for_themes(page, ["light", "light", "", "", ""])
        before = heights(page)
        page.emulate_media(color_scheme="dark")
        wait_for_themes(page, ["dark", "dark", "", "", ""])

        page.locator(".chart").last.scroll_into_view_if_needed()
        wait_for_themes(page, ["dark", "dark", "", "dark", "dark"])
        assert abs(heights(page)[-1] - before[-1]) < 20


NO_SCROLL_ANCHORING = """
CSS.supports = () => false;
document.addEventListener('readystatechange', () =>
  { document.documentElement.style.overflowAnchor = 'none'; });
"""
"""A browser that does not move the scroll when what is above the reader changes its height."""


@pytest.mark.parametrize(
    ("before", "drawn"),
    [
        ("", ["", "", "light", "light", "light"]),
        (NO_SCROLL_ANCHORING, ["", "", "", "light", "light"]),
    ],
    ids=["the browser keeps the position", "the browser has no scroll anchoring"],
)
def test_a_link_to_a_chart_lands_on_it_and_the_drawings_do_not_move_it(
    browser: Browser, drawing_site: Path, before: str, drawn: list[str]
) -> None:
    """The chart above the target takes less than its place once it is drawn."""
    top = "(element) => element.getBoundingClientRect().top"
    with browsing(browser, drawing_site, viewport=WIDE) as seen:
        seen.context.add_init_script(before)
        page = seen.open("long.html#legende-graphique-4")
        wait_for_themes(page, drawn)
        assert abs(page.locator("#legende-graphique-4").evaluate(top)) < 1


def test_a_new_drawing_does_not_move_a_reader_who_is_at_the_end_of_the_page(
    browser: Browser, drawing_site: Path
) -> None:
    to_the_end = "scrollTo(0, document.documentElement.scrollHeight)"
    with browsing(browser, drawing_site, viewport=WIDE) as seen:
        seen.context.add_init_script(NO_SCROLL_ANCHORING)
        page = seen.open("long.html")
        wait_for_themes(page, ["light", "light", "", "", ""])
        page.evaluate(to_the_end)
        wait_for_themes(page, ["light", "light", "", "", "light"])
        page.evaluate(to_the_end)
        end = page.evaluate("scrollY")
        page.emulate_media(color_scheme="dark")
        wait_for_themes(page, ["light", "light", "", "", "dark"])
        assert page.evaluate("scrollY") == end


AT_THE_PRINT = f"""
matchMedia('print').addEventListener('change', ({{matches}}) => {{
  if (!matches) return;
  window.printed = {{
    themes: ({THEMES})({SURFACES}),
    page: getComputedStyle(document.body).backgroundColor,
    cut: [...document.querySelectorAll('.chart-wrapper')]
      .filter((frame) => frame.scrollWidth > frame.clientWidth).length,
  }};
}});
"""


@pytest.mark.parametrize(
    ("path", "charts"),
    [("long.html", 5), ("pair.html", 2)],
    ids=["charts not drawn yet", "a chart wider than the sheet"],
)
def test_a_printed_page_has_each_chart_whole_in_the_light_theme(
    browser: Browser, drawing_site: Path, path: str, charts: int
) -> None:
    with browsing(browser, drawing_site, viewport=SHORT) as seen:
        seen.context.add_init_script(AT_THE_PRINT)
        page = seen.open(path)
        choose_theme(page, "Sombre")
        page.evaluate("document.fonts.ready.then(() => {})")
        page.pdf(width="14cm", height="20cm")
        assert page.evaluate("printed") == {
            "themes": ["light"] * charts,
            "page": "rgb(255, 255, 255)",
            "cut": 0,
        }
        page.locator(".chart").first.scroll_into_view_if_needed()
        wait_for_first_theme(page, "dark")


def test_a_drawing_higher_than_a_sheet_is_printed_on_one_sheet_from_its_title_to_its_source(
    browser: Browser, drawing_site: Path
) -> None:
    from_title_to_source = """(chart) =>
      chart.querySelector('.chart-source').getBoundingClientRect().bottom
      - chart.querySelector('figcaption').getBoundingClientRect().top"""
    sheet: ViewportSize = {"width": 700, "height": 800}
    with browsing(browser, drawing_site, viewport=sheet) as seen:
        page = seen.open("full.html")
        figure = page.locator("#graphique-1")
        figure.locator(".chart-view svg").wait_for()
        assert figure.evaluate(from_title_to_source) > sheet["height"]
        page.emulate_media(media="print")
        assert figure.evaluate(from_title_to_source) <= sheet["height"]
