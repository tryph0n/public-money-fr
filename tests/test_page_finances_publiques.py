"""Tests of the page « Vue d’ensemble » on the marts of `tests/three_way_marts_support.py`."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from playwright.sync_api import Browser

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import TableMetadata
from projects.public_finance import three_way as tw
from tests import three_way_marts_support as support
from tests.browser_support import browsing, drawing, wait_for_charts, wait_for_drawing
from tests.download_support import build
from tests.form_support import units
from tests.three_way_marts_support import PAGE_TABLES, YEARS, publish
from web.build import read_marts
from web.model import Chart, Content, Paragraph, Table
from web.pages import finances_publiques as page

VIEWS = {
    "three": {"Avait", "Budget voté", "Dépensé"},
    "had_decided": {"Avait", "Budget voté"},
    "decided_done": {"Budget voté", "Dépensé"},
    "had_done": {"Avait", "Dépensé"},
}


@pytest.fixture
def content_of(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Return a function that publishes the given marts (all by default) and gives the content."""

    def read(tables: set[str] = PAGE_TABLES) -> Content:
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


def drawn_chart(content: Content) -> Chart:
    (drawn,) = [b for b in blocks(content) if isinstance(b, Chart)]
    return drawn


def test_the_series_of_the_page_are_the_series_of_the_mart() -> None:
    assert (page.HAD, page.DECIDED, page.DONE) == (tw.HAD, tw.DECIDED, tw.DONE)


def test_the_first_screen_gives_the_amount_of_each_series_of_the_last_year_with_the_three(
    content_of: Any,
) -> None:
    content = content_of()

    figures = [(f.value, f.unit) for f in content.key_figures]
    assert figures == [(310.0, "Md€"), (420.0, "Md€"), (425.0, "Md€")]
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
    assert "En 2025, l’État en a encaissé 7,0 Md€." in screen


def test_the_summary_tells_the_amounts_of_the_first_screen_and_links_the_table_of_the_chart(
    content_of: Any,
) -> None:
    content = content_of()

    summary = content.summary
    assert summary is not None
    assert summary.answer == (
        "En 2025, au budget général (comptabilité budgétaire), l’État a dépensé 425,0 Md€ et avait "
        "310,0 Md€, sans compter l’argent emprunté. Le Parlement avait voté 420,0 Md€."
    )
    assert [(drawing.name, drawing.last) for drawing in summary.drawings] == [
        ("Ce que l’État avait", "310,0 Md€ en 2025"),
        ("Budget voté", "420,0 Md€ en 2025"),
        ("Dépensé", "425,0 Md€ en 2025"),
    ]
    assert summary.exhibits == (drawn_chart(content),)


def test_the_summary_draws_the_three_amounts_on_one_scale_with_the_sums_that_the_chart_rings(
    content_of: Any,
) -> None:
    drawings = content_of().summary.drawings

    assert [[m.look for m in d.marks if m.look == "tick"] for d in drawings] == [[], [], ["tick"]]
    last = [[m.path for m in d.marks if m.look.startswith("bar")][-1] for d in drawings]
    ends = [re.findall(r"[ V]([\d.]+)", path)[:2] for path in last]
    heights = [float(zero) - float(top) for zero, top in ends]
    assert [round(height / heights[2] * 425) for height in heights] == [310, 420, 425]


def test_a_balance_and_fonds_marts_that_are_not_published_leave_their_sentences_out(
    content_of: Any,
) -> None:
    screen = first_screen(content_of({tw.TABLE}))

    assert "115,0 Md€ de plus" in screen
    assert "solde budgétaire" not in screen
    assert "en a encaissé" not in screen


def test_a_year_that_the_state_spent_less_than_the_vote_does_not_speak_of_an_overspend(
    content_of: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    years = tuple(y if y[0] != 2025 else (2025, "310.00", "420.00", "410.00", None) for y in YEARS)
    monkeypatch.setattr(support, "YEARS", years)

    screen = first_screen(content_of())

    assert "dépensé 10,0 Md€ de moins que le budget voté" in screen
    assert "Cet écart ne mesure pas un dépassement" in screen


@pytest.mark.parametrize("view", sorted(VIEWS))
def test_each_view_draws_its_series_with_the_amounts_of_that_series_and_no_other(
    content_of: Any, view: str
) -> None:
    (drawn,) = [b for b in blocks(content_of()) if isinstance(b, Chart)]

    rows = [
        r
        for dataset in drawn.spec["datasets"].values()
        for r in dataset
        if r.get("view") == view and r["x"] == 2025
    ]
    assert {r["name"]: r["v"] for r in rows} == {
        name: amount
        for name, amount in {"Avait": 310.0, "Budget voté": 420.0, "Dépensé": 425.0}.items()
        if name in VIEWS[view]
    }


def test_the_words_of_a_view_speak_of_a_series_that_it_draws(content_of: Any) -> None:
    drawn = drawn_chart(content_of())

    assert {r.keys["view"]: (r.figure, r.beside) for r in drawn.readings} == {
        "three": ("425,0 Md€", "en 2025, dépensé"),
        "had_decided": ("420,0 Md€", "en 2025, budget voté"),
        "decided_done": ("425,0 Md€", "en 2025, dépensé"),
        "had_done": ("425,0 Md€", "en 2025, dépensé"),
    }


def test_each_line_is_drawn_from_the_rows_of_its_own_series(content_of: Any) -> None:
    drawn = drawn_chart(content_of())

    lines = {
        unit["mark"]["style"]: {r["series"] for r in drawn.spec["datasets"][unit["data"]["name"]]}
        for unit in units(drawn.spec)
        if unit["mark"]["type"] == "line"
    }
    assert lines == {
        "line.revenue.outturn": {"had"},
        "line.spending.voted": {"decided"},
        "line.spending.outturn": {"done"},
    }


def test_a_total_that_differs_from_its_lines_is_ringed_and_named_before_the_chart(
    content_of: Any,
) -> None:
    content = content_of()
    drawn = drawn_chart(content)

    (ring,) = [
        u for u in units(drawn.spec) if u["mark"]["type"] == "point" and "style" not in u["mark"]
    ]
    ringed = drawn.spec["datasets"][ring["data"]["name"]]
    assert {(r["x"], r["name"], r["v"]) for r in ringed} == {(2024, "Dépensé", 420.0)}
    (sentence,) = [
        text_of(b.parts)
        for b in blocks(content)
        if isinstance(b, Paragraph) and "Les points entourés" in text_of(b.parts)
    ]
    assert sentence.startswith("En 2024, le total « Dépensé » que la source publie ne retombe pas")
    assert "qui donne 395,0 Md€" in sentence


def mart_of(*rows: tuple[int, str, int | None, int | None]) -> Mart:
    """Return a mart of (year, series, amount, sum of lines) in billions, marked if they differ."""
    frame = pd.DataFrame(
        {
            "year": [r[0] for r in rows],
            "series": [r[1] for r in rows],
            "amount_eur": [None if r[2] is None else r[2] * 10**9 for r in rows],
            "lines_sum_eur": [None if r[3] is None else r[3] * 10**9 for r in rows],
            "is_marked": [r[3] is not None and r[2] != r[3] for r in rows],
            "gap_eur": [None if None in r[2:] else (r[2] - r[3]) * 10**9 for r in rows],
        }
    )
    return Mart("finance", tw.TABLE, frame, TableMetadata(tw.TABLE, (), "2026-12-27", "0" * 7))


@pytest.mark.parametrize(
    ("rows", "sentence"),
    [
        pytest.param(
            ((2019, tw.DONE, 400, 300), (2021, tw.DECIDED, 200, 100), (2021, tw.DONE, 500, 450)),
            "En 2021, le total « Budget voté » que la source publie ne retombe pas sur la somme "
            "de ses lignes, qui donne 100,0 Md€. "
            "En 2019 et 2021, le total « Dépensé » que la source publie ne retombe pas sur la "
            "somme de ses lignes, qui donne 300,0 Md€ et 450,0 Md€.",
            id="two_series_in_years_not_in_a_row",
        ),
        pytest.param(
            tuple((year, tw.DONE, 400, 300) for year in (2019, 2020, 2021)),
            "De 2019 à 2021, le total « Dépensé » que la source publie ne retombe pas sur la "
            "somme de ses lignes, qui donne 300,0 Md€, 300,0 Md€ et 300,0 Md€.",
            id="three_years_in_a_row",
        ),
        pytest.param(
            ((2019, tw.HAD, 5, 3), (2021, tw.HAD, 8, 7)),
            "En 2019 et 2021, le total des prélèvements sur les recettes, qui sert à calculer "
            "« Avait », ne retombe pas sur la somme de ses lignes ; avec cette somme, « Avait » "
            "serait de 3,0 Md€ et 7,0 Md€.",
            id="the_series_that_the_mart_computes",
        ),
    ],
)
def test_the_ringed_points_are_named_by_series_with_their_years_and_sums(
    rows: tuple[tuple[int, str, int | None, int | None], ...], sentence: str
) -> None:
    mart = mart_of(*rows)
    table = page.marked_table(mart)

    (paragraph,) = page.ring_sentence(mart, table)

    assert text_of(paragraph.parts).startswith(sentence + " Les points entourés")


def test_two_years_of_a_total_with_no_lines_are_named_in_the_plural() -> None:
    mart = mart_of((2019, tw.HAD, 100, None), (2020, tw.HAD, 110, None))

    (paragraph,) = page.uncheckable_sentence(mart)

    assert text_of(paragraph.parts) == (
        "Les totaux « Avait » de 2019 et 2020 ne sont pas vérifiables : la source ne donne pas "
        "leurs lignes."
    )


def test_the_table_of_the_chart_gives_the_three_series_of_each_year_and_marks_the_doubtful_one(
    content_of: Any,
) -> None:
    content = content_of()
    drawn = drawn_chart(content)

    rows = {r.name: r.values for r in drawn.table.rows}
    assert rows["2024"] == (340.0, 400.0, 420.0, "dépensé")
    assert rows["2025"] == (310.0, 420.0, 425.0, "non")
    assert rows["2022"] == (320.0, 370.0, None, "non")
    assert rows["2023"] == (330.0, 380.0, 390.0, "pas vérifiable")
    assert "Le total voté de 2023 n’est pas vérifiable : la source ne donne pas ses lignes." in [
        text_of(b.parts) for b in blocks(content) if isinstance(b, Paragraph)
    ]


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
    assert content.summary is None
    said = [b for b in blocks(content) if isinstance(b, Paragraph)]
    assert sum("pas encore publiées" in text_of(p.parts) for p in said) == 2


def test_the_page_builds_and_gives_the_file_of_the_mart_and_the_file_of_the_view(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(tmp_path / "marts", PAGE_TABLES)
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
    publish(tmp_path / "marts", PAGE_TABLES)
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
