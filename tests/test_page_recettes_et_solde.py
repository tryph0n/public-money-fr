"""Tests of « Recettes et solde budgétaire » on the marts of `tests/revenue_marts_support.py`."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from playwright.sync_api import Browser

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance import budget_flows as bf
from projects.public_finance import revenue_balance as rb
from projects.public_finance.totals_check import SPENDING_TOTAL
from tests import budget_flows_marts_support
from tests.browser_support import browsing, wait_for_charts
from tests.download_support import build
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


def units(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield each unit of a spec that draws a mark, however deep its layers lie."""
    if "mark" in spec:
        yield spec
    for layer in spec.get("layer", []):
        yield from units(layer)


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


def test_the_break_between_2022_and_2023_is_drawn_and_written_in_the_table(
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
    (rule,) = [unit for unit in units(drawn.spec) if unit["mark"]["type"] == "rule"]
    assert drawn.spec["datasets"][rule["data"]["name"]] == [{"year": 2023}]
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

    for title, voted, other in (
        ("Recettes nettes", {2023: 360.0, 2024: 370.0, 2026: 380.0}, {2023: 350.0, 2024: 380.0}),
        (
            "Solde budgétaire de l’État par année",
            {2023: -160.0, 2025: -140.0},
            {2023: -170.0, 2025: -150.0},
        ),
    ):
        spec = chart_of(content, title).spec
        by_style = {
            u["mark"]["style"].rsplit(".", 1)[1]: u
            for u in units(spec)
            if u["mark"]["type"] == "bar"
        }
        for style, expected in (("voted", voted), ("outturn", other)):
            rows = spec["datasets"][by_style[style]["data"]["name"]]
            assert {r["year"]: r["amount"] for r in rows if r["year"] in expected} == expected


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


def test_the_total_from_january_and_the_flow_of_a_month_are_two_charts_and_the_year_stops(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    total = chart_of(content, "Solde budgétaire de l’État, total depuis le 1er janvier")
    flow = chart_of(content, "Solde budgétaire de l’État de chaque mois pris seul")
    for drawn, field, march, last, figures in (
        (
            total,
            "from_january",
            -30.0,
            {"décembre 2024": (-120.0,), "mars 2025": (-15.0,)},
            {2024: "−120,0 Md€", 2025: "−15,0 Md€"},
        ),
        (
            flow,
            "of_month",
            -10.0,
            {"décembre 2024": (-10.0,), "mars 2025": (-5.0,)},
            {2024: "−10,0 Md€", 2025: "−5,0 Md€"},
        ),
    ):
        (unit,) = units(drawn.spec)
        assert unit["encoding"]["y"]["field"] == field
        rows = drawn.spec["datasets"][unit["data"]["name"]]
        assert next(r[field] for r in rows if (r["year"], r["month"]) == (2024, 3)) == march
        assert drawn.table is not None
        assert {r.name: r.values for r in drawn.table.rows} == last
        assert {r.keys["year"]: r.figure for r in drawn.readings} == figures
    text = words(content)
    both = paragraph_with(content, "Le choix de l’année, au-dessus du ")
    assert cited(both) == [total, flow]
    assert total.controls == flow.controls
    (control,) = total.controls
    assert [o.value for o in control.options] == [2024, 2025] and control.chosen == 2025
    assert "L’année 2025 n’est pas complète : le dernier mois publié est mars" in text

    done = frames(None)["budget_balance_months"].query("year == 2024")
    complete = page.PAGE.content(marts_in(budget_balance_months=done))
    assert "n’est pas complète" not in words(complete)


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
    assert f"le fichier CSV « {every.title} » les donne tous" in words(content)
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


def test_after_a_choice_in_each_control_each_file_holds_the_rows_of_the_year_and_undoes(
    browser: Browser, tmp_path: Path, marts_in: Any
) -> None:
    marts = marts_in()
    site = build(tmp_path / "site", page.PAGE)
    flows = marts[budget_flows.FLOWS].rows
    months = marts[page.BALANCE_MONTHS].rows
    flow_button = "Télécharger : Flux du budget général, année choisie (CSV)"
    month_button = "Télécharger : Solde budgétaire de chaque mois, année choisie (CSV)"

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
        month_opening = shown(browsed, month_button)
        browsed.select_option("#filtre-flow_year", "2024")
        flow_2024 = shown(browsed, flow_button)
        browsed.select_option("#filtre-year", "2024")
        month_2024 = shown(browsed, month_button)
        browsed.select_option("#filtre-flow_year", "2025")
        browsed.select_option("#filtre-year", "2025")
        flow_undone = shown(browsed, flow_button)
        month_undone = shown(browsed, month_button)

    for name, header, rows, table_years in (flow_opening, flow_2024):
        year = rows[0][header.index("year")]
        assert name == f"flux-du-budget-{year}.csv"
        assert {row[header.index("year")] for row in rows} == {year}
        assert len(rows) == (flows["year"] == int(year)).sum()
        assert set(table_years) == {year}
    assert flow_2024 != flow_opening
    assert flow_undone == flow_opening
    for _, header, rows, _ in (month_opening, month_2024):
        year = rows[0][header.index("year")]
        assert {row[header.index("year")] for row in rows} == {year}
        assert len(rows) == (months["year"] == int(year)).sum()
    assert (len(month_opening[2]), len(month_2024[2])) == (3, 12)
    assert month_undone == month_opening
