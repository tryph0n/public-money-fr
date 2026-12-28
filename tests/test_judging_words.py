"""The words that judge: the list of the wording rules and the constant of project 2 are one."""

import re

from projects.public_finance.judging_words import JUDGING_WORDS
from tests.test_import_boundaries import ROOT


def test_the_constant_holds_the_words_of_the_wording_rules_and_no_other() -> None:
    page = (ROOT / "docs" / "wording_rules.md").read_text(encoding="utf-8")
    block = re.search(r"(?ms)^\(judging-words\)=\n.*?^```text\n(.*?)^```", page)

    assert block is not None
    assert {word.strip() for word in block[1].split(",")} == JUDGING_WORDS
