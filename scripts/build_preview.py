"""Draw the image that other sites show for a link of the site, from the published tables.

Run `uv run python scripts/build_preview.py` to rewrite `web/static/preview.png`. The amounts are
those of the page « Vue d’ensemble », read from the published table as the build of the site reads
them, for each year that has both budgets. One thing differs: for a total that differs from the sum
of its lines, the image draws that sum. A second run on the same table, with the same Chromium,
writes the same bytes.

The image is an HTML page that Chromium draws with the style sheets of the site, so its colours, its
fonts, its folder and its marks are those of the site. It is laid out at the sizes of the site and
enlarged `SCALE` times, because other sites often show it at a third of its size.
"""

import logging
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from playwright.sync_api import Browser, ViewportSize, sync_playwright

from core.publish.mart import Mart
from core.publish.reader import MartError, load_mart
from web import theme
from web.model import SITE_NAME, Break, Mark
from web.pages.finances_publiques import DECIDED, DONE, THREE_WAY, wide
from web.share import IMAGE_FILE, IMAGE_HEIGHT, IMAGE_WIDTH
from web.state_budget import BREAK
from web.writer import STATIC_DIR

logger = logging.getLogger(__name__)

SCALE = 2.5
"""The pixels of the image for one pixel of the layout: 17 px of the layout make 42.5 px."""
CHART_WIDTH, CHART_HEIGHT = 392, 92
"""The size of the drawing in the layout."""
PAIR_SHARE = 0.76
"""The part of the step of a year that its two bars take."""
GAP = 1.5
"""The space between the two bars of a year."""
OUTLINE = 1.2
"""The width of the outline of a voted budget. It lies inside the bar, so that an outline and a full
bar of one amount have one height."""

type Year = tuple[int, float, float]
"""A year, its voted budget and its spent budget."""

PAGE = """<!DOCTYPE html>
<html lang="fr" data-theme="light">
<head>
<meta charset="utf-8">
<title>{name}</title>
<style>{tokens}</style>
<link rel="stylesheet" href="{static}/style.css">
<style>
body {{ display: block; min-height: 0; }}
.folder-top {{ height: 66px; padding: 16px 24px 0; }}
.folder-tab {{ padding: 9px 18px 7px; font: 400 34px/1 var(--font-text); }}
.folder-body {{ display: block; height: 186px; padding: 12px 24px; }}
.folder-body .sheet {{ height: 162px; padding: 9px 20px 0; }}
.chart-key {{ gap: 14px; margin: 0; font-size: 18.5px; font-weight: 600; line-height: 1.3; }}
.small-chart svg {{ width: {width}px; height: {height}px; margin: 8px 0 0; }}
.small-chart .voted {{ stroke-width: {outline}px; }}
.years {{ display: flex; justify-content: space-between; margin: 0; line-height: 1.35; }}
</style>
</head>
<body>
<div class="folder-top"><p class="folder-tab folder-overview">{name}</p></div>
<div class="folder-body folder-overview">
<div class="sheet">
<ul class="chart-key">
<li><svg viewBox="0 0 18 18"><rect class="spending voted" x="1" y="1" width="16" height="16"/></svg>
Le budget voté et</li>
<li><svg viewBox="0 0 18 18"><rect class="spending" x="1" y="1" width="16" height="16"/></svg>
le budget dépensé</li>
</ul>
<div class="small-chart"><svg viewBox="0 0 {width} {height}">{marks}</svg></div>
<p class="years"><span>{first}</span><span>{last}</span></p>
</div>
</div>
</body>
</html>
"""


def years_with_both(mart: Mart) -> list[Year]:
    """Return the years that have a voted and a spent budget, in order.

    A marked total is replaced by the sum of its lines. The page shows the published total with a
    mark and explains it; the image has no room for that, and the source gives for the spending of
    2019 to 2021 the total of the year before.
    """
    rows = mart.rows.copy()
    rows["amount_eur"] = rows["amount_eur"].mask(rows["is_marked"], rows["lines_sum_eur"])
    kept = wide(replace(mart, rows=rows)).dropna(subset=[DECIDED, DONE]).sort_values("year")
    return [
        (int(year), float(voted), float(spent))
        for year, voted, spent in zip(kept["year"], kept[DECIDED], kept[DONE], strict=True)
    ]


def bars(years: Sequence[Year], broken: Break) -> list[Mark]:
    """Return the shapes of the drawing: for each year an outline, then a full bar, from zero.

    All the bars have one scale. A year that lacks a budget, between two others, leaves its place
    empty.
    """
    first, last = years[0][0], years[-1][0]
    highest = max(amount for _, *both in years for amount in both)
    step = CHART_WIDTH / (last - first + 1)
    width = (PAIR_SHARE * step - GAP) / 2

    def bar(left: float, amount: float, stage: str, inset: float = 0) -> Mark:
        base, top = CHART_HEIGHT - inset, CHART_HEIGHT * (1 - amount / highest) + inset
        path = f"M{left + inset:.2f} {base:.2f}V{top:.2f}H{left + width - inset:.2f}V{base:.2f}Z"
        return Mark(f"bar spending {stage}", path)

    marks = [Mark("base", f"M0 {CHART_HEIGHT}H{CHART_WIDTH}")]
    if broken.within(year for year, *_ in years):
        marks.append(Mark("break", f"M{(broken.year - first) * step:.2f} 0V{CHART_HEIGHT}"))
    for year, voted, spent in years:
        left = (year - first + (1 - PAIR_SHARE) / 2) * step
        marks.append(bar(left, voted, "voted", OUTLINE / 2))
        marks.append(bar(left + width + GAP, spent, "outturn"))
    return marks


def page_of(years: Sequence[Year]) -> str:
    """Return the image as an HTML page, `SCALE` times smaller than the file."""
    marks = "".join(f'<path class="{m.look}" d="{m.path}"/>' for m in bars(years, BREAK))
    return PAGE.format(
        name=SITE_NAME,
        tokens=theme.tokens_css(),
        static=STATIC_DIR.as_uri(),
        width=CHART_WIDTH,
        height=CHART_HEIGHT,
        outline=OUTLINE,
        marks=marks,
        first=years[0][0],
        last=years[-1][0],
    )


def draw(browser: Browser, html: str) -> bytes:
    """Return the page as a PNG of the size that the pages of the site declare.

    Raises:
        ValueError: If a font of the site did not load: the text would have another one.
    """
    size = ViewportSize(width=round(IMAGE_WIDTH / SCALE), height=round(IMAGE_HEIGHT / SCALE))
    with (
        tempfile.TemporaryDirectory() as folder,
        browser.new_context(viewport=size, device_scale_factor=SCALE) as context,
    ):
        file = Path(folder) / "preview.html"
        file.write_text(html, encoding="utf-8")
        page = context.new_page()
        page.goto(file.as_uri())
        states = page.evaluate(
            "document.fonts.ready.then(fonts => [...fonts].map(f => `${f.family}: ${f.status}`))"
        )
        if not states or any(not state.endswith(": loaded") for state in states):
            raise ValueError(f"a font of the site did not load ({', '.join(states) or 'none'})")
        return page.screenshot()


def main() -> int:
    """Rewrite `web/static/preview.png`."""
    logging.basicConfig(format="%(message)s")
    logger.setLevel(logging.INFO)
    try:
        years = years_with_both(load_mart(THREE_WAY.dataset, THREE_WAY.table, THREE_WAY.columns))
        with sync_playwright() as playwright, playwright.chromium.launch() as browser:
            image = draw(browser, page_of(years))
    except (MartError, ValueError) as error:
        logger.error("no image written: %s", error)
        return 1
    target = STATIC_DIR / IMAGE_FILE
    target.write_bytes(image)
    logger.info("wrote %s, %d to %d (%d bytes)", target, years[0][0], years[-1][0], len(image))
    return 0


if __name__ == "__main__":
    sys.exit(main())
