"""The sentences that explain why two pages give two gaps for one year."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.publish.reader import MARTS_DIR_ENV
from projects.public_finance import spending_voted_executed as spending_mart
from projects.public_finance import three_way
from projects.public_finance.spending_voted_executed import PROGRAMME_TABLE, TABLE, spending
from tests.marts_support import write_marts
from tests.sources_support import OPEN
from tests.three_way_marts_support import publish as publish_three_way
from tests.voted_executed_support import line, nomenclature
from web.build import read_marts
from web.exhibits import blocks_of
from web.gap_reconciliation import Reconciliation, reconcile
from web.model import Content, Paragraph
from web.pages import depenses, finances_publiques


def net(voted: str, executed: str, year: int = 2025) -> pd.DataFrame:
    """Return rows of the net mart: the amount of « Avait » is of no use here."""
    return pd.DataFrame(
        {
            "year": [year] * 3,
            "series": ["had", "decided", "done"],
            "amount_eur": [Decimal(1), Decimal(voted), Decimal(executed)],
        }
    )


def programmes(*rows: tuple[str, str | None, str | None]) -> pd.DataFrame:
    """Return rows of the programme mart for the general budget in 2025: (code, voted, executed)."""
    return pd.DataFrame(
        {
            "year": [2025] * len(rows),
            "budget_part": ["BG"] * len(rows),
            "programme_code": [code for code, _, _ in rows],
            "voted": [None if voted is None else Decimal(voted) for _, voted, _ in rows],
            "executed": [None if done is None else Decimal(done) for _, _, done in rows],
        }
    )


PUBLISHED_2025 = programmes(
    ("150", "438820187244.00", "441194313369.76"),
    ("200", "143576796000.00", "136844347947.57"),
)
"""The shape of the published 2025: the net amounts are the programmes minus programme 200."""
NET_2025 = net("438820187244.00", "441194313369.76")


def test_a_year_where_the_net_amounts_are_the_programmes_minus_programme_200_reconciles() -> None:
    found = reconcile(2025, NET_2025, PUBLISHED_2025)

    assert found == Reconciliation(
        net_voted=Decimal("438820187244.00"),
        net_executed=Decimal("441194313369.76"),
        gross_voted=Decimal("582396983244.00"),
        gross_executed=Decimal("578038661317.33"),
        refunds_voted=Decimal("143576796000.00"),
        refunds_executed=Decimal("136844347947.57"),
    )
    assert found.net_gap == Decimal("2374126125.76")
    assert found.gross_gap == Decimal("-4358321926.67")
    assert found.refunds_gap == Decimal("-6732448052.43")


def test_amounts_that_the_sources_round_to_the_euro_reconcile() -> None:
    assert reconcile(2025, net("438820187245.00", "441194313368.76"), PUBLISHED_2025) is not None


@pytest.mark.parametrize(
    ("amounts", "rows"),
    [
        pytest.param(("438820187244.00", "441194313368.75"), PUBLISHED_2025, id="executed off"),
        pytest.param(("438820187245.01", "441194313369.76"), PUBLISHED_2025, id="voted off"),
        pytest.param(
            ("100.00", "110.00"),
            programmes(("150", "100.00", "110.00"), ("201", "5.00", "5.00")),
            id="no programme 200",
        ),
        pytest.param(
            ("100.00", "110.00"),
            programmes(("150", "100.00", "110.00"), ("200", "5.00", None)),
            id="programme 200 without executed amount",
        ),
    ],
)
def test_amounts_that_do_not_add_up_give_no_reconciliation(
    amounts: tuple[str, str], rows: pd.DataFrame
) -> None:
    assert reconcile(2025, net(*amounts), rows) is None


def test_a_year_that_the_net_mart_does_not_hold_gives_no_reconciliation() -> None:
    assert (
        reconcile(2025, net("438820187244.00", "441194313369.76", year=2024), PUBLISHED_2025)
        is None
    )


def publish(folder: Path, voted_programme: str) -> None:
    """Write the net mart of 2025 (420 and 425 billion euros) and the programme marts of 2025.

    Programme 200 is voted at 40 billion euros and executed at 30. Programme 150 is executed at 425
    and voted at `voted_programme`: at 420 the net amounts are the programmes minus programme 200.
    """
    publish_three_way(folder, {three_way.TABLE})
    lines = pd.DataFrame(
        [
            line("voted", voted_programme, "150", 2025),
            line("executed", "425000.00", "150", 2025),
            line("voted", "40000.00", "200", 2025),
            line("executed", "30000.00", "200", 2025),
        ]
    ).astype({"year": "int16"})
    lines["source_id"] = OPEN
    labels = nomenclature(lines)
    frames = {
        PROGRAMME_TABLE: spending(lines, labels, by_title_group=False),
        TABLE: spending(lines, labels, by_title_group=True),
    }
    write_marts(folder, spending_mart.builders(), frames, {table: [OPEN] for table in frames})


def folder_of_the_spending_page() -> str:
    """Return what the folder of the page « Dépenses » says on the home page."""
    told = depenses.PAGE.content(read_marts(depenses.PAGE)).summary
    assert told is not None
    return told.answer


def explained(content: Content) -> list[str]:
    """Return the text of each paragraph that compares the refunds of a page with their vote."""
    texts = [
        "".join(part for part in block.parts if isinstance(part, str))
        for block in blocks_of(content)
        if isinstance(block, Paragraph)
    ]
    return [text for text in texts if "votés, soit" in text]


@pytest.fixture
def published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path))
    return tmp_path


def test_each_page_explains_the_gap_of_the_other_once_when_the_amounts_reconcile(
    published: Path,
) -> None:
    publish(published, voted_programme="420000.00")

    (overview,) = explained(finances_publiques.PAGE.content(read_marts(finances_publiques.PAGE)))
    (spending_page,) = explained(depenses.PAGE.content(read_marts(depenses.PAGE)))

    assert "donne, pour 2025, 5,0 Md€ de moins que le vote" in overview
    assert "30,0 Md€ dépensés pour 40,0 Md€ votés, soit 10,0 Md€ de moins" in overview
    assert "Sans eux, l’écart devient 5,0 Md€ de plus" in overview
    assert "donne, pour 2025, 5,0 Md€ de plus que le vote" in spending_page
    assert "30,0 Md€ pour 40,0 Md€ votés, soit 10,0 Md€ de moins" in spending_page
    assert "l’écart de −5,0 Md€ devient +5,0 Md€" in spending_page


def test_the_folder_of_the_spending_page_gives_the_refunds_that_the_overview_leaves_out(
    published: Path,
) -> None:
    publish(published, voted_programme="420000.00")

    told = folder_of_the_spending_page()

    assert "(30,0 Md€ dépensés, 40,0 Md€ votés), que la « Vue d’ensemble » laisse de côté" in told


def test_no_text_explains_a_gap_when_the_amounts_do_not_reconcile(published: Path) -> None:
    publish(published, voted_programme="421000.00")

    for page in (finances_publiques.PAGE, depenses.PAGE):
        assert explained(page.content(read_marts(page))) == []
    assert "Vue d’ensemble" not in folder_of_the_spending_page()
