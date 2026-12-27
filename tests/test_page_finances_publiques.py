"""Tests of the page « Finances publiques » on the marts of `tests/three_way_marts_support.py`."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance import three_way as tw
from tests.browser_support import browsing, drawing, wait_for_charts, wait_for_drawing
from tests.download_support import build
from tests.three_way_marts_support import PAGE_TABLES, publish
from web.build import read_marts
from web.model import Chart, Content, Paragraph, Table
from web.pages import finances_publiques as page

ALL = PAGE_TABLES
VIEWS = {
    "three": {"Avait", "Budget voté", "Dépensé"},
    "had_decided": {"Avait", "Budget voté"},
    "decided_done": {"Budget voté", "Dépensé"},
    "had_done": {"Avait", "Dépensé"},
}


@pytest.fixture
def content_of(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Return a function that publishes the given marts (all by default) and gives the content."""

    def read(tables: set[str] = ALL) -> Content:
        publish(tmp_path / "marts", tables)
        monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
        return page.PAGE.content(read_marts(page.PAGE))

    return read


def blocks(content: Content) -> Iterator[Any]:
    yield from (*content.blocks, *(b for s in content.sections for b in s.blocks))


def text_of(parts: Any) -> str:
    return "".join(part for part in parts if isinstance(part, str))


def first_screen(content: Content) -> str:
    figures = [text_of(f.sentence.parts) for f in content.key_figures]
    return " ".join([*figures, *(text_of(p.parts) for p in content.key_points)])


def test_the_marts_of_the_page_are_columns_that_the_builder_publishes() -> None:
    schemas = {b.table: b.schema for b in [*tw.builders()]}
    assert set(page.THREE_WAY.columns) <= set(schemas[tw.TABLE].columns)
    assert (page.HAD, page.DECIDED, page.DONE) == (tw.HAD, tw.DECIDED, tw.DONE)


def test_the_first_screen_gives_the_amount_of_each_series_of_the_last_year_with_the_three(
    content_of: Any,
) -> None:
    content = content_of()

    figures = [(f.value, f.unit) for f in content.key_figures]
    assert figures == [(310.0, "Md€"), (420.0, "Md€"), (425.0, "Md€")]
    assert [text_of(f.sentence.parts)[:30] for f in content.key_figures] == [
        "Ce que l’État avait en 2025, e",
        "Le budget voté de 2025 : les d",
        "Ce que l’État a dépensé en 202",
    ]
    assert [(f.name, f.value) for f in content.facts] == [
        ("Dernière année avec les trois montants", "2025")
    ]


def test_the_key_points_give_the_gaps_between_the_series_and_what_the_balance_also_holds(
    content_of: Any,
) -> None:
    screen = first_screen(content_of())

    assert "dépensé 425,0 Md€, 115,0 Md€ de plus que les 310,0 Md€ qu’il avait" in screen
    assert "Ce n’est pas le solde budgétaire de 2025, un déficit de 150,0 Md€" in screen
    assert "dépensé 5,0 Md€ de plus que le budget voté" in screen
    assert "Les fonds de concours encaissés en 2025 sont de 7,0 Md€." in screen
    assert screen.count("lois de finances rectificatives") == 1


def test_a_balance_and_fonds_marts_that_are_not_published_leave_their_sentences_out(
    content_of: Any,
) -> None:
    screen = first_screen(content_of({tw.TABLE}))

    assert "115,0 Md€ de plus" in screen
    assert "solde budgétaire" not in screen
    assert "fonds de concours encaissés" not in screen


@pytest.mark.parametrize("view", sorted(VIEWS))
def test_each_view_draws_its_series_with_the_amounts_of_that_series_and_no_other(
    content_of: Any, view: str
) -> None:
    (drawn,) = [b for b in blocks(content_of()) if isinstance(b, Chart)]

    rows = [
        r
        for dataset in drawn.spec["datasets"].values()
        for r in dataset
        if r.get("view") == view and r.get("year") == 2025
    ]
    assert {r["name"]: r["amount"] for r in rows} == {
        name: amount
        for name, amount in {"Avait": 310.0, "Budget voté": 420.0, "Dépensé": 425.0}.items()
        if name in VIEWS[view]
    }


def test_the_table_of_the_chart_gives_the_three_series_of_each_year_and_marks_the_doubtful_one(
    content_of: Any,
) -> None:
    (drawn,) = [b for b in blocks(content_of()) if isinstance(b, Chart)]

    rows = {r.name: r.values for r in drawn.table.rows}
    assert rows["2024"] == (340.0, 400.0, 420.0, "dépensé")
    assert rows["2025"] == (310.0, 420.0, 425.0, "non")
    assert rows["2022"] == (320.0, 370.0, None, "non")
    assert all(r.keys is None or not r.keys for r in drawn.table.rows)


def test_a_total_that_differs_from_its_lines_is_shown_as_published_with_the_sum_beside_it(
    content_of: Any,
) -> None:
    (table,) = [b for b in blocks(content_of()) if isinstance(b, Table)]

    assert table.caption == "Totaux dont la somme des lignes ne retombe pas sur le total publié"
    assert [(r.name, r.values) for r in table.rows] == [
        ("2024, budget exécuté : dépenses nettes du budget général", (420.0, 395.0, 25.0))
    ]


def test_the_page_builds_with_no_mart_and_says_so_in_each_part(content_of: Any) -> None:
    content = content_of(set())

    assert content.key_figures == ()
    said = [b for b in blocks(content) if isinstance(b, Paragraph)]
    assert sum("pas encore publiées" in text_of(p.parts) for p in said) == 2


def test_the_page_builds_and_gives_the_file_of_the_mart_and_the_file_of_the_view(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(tmp_path / "marts", ALL)
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))

    site = build(tmp_path / "site", page.PAGE)

    files = sorted(p.name for p in site.glob("finances-publiques.*.data.json"))
    assert files == [
        "finances-publiques.trois-montants-vue.data.json",
        "finances-publiques.trois-montants.data.json",
    ]


@pytest.mark.browser
def test_choosing_a_view_draws_its_series_and_choosing_the_first_again_draws_the_first_drawing(
    browser: Browser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(tmp_path / "marts", ALL)
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
    site = build(tmp_path / "site", page.PAGE)

    with browsing(browser, site) as seen:
        browsed = seen.open("finances-publiques.html")
        wait_for_charts(browsed)
        first = drawing(browsed)
        names = {"Avait", "Budget voté", "Dépensé"}
        assert names <= set(first[0]["texts"])
        for view in ("had_decided", "decided_done", "had_done"):
            browsed.select_option("#filtre-view", view)
            wait_for_drawing(browsed, first, same=False)
            assert names & set(drawing(browsed)[0]["texts"]) == VIEWS[view]
        browsed.select_option("#filtre-view", "three")
        wait_for_drawing(browsed, first)
        assert drawing(browsed) == first
        assert seen.problems == []
