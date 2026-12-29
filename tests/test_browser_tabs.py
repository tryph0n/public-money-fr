"""The header and the tabs in a browser: rows by width, no cut name, with or without a script."""

from pathlib import Path

import pytest
from playwright.sync_api import Browser, ViewportSize

from tests.browser_support import axe_violations, browsing

OVERFLOW = "document.documentElement.scrollWidth - document.documentElement.clientWidth"

TABS = """
[...document.querySelectorAll('.tabs a')].map((a) => {
  const box = a.getBoundingClientRect();
  const name = a.lastElementChild.getBoundingClientRect();
  const style = getComputedStyle(a);
  const column = a.closest('ol').getBoundingClientRect();
  return {
    inColumn: box.left >= column.left - 0.5 && box.right <= column.right + 0.5,
    size: style.fontSize,
    top: Math.round(box.top),
    fits: a.scrollWidth <= a.clientWidth && name.right <= box.right && name.bottom <= box.bottom,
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
def test_the_tabs_make_the_rows_of_their_width_with_no_cut_name_and_square_bottom_corners(
    browser: Browser, site: Path, width: int, per_row: int
) -> None:
    with browsing(browser, site, viewport=viewport(width)) as seen:
        page = seen.open("budget-execute.html")
        tabs = page.evaluate(TABS)
        assert page.evaluate(OVERFLOW) == 0

    rows = [tab["top"] for tab in tabs]
    assert [rows.count(top) for top in sorted(set(rows))] == [per_row] * (8 // per_row)
    assert all(tab["fits"] for tab in tabs)
    assert all(tab["inColumn"] for tab in tabs)
    assert {tab["size"] for tab in tabs} == {"15px"}
    assert {tab["bottomRadius"] for tab in tabs} == {"0px 0px"}
    assert [tab["current"] for tab in tabs] == [False] * 6 + [True, False]
    assert len({tab["background"] for tab in tabs}) == 8


@pytest.mark.parametrize("width", [1280, 760, 390])
@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_the_header_and_the_tabs_have_no_axe_violation_and_fit_the_screen(
    browser: Browser, site: Path, width: int, color_scheme: str
) -> None:
    with browsing(browser, site, color_scheme=color_scheme, viewport=viewport(width)) as seen:
        page = seen.open("depenses.html")
        assert page.evaluate(OVERFLOW) == 0
        assert axe_violations(page) == []


def test_the_tabs_and_the_header_links_show_without_javascript_with_one_current_tab(
    browser: Browser, site: Path
) -> None:
    with browsing(browser, site, viewport=viewport(390), java_script_enabled=False) as seen:
        page = seen.open("depenses.html")
        assert page.get_by_role("navigation", name="Pages de Finances publiques").is_visible()
        assert page.get_by_role("navigation", name="Projets").get_by_role("link").count() == 4
        assert page.locator(".tabs a").count() == 8
        assert page.locator(".tabs a[aria-current=page]").count() == 1
        assert page.evaluate(OVERFLOW) == 0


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
