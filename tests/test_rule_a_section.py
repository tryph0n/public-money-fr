"""The section of rule A on the pages of test 2 and test 3, from the mart of five plans."""

import datetime
import re
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.publish.mart import Mart
from core.publish.reader import MARTS_DIR_ENV
from core.tables.writer import TableMetadata
from tests.commitment_marts_support import SOURCES, frame, publish
from tests.rule_part_support import flat
from web.build import build_site
from web.catalog import SITE
from web.marts import NOT_PUBLISHED
from web.model import NOT_COMPUTABLE, Block, Chart, Marts, Paragraph
from web.pages.rules import BudgetTest
from web.pages.rules.commitments import (
    BALANCE,
    DEBT,
    DEVIATIONS,
    downloads,
    origin_paragraphs,
    part,
    year_list,
)


def marts_of(rows: pd.DataFrame) -> Marts:
    metadata = TableMetadata("commitment_deviations", tuple(SOURCES), "2025-12-01", "abc")
    return {DEVIATIONS: Mart("finance", "commitment_deviations", rows, metadata)}


def section(test: BudgetTest) -> tuple[Block, ...]:
    return flat(part(marts_of(frame()), test))


def votes(first: int, last: int) -> pd.DataFrame:
    """Return the rows of the voted balance of each budget: those of the one of 2021."""
    rows = frame()
    one = rows[(rows["test"] == 2) & (rows["target_year"] == 2021) & (rows["indicator"] == BALANCE)]
    return pd.concat([one.assign(target_year=year) for year in range(first, last + 1)])


def texts(content: tuple[Block, ...]) -> str:
    return "\n".join(
        "".join(
            part if isinstance(part, str) else getattr(part, "text", "") for part in block.parts
        )
        for block in content
        if isinstance(block, Paragraph)
    )


def charts(content: tuple[Block, ...]) -> list[Chart]:
    return [block for block in content if isinstance(block, Chart)]


def table_rows(drawing: Chart) -> dict[str, tuple[Any, ...]]:
    """Return the values of the table by year, the document with plain spaces."""
    assert drawing.table is not None
    return {
        row.name: (*row.values[:-1], str(row.values[-1]).replace("\u00a0", " "))
        for row in drawing.table.rows
    }


def drawn(drawing: Chart) -> dict[int, float]:
    """Return the values of the bars by year, read through the fields that the bars encode."""
    bars = drawing.spec["layer"][0]
    x, y = (bars["encoding"][axis]["field"] for axis in ("x", "y"))
    rows = drawing.spec["datasets"][bars["data"]["name"]]
    return {row[x]: row[y] for row in rows}


def test_test_2_shows_the_gap_the_vote_the_plan_and_the_document_of_each_voted_budget() -> None:
    (drawing,) = charts(section(BudgetTest.VOTED_BUDGET))

    assert table_rows(drawing) == {
        "2020": (NOT_COMPUTABLE, None, -1.5, "programme de stabilité de mai 2017"),
        "2021": (-5.5, -8.5, -3.0, "loi de programmation du 22 janvier 2018"),
        "2022": (0.2, -4.8, -5.0, "programme de stabilité d’avril 2021"),
        "2023": (0.0, -4.0, -4.0, "plan à moyen terme de juillet 2022"),
    }
    assert drawn(drawing) == {2021: -5.5, 2022: 0.2, 2023: 0.0}
    assert drawing.note == "Non calculable (n. c.) : 2020. Valeur de zéro, sans barre : 2023."
    assert drawing.readings[0].beside == "en 2023, un solde voté égal au solde prévu"


def test_the_table_of_more_budgets_than_it_shows_first_opens_on_the_last_one() -> None:
    shown = flat(part(marts_of(votes(2011, 2021)), BudgetTest.VOTED_BUDGET))

    (drawing,) = charts(shown)

    assert next(iter(table_rows(drawing))) == "2021"


def test_test_2_says_the_last_vote_and_the_signs() -> None:
    text = texts(section(BudgetTest.VOTED_BUDGET))

    assert "Depuis 2014, chaque loi de finances initiale donne" in text
    assert "sous zéro, le déficit voté est plus élevé que prévu" in text
    assert "Pour 2023, le solde public voté est de −4,0 %\u00a0du PIB" in text
    assert "l’écart est de 0,0 point de PIB" in text
    assert "sous zéro pour 1 des 3 budgets de 2021 à 2023" in text
    assert "de −5,5 points de PIB en 2021, le plus haut de 0,2 point de PIB en 2022" in text


@pytest.mark.parametrize(
    ("years", "answers"),
    [
        ((2021, 2022), []),
        ((2020, 2021), ["Non calculable pour 2020"]),
        ((2020, 2023), ["Non calculable pour 2020", "Les autres années sans barre"]),
    ],
    ids=["all-computed", "one-not-computable", "one-not-computable-and-one-at-zero"],
)
def test_page_6_explains_the_places_with_no_bar_that_its_chart_has(
    years: tuple[int, ...], answers: list[str]
) -> None:
    rows = frame()

    shown = part(marts_of(rows[rows["target_year"].isin(years)]), BudgetTest.VOTED_BUDGET)

    said = [
        texts((block,))
        for caveat in shown.caveats
        if "calculables" in caveat.question
        for block in caveat.answer
    ]
    assert [text[: len(start)] for text, start in zip(said, answers, strict=True)] == answers


def test_test_3_shows_the_balance_and_the_debt_each_with_its_own_values() -> None:
    balance, debt = charts(section(BudgetTest.EXECUTION))

    assert drawn(balance) == {2020: -7.75, 2021: -3.5, 2022: 0.25, 2023: -1.5}
    assert drawn(debt) == {2020: 24.75, 2021: 18.0, 2022: -7.0, 2023: -1.75}
    assert [drawing.readings[0].beside for drawing in (balance, debt)] == [
        "en 2023, un déficit plus élevé que prévu",
        "en 2023, une dette plus basse que prévu",
    ]
    assert table_rows(balance)["2020"] == (-7.75, -9.25, -1.5, "programme de stabilité de mai 2017")
    assert table_rows(debt)["2020"] == (24.75, 114.75, 90.0, "programme de stabilité de mai 2017")


def test_test_3_says_the_last_closed_year_what_each_sign_means_and_the_ameco_release() -> None:
    text = texts(section(BudgetTest.EXECUTION))

    assert "pour le solde, au-dessus de zéro, le déficit est plus faible que prévu" in text
    assert "pour la dette, au-dessus de zéro, la dette est plus élevée que prévu" in text
    assert "est de −5,50 %\u00a0du PIB, et le plan (plan à moyen terme de juillet 2022)" in text
    assert "prévoyait −4,0 %\u00a0du PIB : l’écart est de −1,50 point de PIB" in text
    assert "de −7,75 points de PIB en 2020, le plus haut de 0,25 point de PIB en 2022" in text
    assert "est de 109,75 %\u00a0du PIB" in text
    assert "sous zéro pour 3 des 4 années de 2020 à 2023" in text
    assert "sous zéro pour 2 des 4 années de 2020 à 2023" in text
    assert "publication du 14\u00a0novembre\u00a02025" in text
    assert "qui donne ce chiffre pour cette année dans les tables du site" in text
    assert "une publication plus récente peut réviser une année passée" in text


def test_test_3_draws_both_gaps_in_the_balance_colour_on_one_scale() -> None:
    balance, debt = charts(section(BudgetTest.EXECUTION))

    for drawing in (balance, debt):
        assert drawing.spec["layer"][0]["mark"]["style"] == "fill.balance.outturn"
    scales = [
        drawing.spec["layer"][0]["encoding"]["y"]["scale"]["domain"] for drawing in (balance, debt)
    ]
    assert scales[0] == scales[1] == [-7.75, 24.75]


def test_the_summary_of_test_2_gives_the_vote_and_the_plan_in_words_and_cites_its_chart() -> None:
    marts = marts_of(frame())

    summary = part(marts, BudgetTest.VOTED_BUDGET).summary

    assert summary is not None
    assert summary.answer == (
        "Pour 2023, en comptabilité nationale, le budget voté prévoit un déficit de 4,0 "
        "%\u00a0du PIB (ensemble des administrations publiques). Le plan pris comme référence, "
        "plan à moyen terme de juillet 2022, prévoyait un déficit de 4,0 %\u00a0du PIB."
    )
    assert summary.exhibits == tuple(charts(part(marts, BudgetTest.VOTED_BUDGET).blocks))
    assert part(marts, BudgetTest.EXECUTION).summary is None


@pytest.mark.parametrize(
    ("year", "last"),
    [
        (2021, "−5,5 points de PIB en 2021, un déficit voté plus élevé que prévu"),
        (2022, "0,2 point de PIB en 2022, un déficit voté plus faible que prévu"),
        (2023, "0,0 point de PIB en 2023, un solde voté égal au solde prévu"),
    ],
    ids=["below-the-plan", "above-the-plan", "at-the-plan"],
)
def test_the_drawing_of_the_summary_says_what_the_sign_of_the_last_gap_means(
    year: int, last: str
) -> None:
    rows = frame()

    summary = part(marts_of(rows[rows["target_year"] <= year]), BudgetTest.VOTED_BUDGET).summary

    assert summary is not None
    assert [drawing.last for drawing in summary.drawings] == [last]


def test_a_year_with_no_outturn_keeps_its_plan_and_is_not_computable() -> None:
    shown = section(BudgetTest.EXECUTION)

    plans = [table_rows(drawing)["2024"] for drawing in charts(shown)]
    report = "rapport d’avancement d’août 2023"
    assert plans == [(NOT_COMPUTABLE, None, -4.5, report), (NOT_COMPUTABLE, None, 110.0, report)]
    assert all(
        str(drawing.readings[0].sentence).endswith("Non calculable ensuite.")
        for drawing in charts(shown)
    )
    assert "Non calculable pour 2024 : les données AMECO du site" in texts(shown)


def test_a_mart_not_published_gives_its_message_in_the_section_and_the_fold_and_no_file() -> None:
    marts: Marts = {DEVIATIONS: None}

    for test in BudgetTest:
        missing = part(marts, test)
        assert missing.blocks == (NOT_PUBLISHED,)
        (fold,) = missing.folds
        assert (fold.blocks, fold.id) == ((NOT_PUBLISHED,), "regle-a-les-engagements")
        assert downloads(marts, test) == ()


def test_the_file_of_a_page_holds_the_rows_of_its_test_only() -> None:
    marts = marts_of(frame())

    (voted,) = downloads(marts, BudgetTest.VOTED_BUDGET)
    (executed,) = downloads(marts, BudgetTest.EXECUTION)

    assert set(voted.rows["test"]) == {2}
    assert set(executed.rows["test"]) == {3}
    assert {"document", "document_date", "no_deviation_reason"} <= set(voted.rows.columns)


def test_the_built_pages_say_each_result_that_is_not_computable_with_its_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    publish(tmp_path / "marts")
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path / "marts"))

    build_site(SITE, tmp_path / "site")

    voted, executed = (
        re.sub(r"\s+", " ", (tmp_path / "site" / name).read_text(encoding="utf-8"))
        for name in ("budget-vote.html", "budget-execute.html")
    )
    assert re.search(r'<th scope="row">2020</th> <td[^>]*>non calculable</td>', voted)
    assert "<strong>Non calculable</strong> pour 2020 : aucun article liminaire" in voted
    assert (
        "la règle est <strong>non calculable</strong> : aucune table du site n’a de valeur votée"
        in voted
    )
    assert (
        "la règle est <strong>non calculable</strong> : aucune table du site n’a de valeur observée"
        in executed
    )
    assert "Pour la dette publique, la règle est <strong>non calculable</strong>" in voted
    assert re.search(r'<th scope="row">2024</th> <td[^>]*>non calculable</td>', executed)
    for html in (voted, executed):
        assert 'id="regle-a-les-engagements"' in html


@pytest.mark.parametrize(
    ("years", "expected"),
    [
        ([2002, 2003, 2004, 2005, 2007, 2011, 2012, 2013], "2002 à 2005, 2007 et 2011 à 2013"),
        ([2014, 2015], "2014 et 2015"),
        ([2020], "2020"),
    ],
    ids=["ranges and a single year", "two in a row are listed", "one year"],
)
def test_the_years_of_a_sentence_group_three_in_a_row_as_a_range(
    years: list[int], expected: str
) -> None:
    assert year_list(years) == expected


def plan_row(
    year: int,
    indicator: str,
    source: str,
    day: datetime.date,
) -> dict[Hashable, Any]:
    return {
        "commitment_type": "stability_programme",
        "target_year": year,
        "indicator": indicator,
        "planned_source_id": source,
        "document_date": day,
    }


SCENARIOS = (
    "Plusieurs programmes de stabilité, de décembre 1998 à novembre 2007, donnent deux "
    "scénarios de croissance : le plan est alors celui de la croissance la plus faible."
)


def said(rows: list[dict[Hashable, Any]]) -> list[str]:
    return ["".join(str(part) for part in p.parts) for p in origin_paragraphs(rows)]


def test_the_origin_of_the_plans_is_read_from_the_rows() -> None:
    december_2006, november_2007 = datetime.date(2006, 12, 1), datetime.date(2007, 11, 1)
    rows = [
        plan_row(2008, BALANCE, "stability-programme-france-2006-12", december_2006),
        plan_row(2009, BALANCE, "stability-programme-france-2007-11", november_2007),
        plan_row(2011, BALANCE, "scp-database", datetime.date(2010, 1, 1)),
        plan_row(2012, BALANCE, "scp-database", datetime.date(2011, 4, 1)),
        plan_row(2025, BALANCE, "stability-programme-france-2024", datetime.date(2024, 4, 1)),
    ]

    assert said(rows) == [
        "Les plans de 2011 et 2012 sont lus dans une base de données de la Commission "
        "européenne, et non dans les programmes eux-mêmes.",
        SCENARIOS,
    ]
    assert said([rows[-1]]) == []


def test_a_year_whose_balance_and_debt_come_from_two_programmes_names_both() -> None:
    rows = [
        plan_row(2002, BALANCE, "scp-database", datetime.date(1998, 12, 1)),
        plan_row(2002, DEBT, "stability-programme-france-2001-01", datetime.date(2001, 1, 1)),
    ]

    assert said(rows) == [
        "Pour 2002, le solde et la dette viennent de deux programmes : celui de décembre 1998 "
        "(lu dans la base de la Commission) pour le solde, celui de janvier 2001 pour la dette.",
        SCENARIOS,
    ]
