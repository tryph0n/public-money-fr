"""The forms of the charts in a browser: what each one draws, at each width of its place."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import browsing, set_browser_font, undrawn_charts
from tests.form_support import form_charts
from tests.site_support import completed
from tests.test_browser_chart_text import DRAWN_TEXTS
from web.model import Content, Section, Site
from web.model import Page as SitePage
from web.writer import write_site

DRAWN = """
(title) => {
  const chart = [...document.querySelectorAll('.chart')]
    .find((figure) => figure.querySelector('h3').textContent === title);
  const all = (selector) => [...chart.querySelectorAll(`.chart-view svg ${selector}`)];
  const middle = (node) => {
    const { left, right } = node.getBoundingClientRect();
    return (left + right) / 2;
  };
  const texts = all('text').filter((text) => !text.getAttribute('stroke') && text.textContent);
  const years = texts.filter((text) => /^\\d{4}$/.test(text.textContent)
    && text.closest('.role-axis-label'));
  return {
    texts: texts.map((text) => [text.textContent, middle(text)]),
    years: years.map((text) => [text.textContent, middle(text)]),
    apart: years.slice(1).map((text, place) =>
      text.getBoundingClientRect().left - years[place].getBoundingClientRect().right),
    bars: all('.mark-rect.role-mark path').map((bar) => ({
      middle: middle(bar),
      width: bar.getBoundingClientRect().width,
      height: bar.getBoundingClientRect().height,
      filled: !['none', 'transparent', null].includes(bar.getAttribute('fill')),
    })),
    lines: all('.mark-line path').map((line) => [
      line.getAttribute('stroke-width'), line.getAttribute('stroke-dasharray'),
      line.getBoundingClientRect().width > 0]),
    dashed: all('.mark-rule line').filter((line) =>
      line.getAttribute('stroke-dasharray') === '5,5').map(middle),
  };
}
"""
"""What the drawing with a title shows: its texts, its years and its marks, with their places."""
OVER_ZERO = """
([title, value]) => {
  const texts = [...document.querySelectorAll('.chart')]
    .find((figure) => figure.querySelector('h3').textContent === title)
    .querySelectorAll('.chart-view svg text');
  const middle = (said) => {
    const text = [...texts].findLast((one) => one.textContent === said);
    const { top, bottom } = text.getBoundingClientRect();
    return (top + bottom) / 2;
  };
  return middle(value) < middle('0');
}
"""
"""Whether a drawing has a value over the zero line, which stands at the label 0 of its axis."""
AMOUNT, SIGNS = "Montant par année", "Écart des deux signes"
LONG_GAP, LONG_LINE = (
    "Solde sur 48 ans, avec une prévision",
    "Niveau sur 48 ans, avec une prévision",
)


@pytest.fixture(scope="module")
def forms_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("browser-forms")
    page = SitePage("forms.html", title="Essai", content=lambda _: Content())
    content = Content(sections=(Section("Les formes", form_charts()),))
    write_site(Site(page, ()), {"forms.html": completed(content)}, folder)
    return folder


@contextmanager
def forms_page(
    browser: Browser, folder: Path, width: int, font: int = 16, theme: str = "light"
) -> Iterator[Page]:
    """Open the forms, each drawing in a place of `width` px."""
    view = {"width": max(width + 60, 900), "height": 900}
    with browsing(browser, folder, viewport=view, color_scheme=theme) as seen:
        seen.context.add_init_script(
            "const sheet = new CSSStyleSheet();"
            f"sheet.replaceSync('.chart-view {{ width: {width}px !important }}');"
            "document.adoptedStyleSheets = [sheet];"
        )
        page = seen.open("forms.html")
        if font != 16:
            set_browser_font(page, font)
            page.reload()
        assert undrawn_charts(page) == []
        yield page
        assert seen.problems == []


@pytest.mark.parametrize(
    ("width", "font", "theme"),
    [
        pytest.param(240, 16, "light", id="three-side-by-side"),
        pytest.param(358, 16, "light", id="phone"),
        pytest.param(358, 16, "dark", id="phone-dark"),
        pytest.param(298, 32, "light", id="phone-font-of-200-per-cent"),
        pytest.param(720, 16, "light", id="tablet"),
        pytest.param(1200, 16, "light", id="wide"),
    ],
)
def test_no_text_of_a_form_is_cut_or_lies_on_a_text_a_bar_or_a_line(
    browser: Browser, forms_site: Path, width: int, font: int, theme: str
) -> None:
    with forms_page(browser, forms_site, width, font, theme) as page:
        drawn = page.evaluate(DRAWN_TEXTS)
    assert {chart["title"]: chart["faults"] for chart in drawn if chart["faults"]} == {}


@pytest.mark.parametrize(
    ("width", "font", "of_13_years", "of_51_years"),
    [
        (240, 16, "2013 2017 2021 2025", "1978 2000 2028"),
        (358, 16, "2013 2016 2019 2022 2025", "1978 1990 2000 2010 2028"),
        (298, 32, "2013 2019 2025", "1978 2000 2028"),
        (
            720,
            16,
            "2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025",
            "1978 1990 2000 2010 2020 2028",
        ),
    ],
)
def test_the_first_and_the_last_year_and_those_of_one_step_have_a_label_under_their_bar(
    browser: Browser,
    forms_site: Path,
    width: int,
    font: int,
    of_13_years: str,
    of_51_years: str,
) -> None:
    with forms_page(browser, forms_site, width, font) as page:
        drawn = [page.evaluate(DRAWN, title) for title in (AMOUNT, LONG_GAP)]
    assert [" ".join(year for year, _ in one["years"]) for one in drawn] == [
        of_13_years,
        of_51_years,
    ]
    for one in drawn:
        assert min(one["apart"]) >= 12
        middles = [bar["middle"] for bar in one["bars"]]
        assert max(min(abs(x - m) for m in middles) for _, x in one["years"]) < 1


def test_a_series_of_48_years_shows_its_forecast_apart_from_what_is_measured_on_a_phone(
    browser: Browser, forms_site: Path
) -> None:
    with forms_page(browser, forms_site, 358) as page:
        line, gap = (page.evaluate(DRAWN, title) for title in (LONG_LINE, LONG_GAP))
    assert line["lines"] == [["3", None, True], ["3", "6,5", True]]
    words = [text for text, _ in line["texts"]]
    assert {"21,2", "115,7", "prévision", "118,9"} <= set(words)
    assert [bar["filled"] for bar in gap["bars"]] == [True] * 48 + [False] * 3
    assert min(bar["width"] for bar in gap["bars"]) >= 3


def test_the_last_gap_of_a_narrow_chart_stands_on_the_side_of_zero_of_its_sign(
    browser: Browser, forms_site: Path
) -> None:
    """Beside a longer bar of the other sign or of its own, where the other side has more room."""
    with forms_page(browser, forms_site, 358) as page:
        over = {
            value: page.evaluate(OVER_ZERO, [title, value])
            for title, value in ((SIGNS, "+0,6"), (LONG_GAP, "\u22125,1"))
        }
    assert over == {"+0,6": True, "\u22125,1": False}


def test_the_last_gap_is_left_out_where_it_would_stand_at_the_end_of_the_lowest_bar(
    browser: Browser, forms_site: Path
) -> None:
    with forms_page(browser, forms_site, 240) as page:
        words = [text for text, _ in page.evaluate(DRAWN, LONG_GAP)["texts"]]
    assert "\u22128,9" in words
    assert "\u22125,1" not in words


def test_the_first_value_of_the_lower_line_is_left_out_where_it_would_stand_under_zero(
    browser: Browser, forms_site: Path
) -> None:
    with forms_page(browser, forms_site, 640) as page:
        near, far = (
            [text for text, _ in page.evaluate(DRAWN, title)["texts"]]
            for title in ("Deux niveaux, dont un près de zéro", "Deux niveaux")
        )
    assert ("44,3" in near, "3,0" in near) == (True, False)
    assert {"59,8", "75,9"} <= set(far)


def test_a_year_with_no_value_has_its_mark_and_a_gap_of_zero_its_figure_and_no_bar(
    browser: Browser, forms_site: Path
) -> None:
    with forms_page(browser, forms_site, 720) as page:
        drawn: dict[str, Any] = page.evaluate(DRAWN, SIGNS)
    of_year = dict(drawn["years"])
    said = [[text for text, x in drawn["texts"] if abs(x - of_year[y]) < 8] for y in of_year]
    by_year = dict(zip(of_year, said, strict=True))
    assert by_year["2022"] == ["2022", "n. c."]
    assert by_year["2015"] == ["2015", "0,0"]
    seen = [bar["middle"] for bar in drawn["bars"] if bar["height"] > 1]
    assert len(seen) == 11
    assert min(abs(x - of_year[y]) for x in seen for y in ("2015", "2022")) > 8


def test_a_break_is_drawn_between_its_year_and_the_one_before(
    browser: Browser, forms_site: Path
) -> None:
    with forms_page(browser, forms_site, 720) as page:
        drawn = page.evaluate(DRAWN, AMOUNT)
    of_year = dict(drawn["years"])
    assert drawn["dashed"] == [pytest.approx((of_year["2022"] + of_year["2023"]) / 2, abs=1)]
    assert "Rupture de 2023" in [text for text, _ in drawn["texts"]]
