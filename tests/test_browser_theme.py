"""The theme switch in a browser: axe-core in the four states, the stored choice, two tabs."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, Route

from tests.browser_support import axe_violations, browsing
from web.catalog import PAGES
from web.theme import THEME_KEY

PATHS = [page.path for page in PAGES]
SURFACE = "getComputedStyle(document.body).backgroundColor"
THEME = "document.documentElement.dataset.theme ?? null"


def choose_theme(page: Page, name: str) -> None:
    page.locator(".theme-switch label", has_text=name).click()


@pytest.mark.parametrize("path", PATHS)
def test_a_page_has_no_axe_violation_in_the_four_states_of_the_theme_switch(
    browser: Browser, serve_site: Callable[[Path], str], site: Path, path: str
) -> None:
    with browsing(browser, serve_site(site), color_scheme="light") as seen:
        page = seen.open(path)
        light = page.evaluate(SURFACE)
        violations = {"system light": axe_violations(page)}

        page.emulate_media(color_scheme="dark")
        dark = page.evaluate(SURFACE)
        violations["system dark"] = axe_violations(page)

        choose_theme(page, "Clair")
        assert page.evaluate(SURFACE) == light
        violations["stored Clair on a dark system"] = axe_violations(page)

        page.emulate_media(color_scheme="light")
        choose_theme(page, "Sombre")
        assert page.evaluate(SURFACE) == dark
        violations["stored Sombre on a light system"] = axe_violations(page)

    assert light != dark
    assert {state: found for state, found in violations.items() if found} == {}
    assert seen.foreign == []


@pytest.mark.parametrize(
    ("body", "violation"),
    [
        pytest.param(
            '<img src="x.png">',
            {"id": "image-alt", "impact": "critical", "targets": ["img"]},
            id="rule-on-by-default",
        ),
        pytest.param(
            '<style>button {all: unset}</style><button id="a">a</button><button id="b">b</button>',
            {"id": "target-size", "impact": "serious", "targets": ["#a", "#b"]},
            id="target-size-turned-on-here",
        ),
    ],
)
def test_axe_reports_a_violation_of_a_page_that_has_one(
    browser: Browser,
    serve_site: Callable[[Path], str],
    tmp_path: Path,
    body: str,
    violation: dict[str, Any],
) -> None:
    (tmp_path / "bad.html").write_text(
        f'<!DOCTYPE html><html lang="fr"><title>Page</title><main>{body}</main>', encoding="utf-8"
    )
    with browsing(browser, serve_site(tmp_path)) as seen:
        found = axe_violations(seen.open("bad.html"))
    assert violation in found


WATCH_THEME = """
new MutationObserver((records, observer) => {
  window.themeWhenSet = {theme: document.documentElement.dataset.theme,
                         bodyParsed: document.body !== null};
  observer.disconnect();
}).observe(document, {subtree: true, attributes: true, attributeFilter: ['data-theme']});
"""


def without_inline_script(route: Route) -> None:
    """Serve the page without its first inline script; fail when the page has none."""
    response = route.fetch()
    before, opening, rest = response.text().partition("<script>")
    _, closing, after = rest.partition("</script>")
    assert opening and closing, "the page has no inline script to cut out"
    route.fulfill(response=response, body=before + after)


def theme_when_first_set(
    browser: Browser, base_url: str, *, keep_inline_script: bool
) -> dict[str, Any] | None:
    """Open the home page with a stored 'dark', `theme.js` blocked, and say when the theme was set.

    Returns the theme and whether the `<body>` was parsed when the attribute `data-theme` was
    first set, or None when nothing set it.
    """
    stored = {
        "origin": base_url.rstrip("/"),
        "localStorage": [{"name": THEME_KEY, "value": "dark"}],
    }
    with browsing(
        browser,
        base_url,
        color_scheme="light",
        storage_state={"cookies": [], "origins": [stored]},
    ) as seen:
        seen.context.add_init_script(WATCH_THEME)
        seen.context.route("**/theme.js", lambda route: route.abort())
        if not keep_inline_script:
            seen.context.route("**/index.html", without_inline_script)
        page = seen.open("index.html")
        return page.evaluate("window.themeWhenSet ?? null")  # type: ignore[no-any-return]


def test_a_stored_choice_applies_before_the_body_is_parsed_without_theme_js(
    browser: Browser, serve_site: Callable[[Path], str], site: Path
) -> None:
    when = theme_when_first_set(browser, serve_site(site), keep_inline_script=True)
    assert when == {"theme": "dark", "bodyParsed": False}


def test_the_check_of_the_stored_choice_fails_when_the_inline_script_of_the_head_is_removed(
    browser: Browser, serve_site: Callable[[Path], str], site: Path
) -> None:
    assert theme_when_first_set(browser, serve_site(site), keep_inline_script=False) is None


def test_a_choice_made_in_one_tab_reaches_a_second_tab_and_the_system_choice_undoes_it(
    browser: Browser, serve_site: Callable[[Path], str], site: Path
) -> None:
    with browsing(browser, serve_site(site)) as seen:
        first, second = seen.open("index.html"), seen.open("securite.html")
        start = second.evaluate(SURFACE)

        choose_theme(first, "Sombre")
        second.wait_for_function("document.documentElement.dataset.theme === 'dark'")
        assert second.is_checked("input[value=dark]")
        dark = second.evaluate(SURFACE)

        choose_theme(first, "Système")
        second.wait_for_function("document.documentElement.dataset.theme === undefined")
        assert second.is_checked("input[value=system]")
        assert second.evaluate(SURFACE) == start
    assert dark != start
