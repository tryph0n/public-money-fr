"""Tests of the page « Recettes et solde » on the marts of `tests/revenue_marts_support.py`."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance import revenue_balance as rb
from tests.download_support import build
from tests.revenue_marts_support import euros, frames, publish
from tests.sources_support import OPEN
from web.build import read_marts
from web.model import Chart, Content, Paragraph, Table
from web.pages import recettes_et_solde as page

DOWNLOADS = {
    page.CHECK: "totaux-verifies",
    page.REVENUE: "recettes",
    page.SECTIONS: "recettes-par-ligne",
    page.BALANCE_YEARS: "solde-annuel",
    page.BALANCE_MONTHS: "solde-mensuel",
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


def text_of(parts: Any) -> str:
    return "".join(part for part in parts if isinstance(part, str))


def words(content: Content) -> str:
    return " ".join(text_of(b.parts) for b in exhibits(content) if isinstance(b, Paragraph))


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
    schemas = {b.table: b.schema for b in rb.builders()}
    for ref in page.PAGE.marts:
        assert set(ref.columns) <= set(schemas[ref.table].columns), ref.table
    assert (page.NET_REVENUE, page.FONDS) == (rb.NET_REVENUE_TOTAL, rb.FONDS_LABEL)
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
    assert files == sorted(f"recettes-et-solde.{DOWNLOADS[ref]}.data.json" for ref in published)
    missing = len(ALL) - len(published)
    assert html.count("Les données de cette partie ne sont pas encore publiées.") == missing


BALANCE_DEFICITS = (
    balance_frame(
        (2023, "-160.00", "-170.00"), (2024, "-140.00", "-120.00"), (2025, "-140.00", "-150.00")
    ),
    [
        "à la fin de 2025, c’est un déficit : ce montant manquait pour couvrir ses dépenses",
        "est un déficit de 150,0 Md€, contre un déficit de 140,0 Md€ au budget voté",
        "Depuis 2023, le solde le plus bas est un déficit de 170,0 Md€ en 2023 et le plus haut "
        "un déficit de 120,0 Md€ en 2024.",
    ],
)
BALANCE_SURPLUS = (
    balance_frame((2023, "10.00", "20.00"), (2024, "40.00", "50.00"), (2025, "25.00", "30.00")),
    [
        "à la fin de 2025, c’est un excédent : ce montant restait une fois ses dépenses couvertes",
        "est un excédent de 30,0 Md€, contre un excédent de 25,0 Md€ au budget voté",
        "Depuis 2023, le solde le plus bas est un excédent de 20,0 Md€ en 2023 et le plus haut "
        "un excédent de 50,0 Md€ en 2024.",
    ],
)


@pytest.mark.parametrize(
    ("balance", "expected", "value"),
    [(*BALANCE_DEFICITS, 150.0), (*BALANCE_SURPLUS, 30.0)],
    ids=["deficit", "surplus"],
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
                "Depuis 2023, première année de la mesure actuelle des recettes nettes, le plus "
                "bas est 350,0 Md€ en 2023 et le plus haut 380,0 Md€ en 2024.",
                "Cet écart n’est ni une faute ni une prévision",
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
            ["première année de la mesure actuelle"],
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
        "après déduction des impôts remboursés ou annulés",
        "comptabilité budgétaire de l’État, qui compte ce qui est encaissé et payé dans l’année",
        "la prévision de recettes adoptée par le Parlement",
        "comptes spéciaux, des comptes à part",
        "budgets annexes, ceux de certains services de l’État",
    ):
        assert explained in text
    assert len(content.key_points) == 3
    assert "totaux" not in text and "séries" not in text


def test_a_total_whose_lines_do_not_add_up_shows_both_numbers_the_size_of_the_gap_and_its_reason(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    table = table_of(content, "Totaux dont la somme")
    assert [(r.name, r.values) for r in table.rows] == [
        ("2019, budget exécuté : dépenses nettes du budget général", (100.0, 106.0, -6.0)),
        ("2020, budget exécuté : dépenses nettes du budget général", (100.0, 153.0, -53.0)),
    ]
    assert "Pour 2 totaux, la somme des lignes s’écarte du total publié de plus d’un euro" in (
        words(content)
    )
    assert "6,00 Md€ au plus petit (2019) et de 53,00 Md€ au plus grand (2020)" in words(content)
    assert "Pour 3 totaux sur 4, la source donne les lignes" in words(content)


def test_the_years_with_no_forecast_for_the_fonds_de_concours_have_no_value_and_no_gap(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    rows = {r.name: r.values for r in table_of(content, "Fonds de concours").rows}
    assert rows == {"2022": (7.0, None, None), "2023": (6.0, None, None), "2024": (8.0, 6.0, 2.0)}
    assert "De 2022 à 2023, la loi de finances initiale ne donne aucune prévision" in words(content)


def test_the_rows_with_a_reason_have_no_gap_and_the_notes_come_before_the_table(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    table = table_of(content, "Recettes de 2024")
    rows = {r.name: r for r in table.rows}
    assert rows["11 - Impôt sur le revenu (total)"].values == (9.0, 10.0, -1.0, -10.0)
    assert rows[LINE_17].values == (6.0, 5.0, None, None)
    assert rows["51 - Fonds (total)"].values == (7.0, 0.0, None, None)
    total = rows["Recettes fiscales (total)"]
    assert total.total and total.values[2:] == (None, None)
    section = next(s for s in content.sections if s.heading.startswith("Le détail de 2024"))
    position = section.blocks.index(table)
    before = " ".join(
        text_of(b.parts) for b in section.blocks[:position] if isinstance(b, Paragraph)
    )
    assert "« 17 - … (total) (total) »" in before
    assert "« Prélèvements sur les recettes de l’État (total) »" in before
    assert "Les libellés des lignes sont ceux de la source" in before

    plain = frames(None)["revenue_sections_vote_execution"].iloc[:1]
    without = page.PAGE.content(marts_in(revenue_sections_vote_execution=plain))
    assert "(total) (total)" not in words(without)
    assert "lignes 51 et 55" not in words(without)


def test_the_break_between_2022_and_2023_is_drawn_and_written_in_the_table(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    drawn = chart_of(content, "Recettes nettes")
    assert drawn.table is not None
    flags = {r.name: r.values[-1] for r in drawn.table.rows}
    assert flags == {"2022": "oui", "2023": "non", "2024": "non", "2025": "non"}
    (rule,) = [unit for unit in units(drawn.spec) if unit["mark"]["type"] == "rule"]
    assert drawn.spec["datasets"][rule["data"]["name"]] == [{"year": 2023}]
    section = next(s for s in content.sections if s.heading == "Ce que l’État a encaissé")
    note = next(
        i
        for i, b in enumerate(section.blocks)
        if "Rupture de série" in text_of(getattr(b, "parts", ()))
    )
    assert note < section.blocks.index(drawn)


def test_a_bar_chart_draws_the_voted_amount_in_outline_and_the_executed_one_filled(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    for title, voted, other in (
        ("Recettes nettes", {2023: 360.0, 2024: 370.0}, {2023: 350.0, 2024: 380.0}),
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


def test_the_total_from_january_and_the_flow_of_a_month_are_two_charts_and_the_year_stops(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    total = chart_of(content, "Solde budgétaire de l’État, total depuis le 1er janvier")
    flow = chart_of(content, "Solde budgétaire de l’État de chaque mois pris seul")
    for drawn, field, march, last in (
        (total, "from_january", -30.0, {"décembre 2024": (-120.0,), "mars 2025": (-15.0,)}),
        (flow, "of_month", -10.0, {"décembre 2024": (-10.0,), "mars 2025": (-5.0,)}),
    ):
        (unit,) = units(drawn.spec)
        assert unit["encoding"]["y"]["field"] == field
        rows = drawn.spec["datasets"][unit["data"]["name"]]
        assert next(r[field] for r in rows if (r["year"], r["month"]) == (2024, 3)) == march
        assert drawn.table is not None
        assert {r.name: r.values for r in drawn.table.rows} == last
    assert "le fichier CSV « Solde budgétaire de chaque mois » les donne tous" in words(content)
    assert total.controls == flow.controls
    (control,) = total.controls
    assert [o.value for o in control.options] == [2024, 2025] and control.chosen == 2025
    assert "le dernier mois publié est mars" in words(content)

    done = frames(None)["budget_balance_months"].query("year == 2024")
    complete = page.PAGE.content(marts_in(budget_balance_months=done))
    assert "n’est pas finie" not in words(complete)


def test_the_page_gives_one_file_for_each_mart_and_the_months_file_follows_the_year(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in())

    assert sorted(d.name for d in content.downloads) == sorted(DOWNLOADS.values())
    (months,) = [d for d in content.downloads if d.name == "solde-mensuel"]
    (filter_,) = months.filters
    assert filter_.control.name in months.rows.columns
    assert {d.name: d.marts for d in content.downloads if d.name != "solde-mensuel"} == {
        name: (ref,) for ref, name in DOWNLOADS.items() if ref != page.BALANCE_MONTHS
    }
