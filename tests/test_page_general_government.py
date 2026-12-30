"""Tests of the page of general government: what its charts and texts hold and how it builds."""

import json
from collections.abc import Iterable, Iterator
from typing import Any

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.tables.writer import TableMetadata
from tests.form_support import drawn_levels, units
from tests.general_government_support import line, mart_rows
from web.marts import NOT_PUBLISHED
from web.model import BeforeComparing, Chart, Content, Fold, Link, Paragraph, Strong, Table
from web.pages.administrations_publiques import MART, content

STAGES = ("outturn", "forecast")


def make_mart(rows: pd.DataFrame) -> Mart:
    metadata = TableMetadata("general_government", ("test",), "2026-01-01", "0" * 40)
    return Mart("finance", "general_government", rows, metadata)


@pytest.fixture
def mart() -> Mart:
    return make_mart(mart_rows())


def flat(items: Iterable[Any]) -> Iterator[Any]:
    """Yield the blocks, those in a fold and those that answer a caveat included."""
    for item in items:
        yield item
        if isinstance(item, Fold):
            yield from flat(item.blocks)
        if isinstance(item, BeforeComparing):
            for caveat in item.caveats:
                yield from flat(caveat.answer)


def blocks(mart: Mart) -> list[Any]:
    built = content({MART: mart})
    return list(flat([*(b for s in built.sections for b in s.blocks), *built.closing]))


def charts(mart: Mart) -> dict[str, Chart]:
    return {block.title.split(" (")[0]: block for block in blocks(mart) if isinstance(block, Chart)}


def table_of(chart: Chart) -> Table:
    assert chart.table is not None
    return chart.table


def row_of(chart: Chart, year: int) -> tuple[object, ...]:
    """Return the values of the row of the table that is named after `year`."""
    (row,) = [row for row in table_of(chart).rows if row.name == str(year)]
    return row.values


def text_of(paragraph: Paragraph) -> str:
    return "".join(
        part.text if isinstance(part, Link | Strong) else str(part) for part in paragraph.parts
    )


def y_domain(chart: Chart) -> list[float]:
    return next(
        unit["encoding"]["y"]["scale"]["domain"]
        for unit in units(chart.spec)
        if "domain" in unit["encoding"]["y"].get("scale", {})
    )


def test_each_table_opens_on_the_newest_year(mart: Mart) -> None:
    for chart in charts(mart).values():
        years = [row.name for row in table_of(chart).rows]
        assert years == sorted(years, reverse=True)


def test_the_sections_come_in_the_order_of_the_questions(mart: Mart) -> None:
    built = content({MART: mart})

    assert [section.heading for section in built.sections] == [
        "La dette publique",
        "Le solde public",
        "Les trois sous-secteurs",
        "L’État et les organismes divers d’administration centrale",
    ]


@pytest.mark.parametrize(
    ("title", "look", "forecast"),
    [
        ("Solde public de chaque année, négatif pour un déficit", "fill.balance", [1998]),
        ("Dette publique au sens de Maastricht", "line.debt", [1997, 1998]),
    ],
    ids=["a-bar-in-outline", "a-line-in-dashes-from-the-last-measured-year"],
)
def test_a_forecast_year_is_drawn_apart_from_the_measured_ones(
    mart: Mart, title: str, look: str, forecast: list[int]
) -> None:
    chart = charts(mart)[title]

    drawn = {stage: list(drawn_levels(chart.spec, f"{look}.{stage}")) for stage in STAGES}

    assert drawn == {"outturn": [1993, 1994, 1995, 1996, 1997], "forecast": forecast}


def test_the_name_of_the_marked_year_has_the_french_spaces(mart: Mart) -> None:
    chart = charts(mart)["Dette publique au sens de Maastricht"]

    assert "'1995\u00a0: Crédit lyonnais'" in json.dumps(chart.spec, ensure_ascii=False)


def test_a_year_that_becomes_measured_leaves_the_dashes_the_outlines_and_the_notes() -> None:
    rows = mart_rows()
    measured = make_mart(rows.assign(is_forecast=False))

    built = charts(measured)

    debt = built["Dette publique au sens de Maastricht"]
    balance = built["Solde public de chaque année, négatif pour un déficit"]
    assert list(drawn_levels(debt.spec, "line.debt.outturn")) == [
        1993,
        1994,
        1995,
        1996,
        1997,
        1998,
    ]
    assert list(drawn_levels(debt.spec, "line.debt.forecast")) == []
    assert list(drawn_levels(balance.spec, "fill.balance.forecast")) == []
    assert (debt.note, balance.note, balance.key) == (
        "Le trait pointillé horizontal est le seuil du traité de Maastricht : 60 %\u00a0du PIB.",
        "Le trait pointillé horizontal est le seuil du traité de Maastricht : −3 %\u00a0du PIB.",
        (),
    )
    assert len(content({MART: measured}).closing[0].caveats) == 2


def test_the_reading_counts_the_measured_years_whose_shown_balance_is_under_the_threshold() -> None:
    rows = mart_rows((-2.0, -4.0, -3.04, -3.06, 1.0))

    chart = charts(make_mart(rows))["Solde public de chaque année, négatif pour un déficit"]

    (read,) = chart.readings
    assert read.sentence.endswith(
        "Le solde public est plus bas que −3 %\u00a0du PIB dans 2 des 5 années constatées de 1993 "
        "à 1997. Des prévisions ensuite, jusqu’en 1998."
    )


def test_the_notes_under_the_charts_name_the_forecast_years_and_how_they_are_drawn(
    mart: Mart,
) -> None:
    built = charts(mart)

    assert str(built["Dette publique au sens de Maastricht"].note).endswith(
        " En tirets : prévisions de la Commission européenne, 1998."
    )
    assert str(built["Solde public de chaque année, négatif pour un déficit"].note).endswith(
        " En contour : prévisions de la Commission européenne, 1998."
    )


def test_the_three_sub_sectors_have_a_chart_each_on_one_scale_and_share_one_table_and_file(
    mart: Mart,
) -> None:
    built = charts(mart)
    names = (
        "Solde public des administrations centrales",
        "Solde public des administrations locales",
        "Solde public des administrations de sécurité sociale",
    )

    sub_sectors = [built[name] for name in names]

    assert [list(drawn_levels(c.spec, "fill.balance.outturn").values()) for c in sub_sectors] == [
        pytest.approx([-1.0] * 5),
        pytest.approx([-0.5] * 5),
        pytest.approx([-0.25, -0.25, -0.25, 0.25, -0.25]),
    ]
    assert [y_domain(c) for c in sub_sectors] == [[-1.0, 0.25]] * 3
    assert sub_sectors[0].table is sub_sectors[1].table is sub_sectors[2].table
    assert {c.file for c in sub_sectors} == {"administrations-publiques"}
    assert [column.header for column in table_of(sub_sectors[0]).columns] == [
        "Ensemble des administrations publiques (%\u00a0du PIB)",
        "Administrations centrales (%\u00a0du PIB)",
        "Administrations locales (%\u00a0du PIB)",
        "Administrations de sécurité sociale (%\u00a0du PIB)",
    ]
    assert row_of(sub_sectors[0], 1993) == (-2.0, -1.0, -0.5, -0.25)


def test_the_state_and_odac_charts_draw_their_own_lines_and_never_central_government(
    mart: Mart,
) -> None:
    built = charts(mart)

    balance = built["Solde de l’État et des organismes divers d’administration centrale"]
    debt = built["Dette de l’État et des ODAC au sens de Maastricht"]

    # The State is the first line and the ODAC the second; central government (-2.0 and 30.0)
    # is no line.
    for chart, concept, state, odac in (
        (balance, "balance", [-3.0] * 5, [1.0, 1.1, -2.0, 1.2, 1.4]),
        (debt, "debt", [20.0] * 5, [4.0, 5.0, 9.0, 9.5, 9.8]),
    ):
        marks = [unit["mark"] for unit in units(chart.spec)]
        lines = [mark["style"] for mark in marks if mark["type"] == "line"]
        first, second = f"line.{concept}.outturn", "line.comparison.second"
        assert lines == [first, second]
        assert list(drawn_levels(chart.spec, first).values()) == pytest.approx(state)
        assert list(drawn_levels(chart.spec, second).values()) == pytest.approx(odac)
        assert row_of(chart, 1993) == pytest.approx((state[0], odac[0]))


def test_the_two_amounts_of_1995_come_from_the_mart_and_from_the_cited_source(
    mart: Mart,
) -> None:
    notes = [
        text_of(block)
        for block in blocks(mart)
        if isinstance(block, Paragraph) and "milliards de francs" in text_of(block)
    ]

    assert len(notes) == 1
    text = notes[0]
    assert (
        "passe de 5,0 à 9,0 milliards d’euros, soit 4,0 de plus, pour un déficit des ODAC de 2,0"
        in text
    )
    assert "186 milliards de francs fin 1995, soit 28,4 milliards d’euros" in text


def test_the_page_asks_the_three_questions_to_ask_before_comparing(mart: Mart) -> None:
    (before,) = [b for b in content({MART: mart}).closing if isinstance(b, BeforeComparing)]

    assert [caveat.question for caveat in before.caveats] == [
        "Ces chiffres sont-ils ceux du budget de l’État ?",
        "Le dernier chiffre mesuré est-il définitif ?",
        "Une prévision est-elle un résultat ?",
    ]
    assert "son solde n’est pas le solde budgétaire" in text_of(before.caveats[0].answer[1])
    assert text_of(before.caveats[2].answer[0]).startswith(
        "Non. En 1998, les chiffres sont des prévisions de la Commission européenne"
    )


def test_the_caveat_on_the_last_year_names_a_newer_one_and_gives_the_two_deficits_of_2025() -> None:
    rows = pd.concat(
        [mart_rows(), pd.DataFrame([line(2025, "net_lending", "S13", "eur", -151.592e9)])],
        ignore_index=True,
    )

    built = content({MART: make_mart(rows)})
    without = content({MART: make_mart(mart_rows())})
    newer = content({MART: make_mart(mart_rows().assign(year=mart_rows()["year"] + 29))})

    def last_year(page: Content) -> str:
        (before,) = [b for b in page.closing if isinstance(b, BeforeComparing)]
        return text_of(before.caveats[1].answer[0])

    assert "en mai 2026, contre 151,6 ici" in last_year(built)
    assert "en mai 2026." in last_year(without)
    assert last_year(newer).startswith(
        "Non. Les chiffres de 2026, les derniers publiés, peuvent changer. Selon l’Insee"
    )
    assert last_year(without).startswith("Non. Selon l’Insee")


@pytest.mark.parametrize(
    ("shift", "deficit", "answer"),
    [
        pytest.param(
            0,
            (-2.0, -4.0, -3.5, -1.0, -6.0),
            "En 1997, le déficit public (ensemble des administrations publiques) est de 6,0 % "
            "du PIB et la dette publique de 42,0 % du PIB.",
            id="a deficit, and a year that is not the provisional one",
        ),
        pytest.param(
            0,
            (-2.0, -4.0, -3.5, -1.0, 1.0),
            "En 1997, l’excédent public (ensemble des administrations publiques) est de 1,0 % "
            "du PIB et la dette publique de 42,0 % du PIB.",
            id="a surplus",
        ),
        pytest.param(
            0,
            (-2.0, -4.0, -3.5, -1.0, 0.0),
            "En 1997, le solde public (ensemble des administrations publiques) est nul et la "
            "dette publique de 42,0 % du PIB.",
            id="a balance of zero",
        ),
        pytest.param(
            28,
            (-2.0, -4.0, -3.5, -1.0, -5.1),
            "En 2025, le déficit public (ensemble des administrations publiques) est de 5,1 % "
            "du PIB et la dette publique de 42,0 % du PIB, chiffres provisoires.",
            id="the provisional year says so",
        ),
        pytest.param(
            29,
            (-2.0, -4.0, -3.5, -1.0, -5.1),
            "En 2026, le déficit public (ensemble des administrations publiques) est de 5,1 % "
            "du PIB et la dette publique de 42,0 % du PIB, chiffres provisoires.",
            id="a year after the provisional one says so too",
        ),
    ],
)
def test_the_summary_gives_the_last_measured_balance_and_debt_with_the_sign_in_words(
    shift: int, deficit: tuple[float, ...], answer: str
) -> None:
    rows = mart_rows(deficit)
    rows = rows.assign(year=rows["year"] + shift)

    summary = content({MART: make_mart(rows)}).summary

    assert summary is not None
    assert summary.answer.replace("\u202f", " ").replace("\u00a0", " ") == (
        f"{answer} Ces chiffres viennent de la comptabilité nationale : ils ne s’ajoutent pas à "
        "ceux du budget de l’État."
    )
    assert summary.exhibits == (charts(make_mart(rows))["Dette publique au sens de Maastricht"],)


def test_the_summary_draws_the_public_debt_with_its_forecast_in_dashes(mart: Mart) -> None:
    summary = content({MART: mart}).summary

    assert summary is not None
    (drawing,) = summary.drawings
    assert (drawing.name, drawing.last) == ("Dette publique", "42,0 %\u00a0du PIB en 1997")
    assert any(mark.look == "line first debt forecast" for mark in drawing.marks)


def test_a_missing_mart_gives_the_message_and_no_summary_or_download() -> None:
    built = content({MART: None})

    assert built.blocks == (NOT_PUBLISHED,)
    assert (built.summary, built.downloads, built.sections, built.closing) == (None, (), (), ())


def test_two_rows_for_one_year_of_a_series_stop_the_build(mart: Mart) -> None:
    duplicated = pd.concat([mart.rows, mart.rows.iloc[[0]]], ignore_index=True)
    twice = Mart(mart.dataset, mart.table, duplicated, mart.metadata)

    with pytest.raises(ValueError, match="several rows"):
        content({MART: twice})
