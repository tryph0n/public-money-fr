"""The texts in the drawings of the built pages, and the names of their links and buttons."""

from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser

from tests.browser_support import BASE_URL, browsing, open_folds, set_browser_font, wait_for_charts
from web.catalog import SITE

DRAWN_TEXTS = """
() => [...document.querySelectorAll('.chart')].map((chart) => {
  const drawing = chart.querySelector('.chart-view svg').getBoundingClientRect();
  const every = [...chart.querySelectorAll('.chart-view svg text')]
    .filter((text) => text.textContent.trim() && getComputedStyle(text).opacity !== '0');
  const halos = every.filter((text) => text.getAttribute('stroke')).map((text) => text.textContent);
  const texts = every.filter((text) => !text.getAttribute('stroke')).map((text) => ({
    words: text.textContent,
    size: parseFloat(getComputedStyle(text).fontSize),
    box: text.getBoundingClientRect(),
  }));
  const drawn = (selector) => [...chart.querySelectorAll(`.chart-view svg ${selector}`)]
    .filter((mark) => getComputedStyle(mark).opacity !== '0');
  const boxes = (selector) => drawn(selector).map((mark) => mark.getBoundingClientRect());
  const points = drawn('.mark-line path').flatMap((path) => {
    const toScreen = path.getScreenCTM();
    return Array.from({ length: Math.ceil(path.getTotalLength() / 2) }, (_, step) =>
      path.getPointAtLength(2 * step).matrixTransform(toScreen))
      .map(({ x, y }) => ({ left: x, right: x, top: y, bottom: y }));
  });
  const marks = [
    ['a bar', boxes('.mark-rect.role-mark path')],
    ['a line', [...points, ...boxes('.mark-rule.role-mark line')]],
  ];
  const faults = texts
    .filter(({ box }) => box.left < drawing.left - 1 || box.right > drawing.right + 1
      || box.top < drawing.top - 1 || box.bottom > drawing.bottom + 1)
    .map(({ words }) => `cut: ${words}`);
  texts.forEach((a, index) => {
    for (const b of texts.slice(index + 1)) {
      const across = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
      const down = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
      if (across > 1 && down > 0.45 * Math.min(a.box.height, b.box.height)) {
        faults.push(`covers: ${a.words} | ${b.words}`);
      }
    }
  });
  for (const { words, box } of texts) {
    const [top, bottom] = [box.top + 0.25 * box.height, box.bottom - 0.25 * box.height];
    for (const [name, places] of marks) {
      if (!(name === 'a line' && halos.includes(words)) && places.some((mark) =>
        mark.left < box.right - 1 && mark.right > box.left + 1
          && mark.top < bottom && mark.bottom > top)) {
        faults.push(`on ${name}: ${words}`);
      }
    }
  }
  return {
    title: chart.querySelector('h3').textContent,
    smallest: Math.min(...texts.map(({ size }) => size)),
    faults,
  };
})
"""
"""The smallest text of each drawing, and its texts that the drawing cuts, that cover another or
that lie on a bar or a line. The box of a text is higher than its letters, so two lines set close
share a part of their boxes, and a text lies on a mark only when the middle half of its box does. A
text with a halo, drawn first with an outline, may cross a line."""

TARGETS = """
() => [...document.querySelectorAll('a[href], button, summary')]
  .filter((node) => node.checkVisibility({ visibilityProperty: true }))
  .map((node) => [
    (node.getAttribute('aria-label') ?? node.textContent).replace(/\\s+/g, ' ').trim(),
    node.closest('.vega-embed') ? node.closest('.chart').id
      : node.getAttribute('href') ?? node.closest('[data-download]')?.dataset.download
        ?? [...document.querySelectorAll('button, summary')].indexOf(node).toString(),
  ])
"""
"""The name of each link and button that shows, with where it leads: an address, a file, the chart
whose drawing it saves, or itself."""

KEEP_THEIR_TEXT = {
    "D’où vient l’argent du budget général de l’État et où il va, en une année",
    "Dette de l’État et des ODAC au sens de Maastricht",
    "Solde public des trois sous-secteurs",
    "Écart des ETPT exécutés aux emplois votés, par mission",
}
"""The charts of the limit, with the reason of each in `docs/site_design.md`: a larger text would
cut or cover their names."""

ON_THEIR_MARKS = {
    "Dette publique au sens de Maastricht",
    "Écart entre le solde primaire et celui qui stabiliserait la dette",
    "Solde de l’État et des ODAC",
    "Solde public de chaque année, négatif pour un déficit",
}
"""The charts whose page still places a name on its marks."""


def chart_pages(site: Path) -> list[str]:
    return [p.path for p in SITE.pages if "chart sheet" in (site / p.path).read_text("utf-8")]


@pytest.mark.parametrize("width", [390, 1440])
def test_a_larger_browser_font_gives_a_larger_text_in_the_charts_and_no_label_cut_or_covered(
    browser: Browser, site: Path, width: int
) -> None:
    drawn: list[dict[str, Any]] = []
    with browsing(browser, site, viewport={"width": width, "height": 900}) as seen:
        page = seen.open("index.html")
        set_browser_font(page, 32)
        for path in chart_pages(site):
            page.goto(BASE_URL + path)
            wait_for_charts(page)
            drawn += page.evaluate(DRAWN_TEXTS)

    faults = {chart["title"]: chart["faults"] for chart in drawn if chart["faults"]}
    assert {title: found for title, found in faults.items() if title not in ON_THEIR_MARKS} == {}
    assert {chart["title"] for chart in drawn if chart["smallest"] < 21.9} == KEEP_THEIR_TEXT


def test_the_reading_of_a_drawing_reports_a_text_that_is_cut_or_lies_on_a_text_or_a_mark(
    browser: Browser, tmp_path: Path
) -> None:
    (tmp_path / "bad.html").write_text(
        "<!DOCTYPE html><meta charset='utf-8'><div class='chart'><h3>Dette</h3>"
        "<div class='chart-view'><svg width='200' height='199' font-size='15'>"
        "<text y='30'>Seuil</text><text x='9' y='32'>État</text>"
        "<text x='190' y='80'>ODAC</text>"
        "<g class='mark-rect role-mark'><path d='M0,90h40v40h-40Z'/></g><text y='110'>Voté</text>"
        "<g class='mark-line'><path d='M100,90L180,130' stroke='red' fill='none'/></g>"
        "<text x='120' y='116'>2,4</text>"
        "<g class='mark-rule role-mark'><line x1='110' y1='140' x2='110' y2='199' stroke='red'/>"
        "</g><text x='100' y='160' stroke='white'>7,1</text><text x='100' y='160'>7,1</text>"
        "</svg></div></div>",
        encoding="utf-8",
    )
    with browsing(browser, tmp_path) as seen:
        found = seen.open("bad.html").evaluate(DRAWN_TEXTS)

    faults = ["cut: ODAC", "covers: Seuil | État", "on a bar: Voté", "on a line: 2,4"]
    assert found == [{"title": "Dette", "smallest": 15, "faults": faults}]


def test_no_two_links_or_buttons_of_a_page_have_one_name_and_two_targets(
    browser: Browser, site: Path
) -> None:
    shared = {}
    with browsing(browser, site) as seen:
        for path in (page.path for page in SITE.pages):
            page = seen.open(path)
            wait_for_charts(page)
            open_folds(page)
            targets: dict[str, set[str]] = {}
            for name, target in page.evaluate(TARGETS):
                targets.setdefault(name, set()).add(target)
            if found := {name: t for name, t in targets.items() if len(t) > 1}:
                shared[path] = found
    assert shared == {}
