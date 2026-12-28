"""The sections of rules A, B and C on the pages of test 2 and test 3.

The tests replace the content of the three rules, so a rule that shows more changes nothing here.
"""

import runpy
from types import ModuleType

import pytest

from web.model import Block, MartRef, Marts, Page, Paragraph, Section, Strong
from web.pages import budget_execute, budget_tests, budget_vote
from web.pages.rules import BudgetTest, commitments, debt_arithmetic, forecast_realism

RULES = {"A": commitments, "B": debt_arithmetic, "C": forecast_realism}
MARTS: Marts = {MartRef("core", "macro_fr", ("year",)): None}


def show_only(monkeypatch: pytest.MonkeyPatch, *names: str) -> None:
    """Make each named rule show one paragraph, and each other rule nothing."""

    def blocks_of(name: str, marts: Marts, test: BudgetTest) -> tuple[Block, ...]:
        shown = (Paragraph(f"{name} of {test.name}, {len(marts)} mart"),)
        return shown if name in names else ()

    for name, module in RULES.items():
        monkeypatch.setattr(
            module, "blocks", lambda marts, test, name=name: blocks_of(name, marts, test)
        )


@pytest.mark.parametrize(
    ("page", "test"),
    [
        pytest.param(budget_vote.PAGE, "VOTED_BUDGET", id="test-2"),
        pytest.param(budget_execute.PAGE, "EXECUTION", id="test-3"),
    ],
)
def test_a_test_page_shows_the_section_of_each_rule_for_its_test(
    monkeypatch: pytest.MonkeyPatch, page: Page, test: str
) -> None:
    show_only(monkeypatch, "A", "B", "C")

    content = page.content(MARTS)

    assert content.blocks == ()
    assert content.sections == (
        Section("Règle A : les engagements", (Paragraph(f"A of {test}, 1 mart"),)),
        Section("Règle B : l’arithmétique de la dette", (Paragraph(f"B of {test}, 1 mart"),)),
        Section("Règle C : le réalisme des prévisions", (Paragraph(f"C of {test}, 1 mart"),)),
    )


def test_a_rule_that_shows_nothing_has_no_heading_on_the_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    show_only(monkeypatch, "B")

    content = budget_vote.PAGE.content(MARTS)

    assert [section.heading for section in content.sections] == [debt_arithmetic.HEADING]
    assert content.blocks == ()


def test_a_test_page_says_that_it_is_in_construction_while_no_rule_shows_anything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    show_only(monkeypatch)

    content = budget_vote.PAGE.content(MARTS)

    assert content.sections == ()
    (paragraph,) = content.blocks
    assert isinstance(paragraph, Paragraph)
    assert paragraph.parts[0] == Strong("En construction.")


def test_a_rule_gives_its_marts_to_the_page_of_a_test_that_reads_them_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    only_test_3 = MartRef("finance", "only_test_3", ("year",))
    monkeypatch.setattr(
        debt_arithmetic,
        "marts",
        lambda test: (only_test_3,) if test is BudgetTest.EXECUTION else (),
    )
    monkeypatch.setattr(commitments, "marts", lambda test: ())
    monkeypatch.setattr(forecast_realism, "marts", lambda test: ())

    assert budget_tests.rule_marts(BudgetTest.EXECUTION) == (only_test_3,)
    assert budget_tests.rule_marts(BudgetTest.VOTED_BUDGET) == ()


@pytest.mark.parametrize("page", [budget_vote, budget_execute], ids=["test-2", "test-3"])
def test_a_test_page_reads_the_marts_of_the_three_rules(
    monkeypatch: pytest.MonkeyPatch, page: ModuleType
) -> None:
    refs = {name: MartRef("finance", f"rule_{name}", ("year",)) for name in RULES}
    for name, module in RULES.items():
        monkeypatch.setattr(module, "marts", lambda test, ref=refs[name]: (ref,))

    built = runpy.run_path(str(page.__file__))["PAGE"]

    assert set(built.marts) == set(refs.values())


def test_a_mart_that_two_rules_read_is_listed_once_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shared = MartRef("finance", "shared", ("year",))
    own = MartRef("finance", "own", ("year",))
    monkeypatch.setattr(commitments, "marts", lambda test: (shared,))
    monkeypatch.setattr(debt_arithmetic, "marts", lambda test: (own, shared))
    monkeypatch.setattr(forecast_realism, "marts", lambda test: (shared,))

    assert budget_tests.rule_marts(BudgetTest.EXECUTION) == (shared, own)
