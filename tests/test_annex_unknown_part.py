from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from core.parse.budget_rows import BudgetRowError
from core.parse.decoding import read_table_by_line
from core.tables import execution_2017, execution_2018, voted_2018

FIXTURES = Path(__file__).parent / "fixtures"
STAFF_2018 = "execution-2018-staff"


def _execution_2017() -> tuple[pd.DataFrame, Callable[[pd.DataFrame], object], str, str]:
    table = read_table_by_line(FIXTURES / "execution_2017" / execution_2017.STAFF_FILE)
    return table, execution_2017.parse_staff_annex, execution_2017.STAFF_PART_COLUMN, "line"


def _execution_2018() -> tuple[pd.DataFrame, Callable[[pd.DataFrame], object], str, str]:
    table = execution_2018.read_staff(FIXTURES / "execution_2018" / "staff.json", STAFF_2018)
    return (
        table,
        lambda t: execution_2018.parse_staff_annex(t, STAFF_2018),
        "type_de_budget",
        "record",
    )


def _voted_2018() -> tuple[pd.DataFrame, Callable[[pd.DataFrame], object], str, str]:
    table = read_table_by_line(FIXTURES / "voted_2018" / voted_2018.STAFF_FILE)
    return table, voted_2018.parse_staff_annex, voted_2018.STAFF_PART_COLUMN, "line"


@pytest.mark.parametrize("load", [_execution_2017, _execution_2018, _voted_2018])
def test_an_unknown_part_makes_the_annex_step_fail_and_names_it(
    load: Callable[[], tuple[pd.DataFrame, Callable[[pd.DataFrame], object], str, str]],
) -> None:
    table, parse, part_column, noun = load()
    first = table.index[0]
    table.loc[first, part_column] = "Foo"
    with pytest.raises(BudgetRowError, match=f"{noun} {first}: .*'Foo'"):
        parse(table)


def test_an_unknown_part_in_the_2018_staff_records_names_the_record() -> None:
    table, parse, part_column, _ = _execution_2018()
    table.loc[2, part_column] = "Foo"
    with pytest.raises(BudgetRowError, match="record 2: Unknown budget part: 'Foo'"):
        parse(table)
