"""The image for shared links: the committed file, and what its script draws from the tables."""

import re
import shutil
import struct
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from core.publish.reader import MARTS_DIR_ENV, load_mart
from tests.scripts_support import load_script
from web.model import Break, Mark
from web.pages.finances_publiques import THREE_WAY
from web.writer import STATIC_DIR

if TYPE_CHECKING:
    from playwright.sync_api import Browser

script = load_script("build_preview")

YEARS = [(2023, 380e9, 390e9), (2024, 400e9, 395e9), (2025, 420e9, 425e9)]
"""The years of the fixture mart that have both budgets. The published total of 2024 is 420 billion,
and its lines add up to 395."""


def png_size(data: bytes) -> tuple[int, int]:
    """Return the width and the height that the header of a PNG gives."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def box(mark: Mark) -> tuple[float, float, float, float]:
    """Return the left, the right, the top and the bottom of a bar as the reader sees it."""
    match = re.fullmatch(r"M(\S+) (\S+)V(\S+)H(\S+)V\S+Z", mark.path)
    assert match is not None
    left, bottom, top, right = map(float, match.groups())
    edge = 0.6 if "voted" in mark.look else 0
    return left - edge, right + edge, top - edge, bottom + edge


def looks(marks: list[Mark]) -> list[str]:
    return [mark.look for mark in marks]


def test_the_built_site_serves_the_image_at_its_root_in_the_size_that_other_sites_ask(
    site: Path,
) -> None:
    data = (site / "preview.png").read_bytes()
    assert png_size(data) == (1200, 630)
    assert len(data) < 1_000_000


def test_the_image_has_each_year_with_both_budgets_and_the_lines_of_a_doubtful_total() -> None:
    mart = load_mart(THREE_WAY.dataset, THREE_WAY.table, THREE_WAY.columns)
    assert script.years_with_both(mart) == YEARS


def test_each_bar_has_the_height_of_its_amount_on_one_scale_from_zero() -> None:
    marks = script.bars([(2024, 200.0, 100.0), (2025, 50.0, 400.0)], Break(2023))
    drawn = [box(mark) for mark in marks if mark.look.startswith("bar")]
    assert looks(marks)[1:] == ["bar spending voted", "bar spending outturn"] * 2
    assert [bottom for *_, bottom in drawn] == pytest.approx([92] * 4)
    assert [bottom - top for *_, top, bottom in drawn] == pytest.approx([46, 23, 11.5, 92])


def test_a_year_with_no_bar_keeps_its_place_and_the_break_is_a_line_before_its_year() -> None:
    marks = script.bars([(2021, 1.0, 1.0), (2023, 1.0, 1.0)], Break(2023))
    lefts = [box(mark)[0] for mark in marks if mark.look == "bar spending voted"]
    step = 392 / 3
    assert lefts[1] - lefts[0] == pytest.approx(2 * step, abs=0.02)
    assert [mark.path for mark in marks if mark.look == "break"] == [f"M{2 * step:.2f} 0V92"]


def test_the_words_of_the_image_are_large_and_whole_and_clear_of_its_sides(
    browser: "Browser", tmp_path: Path
) -> None:
    html = script.page_of(YEARS)
    assert png_size(script.draw(browser, html)) == (1200, 630)
    file = tmp_path / "preview.html"
    file.write_text(html, encoding="utf-8")
    with browser.new_context(viewport={"width": 480, "height": 252}) as context:
        page = context.new_page()
        page.goto(file.as_uri())
        words = page.evaluate(
            """() => {
              const seen = [];
              const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
              while (walk.nextNode()) {
                const node = walk.currentNode, range = document.createRange();
                if (!node.data.trim()) continue;
                range.selectNodeContents(node);
                const box = range.getBoundingClientRect();
                const holder = node.parentElement.closest('.folder-top, .sheet');
                const room = holder.getBoundingClientRect();
                seen.push({
                  text: node.data.trim(),
                  size: 2.5 * parseFloat(getComputedStyle(node.parentElement).fontSize),
                  left: 2.5 * box.left, right: 2.5 * box.right,
                  whole: box.top >= room.top && box.bottom <= room.bottom,
                });
              }
              return seen;
            }"""
        )
    assert [word["text"] for word in words] == [
        "Argent public",
        "Le budget voté et",
        "le budget dépensé",
        "2023",
        "2025",
    ]
    assert min(word["size"] for word in words) >= 42
    assert min(word["left"] for word in words) >= 60
    assert max(word["right"] for word in words) <= 1140
    assert all(word["whole"] for word in words)


@pytest.mark.parametrize(
    "kept", [pytest.param((), id="no style sheet"), pytest.param(("style.css",), id="no font file")]
)
def test_no_image_is_drawn_without_the_fonts_of_the_site(
    browser: "Browser", tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kept: tuple[str, ...]
) -> None:
    for name in kept:
        shutil.copy(STATIC_DIR / name, tmp_path)
    monkeypatch.setattr(script, "STATIC_DIR", tmp_path)
    html = script.page_of(YEARS)
    with pytest.raises(ValueError, match="font"):
        script.draw(browser, html)


def test_the_committed_image_stays_when_the_table_cannot_be_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "no-marts"))
    monkeypatch.setattr(script, "STATIC_DIR", tmp_path)
    assert script.main() == 1
    assert list(tmp_path.iterdir()) == []
