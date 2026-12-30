"""Tests of the page « Vue d’ensemble » on the marts of `tests/three_way_marts_support.py`."""

import re
from collections.abc import Iterator
from decimal import Decimal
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
from tests.browser_support import browsing
from tests.download_support import build
from tests.three_way_marts_support import PAGE_TABLES, YEARS, publish
from tests.voted_executed_support import publish as publish_spending
from web.build import read_marts
from web.exhibits import blocks_of
from web.model import BeforeComparing, Chart, ChartRow, Content, Fold, Paragraph, Table
from web.pages import depenses
from web.pages import finances_publiques as page


@pytest.fixture
def content_of(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Return a function that publishes the given marts (all by default) and gives the content."""

    def read(tables: set[str] = PAGE_TABLES) -> Content:
        publish(tmp_path / "marts", tables)
        publish_spending(tmp_path / "marts")
        monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
        return page.PAGE.content(read_marts(page.PAGE))

    return read


def blocks(content: Content) -> Iterator[Any]:
    yield from blocks_of(content)


def text_of(parts: Any) -> str:
    return "".join(part for part in parts if isinstance(part, str))


def folds_of(content: Content) -> dict[str, Fold]:
    return {b.line: b for b in blocks(content) if isinstance(b, Fold)}


def charts_of(content: Content) -> tuple[Chart, ...]:
    (row,) = [b for b in blocks(content) if isinstance(b, ChartRow)]
    return row.charts


def questions_of(content: Content) -> dict[str, str]:
    """Return the question of each caveat with the text of its answer."""
    (caveats,) = [b for b in blocks(content) if isinstance(b, BeforeComparing)]
    return {c.question: " ".join(text_of(p.parts) for p in c.answer) for c in caveats.caveats}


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


def test_the_series_of_the_page_are_the_series_of_the_mart() -> None:
    assert (page.HAD, page.DECIDED, page.DONE) == (tw.HAD, tw.DECIDED, tw.DONE)


def test_each_chart_answers_one_question_with_the_last_amount_of_its_series(
    content_of: Any,
) -> None:
    charts = charts_of(content_of())

    assert [c.title for c in charts] == [
        "Combien l’État avait-il ?",
        "Combien le Parlement a-t-il voté ?",
        "Combien l’État a-t-il dépensé ?",
    ]
    assert [(c.readings[0].figure, c.readings[0].beside) for c in charts] == [
        ("310,0 Md€", "en 2025, sans compter l’argent emprunté"),
        ("420,0 Md€", "en 2025, avant toute rectification en cours d’année"),
        ("425,0 Md€", "en 2025, dans le total publié"),
    ]


def test_the_page_opens_on_its_charts_then_says_that_the_amounts_hold_the_rise_of_prices(
    content_of: Any,
) -> None:
    first, after = content_of().sections[0].blocks[:2]

    assert isinstance(first, ChartRow)
    assert "hausse des prix comprise" in text_of(after.parts)


def test_the_three_charts_draw_one_scale_that_the_highest_amount_sets(content_of: Any) -> None:
    charts = charts_of(content_of())

    tops = [c.spec["layer"][0]["encoding"]["y"]["scale"]["domain"] for c in charts]
    assert tops == [[0.0, 425.0]] * 3


def test_the_three_charts_share_the_table_that_a_fold_holds_with_the_newest_year_first(
    content_of: Any,
) -> None:
    content = content_of()
    charts = charts_of(content)

    table = charts[0].table
    assert all(c.table is table for c in charts)
    assert folds_of(content)["Le tableau, de 2022 à 2025"].blocks == (table,)
    assert table.caption == (
        "Ce que l’État avait, le budget voté et ce que l’État a dépensé, de 2022 à 2025"
    )
    assert [(r.name, r.values) for r in table.rows] == [
        ("2025", (310.0, 420.0, 425.0, "même montant")),
        ("2024", (340.0, 400.0, 420.0, "395,00")),
        ("2023", (330.0, 380.0, 390.0, "même montant")),
        ("2022", (320.0, 370.0, None, "pas de montant")),
    ]


def test_the_chart_of_the_spending_marks_the_sum_of_the_lines_of_a_total_that_differs(
    content_of: Any,
) -> None:
    (_, _, spent) = charts_of(content_of())

    sums = [r for d in spent.spec["datasets"].values() for r in d if "s" in r]
    assert sums == [{"x": 2024, "v": 420.0, "s": 395.0}]


def test_the_summary_tells_the_amounts_and_links_the_table_that_the_fold_holds(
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
    assert summary.exhibits == (charts_of(content)[2],)


def test_the_summary_draws_the_three_amounts_on_one_scale(content_of: Any) -> None:
    drawings = content_of().summary.drawings

    assert [[m.look for m in d.marks if m.look == "tick"] for d in drawings] == [[], [], ["tick"]]
    last = [[m.path for m in d.marks if m.look.startswith("bar")][-1] for d in drawings]
    ends = [re.findall(r"[ V]([\d.]+)", path)[:2] for path in last]
    heights = [float(zero) - float(top) for zero, top in ends]
    assert [round(height / heights[2] * 425) for height in heights] == [310, 420, 425]


def test_the_caveats_answer_the_deficit_the_break_and_the_totals_that_miss_their_lines(
    content_of: Any,
) -> None:
    said = questions_of(content_of())

    assert list(said) == [
        "425,0 moins 310,0 : est-ce le déficit ?",
        "Peut-on comparer 2022 et 2023 ?",
        "Pourquoi deux totaux en 2024 ?",
    ]
    assert (
        "ne sont pas le solde budgétaire de 2025, un déficit de 150,0 Md€"
        in said["425,0 moins 310,0 : est-ce le déficit ?"]
    )
    assert (
        "En 2024, le total « Dépensé » que la source publie ne retombe pas"
        in (said["Pourquoi deux totaux en 2024 ?"])
    )
    assert "qui donne 395,00 Md€" in said["Pourquoi deux totaux en 2024 ?"]


def test_the_balance_is_left_out_when_its_mart_is_not_published(content_of: Any) -> None:
    said = questions_of(content_of({tw.TABLE}))

    (answer,) = [v for k, v in said.items() if "est-ce le déficit" in k]
    assert "un déficit" not in answer
    assert "ne sont pas le solde budgétaire de 2025 :" in answer


@pytest.mark.parametrize(
    ("rows", "sentence"),
    [
        pytest.param(
            ((2019, tw.DONE, 330, 330), (2020, tw.DONE, 330, 300)),
            "Le total publié pour 2020 est celui de 2019.",
            id="the_total_of_the_year_before",
        ),
        pytest.param(
            ((2019, tw.DONE, 400, 330), (2020, tw.DONE, 330, 250)),
            "Le total publié pour 2020 est égal à la somme des lignes de 2019.",
            id="the_lines_of_the_year_before",
        ),
    ],
)
def test_a_total_that_is_the_total_or_the_lines_of_the_year_before_says_so(
    rows: tuple[tuple[int, str, int | None, int | None], ...], sentence: str
) -> None:
    frame = page.wide(mart_of(*rows))

    assert page.where_it_comes_from(frame) == [sentence]


def test_a_total_that_matches_nothing_of_the_year_before_gets_no_such_sentence() -> None:
    frame = page.wide(mart_of((2019, tw.DONE, 400, 330), (2020, tw.DONE, 390, 250)))

    assert page.where_it_comes_from(frame) == []


@pytest.mark.parametrize(
    ("rows", "sentence"),
    [
        pytest.param(
            ((2019, tw.DONE, 400, 300), (2021, tw.DECIDED, 200, 100), (2021, tw.DONE, 500, 450)),
            "En 2021, le total « Budget voté » que la source publie ne retombe pas sur la somme "
            "de ses lignes, qui donne 100,00 Md€. "
            "En 2019 et 2021, le total « Dépensé » que la source publie ne retombe pas sur la "
            "somme de ses lignes, qui donne 300,00 Md€ et 450,00 Md€.",
            id="two_series_in_years_not_in_a_row",
        ),
        pytest.param(
            tuple((year, tw.DONE, 400, 300) for year in (2019, 2020, 2021)),
            "De 2019 à 2021, le total « Dépensé » que la source publie ne retombe pas sur la "
            "somme de ses lignes, qui donne 300,00 Md€, 300,00 Md€ et 300,00 Md€. "
            "Le total publié pour 2020 est celui de 2019. "
            "Le total publié pour 2021 est celui de 2020.",
            id="three_years_in_a_row_with_the_same_total",
        ),
        pytest.param(
            ((2019, tw.HAD, 5, 3), (2021, tw.HAD, 8, 7)),
            "En 2019 et 2021, le total des prélèvements sur les recettes, qui sert à calculer "
            "« Avait », ne retombe pas sur la somme de ses lignes ; avec cette somme, « Avait » "
            "serait de 3,00 Md€ et 7,00 Md€.",
            id="the_series_that_the_mart_computes",
        ),
    ],
)
def test_the_totals_that_miss_their_lines_are_named_by_series_with_their_years_and_sums(
    rows: tuple[tuple[int, str, int | None, int | None], ...], sentence: str
) -> None:
    mart = mart_of(*rows)
    table = page.marked_table(mart)

    (paragraph,) = page.sum_sentences(mart, table, page.wide(mart))

    assert text_of(paragraph.parts).startswith(sentence + " Les graphiques montrent")


def test_the_file_gives_no_answer_for_a_total_that_the_source_does_not_detail() -> None:
    mart = mart_of((2019, tw.DONE, 100, 106), (2020, tw.DONE, 110, 110), (2021, tw.DONE, 120, None))

    (file,) = page.downloads({page.THREE_WAY: mart})

    assert file.rows["is_marked"].tolist() == [True, False, None]


def test_two_years_of_a_total_with_no_lines_are_named_in_the_plural() -> None:
    mart = mart_of((2019, tw.HAD, 100, None), (2020, tw.HAD, 110, None))

    assert page.uncheckable_sentence(mart) == (
        "Les totaux « Avait » de 2019 et 2020 ne sont pas vérifiables : la source ne donne pas "
        "leurs lignes"
    )


def test_the_folds_say_that_a_total_misses_its_lines_and_that_another_cannot_be_checked(
    content_of: Any,
) -> None:
    folds = folds_of(content_of())

    (miss,) = [f for line, f in folds.items() if "ne tombe pas juste" in line]
    assert [(r.name, r.values) for t in miss.blocks if isinstance(t, Table) for r in t.rows] == [
        ("2024, budget exécuté : dépenses nettes du budget général", (420.0, 395.0, 25.0))
    ]
    assert miss.id == "les-totaux-de-la-source-qui-ne-tombent-pas-juste"
    assert "Le total voté de 2023 n’est pas vérifiable : la source ne donne pas ses lignes" in folds


def test_a_year_that_the_state_spent_less_than_the_vote_does_not_speak_of_an_overspend(
    content_of: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    years = tuple(y if y[0] != 2025 else (2025, "310.00", "420.00", "410.00", None) for y in YEARS)
    monkeypatch.setattr(support, "YEARS", years)

    fold = folds_of(content_of())["L’écart au budget voté ne mesure pas un dépassement"]

    text = text_of(fold.blocks[0].parts)
    assert "dépensé 10,0 Md€ de moins que le budget voté" in text
    assert "En 2025, l’État en a encaissé 7,0 Md€." in text


def spending_marts(*rows: tuple[str, str, int, int]) -> dict[Any, Mart | None]:
    """Return the marts of 2025: net amounts of 295 and 305 Md€, and the given programmes.

    Args:
        rows: The budget part, the programme, its vote and its spending in Md€.
    """
    frame = pd.DataFrame(
        {
            "year": [2025] * len(rows),
            "budget_part": [r[0] for r in rows],
            "programme_code": [r[1] for r in rows],
            "voted": [Decimal(r[2]) * 10**9 for r in rows],
            "executed": [Decimal(r[3]) * 10**9 for r in rows],
        }
    )
    mart = Mart("finance", "programmes", frame, TableMetadata("programmes", (), "2026-12-27", "0"))
    net = mart_of((2025, page.DECIDED, 295, 295), (2025, page.DONE, 305, 305))
    return {page.THREE_WAY: net, depenses.PROGRAMMES: mart}


#: Governed by `spending_marts`: the general budget voted 440 and spent 435, of which programme 200
#: voted 145 and spent 130: the page « Dépenses » gives 5 less than the vote, this page 10 more.
BOTH = (
    ("BG", "200", 145, 130),
    ("BG", "201", 5, 5),
    ("BG", "150", 290, 300),
    ("CAS", "900", 70, 70),
)


def test_the_page_of_the_spending_gets_the_refunds_that_explain_its_totals_and_its_gap() -> None:
    fold = page.refunds_fold(spending_marts(*BOTH), 2025)

    assert fold is not None
    assert fold.line == (
        "La page « Dépenses » donne 435,0 Md€ pour 2025, et cette page 305,0 Md€ : la différence "
        "est 130,0 Md€ de remboursements et dégrèvements d’impôts de l’État (programme 200)"
    )
    gap, local = [text_of(b.parts) for b in fold.blocks if isinstance(b, Paragraph)][1:]
    assert gap == (
        "La page « Dépenses » donne, pour 2025, 5,0 Md€ de moins que le vote. Elle compte aussi "
        "les remboursements et dégrèvements d’impôts de l’État (programme 200) : 130,0 Md€ "
        "dépensés pour 145,0 Md€ votés, soit 15,0 Md€ de moins. Sans eux, l’écart devient "
        "10,0 Md€ de plus ()."
    )
    assert local.startswith("Le programme 201, les remboursements et dégrèvements d’impôts locaux")


def test_no_fold_explains_the_page_of_the_spending_when_its_mart_is_not_published() -> None:
    marts = {**spending_marts(*BOTH), depenses.PROGRAMMES: None}

    assert page.refunds_fold(marts, 2025) is None


def test_the_page_builds_with_no_mart_and_says_so_in_each_part(content_of: Any) -> None:
    content = content_of(set())

    assert content.summary is None
    said = [b for b in blocks(content) if isinstance(b, Paragraph)]
    assert sum("pas encore publiées" in text_of(p.parts) for p in said) == 1


def test_the_page_builds_and_gives_the_one_file_that_the_three_charts_draw_from(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(tmp_path / "marts", PAGE_TABLES)
    publish_spending(tmp_path / "marts")
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))

    site = build(tmp_path / "site", page.PAGE)

    assert [p.name for p in site.glob("finances-publiques.*.data.json")] == [
        "finances-publiques.trois-montants.data.json"
    ]


@pytest.mark.browser
def test_the_link_of_the_home_page_to_the_table_opens_the_fold_that_holds_it(
    browser: Browser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(tmp_path / "marts", PAGE_TABLES)
    publish_spending(tmp_path / "marts")
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))
    site = build(tmp_path / "site", page.PAGE)

    with browsing(browser, site) as seen:
        home = seen.open("index.html")
        home.get_by_role("link", name="Voir le tableau de 2022 à 2025").click()

        home.locator("#valeurs-tableau-1").wait_for(state="visible")
        assert home.url.endswith("finances-publiques.html#valeurs-tableau-1")
