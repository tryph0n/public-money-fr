"""The section of rule B on the pages of test 2 and test 3, from a mart of a few years."""

import pytest

from core.publish.mart import Mart
from core.tables.writer import TableMetadata
from tests.debt_arithmetic_marts_support import YEARS, frame, frame_over
from tests.rule_part_support import flat
from web.marts import NOT_PUBLISHED
from web.model import FIRST_ROWS, Chart, Download, Marts, Paragraph, Strong
from web.pages import budget_execute, budget_vote
from web.pages.rules import BudgetTest
from web.pages.rules.debt_arithmetic import DEBT, downloads, part
from web.pages.rules.wording import EXECUTION_PAGE


def debt_mart() -> Mart:
    metadata = TableMetadata("debt_arithmetic", ("insee-debt-sector",), "2026-12-27", "abc")
    return Mart("finance", "debt_arithmetic", frame(), metadata)


def texts(content: tuple[object, ...]) -> str:
    return " ".join(
        part if isinstance(part, str) else getattr(part, "text", "")
        for block in content
        if isinstance(block, Paragraph)
        for part in block.parts
    )


def second_parts(content: tuple[object, ...]) -> tuple[object, ...]:
    paragraph = content[1]
    assert isinstance(paragraph, Paragraph)
    return paragraph.parts


def test_test_3_charts_the_gap_and_says_that_stock_flow_adjustments_are_ignored() -> None:
    shown = flat(part({DEBT: debt_mart()}, BudgetTest.EXECUTION))

    drawing = next(block for block in shown if isinstance(block, Chart))
    assert drawing.table is not None
    assert [row.name for row in drawing.table.rows] == ["1994", "1995", "1996", "1997"]
    assert drawing.readings[0].beside == (
        "en 1997, un solde primaire trop bas pour garder stable le ratio de la dette"
    )
    text = texts(shown)
    assert "La règle ignore les ajustements stock-flux" in text
    assert "l’écart est de −1,71 point de PIB" in text
    assert "2 des 2 années de 1994 à 1995" in text
    assert "jusqu’à 2,8 points de PIB en 1995" in text
    assert "est de −0,16 point de PIB (un déficit)" in text
    assert "sous zéro dans 4 d’entre elles" in text
    assert "le plus bas est de −3,90 points de PIB en 1994" in text
    assert "le plus haut de −1,71 point de PIB en 1997" in text
    first = [column.header for column in drawing.table.columns][:3]
    assert first == [
        "Écart (points de PIB)",
        "Solde primaire (points de PIB)",
        "Solde primaire qui stabiliserait la dette (points de PIB)",
    ]
    assert "Croissance du PIB, hausse des prix comprise (%)" in [
        column.header for column in drawing.table.columns
    ]


def test_test_3_explains_the_break_of_1995_with_the_adjustment_of_that_year() -> None:
    text = texts(flat(part({DEBT: debt_mart()}, BudgetTest.EXECUTION)))

    assert (
        "En 1995, la dette a augmenté d’environ 2,8 points de PIB de plus que ne l’explique" in text
    )
    assert "Consortium de réalisation (CDR)" in text
    assert "186 milliards de francs fin 1995, soit 2,4 % du PIB de l’année" in text
    assert "45,5 milliards de francs (0,6 % du PIB)" in text


def test_test_3_defines_the_ratio_and_says_that_the_gap_is_not_a_forecast() -> None:
    text = texts(flat(part({DEBT: debt_mart()}, BudgetTest.EXECUTION)))

    assert "le ratio de la dette (la dette publique divisée par le PIB)" in text
    assert "L’écart n’est pas une prévision" in text
    assert "non un objectif que ce site fixe" in text


def test_test_3_says_which_interest_it_uses_and_that_another_leaves_the_gap_unchanged() -> None:
    text = texts(flat(part({DEBT: debt_mart()}, BudgetTest.EXECUTION)))

    assert "viennent d’AMECO" in text
    assert "Le choix de la mesure des intérêts ne change pas l’écart de la règle" in text


def test_the_summary_of_test_3_gives_the_two_primary_balances_in_words_and_cites_its_chart() -> (
    None
):
    executed = part({DEBT: debt_mart()}, BudgetTest.EXECUTION)

    assert executed.summary is not None
    assert executed.summary.answer.startswith(
        "En 1997, en comptabilité nationale, le solde primaire (solde hors intérêts) de "
        "l’ensemble des administrations publiques est un déficit de "
    )
    assert "Le solde primaire qui stabiliserait la dette serait " in executed.summary.answer
    assert executed.summary.exhibits == tuple(
        block for block in executed.blocks if isinstance(block, Chart)
    )


def test_test_3_asks_a_question_and_keeps_the_old_id_of_the_rule_on_its_fold() -> None:
    executed = part({DEBT: debt_mart()}, BudgetTest.EXECUTION)

    drawing = next(block for block in executed.blocks if isinstance(block, Chart))
    assert drawing.title.startswith("Le solde primaire de l’ensemble des administrations publiques")
    assert "?" in drawing.title
    assert [fold.id for fold in executed.folds] == ["regle-b-l-arithmetique-de-la-dette"]
    assert [caveat.question for caveat in executed.caveats] == [
        "Qu’est-ce qui fait aussi bouger la dette ?"
    ]


def test_test_2_says_that_the_rule_is_not_computable_with_or_without_the_mart() -> None:
    with_mart = part({DEBT: debt_mart()}, BudgetTest.VOTED_BUDGET)
    without: Marts = {DEBT: None}

    assert part(without, BudgetTest.VOTED_BUDGET) == with_mart
    (visible,) = with_mart.blocks
    assert isinstance(visible, Paragraph)
    assert Strong("non calculable") in visible.parts
    assert EXECUTION_PAGE in visible.parts
    assert not any(isinstance(block, Chart) for block in flat(with_mart))
    text = texts(flat(with_mart))
    assert "aucune table du site ne contient les prévisions de ses trois données" in text
    assert "La règle B demande si le solde primaire (solde hors intérêts)" in text
    (fold,) = with_mart.folds
    assert fold.id == "regle-b-l-arithmetique-de-la-dette"


def test_test_3_shows_the_message_of_a_mart_not_published_in_the_section_and_the_fold() -> None:
    missing = part({DEBT: None}, BudgetTest.EXECUTION)

    assert missing.blocks == (NOT_PUBLISHED,)
    (fold,) = missing.folds
    assert (fold.blocks, fold.id) == ((NOT_PUBLISHED,), "regle-b-l-arithmetique-de-la-dette")


def test_only_test_3_with_a_published_mart_gives_the_rows_to_download() -> None:
    marts: Marts = {DEBT: debt_mart()}

    (download,) = downloads(marts, BudgetTest.EXECUTION)

    assert isinstance(download, Download)
    assert list(download.rows["year"]) == YEARS
    assert downloads(marts, BudgetTest.VOTED_BUDGET) == ()
    assert downloads({DEBT: None}, BudgetTest.EXECUTION) == ()


def test_the_page_of_test_2_names_no_mart_of_rule_b_and_so_credits_none_of_its_sources() -> None:
    assert DEBT in budget_execute.PAGE.marts
    assert DEBT not in budget_vote.PAGE.marts


@pytest.mark.parametrize(
    ("rows", "first"),
    [(FIRST_ROWS, "oldest"), (FIRST_ROWS + 1, "newest")],
    ids=["a table of 10 rows starts with the oldest year", "a longer one starts with the newest"],
)
def test_the_table_of_more_than_the_first_rows_starts_with_the_newest_year(
    rows: int, first: str
) -> None:
    since = frame_over(YEARS[-1] + 1 - rows, YEARS[-1])
    mart = Mart("finance", "debt_arithmetic", since, debt_mart().metadata)

    drawing = next(
        block
        for block in flat(part({DEBT: mart}, BudgetTest.EXECUTION))
        if isinstance(block, Chart)
    )

    assert drawing.table is not None
    assert len(drawing.table.rows) == rows
    assert drawing.table.rows[0].name == str(
        YEARS[-1] + 1 - rows if first == "oldest" else YEARS[-1]
    )
