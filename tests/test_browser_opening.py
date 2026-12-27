"""The opening of a data page in a browser: the first screen of a phone, and the margin column."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import axe_violations, browsing, wait_for_charts
from tests.opening_support import write_opening_site


@pytest.fixture(scope="module")
def opening_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_opening_site(tmp_path_factory.mktemp("opening"))


def box(page: Page, selector: str) -> dict[str, float]:
    found = page.locator(selector).first.bounding_box()
    assert found is not None
    return found


def test_a_phone_shows_a_key_figure_and_its_sentence_under_the_question_on_one_line_each(
    browser: Browser, opening_site: Path
) -> None:
    with browsing(browser, opening_site, viewport={"width": 390, "height": 844}) as seen:
        page = seen.open("index.html")

        assert box(page, ".question")["y"] < box(page, ".key-points")["y"]
        for selector in (".figure-value", ".figure-sentence"):
            shown = box(page, selector)
            assert shown["y"] + shown["height"] <= 844
        for value in page.locator(".figure-value").all():
            lines = value.evaluate(
                "(e) => Math.round(e.getBoundingClientRect().height / parseFloat("
                "getComputedStyle(e).lineHeight))"
            )
            assert lines == 1
        assert page.evaluate("document.documentElement.scrollWidth") == 390
        assert box(page, ".margin")["y"] > box(page, ".key-figures")["y"]


def test_a_screen_narrower_than_20rem_breaks_a_key_figure_rather_than_scroll_sideways(
    browser: Browser, opening_site: Path
) -> None:
    # A reader at 200 % text has fewer rem than a phone has px; the media query counts the
    # browser's rem, so a 300 px screen stands for 390 px at that size.
    with browsing(browser, opening_site, viewport={"width": 300, "height": 844}) as seen:
        page = seen.open("index.html")
        page.add_style_tag(content="html { font-size: 200%; }")

        assert page.evaluate("document.documentElement.scrollWidth") == 300
        for value in page.locator(".figure-value").all():
            shown = value.bounding_box()
            assert shown is not None
            assert shown["x"] + shown["width"] <= 300


def test_a_wide_screen_sets_the_margin_column_at_the_right_of_the_lead_and_keeps_charts_whole(
    browser: Browser, opening_site: Path
) -> None:
    with browsing(browser, opening_site, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("index.html")

        lead, margin = box(page, ".lead"), box(page, ".margin")
        assert margin["x"] >= lead["x"] + lead["width"]
        assert margin["y"] < lead["y"] + lead["height"]
        assert page.locator(".margin dt").all_inner_texts() == ["Dernière année", "Source"]
        assert page.locator(".margin nav a").count() == 3
        frame = box(page, "main")
        chart = box(page, ".chart")
        assert chart["x"] == frame["x"]
        assert chart["x"] + chart["width"] == pytest.approx(margin["x"] + margin["width"], abs=1)
        assert chart["y"] > max(lead["y"] + lead["height"], margin["y"] + margin["height"])


def test_on_paper_the_facts_stay_and_the_contents_go(browser: Browser, opening_site: Path) -> None:
    with browsing(browser, opening_site, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("index.html")
        page.emulate_media(media="print")

        assert page.locator(".facts").is_visible()
        assert not page.locator(".contents").is_visible()
        assert box(page, ".facts")["x"] == box(page, ".lead")["x"]


@pytest.mark.parametrize(
    ("width", "scheme", "scale"),
    [(390, "light", 1.5), (390, "dark", 1.25), (1280, "light", 1.25), (1280, "dark", 1.5)],
)
def test_the_opening_has_no_axe_violation_at_the_widths_themes_and_scales_of_a_reader(
    browser: Browser, opening_site: Path, width: int, scheme: str, scale: float
) -> None:
    with browsing(
        browser,
        opening_site,
        color_scheme=scheme,
        device_scale_factor=scale,
        viewport={"width": width, "height": 844},
    ) as seen:
        page = seen.open("index.html")
        wait_for_charts(page)

        assert axe_violations(page) == []
