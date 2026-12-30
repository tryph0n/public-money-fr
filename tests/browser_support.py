"""What the browser tests share: the context of the browser, and the checks of a page.

The network block of the tests (`no_network` in `tests/conftest.py`) sees the sockets of Python,
not those of a browser, so the browser tests keep the rule themselves. No server runs: the context
answers each request to the site from the folder of the built site, which is at the base URL
`https://site.test/` (`.test` is reserved, RFC 6761 section 6.2, so no DNS resolves it and a request
that the context misses reaches nothing). The context records each request that the page makes, and
a request to another host is refused and fails the test that asked for it.

A test that asks for the fixture `browser` (`tests/conftest.py`) gets the marker `browser` from the
collection hook there, so `-m 'not browser'` leaves it out.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Browser, BrowserContext, Page, Route

AXE = Path(__file__).resolve().parent / "axe" / "axe.min.js"
BASE_URL = "https://site.test/"


@dataclass
class Browsing:
    """One browser context that records its requests and refuses those to another host."""

    context: BrowserContext
    requests: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def foreign(self) -> list[str]:
        """Each requested URL that is on the network and not on the site."""
        host = urlsplit(BASE_URL).netloc
        return [
            url
            for url in self.requests
            if urlsplit(url).scheme in {"http", "https", "ws", "wss"}
            and urlsplit(url).netloc != host
        ]

    def open(self, path: str) -> Page:
        """Open a page of the site, and record what it logs as an error."""
        page = self.context.new_page()
        page.on("console", lambda m: self.problems.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda error: self.problems.append(str(error)))
        page.goto(BASE_URL + path)
        return page


def answer(folder: Path, route: Route) -> None:
    """Answer a request to the site from `folder` (404 when no file is there), abort any other."""
    url = urlsplit(route.request.url)
    if url.netloc != urlsplit(BASE_URL).netloc:
        route.abort()
        return
    root = folder.resolve()
    file = (root / (url.path.lstrip("/") or "index.html")).resolve()
    if file.is_file() and file.is_relative_to(root):
        route.fulfill(path=file)
    else:
        route.fulfill(status=404, content_type="text/plain", body="not found")


@contextmanager
def browsing(
    browser: Browser, folder: Path, *, color_scheme: str = "light", **options: Any
) -> Iterator[Browsing]:
    """Open a context for the built site in `folder`, at `BASE_URL`; close it at the end.

    A test that adds its own `context.route` runs it before this one: the last route added is the
    first asked. A `download` link to a file of the site does not pass through the route, so its
    download is cancelled here; a download made from a `Blob` works.
    """
    context = browser.new_context(color_scheme=color_scheme, **options)  # type: ignore[arg-type]
    seen = Browsing(context)
    context.on("request", lambda request: seen.requests.append(request.url))
    context.route("http*://**/*", lambda route: answer(folder, route))
    try:
        yield seen
    finally:
        context.close()


def open_folds(page: Page) -> None:
    """Open each fold of the page, as a reader who reads all of it does."""
    page.evaluate("document.querySelectorAll('details').forEach((fold) => { fold.open = true; })")


def set_browser_font(page: Page, size: int) -> None:
    """Set the default font size of the browser, in pixels, as a reader does in its settings.

    It moves `rem` and the `em` of a media query together. A `font-size` on `html` moves only the
    first, and a zoom changes the width of the screen too.
    """
    sizes = {"standard": size, "fixed": size}
    page.context.new_cdp_session(page).send("Page.setFontSizes", {"fontSizes": sizes})


def axe_violations(page: Page) -> list[dict[str, Any]]:
    """Run axe-core on the page, in its present state, and return each violation it finds.

    The rule `target-size` (WCAG 2.2 AA, 2.5.8) is off by default in axe-core 4.14.1, so it is
    turned on here.
    """
    page.add_script_tag(content=AXE.read_text("utf-8"))
    result = page.evaluate(
        "axe.run(document, {rules: {'target-size': {enabled: true}}})"
        ".then(r => r.violations.map(v => ({id: v.id, impact: v.impact,"
        " targets: v.nodes.map(n => n.target.join(' '))})))"
    )
    return list(result)


MARKS = 'svg g.role-mark[class*="marks"] > *'
"""The drawn marks of a chart. Vega names the group of a mark `marks` in a chart of one view, and
`layer_0_marks` or `child_marks` in a layer or a facet."""
SNAPSHOT = f"""
() => [...document.querySelectorAll('.chart')].map((chart) => ({{
  marks: [...chart.querySelectorAll('{MARKS}')].map(
    (mark) => [mark.tagName, mark.getAttribute('d') ?? mark.getAttribute('transform') ?? '',
               mark.getAttribute('fill') ?? '', mark.textContent]),
  texts: [...chart.querySelectorAll('svg text')].map((text) => text.textContent),
}}))
"""


def drawing(page: Page) -> list[dict[str, Any]]:
    """Return, for each chart of the page, its marks (shape, colour, text) and its drawn texts."""
    return list(page.evaluate(SNAPSHOT))


def wait_for_drawing(page: Page, expected: list[dict[str, Any]], *, same: bool = True) -> None:
    """Wait until the drawing of the page is `expected` (or, with `same=False`, is another one).

    The wait runs in the browser, with the time limit of Playwright, so it holds no fixed sleep.
    """
    operator = "===" if same else "!=="
    page.wait_for_function(
        f"(want) => JSON.stringify(({SNAPSHOT})()) {operator} JSON.stringify(want)", arg=expected
    )


def choose_theme(page: Page, name: str) -> None:
    page.locator(".theme-switch label", has_text=name).click()


def said(page: Page) -> list[str]:
    """Return the figures and the sentences of the charts that the reader sees, in their order."""
    return page.locator(".chart-figure:visible, .chart-reading:visible").all_inner_texts()


def wait_for_charts(page: Page) -> None:
    """Wait until each chart has drawn or has shown its sentence of failure.

    A chart is drawn when the reader comes near it, so this scrolls to each one, then to the top.
    """
    for wait in page.locator(".chart-wait").element_handles():
        wait.evaluate("(wait) => wait.closest('.chart').scrollIntoView()")
        page.wait_for_function("(wait) => wait.hidden", arg=wait)
    page.evaluate("scrollTo(0, 0)")


def undrawn_charts(page: Page) -> list[str]:
    """Return the title of each chart that shows no mark, or the sentence of failure.

    A chart with no row or with a field that no row has draws its axes and no mark, and a map whose
    rows have no geometry draws a shape with no outline, all with no sentence and no error (Vega
    only warns). So the page is read for marks that have an outline or a text; a rule is a `<line>`,
    which has neither.
    """
    wait_for_charts(page)
    return list(
        page.evaluate(
            f"""() => [...document.querySelectorAll('.chart')]
              .filter((chart) => !chart.querySelector('.chart-error').hidden
                || ![...chart.querySelectorAll('{MARKS}')].some(
                  (mark) => mark.getAttribute('d') || mark.textContent
                    || ['image', 'line'].includes(mark.tagName)))
              .map((chart) => chart.querySelector('figcaption h3').textContent)"""
        )
    )
