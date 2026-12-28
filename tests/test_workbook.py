from pathlib import Path

import pandas as pd
import pytest

from core.parse.workbook import WorkbookError, column_letters, read_sheet
from tests.workbook import write_workbook

ROWS = {1: ["a", "b"], 2: ["x", "y"], 4: ["z", "w"]}


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (0, [["x", "y"], [None, None], ["z", "w"]]),
        (None, [["a", "b"], ["x", "y"], [None, None], ["z", "w"]]),
    ],
    ids=["header-on-first-row", "no-header"],
)
def test_a_blank_row_between_two_data_rows_keeps_its_place(
    tmp_path: Path, header: int | None, expected: list[list[str | None]]
) -> None:
    path = tmp_path / "book.xlsx"
    write_workbook(path, ROWS, sheet_name="Data")

    table = read_sheet(path, "Data", header=header)

    assert table.astype(object).where(table.notna(), None).values.tolist() == expected


def test_the_first_sheet_is_read_by_default(tmp_path: Path) -> None:
    path = tmp_path / "book.xlsx"
    write_workbook(path, ROWS, sheet_name="Data")

    assert list(read_sheet(path).columns) == ["a", "b"]
    assert isinstance(read_sheet(path), pd.DataFrame)


def test_a_missing_sheet_stops_with_the_file_the_name_and_the_sheets_that_exist(
    tmp_path: Path,
) -> None:
    path = tmp_path / "book.xlsx"
    write_workbook(path, ROWS, sheet_name="Data")

    with pytest.raises(WorkbookError, match=r"^book\.xlsx: no sheet 'Figure 1', only 'Data'$"):
        read_sheet(path, "Figure 1")


@pytest.mark.parametrize(
    ("index", "name"), [(0, "A"), (25, "Z"), (26, "AA"), (701, "ZZ"), (702, "AAA")]
)
def test_column_letters_name_the_columns_of_a_sheet(index: int, name: str) -> None:
    assert column_letters(index) == name
