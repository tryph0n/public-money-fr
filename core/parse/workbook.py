"""Read a sheet of a workbook as the cells that the engine gives, and tell a missing cell."""

from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.errors import ParserLayoutError


class WorkbookError(ParserLayoutError):
    """A workbook lacks the sheet that its parser reads."""


def read_sheet(path: Path, sheet: str | int = 0, *, header: int | None = 0) -> pd.DataFrame:
    """Read a sheet of a workbook, every cell as an object.

    A blank row of the sheet stays an empty row of the frame, so the position of a row is its
    row in the sheet (less the header rows): the parsers rely on it to name the row of an
    error. The raw files of some sources have no `.xls` extension in the cache, so the engine
    is named and not guessed from the extension.

    Args:
        path: The workbook.
        sheet: The name or the position of the sheet; the first sheet by default.
        header: The row that holds the column names, or `None` to keep every row as data.

    Returns:
        The cells of the sheet as objects.

    Raises:
        WorkbookError: If the workbook has no sheet of that name; the message gives the file, the
            name and the sheets of the workbook.
    """
    with pd.ExcelFile(path, engine="calamine") as workbook:
        if isinstance(sheet, str) and sheet not in workbook.sheet_names:
            names = ", ".join(repr(name) for name in workbook.sheet_names)
            raise WorkbookError(f"{path.name}: no sheet {sheet!r}, only {names}")
        return pd.read_excel(workbook, sheet_name=sheet, header=header, dtype=object)


def is_empty(value: Any) -> bool:
    """Tell whether a cell is missing.

    Args:
        value: A cell as `read_sheet` gives it.

    Returns:
        True for `None` and for a pandas null that is not a text; an empty text is a cell.
    """
    return value is None or (not isinstance(value, str) and bool(pd.isna(value)))


def column_letters(index: int) -> str:
    """Return the name of a column of a sheet: 0 gives `A`, 26 gives `AA`."""
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(ord("A") + rest) + name
    return name
