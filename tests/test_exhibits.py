"""The exhibits of a page: numbers and ids, citations, the table of a chart, and the tables."""

import dataclasses
import math
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import pytest

from tests.site_support import CHART_TABLE, PageReader, complete, link_problems, read
from web.charts import chart, stages
from web.exhibits import exhibits_of
from web.marts import none_if_missing
from web.model import (
    NOT_COMPUTABLE,
    Break,
    Chart,
    Cite,
    Column,
    Content,
    Entries,
    Entry,
    Fact,
    Fold,
    Page,
    Paragraph,
    Reading,
    Row,
    Section,
    Site,
    Table,
    years_in_order,
)
from web.typography import MINUS_SIGN, NARROW_NO_BREAK_SPACE, NO_BREAK_SPACE
from web.writer import render_page, write_site

NNBSP, NBSP = NARROW_NO_BREAK_SPACE, NO_BREAK_SPACE


def drawn(name: str, **parts: object) -> Chart:
    """Return a complete chart, or with `parts` in place of its own."""
    bars = alt.Chart(alt.Data(values=[{"a": 1}])).mark_bar().encode(x="a:Q")
    block = complete(chart(name, f"Le graphique {name}", bars))
    return dataclasses.replace(block, **parts)  # type: ignore[arg-type]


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
    assert [attrs["id"] for attrs in page.attrs_of("div") if "table-exhibit" in attrs["class"]] == [
        "tableau-1"
    ]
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


def test_a_citation_in_the_links_or_the_note_of_an_entry_must_find_its_exhibit() -> None:
    shown, absent = drawn("un"), drawn("deux")
    entry = Entry("2020", "Essai", (Fact("Écart", "1 €"),), Paragraph("Voir le ", Cite(shown), "."))
    with_note = dataclasses.replace(entry, note=Paragraph("Voir le ", Cite(absent), "."))

    assert 'href="#graphique-1"' in html_of(Content((shown, Entries((entry,)))))
    with pytest.raises(ValueError, match="not on the page"):
        html_of(Content((shown, Entries((with_note,)))))


def test_a_citation_in_a_fold_must_find_its_exhibit() -> None:
    shown, absent = drawn("un"), drawn("deux")
    folds = [Fold("Une ligne.", (Paragraph("Voir le ", Cite(d), "."),)) for d in (shown, absent)]

    assert 'href="#graphique-1"' in html_of(Content((shown, folds[0])))
    with pytest.raises(ValueError, match="not on the page"):
        html_of(Content((shown, folds[1])))


@pytest.mark.parametrize(
    ("entries", "attributes"),
    [
        pytest.param(Entries((), first=5), ' data-first="5"', id="first"),
        pytest.param(Entries((), apart=True), " data-apart", id="apart"),
        pytest.param(Entries(()), "", id="plain"),
    ],
)
def test_a_list_of_entries_holds_every_entry_and_tells_the_script_how_many_to_show_first(
    entries: Entries, attributes: str
) -> None:
    found = tuple(
        Entry("2020", f"Essai {n}", (Fact("Écart", "1 €"),), Paragraph("Voir le fichier."))
        for n in range(1, 13)
    )

    html = html_of(Content((dataclasses.replace(entries, entries=found),)))

    assert re.findall(r"Essai \d+", html) == [f"Essai {n}" for n in range(1, 13)]
    assert f'<ol class="entries" role="list"{attributes}>' in html


def test_the_caption_of_a_figure_names_it_and_its_table_has_the_same_hidden_caption(
    tmp_path: Path,
) -> None:
    page = write_page(tmp_path, Content(blocks=(drawn("un"), drawn("deux"))))
    captions = [attrs for tag, attrs in page.tags if tag in {"h3", "caption"}]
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
    ("sources", "line"),
    [
        (("Insee",), f"Source{NBSP}: Insee."),
        (("Insee", "DGFiP", "Eurostat"), f"Sources{NBSP}: Insee, DGFiP et Eurostat."),
    ],
    ids=["one", "several"],
)
def test_a_chart_gives_its_title_its_last_figure_its_key_its_sentence_then_its_source_line(
    tmp_path: Path, sources: tuple[str, ...], line: str
) -> None:
    said = Reading("De 1,0 Md€ en 2024 à 2,0 Md€ en 2025.", "2,0 Md€", "en 2025, dépensé")
    block = drawn(
        "un",
        key=stages("spending", "Voté", "Dépensé"),
        readings=(said,),
        system="comptabilité nationale",
        sources=sources,
    )

    page = write_page(tmp_path, Content(blocks=(block,)))

    expected = [
        "Le graphique un",
        f"2,0{NNBSP}Md€",
        "en 2025, dépensé",
        "Voté",
        "Dépensé",
        f"De 1,0{NNBSP}Md€ en 2024 à 2,0{NNBSP}Md€ en 2025.",
        f"Graphique{NBSP}1",
        f". Comptabilité nationale. {line}",
        "Voir le tableau",
    ]
    texts = [text.strip() for text in page.text if text.strip()]
    start = texts.index("Le graphique un")
    assert [text for text in texts[start:] if text in expected][: len(expected)] == expected


@pytest.mark.parametrize(
    ("content", "message"),
    [
        *[
            pytest.param(
                Content(blocks=(drawn("un"), drawn("deux", **{part: lack}))),
                f"the chart 'Le graphique deux' with no {word}",
                id=f"chart-no-{part}",
            )
            for part, lack, word in (
                ("table", None, "table"),
                ("system", "", "accounting system"),
                ("sources", (), "source"),
                ("readings", (), "reading"),
            )
        ],
        pytest.param(
            Content(blocks=(drawn("un", table=alone("Légende")),)),
            "'Le graphique un' names the table 'Légende', which is not on the page",
            id="shared-table-not-there",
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
        pytest.param(Content(blocks=(alone(), alone())), "twice", id="table-twice"),
    ],
)
def test_the_build_stops_on_an_exhibit_that_breaks_a_rule(content: Content, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        exhibits_of(content)
    with pytest.raises(ValueError, match=message):
        html_of(content)


def test_two_charts_share_a_table_of_the_page_that_a_fold_holds(tmp_path: Path) -> None:
    before, shared = alone("Avant"), alone("Les trois montants")
    first, second = drawn("un", table=shared), drawn("deux", table=shared)
    fold = Fold("Les montants de chaque année.", (Paragraph(Cite(second)), shared))

    page = write_page(tmp_path, Content(blocks=(before, first, second, fold)))

    links = [attrs["href"] for attrs in page.attrs_of("a") if "#valeurs" in str(attrs.get("href"))]
    assert links == ["#valeurs-tableau-2"] * 2
    assert len(page.attrs_of("table")) == 2
    assert link_problems(tmp_path, "page.html") == []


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


@pytest.mark.parametrize(
    ("last", "shown_first"),
    [(2010, "2001"), (2011, "2011")],
    ids=["ten-rows-the-oldest", "eleven-rows-the-newest"],
)
def test_a_table_of_years_that_its_button_cuts_starts_with_the_newest_one(
    last: int, shown_first: str
) -> None:
    rows = [Row(str(year), (1.0,)) for year in range(2001, last + 1)]

    ordered = years_in_order(rows)

    assert ordered[0].name == shown_first
    assert sorted(row.name for row in ordered) == [row.name for row in rows]


@pytest.mark.parametrize(
    ("years", "names"),
    [
        ((2024, 2023, 2022), ["2024", "2023", "Rupture de 2023", "2022"]),
        ((2021, 2022, 2023), ["2021", "2022", "Rupture de 2023", "2023"]),
        ((2024, 2023), ["2024", "2023"]),
    ],
    ids=["newest-first", "oldest-first", "all-on-one-side"],
)
def test_a_break_goes_across_the_table_between_its_year_and_the_one_before(
    years: tuple[int, ...], names: list[str]
) -> None:
    rows = tuple(Row(str(year), (1.0,)) for year in years)
    table = Table("Année", (Column("Montant", 1),), rows, "Crédits", Break(2023))

    html = html_of(Content(blocks=(table,)))

    assert re.findall(r'<th scope="row">(.+?)<|<td colspan="2">(.+?)<', html) == [
        ("", name) if "Rupture" in name else (name, "") for name in names
    ]


def test_headers_are_real_headers_with_a_scope_and_the_caption_is_a_caption() -> None:
    html = html_of(Content(blocks=(alone(),)))
    assert re.findall(r'<th scope="col">Année</th>', html)
    assert re.findall(r'<th scope="col" class="number">Montant', html)
    assert len(re.findall(r'<th scope="row">', html)) == 2
    assert re.search(r'<caption id="legende-tableau-1">.*Tableau\xa01</span> – Crédits', html, re.S)


def test_a_cell_with_no_value_says_why_in_words_that_everyone_sees_and_zero_stays_a_number() -> (
    None
):
    table = Table(
        "Programme",
        (Column("2023", 1), Column("2024", 1), Column("2025", 1)),
        (Row("Police", (None, NOT_COMPUTABLE, 0.0)),),
        "Un",
    )
    html = html_of(Content(blocks=(table,)))
    assert '<td class="missing number">pas de valeur</td>' in html
    assert '<td class="missing number">non calculable</td>' in html
    assert '<td class="number">0,0</td>' in html
    assert "aria-hidden" not in html


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        pytest.param(Decimal("533910000.00"), f"533{NNBSP}910{NNBSP}000,0", id="decimal"),
        pytest.param(np.int16(1234), f"1{NNBSP}234,0", id="numpy-int16"),
        pytest.param(np.int64(-5), f"{MINUS_SIGN}5,0", id="numpy-int64"),
        pytest.param(np.float32(2.5), "2,5", id="numpy-float32"),
        pytest.param(Decimal("0.15"), "0,1", id="decimal-rounds-as-the-chart-does"),
    ],
)
def test_a_table_takes_the_numbers_that_the_marts_give(value: object, shown: str) -> None:
    table = Table("M", (Column("A", 1),), (Row("x", (value,)),), "Un")  # type: ignore[arg-type]
    assert f'<td class="number">{shown}</td>' in html_of(Content(blocks=(table,)))


def test_the_marts_missing_values_become_none_and_the_other_values_stay() -> None:
    assert [none_if_missing(v) for v in (pd.NA, math.nan, None, pd.NaT)] == [None] * 4
    assert [none_if_missing(v) for v in (0, 0.0, "x", Decimal("1.5"))] == [0, 0.0, "x", 1.5]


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
        pytest.param((Column("A", 1),), (Row("x", (pd.NA,)),), "give None", id="pandas-na"),
        pytest.param(
            (Column("A", 1),), (Row("x", (Decimal("NaN"),)),), "not a number", id="nan-decimal"
        ),
        pytest.param((Column("A", 1),), (Row(pd.NA, (1.0,)),), "name of row 1", id="row-name-na"),  # type: ignore[arg-type]
        pytest.param(
            (Column("A"),),
            (Row("x", ("",)),),
            "a column of texts holds ''; give None",
            id="empty-text-cell",
        ),
        pytest.param((Column("A"),), (Row("x", (pd.NA,)),), "give None", id="pandas-na-in-texts"),
        pytest.param((Column("A", 1),), (Row("x", ("12",)),), "holds '12'", id="text-in-numbers"),
        pytest.param(
            (Column("A"),), (Row("x", (12.0,)),), "texts holds 12.0", id="number-in-texts"
        ),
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


@pytest.mark.parametrize(
    ("build", "message"),
    [
        pytest.param(lambda: Column(""), "a column header", id="column"),
        pytest.param(
            lambda: Table(" ", (Column("A", 1),), (Row("x", (1.0,)),), "Un"),
            "the header of the row names",
            id="row-names",
        ),
    ],
)
def test_a_header_that_is_empty_stops_the_build(build: Callable[[], object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        build()


def test_a_column_refuses_decimals_out_of_range() -> None:
    with pytest.raises(ValueError, match="decimals"):
        Column("A", -1)


def test_the_style_sheet_hides_text_in_one_class_and_no_rule_hides_a_caption_on_its_own() -> None:
    css = (Path(__file__).resolve().parents[1] / "web/static/style.css").read_text("utf-8")
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
    hiding = [
        selector.strip()
        for selector, body in rules
        if re.search(r"clip|clip-path|(?<!-)(?:width|height):\s*1px", body)
    ]
    assert hiding == [".visually-hidden"]
    assert not [s for s, body in rules if "caption" in s and re.search(r"display:\s*none", body)]
