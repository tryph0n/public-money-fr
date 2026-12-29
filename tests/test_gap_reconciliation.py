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
from web.gap_reconciliation import Reconciliation, on_gross_page, on_net_page, reconcile
from web.model import Content, Inline, Page, PageLink
from web.pages import depenses, finances_publiques

OTHER = PageLink("Autre page", "autre.html")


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


def text_of(parts: tuple[Inline, ...]) -> str:
    """Return the words of a sentence: the name of a page link, and no citation."""
    return "".join(
        part if isinstance(part, str) else part.text if isinstance(part, PageLink) else ""
        for part in parts
    )


PUBLISHED_2025 = programmes(
    ("150", "438820187244.00", "441194313369.76"),
    ("200", "143576796000.00", "136844347947.57"),
)
"""The shape of the published 2025: the net amounts are the programmes minus programme 200."""
NET_2025 = net("438820187244.00", "441194313369.76")


def test_a_year_where_the_net_amounts_are_the_programmes_minus_programme_200_reconciles() -> None:
    assert reconcile(2025, NET_2025, PUBLISHED_2025) == Reconciliation(
        2025,
        net_gap=Decimal("2374126125.76"),
        gross_gap=Decimal("-4358321926.67"),
        refunds_voted=Decimal("143576796000.00"),
        refunds_executed=Decimal("136844347947.57"),
    )


@pytest.mark.parametrize(
    ("amounts", "rows"),
    [
        pytest.param(("438820187244.00", "441194313369.75"), PUBLISHED_2025, id="executed off"),
        pytest.param(("438820187244.01", "441194313369.76"), PUBLISHED_2025, id="voted off"),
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


def test_each_page_gives_its_gap_the_figure_of_the_other_and_the_refunds() -> None:
    found = reconcile(2025, NET_2025, PUBLISHED_2025)
    assert found is not None

    assert text_of(on_net_page(found, OTHER)) == (
        " La page « Autre page » donne, pour 2025, 4,4 Md€ de moins que le vote. Elle compte "
        "aussi les remboursements et dégrèvements d’impôts de l’État (programme 200) : "
        "136,8 Md€ dépensés pour "
        "143,6 Md€ votés, soit 6,7 Md€ de moins. Sans eux, l’écart devient 2,4 Md€ de plus."
    )
    assert text_of(on_gross_page(found, OTHER)) == (
        "La page « Autre page » donne, pour 2025, 2,4 Md€ de plus que le vote, parce qu’elle ne "
        "compte pas les remboursements et dégrèvements d’impôts de l’État (programme 200). "
        "Ils représentent "
        "136,8 Md€ dépensés pour 143,6 Md€ votés, soit 6,7 Md€ de moins : sans eux, l’écart de "
        "4,4 Md€ de moins devient un écart de 2,4 Md€ de plus."
    )


def test_the_direction_words_follow_the_signs_when_they_are_the_opposite_ones() -> None:
    rows = programmes(
        ("150", "100000000000.00", "90000000000.00"), ("200", "20000000000.00", "35000000000.00")
    )
    found = reconcile(2025, net("100000000000.00", "90000000000.00"), rows)
    assert found is not None

    assert text_of(on_net_page(found, OTHER)) == (
        " La page « Autre page » donne, pour 2025, 5,0 Md€ de plus que le vote. Elle compte "
        "aussi les remboursements et dégrèvements d’impôts de l’État (programme 200) : "
        "35,0 Md€ dépensés pour "
        "20,0 Md€ votés, soit 15,0 Md€ de plus. Sans eux, l’écart devient 10,0 Md€ de moins."
    )
    assert text_of(on_gross_page(found, OTHER)) == (
        "La page « Autre page » donne, pour 2025, 10,0 Md€ de moins que le vote, parce qu’elle "
        "ne compte pas les remboursements et dégrèvements d’impôts de l’État (programme 200). "
        "Ils représentent "
        "35,0 Md€ dépensés pour 20,0 Md€ votés, soit 15,0 Md€ de plus : sans eux, l’écart de "
        "5,0 Md€ de plus devient un écart de 10,0 Md€ de moins."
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


def paragraphs_of(content: Content, other: Page) -> list[str]:
    """Return the text of each paragraph, key point and section block that links `other`."""
    texts = [text_of(point.parts) for point in content.key_points]
    texts += [text_of(block.parts) for block in content.blocks if hasattr(block, "parts")]
    return [text for text in texts if f"La page « {other.title} »" in text]


@pytest.fixture
def published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path))
    return tmp_path


def test_both_pages_explain_the_gap_when_the_amounts_reconcile(published: Path) -> None:
    publish(published, voted_programme="420000.00")

    shown = paragraphs_of(
        finances_publiques.PAGE.content(read_marts(finances_publiques.PAGE)), depenses.PAGE
    )
    reading = paragraphs_of(
        depenses.PAGE.content(read_marts(depenses.PAGE)), finances_publiques.PAGE
    )

    assert len(shown) == 1
    assert "donne, pour 2025, 5,0 Md€ de moins que le vote" in shown[0]
    assert "30,0 Md€ dépensés pour 40,0 Md€ votés, soit 10,0 Md€ de moins" in shown[0]
    assert "Sans eux, l’écart devient 5,0 Md€ de plus." in shown[0]
    assert len(reading) == 1
    assert "donne, pour 2025, 5,0 Md€ de plus que le vote" in reading[0]


def test_neither_page_explains_anything_when_the_amounts_do_not_reconcile(published: Path) -> None:
    publish(published, voted_programme="421000.00")

    finances = finances_publiques.PAGE.content(read_marts(finances_publiques.PAGE))
    spent = depenses.PAGE.content(read_marts(depenses.PAGE))

    assert paragraphs_of(finances, depenses.PAGE) == []
    assert paragraphs_of(spent, finances_publiques.PAGE) == []
