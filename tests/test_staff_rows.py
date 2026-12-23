from decimal import Decimal

import pytest

from core.parse.budget_rows import BudgetRowError
from core.tables.staff_rows import staff_row


def test_a_kept_row_with_a_programme_that_is_not_three_digits_fails_at_its_place() -> None:
    with pytest.raises(BudgetRowError, match=r"^f.csv: line 7: programme '19' is not"):
        staff_row("f.csv: line 7", 2021, "bill", 2021, "BG", "19", Decimal(5))


def test_a_row_with_no_value_and_a_bad_programme_gives_no_row() -> None:
    assert staff_row("f.csv: line 7", 2021, "bill", 2021, "BG", "19", None) is None


def test_a_kept_row_gives_its_programme_in_three_digits() -> None:
    row = staff_row("f.csv: line 7", 2021, "bill", "2021.0", "BG", " 105.0 ", Decimal(5))

    assert row is not None
    assert row["programme_code"] == "105"
