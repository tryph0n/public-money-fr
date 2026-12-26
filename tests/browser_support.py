"""What the browser tests share: the server of a built site, the browser, and the checks of a page.

The network block of the tests (`no_network` in `tests/conftest.py`) sees the sockets of Python,
not those of a browser, so the browser tests keep the rule themselves: a site is served on
127.0.0.1, the context of the browser records each request that the page makes, and a request to
another host is refused and fails the test that asked for it.

A test that asks for the fixture `browser` or `serve_site` (`tests/conftest.py`) gets the marker
`browser` from the collection hook there, so `-m 'not browser'` leaves it out.
"""

import functools
import http.server
import socketserver
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import Browser, BrowserContext, Page, Route

AXE = Path(__file__).resolve().parent / "axe" / "axe.min.js"
LOOPBACK = "127.0.0.1"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return None


class SiteServer(http.server.ThreadingHTTPServer):
    """Serve a folder on a free port of 127.0.0.1, with no reverse lookup of the address."""

    daemon_threads = True

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = LOOPBACK, self.server_address[1]

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Drop the error of a connection that the browser closed (a request that it aborted)."""
        return None


@contextmanager
def serve(folder: Path) -> Iterator[str]:
    """Serve `folder` on 127.0.0.1 and give its base URL, with a final slash."""
    handler = functools.partial(QuietHandler, directory=str(folder))
    server = SiteServer((LOOPBACK, 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{LOOPBACK}:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@dataclass
class Browsing:
    """One browser context that records its requests and refuses those to another host."""

    context: BrowserContext
    base_url: str
    requests: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def foreign(self) -> list[str]:
        """Each requested URL that is on the network and not on the served site."""
        host = urlsplit(self.base_url).netloc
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
        page.goto(self.base_url + path)
        return page


def refuse_foreign(base_url: str, route: Route) -> None:
    if urlsplit(route.request.url).netloc == urlsplit(base_url).netloc:
        route.fallback()
    else:
        route.abort()


@contextmanager
def browsing(
    browser: Browser, base_url: str, *, color_scheme: str = "light", **options: Any
) -> Iterator[Browsing]:
    """Open a context for a site served at `base_url`; close it at the end."""
    context = browser.new_context(color_scheme=color_scheme, **options)  # type: ignore[arg-type]
    seen = Browsing(context, base_url)
    context.on("request", lambda request: seen.requests.append(request.url))
    context.route("http*://**/*", lambda route: refuse_foreign(base_url, route))
    try:
        yield seen
    finally:
        context.close()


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


SNAPSHOT = """
() => [...document.querySelectorAll('.chart')].map((chart) => ({
  marks: [...chart.querySelectorAll('svg g.role-mark.marks > *')].map(
    (mark) => [mark.tagName, mark.getAttribute('d') ?? mark.getAttribute('transform') ?? '',
               mark.getAttribute('fill') ?? '', mark.textContent]),
  texts: [...chart.querySelectorAll('svg text')].map((text) => text.textContent),
}))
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


def wait_for_charts(page: Page) -> None:
    """Wait until each chart has drawn or has shown its sentence of failure."""
    page.wait_for_function(
        "[...document.querySelectorAll('.chart-wait')].every((wait) => wait.hidden)"
    )


def undrawn_charts(page: Page) -> list[str]:
    """Return the caption of each chart that shows no mark, or the sentence of failure.

    A chart with no row or with a field that no row has draws its axes and no mark, and a map whose
    rows have no geometry draws a shape with no outline, all with no sentence and no error (Vega
    only warns). So the page is read for marks that have an outline or a text.
    """
    wait_for_charts(page)
    return list(
        page.evaluate(
            """() => [...document.querySelectorAll('.chart')]
              .filter((chart) => !chart.querySelector('.chart-error').hidden
                || ![...chart.querySelectorAll('svg g.role-mark.marks > *')].some(
                  (mark) => mark.getAttribute('d') || mark.textContent
                    || mark.tagName === 'image'))
              .map((chart) => chart.querySelector('figcaption').textContent)"""
        )
    )
