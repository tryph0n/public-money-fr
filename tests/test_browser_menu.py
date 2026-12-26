"""The menu in a browser: the list of a group opens with the keyboard and without a script."""

from collections.abc import Callable
from pathlib import Path

import pytest
from playwright.sync_api import Browser, ViewportSize

from tests.browser_support import axe_violations, browsing

PHONE: ViewportSize = {"width": 390, "height": 844}
WIDE: ViewportSize = {"width": 1280, "height": 800}
OVERFLOW = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def test_the_keyboard_opens_the_group_and_a_page_of_it_on_a_phone_without_javascript(
    browser: Browser, serve_site: Callable[[Path], str], site: Path
) -> None:
    with browsing(browser, serve_site(site), viewport=PHONE, java_script_enabled=False) as seen:
        page = seen.open("index.html")
        menu = page.get_by_role("navigation", name="Menu principal")
        first = menu.get_by_role("link", name="Finances publiques", exact=True)
        assert not first.is_visible()

        menu.locator("summary").focus()
        page.keyboard.press("Enter")
        assert first.is_visible()

        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
        page.wait_for_url("**/depenses.html")


def test_the_title_of_a_page_is_in_the_upper_half_of_the_first_phone_screen(
    browser: Browser, serve_site: Callable[[Path], str], site: Path
) -> None:
    with browsing(browser, serve_site(site), viewport=PHONE) as seen:
        box = seen.open("depenses.html").get_by_role("heading", level=1).bounding_box()
    assert box
    assert box["y"] + box["height"] < PHONE["height"] / 2


@pytest.mark.parametrize("viewport", [PHONE, WIDE], ids=["phone", "wide"])
@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_the_open_menu_has_no_axe_violation_and_fits_the_width_of_the_screen(
    browser: Browser,
    serve_site: Callable[[Path], str],
    site: Path,
    viewport: ViewportSize,
    color_scheme: str,
) -> None:
    with browsing(browser, serve_site(site), color_scheme=color_scheme, viewport=viewport) as seen:
        page = seen.open("depenses.html")
        page.locator(".menu summary").click()
        assert page.get_by_role("link", name="Écarts marquants").is_visible()
        assert page.evaluate(OVERFLOW) == 0
        assert axe_violations(page) == []
