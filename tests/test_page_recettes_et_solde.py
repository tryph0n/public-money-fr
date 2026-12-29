"""Tests of « Recettes et solde budgétaire » on the marts of `tests/revenue_marts_support.py`."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from playwright.sync_api import Browser, expect

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance import budget_flows as bf
from projects.public_finance import revenue_balance as rb
from projects.public_finance.totals_check import SPENDING_TOTAL
from tests import budget_flows_marts_support
from tests.browser_support import browsing, wait_for_charts
from tests.download_support import build
from tests.form_support import drawn_levels
from tests.revenue_marts_support import euros, frames, publish
from tests.sources_support import OPEN
from tests.test_browser_download import rows_of, taken
from web.build import read_marts
from web.model import Chart, Cite, Content, JsOnly, Paragraph, Table
from web.pages import budget_flows
from web.pages import recettes_et_solde as page

DOWNLOADS = {
    page.CHECK: "totaux-verifies",
    page.REVENUE: "recettes",
    page.SECTIONS: "recettes-par-ligne",
    page.BALANCE_YEARS: "solde-annuel",
    page.BALANCE_MONTHS: "solde-mensuel",
    budget_flows.FLOWS: "flux-du-budget",
}
ALL_YEARS_FILES = {
    page.BALANCE_MONTHS: "solde-mensuel-toutes-annees",
    budget_flows.FLOWS: "flux-du-budget-toutes-annees",
}
ALL = tuple(DOWNLOADS)
LINE_17 = "17 - Enregistrement, timbre, autres contributions et taxes indirectes (total)"


@pytest.fixture
def marts_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Return a function that publishes marts of the page in a folder and reads them.

    `refs` names the marts to publish (all by default) and `replaced` gives another frame for
    some of them, by table.
    """

    def read(refs: tuple[Any, ...] = ALL, **replaced: pd.DataFrame) -> Any:
        folder = tmp_path / "marts"
        tables = {ref.table for ref in refs}
        publish(folder, tables, source_id={t: OPEN for t in frames()}, replaced=replaced)
        if budget_flows.FLOWS in refs:
            budget_flows_marts_support.publish(folder)
        monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
        return read_marts(page.PAGE)

    return read


def exhibits(content: Content) -> Iterator[Any]:
    yield from (*content.blocks, *(b for s in content.sections for b in s.blocks))


def table_of(content: Content, caption_start: str) -> Table:
    (found,) = [
        b for b in exhibits(content) if isinstance(b, Table) and b.caption.startswith(caption_start)
    ]
    return found


def chart_of(content: Content, title_start: str) -> Chart:
    (found,) = [
        b for b in exhibits(content) if isinstance(b, Chart) and b.title.startswith(title_start)
    ]
    return found


def flat(parts: Any) -> list[Any]:
    """Return the parts of a paragraph, those of a `JsOnly` in place."""
    return [
        inner
        for part in parts
        for inner in (flat(part.parts) if isinstance(part, JsOnly) else [part])
    ]


def text_of(parts: Any) -> str:
    return "".join(part for part in flat(parts) if isinstance(part, str))


def words(content: Content) -> str:
    return " ".join(text_of(b.parts) for b in exhibits(content) if isinstance(b, Paragraph))


def paragraph_with(content: Content, text: str) -> Paragraph:
    (found,) = [
        b for b in exhibits(content) if isinstance(b, Paragraph) and text in text_of(b.parts)
    ]
    return found


def cited(paragraph: Paragraph) -> list[Any]:
    return [part.target for part in flat(paragraph.parts) if isinstance(part, Cite)]


def first_screen(content: Content) -> str:
    """Return the text of the key figures and the key points."""
    sentences = [text_of(f.sentence.parts) for f in content.key_figures]
    return " ".join([*sentences, *(text_of(p.parts) for p in content.key_points)])


def balance_frame(*years: tuple[int, str, str]) -> pd.DataFrame:
    """Return a balance mart frame from (year, voted, executed) in billions."""
    rows = frames(None)["budget_balance_years"].iloc[:0]
    return pd.concat(
        [
            rows,
            pd.DataFrame(
                [
                    {
                        "year": y,
                        "voted_eur": euros(v),
                        "executed_eur": euros(e),
                        "gap_eur": euros(str(float(e) - float(v))),
                        "source_id": OPEN,
                    }
                    for y, v, e in years
                ]
            ),
        ]
    )


def test_the_marts_and_the_labels_of_the_page_are_those_that_the_builder_publishes() -> None:
    schemas = {b.table: b.schema for b in (*rb.builders(), *bf.builders())}
    for ref in page.PAGE.marts:
        assert set(ref.columns) <= set(schemas[ref.table].columns), ref.table
    assert (page.NET_REVENUE, page.NET_SPENDING, page.FONDS, page.LEVIES, page.TAX_TOTAL) == (
        rb.NET_REVENUE_TOTAL,
        SPENDING_TOTAL,
        rb.FONDS_LABEL,
        rb.PSR_TOTAL,
        rb.TAX_TOTAL,
    )
    assert (page.REASON_FONDS_TOTAL, page.REASON_LINE_18, page.REASON_NO_FORECAST) == (
        rb.REASON_FONDS,
        rb.REASON_LINE_18,
        rb.REASON_NO_FORECAST,
    )
    assert set(page.PAGE.marts) == set(DOWNLOADS)


@pytest.mark.parametrize(
    "published",
    [(), (page.REVENUE,), (page.BALANCE_MONTHS, page.CHECK), ALL],
    ids=["none", "revenue", "months and check", "all"],
)
def test_the_page_builds_with_no_mart_a_part_of_them_or_all_and_gives_one_file_for_each(
    tmp_path: Path, marts_in: Any, published: tuple[Any, ...]
) -> None:
    marts_in(published)

    site = build(tmp_path / "site", page.PAGE)

    html = (site / "recettes-et-solde.html").read_text(encoding="utf-8")
    files = sorted(p.name for p in site.glob("recettes-et-solde.*.data.json"))
    names = [DOWNLOADS[ref] for ref in published]
    names += [name for ref, name in ALL_YEARS_FILES.items() if ref in published]
    assert files == sorted(f"recettes-et-solde.{name}.data.json" for name in names)
    balance = {page.BALANCE_YEARS, page.BALANCE_MONTHS}
    missing = len(set(ALL) - balance - set(published))
    if not balance & set(published):
        missing += 1  # one message for the whole balance section
    assert html.count("Les données de cette partie ne sont pas encore publiées.") == missing


BALANCE_DEFICITS = (
    balance_frame(
        (2023, "-160.00", "-170.00"), (2024, "-140.00", "-120.00"), (2025, "-140.00", "-150.00")
    ),
    [
        "à la fin de 2025, c’est un déficit : ce montant manquait pour couvrir ses dépenses",
        "est un déficit de 150,0 Md€, contre un déficit de 140,0 Md€ au budget voté",
        "Depuis 2023, le déficit le plus grand est de 170,0 Md€, en 2023, et le plus petit de "
        "120,0 Md€, en 2024.",
    ],
)
BALANCE_MIXED = (
    balance_frame((2023, "-10.00", "-20.00"), (2024, "40.00", "50.00"), (2025, "25.00", "30.00")),
    [
        "Depuis 2023, le solde le plus bas est un déficit de 20,0 Md€ en 2023 et le plus haut "
        "un excédent de 50,0 Md€ en 2024.",
    ],
)
BALANCE_SURPLUS = (
    balance_frame((2023, "10.00", "20.00"), (2024, "40.00", "50.00"), (2025, "25.00", "30.00")),
    [
        "à la fin de 2025, c’est un excédent : ce montant restait une fois ses dépenses couvertes",
        "est un excédent de 30,0 Md€, contre un excédent de 25,0 Md€ au budget voté",
        "Depuis 2023, l’excédent le plus grand est de 50,0 Md€, en 2024, et le plus petit de "
        "20,0 Md€, en 2023.",
    ],
)


@pytest.mark.parametrize(
    ("balance", "expected", "value"),
    [(*BALANCE_DEFICITS, 150.0), (*BALANCE_SURPLUS, 30.0), (*BALANCE_MIXED, 30.0)],
    ids=["deficit", "surplus", "mixed"],
)
def test_the_balance_of_the_first_screen_says_deficit_or_surplus_with_the_lowest_and_highest_year(
    marts_in: Any, balance: pd.DataFrame, expected: list[str], value: float
) -> None:
    content = page.PAGE.content(marts_in(budget_balance_years=balance))

    text = first_screen(content)
    for sentence in expected:
        assert sentence in text
    assert content.key_figures[1].value == value


def revenue_without(*dropped: int) -> pd.DataFrame:
    rows = frames(None)["revenue_vote_execution"]
    return rows[~rows["year"].isin(dropped)]


@pytest.mark.parametrize(
    ("replaced", "present", "absent"),
    [
        pytest.param(
            {},
            [
                "En 2025, l’État a encaissé 360,0 Md€ de recettes nettes, soit 5,0 Md€ de moins "
                "que le budget voté",
                "un écart de 1,4 %",
                "Depuis 2023, le plus bas est 350,0 Md€ en 2023 et le plus haut 380,0 Md€ en 2024.",
                "Cet écart ne dit pas qu’il y a eu une faute : c’est la différence entre la "
                "prévision votée et l’argent encaissé.",
            ],
            [],
            id="below the vote, three years since the break",
        ),
        pytest.param(
            {"revenue_vote_execution": revenue_without(2025)},
            ["En 2024, l’État a encaissé 380,0 Md€ de recettes nettes, soit 10,0 Md€ de plus"],
            [],
            id="above the vote",
        ),
        pytest.param(
            {"revenue_vote_execution": revenue_without(2024, 2025)},
            ["En 2023, l’État a encaissé 350,0 Md€"],
            ["le plus bas est"],
            id="one year since the break gives no lowest and highest",
        ),
    ],
)
def test_the_revenue_of_the_first_screen_gives_the_gap_and_the_lowest_and_highest_year(
    marts_in: Any, replaced: dict[str, pd.DataFrame], present: list[str], absent: list[str]
) -> None:
    content = page.PAGE.content(marts_in(**replaced))

    text = first_screen(content)
    for sentence in present:
        assert sentence in text
    for sentence in absent:
        assert sentence not in text


def test_the_first_screen_explains_its_words_and_keeps_the_tables_out_of_its_points(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    text = first_screen(content)
    for explained in (
        "milliards d’euros (Md€)",
        "après déduction des impôts remboursés ou annulés et avant ce que l’État reverse aux "
        "collectivités territoriales et à l’Union européenne",
        "comptabilité budgétaire de l’État, qui compte ce qui est encaissé et payé dans l’année",
        "la prévision de recettes adoptée par le Parlement",
        "comptes spéciaux, des comptes à part",
        "budgets annexes, ceux de certains services de l’État",
    ):
        assert explained in text
    assert len(content.key_points) == 3
    assert "totaux" not in text and "séries" not in text


def test_the_headline_is_the_latest_year_with_a_collected_amount_not_a_voted_only_year(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    assert content.key_figures[0].value == 360.0
    assert "en 2025" in text_of(content.key_figures[0].sentence.parts)
    assert "2026" not in first_screen(content)


def test_a_total_whose_lines_do_not_add_up_shows_both_numbers_the_size_of_the_gap_and_its_reason(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    table = table_of(content, "Totaux dont la somme")
    assert [c.header for c in table.columns] == [
        "Total publié (Md€)",
        "Somme des lignes (Md€)",
        "Écart : total moins somme (Md€)",
    ]
    assert [(r.name, r.values) for r in table.rows] == [
        ("2019, budget exécuté : dépenses nettes du budget général", (100.0, 106.0, -6.0)),
        ("2020, budget exécuté : dépenses nettes du budget général", (100.0, 153.0, -53.0)),
        ("2022, budget voté : prélèvements sur les recettes", (70.0, 74.0, -4.0)),
    ]
    text = words(content)
    assert "Pour 3 totaux, la somme des lignes s’écarte du total publié de plus d’un euro" in text
    assert "4,00 Md€ au plus petit (2022) et de 53,00 Md€ au plus grand (2020)" in text
    assert "Pour 4 totaux sur 5, la source donne les lignes" in text
    levies = paragraph_with(content, "comptés en positif dans ce tableau")
    assert cited(levies) == [table_of(content, "Recettes de 2024")]
    assert "et en négatif dans le détail ligne par ligne (" in text_of(levies.parts)


def test_the_levies_sentence_is_left_out_when_no_levy_total_is_in_the_table(
    marts_in: Any,
) -> None:
    check = frames(None)["legislative_totals_check"]
    no_levy = check[~((check["total_label"] == rb.PSR_TOTAL) & check["is_marked"])]

    content = page.PAGE.content(marts_in(legislative_totals_check=no_levy))

    assert "comptés en positif" not in words(content)


def test_the_levies_sentence_names_no_table_that_is_not_published(marts_in: Any) -> None:
    content = page.PAGE.content(marts_in((page.CHECK,)))

    levies = paragraph_with(content, "comptés en positif dans ce tableau")
    assert cited(levies) == [] and "négatif" not in text_of(levies.parts)


def test_the_years_with_no_forecast_for_the_fonds_de_concours_have_no_value_and_no_gap(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    table = table_of(content, "Fonds de concours")
    assert [c.header for c in table.columns] == [
        "Encaissé (Md€)",
        "Budget voté (Md€)",
        "Écart : encaissé moins voté (Md€)",
    ]
    rows = {r.name: r.values for r in table.rows}
    assert rows == {"2022": (7.0, None, None), "2023": (6.0, None, None), "2024": (8.0, 6.0, 2.0)}
    section = next(s for s in content.sections if s.heading == "Ce que l’État a encaissé")
    note = next(
        i
        for i, b in enumerate(section.blocks)
        if "donne 0 pour le budget voté des fonds" in text_of(getattr(b, "parts", ()))
    )
    assert note < section.blocks.index(table)
    text = words(content)
    assert "De 2022 à 2023, le fichier de la Direction générale des Finances publiques donne 0" in (
        text
    )
    assert "aucune prévision" not in text


def test_the_lines_come_by_code_with_the_levies_negative_and_their_gap_in_percent_signed(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    table = table_of(content, "Recettes de 2024")
    assert [c.header for c in table.columns] == [
        "Encaissé (Md€)",
        "Budget voté (Md€)",
        "Écart : encaissé moins voté (Md€)",
        "Écart (% du budget voté)",
    ]
    assert [(r.name, r.values, r.total) for r in table.rows] == [
        ("11 - Impôt sur le revenu (total)", (9.0, 10.0, -1.0, -10.0), False),
        (LINE_17, (6.0, 5.0, 1.0, 20.0), False),
        ("31 - Levies (total)", (-5.0, -4.0, -1.0, -25.0), False),
        ("51 - Fonds (total)", (7.0, 0.0, None, None), False),
        ("Recettes fiscales (total)", (15.0, 15.0, None, None), True),
        ("Prélèvements sur les recettes (total)", (-5.0, -4.0, -1.0, -25.0), True),
        ("Fonds de concours et attributions de produits (total)", (7.0, 0.0, None, None), True),
    ]


def test_a_line_with_no_code_follows_the_lines_of_its_category_and_the_totals_come_last() -> None:
    def line(category: str, code: str | None, level: int = 3) -> dict[str, Any]:
        return {"category": category, "line_code": code, "hierarchy_level": level, "id": code}

    records = [
        line("B (total)", None, 4),
        line("B", None),
        line("A (total)", None, 4),
        line("B", "21"),
        line("B", "22"),
        line("A", "12"),
        line("A", "11"),
    ]

    ordered = page.section_order(records)

    assert [(r["category"], r["line_code"]) for r in ordered] == [
        ("A", "11"),
        ("A", "12"),
        ("B", "21"),
        ("B", "22"),
        ("B", None),
        ("A (total)", None),
        ("B (total)", None),
    ]


def test_the_notes_of_the_detail_say_which_years_it_covers_and_why_the_totals_differ_from_the_law(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    section = next(s for s in content.sections if s.heading.startswith("Le détail de 2024"))
    table = table_of(content, "Recettes de 2024")
    position = section.blocks.index(table)
    before = " ".join(
        text_of(b.parts) for b in section.blocks[:position] if isinstance(b, Paragraph)
    )
    assert position == len(section.blocks) - 1
    assert "Pour les autres années de 2022 à 2026, cette page ne montre que les totaux" in before
    assert "En 2023, le fichier ne dit pas que l’encaissé est net" in before
    assert "nous n’en faisons donc pas de tableau ligne par ligne" in before
    assert "Pas d’écart sur la ligne 18 ni sur le total des recettes fiscales" in before
    assert "ne se comparent pas" not in before
    assert "« 17 - … (total) (total) »" in before
    assert "« Prélèvements sur les recettes de l’État (total) »" in before
    assert "15,00 Md€ dans ce tableau et de 8,00 Md€ dans la loi de finances" in before
    assert "soit 7,00 Md€ de plus" in before and "2,00 Md€ de moins que le voté" in before
    assert "valeur absolue du budget voté" in before
    assert before.count("sont négatifs dans ce tableau") == 1

    sections = frames(None)["revenue_sections_vote_execution"]
    plain = sections[sections["no_gap_reason"].isna()]
    without = page.PAGE.content(marts_in(revenue_sections_vote_execution=plain))
    assert "(total) (total)" not in words(without)
    assert "lignes 51 et 55" not in words(without)


def test_the_gap_to_the_law_is_left_out_when_the_revenue_mart_is_not_published(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in((page.SECTIONS,)))

    text = words(content)
    assert "dans la loi de finances" not in text
    assert "Le détail par ligne n’existe ici que pour 2024." in text
    assert "Pour les autres années" not in text


def test_the_table_says_which_years_have_the_refunds_of_local_taxes_off_and_the_text_why(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    drawn = chart_of(content, "Recettes nettes")
    assert drawn.table is not None
    assert [c.header for c in drawn.table.columns] == [
        "Encaissé (Md€)",
        "Budget voté (Md€)",
        "Écart : encaissé moins voté (Md€)",
        "Impôts locaux remboursés déduits",
    ]
    assert {r.name: r.values for r in drawn.table.rows} == {
        "2022": (330.0, 300.0, 30.0, "oui"),
        "2023": (350.0, 360.0, -10.0, "non"),
        "2024": (380.0, 370.0, 10.0, "non"),
        "2025": (360.0, 365.0, -5.0, "non"),
        "2026": (None, 380.0, None, "non"),
    }
    section = next(s for s in content.sections if s.heading == "Ce que l’État a encaissé")
    note = next(
        i
        for i, b in enumerate(section.blocks)
        if "Rupture de série" in text_of(getattr(b, "parts", ()))
    )
    assert note < section.blocks.index(drawn)
    assert "(les prélèvements sur les recettes, 69,0 Md€ en 2025)" in words(content)


def test_a_bar_chart_draws_the_voted_amount_in_outline_and_the_executed_one_filled(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    for title, concept, voted, other in (
        (
            "Recettes nettes",
            "revenue",
            {2023: 360.0, 2024: 370.0, 2026: 380.0},
            {2023: 350.0, 2024: 380.0, 2026: None},
        ),
        (
            "Solde budgétaire de l’État par année",
            "balance",
            {2023: -160.0, 2025: -140.0},
            {2023: -170.0, 2025: -150.0},
        ),
    ):
        spec = chart_of(content, title).spec
        for stage, expected in (("voted", voted), ("outturn", other)):
            drawn = drawn_levels(spec, f"fill.{concept}.{stage}")
            assert {year: drawn[year] for year in expected} == expected


def test_the_table_of_the_balance_by_year_gives_the_three_amounts_of_each_year(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    drawn = chart_of(content, "Solde budgétaire de l’État par année")
    assert drawn.table is not None
    assert [c.header for c in drawn.table.columns] == [
        "Exécuté (Md€)",
        "Budget voté (Md€)",
        "Écart : exécuté moins voté (Md€)",
    ]
    assert {r.name: r.values for r in drawn.table.rows} == {
        "2023": (-170.0, -160.0, -10.0),
        "2024": (-120.0, -140.0, 20.0),
        "2025": (-150.0, -140.0, -10.0),
    }


def test_the_months_of_a_year_are_one_chart_of_the_total_or_of_each_month_alone(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    drawn = chart_of(content, "Solde budgétaire de l’État, mois par mois")
    total = {"vue": page.FROM_JANUARY}
    alone = {"vue": page.OF_MONTH}
    levels = {
        (year, name): drawn_levels(drawn.spec, style, year=year, **view)
        for year in (2024, 2025)
        for name, style, view in (
            ("total", "line.balance.outturn", total),
            ("alone", "fill.balance.outturn", alone),
        )
    }
    assert levels[2024, "total"] == {month: -10.0 * month for month in range(1, 13)}
    assert levels[2024, "alone"] == dict.fromkeys(range(1, 13), -10.0)
    assert levels[2025, "total"] == {1: -5.0, 2: -10.0, 3: -15.0}
    assert levels[2025, "alone"] == {1: -5.0, 2: -5.0, 3: -5.0}
    assert {tuple(r.keys.values()): f"{r.figure} {r.beside}" for r in drawn.readings} == {
        (2024, page.FROM_JANUARY): "−120,0 Md€ fin décembre 2024, total depuis le 1er janvier, "
        "un déficit",
        (2025, page.FROM_JANUARY): "−15,0 Md€ fin mars 2025, total depuis le 1er janvier, "
        "un déficit",
        (2024, page.OF_MONTH): "−10,0 Md€ en décembre 2024, solde du mois seul, un déficit",
        (2025, page.OF_MONTH): "−5,0 Md€ en mars 2025, solde du mois seul, un déficit",
    }
    assert drawn.table is not None
    assert [(r.name, r.values) for r in drawn.table.rows if r.keys == {"year": 2025}] == [
        ("janvier 2025", (-5.0, -5.0)),
        ("février 2025", (-10.0, -5.0)),
        ("mars 2025", (-15.0, -5.0)),
    ]
    assert "le dernier mois publié est mars" in words(content)


def test_a_month_that_the_source_lacks_cuts_the_line_and_has_no_bar_and_no_row(
    marts_in: Any,
) -> None:
    rows = frames(None)["budget_balance_months"].query("year != 2024 or month != 5")

    content = page.PAGE.content(marts_in(budget_balance_months=rows))

    drawn = chart_of(content, "Solde budgétaire de l’État, mois par mois")
    line = drawn_levels(drawn.spec, "line.balance.outturn", year=2024, vue=page.FROM_JANUARY)
    bars = drawn_levels(drawn.spec, "fill.balance.outturn", year=2024, vue=page.OF_MONTH)
    assert (line[4], line[5], line[6]) == (-40.0, None, -60.0)
    assert sorted(bars) == [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12]
    assert drawn.table is not None
    assert "mai 2024" not in [row.name for row in drawn.table.rows]


def test_the_page_gives_one_file_for_each_mart_and_a_second_one_with_all_the_years_of_a_control(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    by_name = {d.name: d for d in content.downloads}
    assert sorted(by_name) == sorted([*DOWNLOADS.values(), *ALL_YEARS_FILES.values()])
    filters = {name: [f.control.name for f in d.filters] for name, d in by_name.items()}
    assert {name: controls for name, controls in filters.items() if controls} == {
        "solde-mensuel": ["year"],
        "flux-du-budget": ["flow_year"],
    }
    every = by_name[ALL_YEARS_FILES[page.BALANCE_MONTHS]]
    assert len(every.rows) == 15
    flows = by_name[ALL_YEARS_FILES[budget_flows.FLOWS]]
    assert set(flows.rows["year"]) == {2024, 2025, 2026}
    assert by_name["solde-mensuel"].title != every.title
    assert {name: d.marts for name, d in by_name.items() if name != "solde-mensuel"} == {
        name: (ref,) for ref, name in DOWNLOADS.items() if ref != page.BALANCE_MONTHS
    } | {name: (ref,) for ref, name in ALL_YEARS_FILES.items()}


@pytest.mark.parametrize(
    ("published", "message"),
    [
        ((page.BALANCE_YEARS,), "Le solde de chaque mois n’est pas encore publié."),
        (
            (page.BALANCE_MONTHS,),
            "Le solde de chaque année n’est pas encore publié.",
        ),
    ],
    ids=["only the years", "only the months"],
)
def test_with_one_balance_mart_the_message_names_the_missing_part_and_not_the_whole_section(
    marts_in: Any, published: tuple[Any, ...], message: str
) -> None:
    content = page.PAGE.content(marts_in(published))

    section = next(s for s in content.sections if s.heading == "Le solde budgétaire de l’État")
    texts = [text_of(b.parts) for b in section.blocks if isinstance(b, Paragraph)]
    assert message in texts
    assert not any("Les données de cette partie" in t for t in texts)


MONTHS_CHART = "figure:has(h3:text-is('Solde budgétaire de l’État, mois par mois'))"


def test_the_year_and_the_view_change_the_chart_its_figure_its_table_and_its_file_by_keyboard(
    browser: Browser, tmp_path: Path, marts_in: Any
) -> None:
    marts_in()
    site = build(tmp_path / "site", page.PAGE)

    with browsing(browser, site) as seen:
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        chart = browsed.locator(MONTHS_CHART)
        year = chart.get_by_label("Année")

        def state(end_of_line: str, bars: int) -> dict[str, Any]:
            """The full state of the part, once the drawing has the last value and the bars."""
            drawing = chart.locator(".chart-view svg")
            expect(drawing).to_contain_text(end_of_line)
            expect(drawing.locator(".mark-rect.role-mark path")).to_have_count(bars)
            name, text = taken(browsed, "Solde budgétaire de chaque mois, année choisie (CSV)")
            return {
                "figure": chart.locator(".chart-figure:visible").all_inner_texts(),
                "sentence": chart.locator(".chart-reading:visible").all_inner_texts(),
                "marks": [
                    path.get_attribute("d")
                    for path in drawing.locator(".role-mark path").element_handles()
                ],
                "texts": sorted(drawing.locator("text").all_text_contents()),
                "table": browsed.locator(
                    "table:has(th:text-is('Mois')) tbody tr:not([hidden])"
                ).all_text_contents(),
                "file": (name, text),
            }

        opening = state("−15,0", 0)
        year.focus()
        browsed.keyboard.press("ArrowUp")
        of_2024 = state("−120,0", 0)
        year.focus()
        browsed.keyboard.press("Tab")
        browsed.keyboard.press("ArrowRight")
        alone = state("déc.", 12)
        year.focus()
        browsed.keyboard.press("Tab")
        browsed.keyboard.press("ArrowLeft")
        year.focus()
        browsed.keyboard.press("ArrowDown")
        undone = state("−15,0", 0)

    assert [len(one["table"]) for one in (opening, of_2024, alone)] == [3, 12, 12]
    assert [len(rows_of(one["file"][1])) - 1 for one in (opening, of_2024, alone)] == [3, 12, 12]
    assert [one["figure"][0][:6] for one in (opening, of_2024, alone)] == [
        "−15,0\u202f",
        "−120,0",
        "−10,0\u202f",
    ]
    assert alone["sentence"] != of_2024["sentence"]
    assert (alone["table"], alone["file"]) == (of_2024["table"], of_2024["file"])
    assert undone == opening


def test_after_a_choice_the_file_of_the_flows_holds_the_rows_of_the_year_and_undoes(
    browser: Browser, tmp_path: Path, marts_in: Any
) -> None:
    marts = marts_in()
    site = build(tmp_path / "site", page.PAGE)
    flows = marts[budget_flows.FLOWS].rows
    flow_button = "Télécharger : Flux du budget général, année choisie (CSV)"

    def shown(browsed: Any, button: str) -> tuple[Any, ...]:
        """The name, header and rows of the file, and the years that the flows table shows."""
        name, text = taken(browsed, button)
        header, *rows = rows_of(text)
        table_years = browsed.locator(
            "table:has(th:text-is('Sens')) tbody tr:visible td:nth-child(3)"
        )
        return name, header, rows, table_years.all_inner_texts()

    with browsing(browser, site) as seen:
        browsed = seen.open("recettes-et-solde.html")
        wait_for_charts(browsed)
        flow_opening = shown(browsed, flow_button)
        browsed.select_option("#filtre-flow_year", "2024")
        flow_2024 = shown(browsed, flow_button)
        browsed.select_option("#filtre-flow_year", "2025")
        flow_undone = shown(browsed, flow_button)

    for name, header, rows, table_years in (flow_opening, flow_2024):
        year = rows[0][header.index("year")]
        assert name == f"flux-du-budget-{year}.csv"
        assert {row[header.index("year")] for row in rows} == {year}
        assert len(rows) == (flows["year"] == int(year)).sum()
        assert set(table_years) == {year}
    assert flow_2024 != flow_opening
    assert flow_undone == flow_opening
