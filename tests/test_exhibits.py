"""The exhibits of a page: numbers and ids, citations, the table of a chart, and the tables."""

import dataclasses
import math
import re
from pathlib import Path

import altair as alt
import pytest

from tests.site_support import CHART_TABLE, PageReader, link_problems, read
from web.charts import chart
from web.exhibits import exhibits_of
from web.model import (
    Chart,
    Cite,
    Column,
    Content,
    Page,
    Paragraph,
    Row,
    Section,
    Site,
    Table,
)
from web.typography import MINUS_SIGN, NARROW_NO_BREAK_SPACE, NO_BREAK_SPACE
from web.writer import render_page, write_site

NNBSP, NBSP = NARROW_NO_BREAK_SPACE, NO_BREAK_SPACE


def drawn(name: str, table: Table | None = CHART_TABLE) -> Chart:
    bars = alt.Chart(alt.Data(values=[{"a": 1}])).mark_bar().encode(x="a:Q")
    return chart(name, f"Le graphique {name}", bars, table=table)


def alone(caption: str | None = "Crédits") -> Table:
    return dataclasses.replace(CHART_TABLE, caption=caption)


def html_of(content: Content) -> str:
    page = Page("page.html", "Page", lambda _: content)
    return render_page(Site(home=page, menu=()), page, content)


def write_page(folder: Path, content: Content) -> PageReader:
    page = Page("page.html", "Page", lambda _: content)
    write_site(Site(home=page, menu=()), {page.path: content}, folder)
    return read(folder, "page.html")


def test_exhibits_are_numbered_by_kind_in_reading_order_and_a_citation_links_to_each(
    tmp_path: Path,
) -> None:
    first, second, table = drawn("un"), drawn("deux"), alone()
    content = Content(
        blocks=(Paragraph("Voir le ", Cite(second), ", puis le ", Cite(table), "."), first),
        sections=(Section("Suite", (table, Paragraph(Cite(first)))),),
        closing=(second,),
    )
    page = write_page(tmp_path, content)

    figures = [attrs for attrs in page.attrs_of("figure") if "id" in attrs]
    assert [attrs["id"] for attrs in figures] == ["graphique-1", "graphique-2"]
    assert [attrs["id"] for attrs in page.attrs_of("div") if attrs.get("id")] == ["tableau-1"]
    names = [text for text in page.text if re.fullmatch(r"(Graphique|Tableau)\xa0\d", text)]
    assert names == [
        *[f"Graphique{NBSP}1"] * 2,
        f"Tableau{NBSP}1",
        *[f"Graphique{NBSP}2"] * 2,
    ]
    hrefs = [
        a["href"]
        for a in page.attrs_of("a")
        if a["href"].startswith("#graphique") or a["href"].startswith("#tableau")
    ]
    assert hrefs == ["#graphique-2", "#tableau-1", "#graphique-1"]
    cited = [
        t for t in page.text if t.lower() in {"graphique\xa01", "graphique\xa02", "tableau\xa01"}
    ]
    assert [t for t in cited if t == t.lower()] == [
        f"graphique{NBSP}2",
        f"tableau{NBSP}1",
        f"graphique{NBSP}1",
    ]
    assert link_problems(tmp_path, "page.html") == []


def test_a_link_to_an_exhibit_that_is_not_on_the_page_is_found_by_the_link_guard(
    tmp_path: Path,
) -> None:
    (tmp_path / "p.html").write_text(
        '<figure id="graphique-1"></figure><a href="#graphique-2">x</a>'
    )
    assert link_problems(tmp_path, "p.html") == ["no id for #graphique-2"]


def test_the_caption_of_a_figure_names_it_and_its_table_has_the_same_hidden_caption(
    tmp_path: Path,
) -> None:
    page = write_page(tmp_path, Content(blocks=(drawn("un"), drawn("deux"))))
    captions = [attrs for tag, attrs in page.tags if tag in {"figcaption", "caption"}]
    assert [(attrs["id"], attrs.get("class")) for attrs in captions] == [
        ("legende-graphique-1", None),
        ("legende-graphique-1-tableau", "visually-hidden"),
        ("legende-graphique-2", None),
        ("legende-graphique-2-tableau", "visually-hidden"),
    ]
    regions = [attrs for attrs in page.attrs_of("div") if attrs.get("role") == "region"]
    assert [attrs["aria-labelledby"] for attrs in regions] == [
        "legende-graphique-1-tableau",
        "legende-graphique-2-tableau",
    ]
    assert {attrs["tabindex"] for attrs in regions} == {"0"}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        pytest.param(Content(blocks=(drawn("un", None),)), "with no table", id="chart-no-table"),
        pytest.param(
            Content(blocks=(drawn("un", alone("Légende")),)), "has a caption", id="chart-caption"
        ),
        pytest.param(Content(blocks=(alone(None),)), "needs a caption", id="table-no-caption"),
        pytest.param(
            Content(blocks=(Paragraph(Cite(drawn("autre"))), drawn("un"))),
            "not on the page",
            id="cite-of-a-chart-not-there",
        ),
        pytest.param(
            Content(blocks=(Paragraph(Cite(alone())), drawn("un"))),
            "not on the page",
            id="cite-of-a-table-not-there",
        ),
        pytest.param(Content(blocks=(drawn("un"), drawn("un"))), "twice", id="chart-twice"),
        pytest.param(Content(blocks=(alone(), alone())), "twice", id="table-twice"),
    ],
)
def test_the_build_stops_on_an_exhibit_that_breaks_a_rule(content: Content, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        exhibits_of(content)
    with pytest.raises(ValueError, match=message):
        html_of(content)


def test_a_chart_with_no_table_stops_the_build_of_the_site_whatever_the_page(
    tmp_path: Path,
) -> None:
    page = Page("page.html", "Page", lambda _: Content(blocks=(drawn("un", None),)))
    with pytest.raises(ValueError, match="with no table"):
        write_site(Site(home=page, menu=()), {page.path: page.content({})}, tmp_path)


def test_numbers_have_the_form_of_the_charts_and_a_total_is_marked(tmp_path: Path) -> None:
    table = Table(
        "Mission",
        (Column("Voté", 1), Column("Écart", 0)),
        (
            Row("Défense", (1234.5, -2.5)),
            Row("Total", (1234.5, -3.0), total=True),
        ),
        "Crédits",
    )
    html = html_of(Content(blocks=(table,)))
    assert f'<td class="number">1{NNBSP}234,5</td>' in html
    assert f'<td class="number">{MINUS_SIGN}3</td>' in html
    assert re.findall(r'<tr class="total">\s*<th scope="row">Total', html)
    assert html.count('class="total"') == 1


def test_headers_are_real_headers_with_a_scope_and_the_caption_is_a_caption() -> None:
    html = html_of(Content(blocks=(alone(),)))
    assert re.findall(r'<th scope="col">Année</th>', html)
    assert re.findall(r'<th scope="col" class="number">Montant', html)
    assert len(re.findall(r'<th scope="row">', html)) == 2
    assert re.search(r'<caption id="legende-tableau-1">.*Tableau\xa01</span> – Crédits', html, re.S)


def test_a_missing_cell_is_a_dash_hidden_from_screen_readers_and_a_hidden_text() -> None:
    table = Table(
        "Programme", (Column("2023", 1), Column("2024", 1)), (Row("Police", (None, 0.0)),), "Un"
    )
    html = html_of(Content(blocks=(table,)))
    missing = (
        '<td class="missing number"><span aria-hidden="true">–</span>'
        '<span class="visually-hidden">pas de valeur</span></td>'
    )
    assert missing in html
    assert html.count("pas de valeur") == 1
    assert '<td class="number">0,0</td>' in html


def test_a_series_with_its_own_years_is_one_row_with_its_years_and_no_missing_cell() -> None:
    """A column per year would leave a « pas de valeur » for each year a series does not cover."""
    laws = [(2014, 2019), (2019, 2025), (2024, 2030)]
    table = Table(
        "Loi de programmation",
        (Column("Années"), Column("Crédits (Md€)", 1)),
        tuple(Row(f"Loi {i}", (f"{a} à {b}", 100.0 + i)) for i, (a, b) in enumerate(laws, 1)),
        "Les lois",
    )
    html = html_of(Content(blocks=(table,)))
    assert "pas de valeur" not in html
    assert "<td>2019 à 2025</td>" in html
    assert '<td class="number">101,0</td>' in html


@pytest.mark.parametrize(
    ("columns", "rows", "message"),
    [
        pytest.param((Column("A", 1),), (Row("x", (math.nan,)),), "not a number", id="nan"),
        pytest.param((Column("A", 1),), (Row("x", (math.inf,)),), "not a number", id="infinity"),
        pytest.param((Column("A", 1),), (Row("x", (True,)),), "holds True", id="bool"),
        pytest.param((Column("A", 1),), (Row("x", ("12",)),), "holds '12'", id="text-in-numbers"),
        pytest.param((Column("A"),), (Row("x", (12.0,)),), "holds 12.0", id="number-in-texts"),
        pytest.param((Column("A", 1),), (Row("x", (1.0, 2.0)),), "2 values", id="too-many"),
        pytest.param((Column("A", 1), Column("B")), (Row("x", (1.0,)),), "1 values", id="too-few"),
        pytest.param((), (Row("x", ()),), "at least one", id="no-column"),
        pytest.param((Column("A", 1),), (), "at least one", id="no-row"),
    ],
)
def test_a_table_that_does_not_fit_its_columns_stops_the_build(
    columns: tuple[Column, ...], rows: tuple[Row, ...], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Table("Mission", columns, rows, "Un")


def test_a_column_refuses_decimals_out_of_range() -> None:
    with pytest.raises(ValueError, match="decimals"):
        Column("A", -1)


def test_a_missing_value_is_none_and_zero_stays_a_number() -> None:
    table = Table("M", (Column("A", 1),), (Row("x", (None,)), Row("y", (0.0,))), "Un")
    assert [row.values for row in table.rows] == [(None,), (0.0,)]


def test_the_style_sheet_hides_text_in_one_class_and_no_rule_hides_a_caption_on_its_own() -> None:
    css = (Path(__file__).resolve().parents[1] / "web/static/style.css").read_text("utf-8")
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    hiding = [
        selector.strip()
        for selector, body in rules
        if re.search(r"clip|clip-path|width:\s*1px|height:\s*1px", body)
    ]
    assert hiding == [".visually-hidden"]
    assert not [s for s, body in rules if "caption" in s and re.search(r"display:\s*none", body)]
