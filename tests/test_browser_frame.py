"""Each page of the site in a browser: its frame, and what a reader can read and reach on it.

The readings go over every page at the widths of the design, so a page that breaks one shows here.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page

from tests.browser_support import (
    BASE_URL,
    axe_violations,
    browsing,
    open_folds,
    set_browser_font,
)
from tests.site_support import EXPECTED_PATHS
from web.catalog import SITE
from web.pages.depenses import PAGE as SPENDING
from web.pages.ecarts_marquants import PAGE as GAPS
from web.pages.finances_publiques import PAGE as OVERVIEW

DATA_PAGES = [page.path for project in SITE.projects for page in project.pages]
OTHER_PAGES = [path for path in EXPECTED_PATHS if path not in DATA_PAGES]

FRAME = """
() => {
  const colour = (node) => getComputedStyle(node).backgroundColor;
  const folder = document.querySelector('main .folder');
  if (!folder) {
    return { tabs: document.querySelectorAll('.tabs a').length };
  }
  const behind = (node) => {
    while (colour(node) === 'rgba(0, 0, 0, 0)') node = node.parentElement;
    return node;
  };
  const probe = folder.appendChild(document.createElement('i'));
  probe.style.color = 'var(--on-folder)';
  const allowed = getComputedStyle(probe).color;
  probe.remove();
  const folders = [...document.querySelectorAll('main :is(.folder, .folder-body, .folder-tab)')];
  const onFolder = folders.flatMap((each) => [each, ...each.querySelectorAll('*')])
    .filter((node) => folders.includes(behind(node)));
  return {
    sameColourAsTheTab: colour(folder) === colour(document.querySelector('.tabs [aria-current]')),
    title: behind(document.querySelector('h1')) === folder,
    wrongText: onFolder.filter((node) => getComputedStyle(node).color !== allowed)
      .map((node) => node.outerHTML),
    controlsAndDrawings: onFolder.filter((node) => node.matches(
      'button, input, select, textarea, svg, canvas, table')).map((node) => node.outerHTML),
  };
}
"""
"""What lies on the folder of a page with no sheet between: only its title, its question and its
contents, in the one text colour that a folder takes. The same holds for the folder of the next
page."""


LAYOUT = r"""
() => {
  const screen = document.documentElement.clientWidth;
  const problems = [];
  const over = document.documentElement.scrollWidth - screen;
  if (over > 0) problems.push(`the page scrolls sideways by ${over}px`);

  const skipped = 'svg, script, .visually-hidden, .skip-link, .table-scroll';
  const boxOf = (node) => {
    for (; node !== document.body; node = node.parentElement) {
      const style = getComputedStyle(node);
      if (style.backgroundColor !== 'rgba(0, 0, 0, 0)' || parseFloat(style.borderLeftWidth) > 0
          || style.overflowX !== 'visible') return node.getBoundingClientRect();
    }
    return { left: 0, right: screen, top: -Infinity, bottom: Infinity };
  };
  const lines = [];
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const node = texts.currentNode;
    const text = node.data.trim();
    const parent = node.parentElement;
    if (!text || parent.closest(skipped)
        || !parent.checkVisibility({ visibilityProperty: true })) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const box = boxOf(parent);
    for (const line of range.getClientRects()) {
      if (line.left < box.left - 0.5 || line.right > box.right + 0.5
          || line.top < box.top - 2 || line.bottom > box.bottom + 2) {
        problems.push(`leaves its box: ${text}`);
      }
      lines.push({ node, text, line });
    }
  }

  lines.sort((a, b) => a.line.top - b.line.top);
  lines.forEach((a, index) => {
    for (const b of lines.slice(index + 1)) {
      if (b.line.top >= a.line.bottom) break;
      const across = Math.min(a.line.right, b.line.right) - Math.max(a.line.left, b.line.left);
      const down = Math.min(a.line.bottom, b.line.bottom) - b.line.top;
      if (a.node !== b.node && across > 1 && down > a.line.height / 3) {
        problems.push(`covers: ${a.text} | ${b.text}`);
      }
    }
  });
  return problems;
}
"""
"""Each text that leaves its box or covers another text. The box of a text is the nearest element
around it with a colour, a border or a scroll of its own, else the screen. The boxes of two lines
overlap a little when the lines are close, so only a third of a line counts. A table scrolls in its
own box, and the texts of a drawing have a size of their own: both stay out."""

SPACING = """
* { line-height: 1.5 !important; letter-spacing: 0.12em !important; }
* { word-spacing: 0.16em !important; }
p { margin-bottom: 2em !important; }
"""
"""The spacing that a reader may set (WCAG 2.2, 1.4.12)."""

FOCUS = """
() => {
  const problems = [];
  const controls = [...document.querySelectorAll(
    'a[href], button, input, select, summary, [tabindex="0"]')]
    .filter((node) => node.checkVisibility({ visibilityProperty: true }) && !node.disabled);
  for (const control of controls) {
    control.focus({ focusVisible: true });
    const name = control.outerHTML.slice(0, 100);
    const shown = control.matches('[type=radio]') ? control.nextElementSibling : control;
    const style = getComputedStyle(shown);
    const target = (control.closest('label') ?? control).getBoundingClientRect();
    if (style.display !== 'inline' && Math.min(target.width, target.height) < 23.9) {
      problems.push(`under 24px: ${name}`);
    }
    if (style.outlineStyle !== 'solid' || style.outlineWidth !== '3px') {
      problems.push(`no ring of 3px: ${name}`);
    }
    const around = Math.max(0, 3 + parseFloat(style.outlineOffset));
    const clips = [document.documentElement];
    for (let node = shown.parentElement; node !== document.body; node = node.parentElement) {
      if (getComputedStyle(node).overflowX !== 'visible') clips.push(node);
    }
    for (const line of shown.getClientRects()) {
      for (const clip of clips) {
        const box = clip.getBoundingClientRect();
        if (line.left - around < box.left - 0.5 || line.right + around > box.right + 0.5
            || line.top - around < box.top - 0.5 || line.bottom + around > box.bottom + 0.5) {
          problems.push(`ring cut: ${name}`);
        }
      }
    }
  }
  return problems;
}
"""
"""Each control that is too small, or whose focus ring is thin or cut by the page or by a box that
hides what leaves it. A link in a line of text has the height of its line (WCAG 2.2, 2.5.8,
« Inline »)."""


def measured(
    browser: Browser,
    site: Path,
    paths: list[str],
    read: Callable[[Page], Any],
    font: int = 16,
    folds_open: bool = True,
    **options: Any,
) -> dict[str, Any]:
    """Return what `read` finds on each page, by the path of the page."""
    with browsing(browser, site, **options) as seen:
        page = seen.open(paths[0])
        set_browser_font(page, font)
        found = {}
        for path in paths:
            page.goto(BASE_URL + path)
            if folds_open:
                open_folds(page)
            found[path] = read(page)
        return found


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_page_of_a_project_is_a_folder_in_the_colour_of_its_tab_with_only_its_text_on_it(
    browser: Browser, site: Path, color_scheme: str
) -> None:
    folder = {"sameColourAsTheTab": True, "title": True, "wrongText": [], "controlsAndDrawings": []}
    expected = dict.fromkeys(DATA_PAGES, folder) | dict.fromkeys(OTHER_PAGES, {"tabs": 0})

    found = measured(
        browser, site, EXPECTED_PATHS, lambda page: page.evaluate(FRAME), color_scheme=color_scheme
    )

    assert found == expected


@pytest.mark.parametrize(
    ("width", "font"),
    [(1440, 16), (960, 16), (840, 16), (760, 16), (605, 16), (430, 16), (390, 16), (960, 32)],
)
def test_the_title_is_at_the_same_height_on_each_page_of_a_project(
    browser: Browser, site: Path, width: int, font: int
) -> None:
    found = measured(
        browser,
        site,
        DATA_PAGES,
        lambda page: page.locator("h1").evaluate("(title) => title.getBoundingClientRect().top"),
        font=font,
        viewport={"width": width, "height": 900},
    )

    assert max(found.values()) - min(found.values()) < 0.5, found


@pytest.mark.parametrize(
    ("width", "height", "limit"),
    [
        pytest.param(390, 844, 800, id="phone"),
        pytest.param(760, 900, 600, id="tabs-on-two-rows"),
        pytest.param(960, 900, 600, id="tabs-on-one-row"),
        pytest.param(1440, 900, 600, id="wide"),
    ],
)
def test_the_first_drawing_starts_in_the_first_screen_on_the_home_page_and_each_page_of_charts(
    browser: Browser, site: Path, width: int, height: int, limit: int
) -> None:
    def top_of_the_first_drawing(page: Page) -> float:
        drawing = page.locator(".small-chart svg, .chart-view").first
        return drawing.evaluate("(node) => node.getBoundingClientRect().top + scrollY")

    found = measured(
        browser,
        site,
        ["index.html", *(path for path in DATA_PAGES if path != GAPS.path)],
        top_of_the_first_drawing,
        folds_open=False,
        viewport={"width": width, "height": height},
    )

    assert {path: top for path, top in found.items() if top > limit} == {}


def test_the_two_longest_pages_stay_within_their_height_on_a_wide_screen_with_folds_closed(
    browser: Browser, site: Path
) -> None:
    limits = {SPENDING.path: 6000, GAPS.path: 6500}

    found = measured(
        browser,
        site,
        list(limits),
        lambda page: page.evaluate("document.documentElement.scrollHeight"),
        folds_open=False,
        viewport={"width": 1440, "height": 900},
    )

    assert {path: height for path, height in found.items() if height > limits[path]} == {}


def test_the_drawings_of_a_row_start_at_one_height_when_their_captions_differ(
    browser: Browser, site: Path
) -> None:
    tops = "(all) => all.map((node) => Math.round(node.getBoundingClientRect().top))"
    with browsing(browser, site, viewport={"width": 760, "height": 900}) as seen:
        row = seen.open(OVERVIEW.path).locator(".chart-row")
        ends = row.locator("figcaption > :last-child").evaluate_all(
            "(all) => all.map((node) => Math.round(node.getBoundingClientRect().bottom))"
        )

        drawings = row.locator(".chart-place").evaluate_all(tops)

    assert len(set(ends)) > 1
    assert len(drawings) == 3
    assert len(set(drawings)) == 1


CUT_VERBS = """(titles) => titles.flatMap((title) => {
    const walker = document.createTreeWalker(title, NodeFilter.SHOW_TEXT);
    const cut = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        for (const verb of node.data.matchAll(/\\S+-(?:t-)?(?:ils?|elles?|on)(?!\\S)/g)) {
            const range = document.createRange();
            range.setStart(node, verb.index);
            range.setEnd(node, verb.index + verb[0].length);
            if (range.getClientRects().length > 1) cut.push(`${innerWidth} px: ${verb[0]}`);
        }
    }
    return cut;
})"""


def test_no_line_of_a_title_ends_inside_a_verb_and_its_pronoun(
    browser: Browser, site: Path
) -> None:
    cut = []
    with browsing(browser, site) as seen:
        page = seen.open(DATA_PAGES[0])
        for path in DATA_PAGES:
            page.goto(BASE_URL + path)
            for width in range(320, 480, 10):
                page.set_viewport_size({"width": width, "height": 900})
                cut += page.locator("h1, h2, h3").evaluate_all(CUT_VERBS)

    assert cut == []


@pytest.mark.parametrize(
    ("font", "css", "script", "widths"),
    [
        pytest.param(16, None, True, [320, 390, 560, 760, 940, 960, 1180, 1440], id="as-sent"),
        pytest.param(16, None, False, [390, 1440], id="no-script"),
        pytest.param(32, None, True, [390, 760, 1440], id="browser-font-at-200-percent"),
        pytest.param(16, SPACING, True, [320, 390, 560, 760, 960, 1440], id="text-spacing"),
    ],
)
def test_no_page_scrolls_sideways_and_no_text_leaves_its_box_or_covers_another(
    browser: Browser, site: Path, font: int, css: str | None, script: bool, widths: list[int]
) -> None:
    found = {}
    with browsing(browser, site, java_script_enabled=script) as seen:
        page = seen.open(EXPECTED_PATHS[0])
        set_browser_font(page, font)
        for path in EXPECTED_PATHS:
            page.goto(BASE_URL + path)
            if css:
                page.add_style_tag(content=css)
            open_folds(page)
            for width in widths:
                page.set_viewport_size({"width": width, "height": 900})
                found[path, width] = page.evaluate(LAYOUT)

    assert {place: problems for place, problems in found.items() if problems} == {}


def test_the_reading_of_the_layout_reports_each_fault_of_a_page_that_has_them(
    browser: Browser, tmp_path: Path
) -> None:
    (tmp_path / "bad.html").write_text(
        "<!DOCTYPE html><body style='margin: 0'>"
        "<p style='width: 4rem; background: silver; white-space: nowrap'>Un nom trop long</p>"
        "<p>Dessous</p><p style='margin-top: -2rem'>Dessus</p>"
        "<div style='width: 100vw; height: 1px; padding-left: 7px'></div>",
        encoding="utf-8",
    )
    with browsing(browser, tmp_path) as seen:
        found = seen.open("bad.html").evaluate(LAYOUT)

    assert found == [
        "the page scrolls sideways by 7px",
        "leaves its box: Un nom trop long",
        "covers: Dessous | Dessus",
    ]


@pytest.mark.parametrize("width", [1440, 390])
def test_each_control_is_at_least_24px_and_shows_its_whole_focus_ring(
    browser: Browser, site: Path, width: int
) -> None:
    found = measured(
        browser,
        site,
        EXPECTED_PATHS,
        lambda page: page.evaluate(FOCUS),
        viewport={"width": width, "height": 900},
    )

    assert found == dict.fromkeys(EXPECTED_PATHS, [])


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_a_page_has_no_axe_violation_on_a_phone(
    browser: Browser, site: Path, color_scheme: str
) -> None:
    viewport = {"width": 390, "height": 844}
    found = measured(
        browser, site, EXPECTED_PATHS, axe_violations, color_scheme=color_scheme, viewport=viewport
    )

    assert found == dict.fromkeys(EXPECTED_PATHS, [])


@pytest.mark.parametrize(
    ("width", "closed"), [pytest.param(559, True, id="phone"), pytest.param(560, False, id="wide")]
)
def test_the_contents_are_a_closed_fold_on_a_phone_and_links_on_a_wider_screen_with_no_script(
    browser: Browser, site: Path, width: int, closed: bool
) -> None:
    viewport = {"width": width, "height": 900}
    with browsing(browser, site, viewport=viewport, java_script_enabled=False) as seen:
        contents = seen.open("depenses.html").get_by_role("navigation", name="Sur cette page")
        fold, link = contents.get_by_text("Sur cette page"), contents.get_by_role("link").first
        assert (fold.is_visible(), link.is_visible()) == (closed, not closed)

        if closed:
            fold.click()
        assert link.is_visible()


def test_on_paper_the_contents_and_the_next_folder_go(browser: Browser, site: Path) -> None:
    with browsing(browser, site, viewport={"width": 1280, "height": 900}) as seen:
        page = seen.open("depenses.html")
        assert page.locator(".contents").is_visible()

        page.emulate_media(media="print")

        assert not page.locator(".contents").is_visible()
        assert not page.locator(".next-folder").is_visible()
