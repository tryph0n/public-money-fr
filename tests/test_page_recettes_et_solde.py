"""Tests of the page « Recettes et solde » on small marts written with the schemas of the marts."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import write_table
from projects.public_finance import revenue_balance as rb
from tests.download_support import build
from tests.sources_support import OPEN
from web.build import read_marts
from web.model import Chart, Content, Paragraph, Table
from web.pages import recettes_et_solde as page

NET = rb.NET_REVENUE_TOTAL
SPENDING = "Total dépenses nettes du budget général"
TOTAL_17 = "Recettes fiscales (total)"
LINE_17 = "17 - Enregistrement, timbre, autres contributions et taxes indirectes (total)"
SCHEMAS = {
    page.CHECK: (rb.CHECK_SCHEMA, rb.CHECK_KEY),
    page.REVENUE: (rb.REVENUE_SCHEMA, rb.REVENUE_KEY),
    page.SECTIONS: (rb.SECTIONS_SCHEMA, rb.SECTIONS_KEY),
    page.BALANCE_YEARS: (rb.BALANCE_YEARS_SCHEMA, rb.BALANCE_YEARS_KEY),
    page.BALANCE_MONTHS: (rb.BALANCE_MONTHS_SCHEMA, rb.BALANCE_MONTHS_KEY),
}


def euros(billions: str | None) -> Decimal | None:
    """Return an amount written in billions as euros, as the marts hold them."""
    return None if billions is None else Decimal(billions) * 1_000_000_000


def frames() -> dict[Any, pd.DataFrame]:
    """Return a small frame for each mart, with the cases that the page tells apart."""
    check = [
        (2019, "Exécution", SPENDING, "100.00", "106.00", "-6.00", True),
        (2019, "LFI", rb.PSR_TOTAL, "70.00", "70.00", "0.00", False),
        (2024, "Dernière LFR/LFG", SPENDING, "90.00", None, None, False),
    ]
    revenue = [
        (2022, NET, "300.00", "330.00", "30.00", 10.0, None),
        (2023, NET, "360.00", "350.00", "-10.00", -2.78, None),
        (2022, rb.FONDS_LABEL, "0.00", "7.00", None, None, rb.REASON_NO_FORECAST),
        (2023, rb.FONDS_LABEL, "0.00", "6.00", None, None, rb.REASON_NO_FORECAST),
        (2024, rb.FONDS_LABEL, "6.00", "8.00", "2.00", 33.3, None),
    ]
    sections = [
        (2024, 3, "Recettes fiscales", "11 - Impôt sur le revenu (total)", "10", "9", "-1", -10.0),
        (2024, 3, "Recettes fiscales", LINE_17, "5", "6", None, None, rb.REASON_LINE_18),
        (2024, 3, "Fonds de concours", "51 - Fonds (total)", "0", "7", None, None, rb.REASON_FONDS),
        (2024, 4, "Recettes fiscales (total)", TOTAL_17, "15", "15", None, None, rb.REASON_LINE_18),
    ]  # fmt: skip
    months = [(2024, m, f"{-10 * m}.00", "-10.00") for m in range(1, 13)]
    months += [(2025, m, f"{-5 * m}.00", "-5.00") for m in (1, 2, 3)]
    return {
        page.CHECK: pd.DataFrame(
            [
                {
                    "year": y,
                    "legislative_text": t,
                    "total_label": label,
                    "total_eur": euros(total),
                    "lines_sum_eur": euros(total_sum),
                    "gap_eur": euros(gap),
                    "is_marked": marked,
                    "source_id": OPEN,
                }
                for y, t, label, total, total_sum, gap, marked in check
            ]
        ),  # fmt: skip
        page.REVENUE: pd.DataFrame(
            [
                {
                    "year": y,
                    "line_label": label,
                    "voted_eur": euros(v),
                    "executed_eur": euros(e),
                    "gap_eur": euros(g),
                    "gap_pct": pct,
                    "no_gap_reason": reason,
                    "source_id": OPEN,
                }
                for y, label, v, e, g, pct, reason in revenue
            ]
        ),  # fmt: skip
        page.SECTIONS: pd.DataFrame(
            [
                {
                    "year": s[0],
                    "hierarchy_level": s[1],
                    "category": s[2],
                    "line_label": s[3],
                    "line_code": None,
                    "voted_eur": euros(s[4]),
                    "collected_eur": euros(s[5]),
                    "gap_eur": euros(s[6]),
                    "gap_pct": s[7],
                    "no_gap_reason": s[8] if len(s) > 8 else None,
                    "voted_source_id": OPEN,
                    "collected_source_id": OPEN,
                }
                for s in sections
            ]
        ),  # fmt: skip
        page.BALANCE_YEARS: pd.DataFrame(
            [
                {
                    "year": 2023,
                    "voted_eur": euros("-160.00"),
                    "executed_eur": euros("-170.00"),
                    "gap_eur": euros("-10.00"),
                    "source_id": OPEN,
                },
                {
                    "year": 2024,
                    "voted_eur": euros("-140.00"),
                    "executed_eur": euros("-150.00"),
                    "gap_eur": euros("-10.00"),
                    "source_id": OPEN,
                },
            ]
        ),  # fmt: skip
        page.BALANCE_MONTHS: pd.DataFrame(
            [
                {
                    "year": y,
                    "month": m,
                    "balance_from_january_eur": euros(total),
                    "balance_of_month_eur": euros(flow),
                    "source_id": OPEN,
                }
                for y, m, total, flow in months
            ]
        ),  # fmt: skip
    }


SCHEMAS_BY_NAME = {"months": page.BALANCE_MONTHS, "sections": page.SECTIONS}


def write_marts(folder: Path, refs: tuple[Any, ...], replaced: dict[Any, pd.DataFrame]) -> None:
    for ref in refs:
        schema, key = SCHEMAS[ref]
        frame = replaced.get(ref, frames()[ref]).astype({"year": "int16"})
        if "month" in frame:
            frame = frame.astype({"month": "int8"})
        if "hierarchy_level" in frame:
            frame = frame.astype({"hierarchy_level": "int8"})
        path = folder / ref.dataset / f"{ref.table}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_table(frame, ref.table, path, [OPEN], schema=schema, key=key)


@pytest.fixture
def marts_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Return a function that publishes some marts of the page in a folder and reads them.

    A keyword argument replaces the frame of a mart: `publish(*refs, months=frame)`.
    """

    def publish(*refs: Any, **replaced: pd.DataFrame) -> Any:
        folder = tmp_path / "marts"
        write_marts(
            folder, refs, {SCHEMAS_BY_NAME[name]: frame for name, frame in replaced.items()}
        )
        monkeypatch.setenv(MARTS_DIR_ENV, str(folder))
        return read_marts(page.PAGE)

    return publish


DOWNLOADS = {
    page.CHECK: "totaux-verifies",
    page.REVENUE: "recettes",
    page.SECTIONS: "recettes-par-ligne",
    page.BALANCE_YEARS: "solde-annuel",
    page.BALANCE_MONTHS: "solde-mensuel",
}


def exhibits(content: Content) -> Iterator[Any]:
    yield from (*content.blocks, *(b for s in content.sections for b in s.blocks))


def table_of(content: Content, caption_start: str) -> Table:
    (found,) = [
        b for b in exhibits(content) if isinstance(b, Table) and b.caption.startswith(caption_start)
    ]
    return found


def chart_of(content: Content, name_start: str) -> Chart:
    (found,) = [
        b for b in exhibits(content) if isinstance(b, Chart) and b.title.startswith(name_start)
    ]
    return found


def units(spec: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield each unit of a spec that draws a mark, however deep its layers lie."""
    if "mark" in spec:
        yield spec
    for layer in spec.get("layer", []):
        yield from units(layer)


def words(content: Content) -> str:
    parts = (part for b in exhibits(content) if isinstance(b, Paragraph) for part in b.parts)
    return " ".join(part for part in parts if isinstance(part, str))


def test_the_marts_and_the_labels_of_the_page_are_those_that_the_builder_publishes() -> None:
    for ref, (schema, _) in SCHEMAS.items():
        assert set(ref.columns) <= set(schema.columns), ref.table
    assert (page.NET_REVENUE, page.FONDS) == (rb.NET_REVENUE_TOTAL, rb.FONDS_LABEL)
    assert (page.REASON_FONDS_TOTAL, page.REASON_LINE_18, page.REASON_NO_FORECAST) == (
        rb.REASON_FONDS,
        rb.REASON_LINE_18,
        rb.REASON_NO_FORECAST,
    )
    assert set(page.PAGE.marts) == set(SCHEMAS)


@pytest.mark.parametrize(
    "published",
    [(), (page.REVENUE,), (page.BALANCE_MONTHS, page.CHECK), tuple(SCHEMAS)],
    ids=["none", "revenue", "months and check", "all"],
)
def test_the_page_builds_with_no_mart_a_part_of_them_or_all_and_gives_one_file_for_each(
    tmp_path: Path, marts_in: Any, published: tuple[Any, ...]
) -> None:
    marts_in(*published)

    site = build(tmp_path / "site", page.PAGE)

    html = (site / "recettes-et-solde.html").read_text(encoding="utf-8")
    files = sorted(p.name for p in site.glob("recettes-et-solde.*.data.json"))
    assert files == sorted(f"recettes-et-solde.{DOWNLOADS[ref]}.data.json" for ref in published)
    missing = len(SCHEMAS) - len(published)
    assert html.count("Les données de cette partie ne sont pas encore publiées.") == missing


def test_the_first_screen_gives_what_came_in_and_the_deficit_of_the_latest_year(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    revenue, balance = content.key_figures
    assert (revenue.value, revenue.unit) == (350.0, "Md€")
    assert "en 2023" in str(revenue.sentence.parts[0])
    assert (balance.value, balance.unit) == (150.0, "Md€")
    assert "à la fin de 2024 est un déficit" in str(balance.sentence.parts[0])
    gap_point = str(content.key_points[0].parts[0])
    assert "En 2023, l’État a encaissé 350,0 Md€" in gap_point
    assert "10,0 Md€ de moins que le budget voté" in gap_point


def test_a_total_whose_lines_do_not_add_up_shows_both_numbers_and_its_reason(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    table = table_of(content, "Totaux dont la somme")
    (row,) = table.rows
    assert row.name == "2019, budget exécuté : dépenses nettes du budget général"
    assert row.values == (100.0, 106.0, -6.0)
    assert "de plus d’un euro" in words(content)
    assert "Pour 2 totaux sur 3, la source donne les lignes" in words(content)


def test_the_years_with_no_forecast_for_the_fonds_de_concours_have_no_value_and_no_gap(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    rows = {r.name: r.values for r in table_of(content, "Fonds de concours").rows}
    assert rows == {"2022": (None, 7.0, None), "2023": (None, 6.0, None), "2024": (6.0, 8.0, 2.0)}
    assert "De 2022 à 2023, la loi de finances initiale ne donne aucune prévision" in words(content)


def test_the_rows_with_a_reason_have_no_gap_and_the_reason_is_written_only_when_a_row_has_it(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    table = table_of(content, "Recettes de 2024")
    rows = {r.name: r for r in table.rows}
    assert rows["11 - Impôt sur le revenu (total)"].values == (10.0, 9.0, -1.0, -10.0)
    assert rows[LINE_17].values == (5.0, 6.0, None, None)
    assert rows["51 - Fonds (total)"].values == (0.0, 7.0, None, None)
    total = rows["Recettes fiscales (total)"]
    assert total.total and total.values[2:] == (None, None)
    assert "la ligne 18" in words(content)
    assert "lignes 51 et 55" in words(content)

    plain = frames()[page.SECTIONS].iloc[:1]
    without = page.PAGE.content(marts_in(*SCHEMAS, sections=plain))
    assert "la ligne 18" not in words(without)
    assert "lignes 51 et 55" not in words(without)


def test_the_break_between_2022_and_2023_is_drawn_and_written_in_the_table(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    drawn = chart_of(content, "Recettes nettes")
    assert drawn.table is not None
    flags = {r.name: r.values[-1] for r in drawn.table.rows}
    assert flags == {"2022": "oui", "2023": "non"}
    (rule,) = [unit for unit in units(drawn.spec) if unit["mark"]["type"] == "rule"]
    assert drawn.spec["datasets"][rule["data"]["name"]] == [{"year": 2023}]
    assert "Rupture de série" in words(content)


def test_the_total_from_january_and_the_flow_of_a_month_are_two_charts_and_the_year_stops(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    total = chart_of(content, "Solde budgétaire de l’État, total depuis le 1er janvier")
    flow = chart_of(content, "Solde budgétaire de l’État de chaque mois pris seul")
    assert total.table is not None and flow.table is not None
    in_march = {t.name: t.values for t in total.table.rows if t.keys["year"] == 2024}
    flows = {t.name: t.values for t in flow.table.rows if t.keys["year"] == 2024}
    assert in_march["mars 2024"] == (-30.0,)
    assert flows["mars 2024"] == (-10.0,)
    assert total.controls == flow.controls
    (control,) = total.controls
    assert [o.value for o in control.options] == [2024, 2025] and control.chosen == 2025
    assert "le dernier mois publié est mars" in words(content)

    done = frames()[page.BALANCE_MONTHS].query("year == 2024")
    complete = page.PAGE.content(marts_in(*SCHEMAS, months=done))
    assert "dernier mois publié" not in words(complete)


def test_the_page_gives_one_file_for_each_mart_and_the_months_file_follows_the_year(
    marts_in: Any,
) -> None:
    content = page.PAGE.content(marts_in(*SCHEMAS))

    assert sorted(d.name for d in content.downloads) == sorted(DOWNLOADS.values())
    (months,) = [d for d in content.downloads if d.name == "solde-mensuel"]
    (filter_,) = months.filters
    assert filter_.control.name in months.rows.columns
    assert {d.name: d.marts for d in content.downloads if d.name != "solde-mensuel"} == {
        name: (ref,) for ref, name in DOWNLOADS.items() if ref != page.BALANCE_MONTHS
    }
