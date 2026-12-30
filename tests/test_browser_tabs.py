"""The header and the tabs in a browser: rows by width, with or without a script."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, ViewportSize

from tests.browser_support import browsing

TABS = """
[...document.querySelectorAll('.tabs a')].map((a) => {
  const style = getComputedStyle(a);
  return {
    size: style.fontSize,
    bottom: Math.round(a.getBoundingClientRect().bottom),
    bottomRadius: style.borderBottomLeftRadius + ' ' + style.borderBottomRightRadius,
    current: a.hasAttribute('aria-current'),
    background: style.backgroundColor,
  };
})
"""


def viewport(width: int) -> ViewportSize:
    return {"width": width, "height": 900}


@pytest.mark.parametrize(
    ("width", "per_row"),
    [
        pytest.param(1280, 8, id="wide-one-row"),
        pytest.param(940, 8, id="first-width-of-one-row"),
        pytest.param(939, 4, id="last-width-of-two-rows"),
        pytest.param(760, 4, id="half-screen-two-rows"),
        pytest.param(560, 4, id="last-width-above-a-phone"),
        pytest.param(390, 2, id="phone-four-rows"),
    ],
)
def test_the_tabs_make_the_rows_of_their_width_with_square_bottom_corners(
    browser: Browser, site: Path, width: int, per_row: int
) -> None:
    with browsing(browser, site, viewport=viewport(width)) as seen:
        page = seen.open("budget-execute.html")
        tabs = page.evaluate(TABS)

    rows = [tab["bottom"] for tab in tabs]
    assert [rows.count(bottom) for bottom in sorted(set(rows))] == [per_row] * (8 // per_row)
    assert {tab["size"] for tab in tabs} == {"15px"}
    assert {tab["bottomRadius"] for tab in tabs} == {"0px 0px"}
    assert [tab["current"] for tab in tabs] == [False] * 6 + [True, False]
    assert len({tab["background"] for tab in tabs}) == 8


def test_the_tabs_and_the_header_links_show_without_javascript_with_one_current_tab(
    browser: Browser, site: Path
) -> None:
    with browsing(browser, site, viewport=viewport(390), java_script_enabled=False) as seen:
        page = seen.open("depenses.html")
        assert page.get_by_role("navigation", name="Pages de Finances publiques").is_visible()
        assert page.get_by_role("navigation", name="Projets").get_by_role("link").count() == 4
        assert page.locator(".tabs a").count() == 8
        assert page.locator(".tabs a[aria-current=page]").count() == 1


def test_the_keyboard_reaches_each_tab_in_order_and_opens_the_page_of_the_tab(
    browser: Browser, site: Path
) -> None:
    with browsing(browser, site, java_script_enabled=False) as seen:
        page = seen.open("recettes-et-solde.html")
        page.locator(".tabs a").first.focus()
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.textContent") == "3Dépenses"
        page.keyboard.press("Enter")
        page.wait_for_url("**/depenses.html")
