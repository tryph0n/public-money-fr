"""The sections of rules A, B and C on the pages of test 2 and test 3.

The tests replace the content of the three rules, so a rule that shows more changes nothing here.
"""

import runpy
from types import ModuleType

import pytest

from web.model import (
    BeforeComparing,
    Caveat,
    Fold,
    MartRef,
    Marts,
    Page,
    Paragraph,
    Section,
    Summary,
)
from web.pages import budget_execute, budget_tests, budget_vote
from web.pages.rules import BudgetTest, Part, commitments, debt_arithmetic, forecast_realism

RULES = {"A": commitments, "B": debt_arithmetic, "C": forecast_realism}
MARTS: Marts = {MartRef("core", "macro_fr", ("year",)): None}


def show(monkeypatch: pytest.MonkeyPatch, **summaries: Summary | None) -> None:
    """Make each rule give one section, one fold and one caveat, with the summary named for it."""

    def part_of(name: str, test: BudgetTest) -> Part:
        return Part(
            f"Section {name}",
            (Paragraph(f"{name} of {test.name}"),),
            (Fold(f"Fold {name}", (Paragraph(f"fold {name}"),), id=f"fold-{name}"),),
            (Caveat(f"Question {name} ?", (Paragraph(f"answer {name}"),)),),
            summaries.get(name),
        )

    for name, module in RULES.items():
        monkeypatch.setattr(module, "part", lambda marts, test, name=name: part_of(name, test))
        monkeypatch.setattr(module, "downloads", lambda marts, test: ())


@pytest.mark.parametrize(
    ("page", "test", "order"),
    [
        pytest.param(budget_vote.PAGE, "VOTED_BUDGET", "ABC", id="test-2"),
        pytest.param(budget_execute.PAGE, "EXECUTION", "BAC", id="test-3"),
    ],
)
def test_a_test_page_shows_a_section_for_each_rule_in_its_order_then_the_caveats_then_the_folds(
    monkeypatch: pytest.MonkeyPatch, page: Page, test: str, order: str
) -> None:
    show(monkeypatch)

    content = page.content(MARTS)

    assert content.blocks == ()
    assert content.sections == tuple(
        Section(f"Section {name}", (Paragraph(f"{name} of {test}"),)) for name in order
    )
    before, *folds = content.closing
    assert isinstance(before, BeforeComparing)
    assert [caveat.question for caveat in before.caveats] == [f"Question {n} ?" for n in order]
    assert [fold.id for fold in folds if isinstance(fold, Fold)] == [f"fold-{n}" for n in order]


def test_a_test_page_with_no_caveat_has_no_block_before_comparing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for module in RULES.values():
        monkeypatch.setattr(module, "part", lambda marts, test: Part("Section", ()))
        monkeypatch.setattr(module, "downloads", lambda marts, test: ())

    assert budget_vote.PAGE.content(MARTS).closing == ()


def test_a_test_page_takes_the_summary_of_the_first_rule_that_gives_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rule_a, rule_b = Summary("A", ()), Summary("B", ())
    show(monkeypatch, A=rule_a, B=rule_b, C=None)

    assert budget_vote.PAGE.content(MARTS).summary == rule_a
    assert budget_execute.PAGE.content(MARTS).summary == rule_b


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
