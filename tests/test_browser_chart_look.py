"""A fixture chart page in a browser: its accessibility tree, its text, its theme and its labels."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, ViewportSize

from tests.browser_support import axe_violations, browsing, wait_for_charts
from tests.look_support import euro_chart, look_chart
from web.model import Content, Site
from web.model import Page as SitePage
from web.theme import THEME_KEY
from web.writer import write_site

PHONE: ViewportSize = {"width": 390, "height": 800}
WIDE: ViewportSize = {"width": 1280, "height": 900}
CAPTIONS = ["Chaque concept à chaque étape du budget", "Des montants en euros"]
TEXT_SIZES = (
    "[...document.querySelectorAll('.chart svg text')]"
    ".map((t) => parseFloat(getComputedStyle(t).fontSize))"
)
SURFACES = (
    "({svg: document.querySelector('.chart svg').style.backgroundColor,"
    " page: getComputedStyle(document.body).backgroundColor})"
)
LABEL_GAPS = """
() => {
  const axes = document.querySelectorAll('.chart')[1].querySelectorAll('.role-axis');
  const boxes = [...axes].flatMap((axis) => [...axis.querySelectorAll('.role-axis-label text')])
    .filter((text) => /\\d/.test(text.textContent) &&
      getComputedStyle(text).opacity === '1').map((text) => text.getBoundingClientRect())
    .sort((a, b) => a.left - b.left);
  return boxes.slice(1).map((box, i) => box.left - boxes[i].right);
}
"""


@pytest.fixture(scope="module")
def look_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("browser-look")
    home = SitePage("look.html", title="Essai", content=lambda _: Content())
    content = Content(blocks=(look_chart(), euro_chart()))
    write_site(Site(home, ()), {"look.html": content}, folder)
    return folder


def open_look(seen, color_scheme: str = "light") -> Page:
    page = seen.open("look.html")
    wait_for_charts(page)
    return page


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_chart_has_one_french_name_and_no_node_for_a_mark_or_an_axis_label_and_no_axe_violation(
    browser: Browser, look_site: Path, color_scheme: str
) -> None:
    with browsing(browser, look_site, color_scheme=color_scheme, viewport=WIDE) as seen:
        page = open_look(seen)
        figures = page.locator("figure.chart")
        assert figures.count() == 2
        for index, caption in enumerate(CAPTIONS):
            tree = figures.nth(index).aria_snapshot()
            assert tree.splitlines()[0] == f'- figure "{caption}":'
            assert tree.count(caption) == 2
            assert "img" not in tree
        assert page.locator(".chart [title]:not(details)").count() == 0
        assert axe_violations(page) == []


@pytest.mark.parametrize("viewport", [PHONE, WIDE], ids=["phone", "wide"])
def test_each_text_of_a_chart_is_drawn_at_14_px_or_more(
    browser: Browser, look_site: Path, viewport: ViewportSize
) -> None:
    with browsing(browser, look_site, viewport=viewport) as seen:
        page = open_look(seen)
        sizes = page.evaluate(TEXT_SIZES)
        assert len(sizes) > 20
        assert min(sizes) >= 14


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


def test_the_euro_labels_of_the_x_axis_keep_a_gap_at_390_px(
    browser: Browser, look_site: Path
) -> None:
    with browsing(browser, look_site, viewport=PHONE) as seen:
        page = open_look(seen)
        gaps = page.evaluate(LABEL_GAPS)
        assert len(gaps) >= 1
        assert min(gaps) >= 8
