"""Turn rows that a State budget parser has read into rows of `state_budget_lines`.

The steps are the rules of the page "State budget model" of the docs: budget part (rule 2),
title group (rule 3), no row for an empty amount, negative amounts kept, a sum to the
programme, one expected year, and the label frame (rule 1). A parser finds its columns by
name and passes them to `map_budget_rows`.
"""

import re
from collections.abc import Callable, Collection, Iterable, Mapping
from decimal import Decimal
from typing import Any

import pandas as pd

from core.parse.numbers import (
    check_euros,
    normalise_code,
    parse_amount,
    parse_euro_amount,
    to_euros,
)
from core.tables.schemas import BUDGET_PARTS, PROGRAMME_CODE_PATTERN

BASIS = "budget"

#: Tolerance of the totals checks of the parsers, for each non-empty amount cell summed.
TOLERANCE_PER_CELL = Decimal("0.5")

#: Labels and codes of the part column (rule 2). The second apostrophe is the typographic one
#: of the G5 files.
BUDGET_PART_VALUES = {
    "Budget général": "BG",
    "Comptes d'affectation spéciale": "CAS",
    "Comptes d’affectation spéciale": "CAS",
    "Comptes de concours financiers": "CCF",
    "Budgets annexes": "BA",
    **{part: part for part in BUDGET_PARTS},
}
_PART_OF_FIRST_DIGIT = {"6": "BA", "7": "CAS", "8": "CCF"}
#: The pattern of a programme code, three digits.
PROGRAMME_CODE = re.compile(PROGRAMME_CODE_PATTERN)
_CODE_AT_END = re.compile(r"(?<!\d)(\d{3})\s*$")
_NO_TITLE = {"", "#N/A"}
_OTHER_TITLES = {"1", "3", "4", "5", "6", "7"}
_COLUMNS = (
    "year",
    "budget_part",
    "programme_code",
    "title_group",
    "stage",
    "credit_type",
    "basis",
    "amount_eur",
    "source_id",
)
_LABEL_COLUMNS = (
    "year",
    "budget_part",
    "programme_code",
    "programme_label",
    "mission_code",
    "mission_label",
    "source_id",
)


def find_year_before_column(
    names: Iterable[str],
    field: str,
    year: int,
    *,
    separator: str,
    source: str,
    error: type[ValueError],
    other_labels: Collection[str] = (),
    accepted_labels: Collection[str] = (),
) -> str:
    """Find the one column `<field><separator><year - 1>` among the column names of a file.

    This is the rule of every layout: a file gives exactly one column of a field for the year
    before, and the year in its name is the year before the finance law, because a wrong file
    must not load under another year.

    Args:
        names: The column names of the file.
        field: The name of the field (`aelf`, `cplf`, `etplf`).
        year: The finance-law year of the file.
        separator: What joins the field and the year in a column name (a space in the G2 files,
            an underscore in the G1 records).
        source: The file or the source, named in each message.
        error: The error type to raise.
        other_labels: Labels that a column name may hold in place of a year (`n1`); such a
            column counts as the column of the field, and fails unless it is accepted.
        accepted_labels: The labels of `other_labels` that count as the year before.

    Returns:
        The name of the column.

    Raises:
        ValueError: Of type `error`, if the names hold no column of the field or more than one
            (the message names the columns found), or the year of the column is not `year - 1`.
    """
    labels = "|".join(["\\d{4}", *map(re.escape, other_labels)])
    pattern = re.compile(rf"{re.escape(field)}{re.escape(separator)}({labels})")
    found = [(name, match.group(1)) for name in names if (match := pattern.fullmatch(name))]
    if len(found) != 1:
        raise error(
            f"{source}: expected one `{field}{separator}<year>` column, got "
            f"{[name for name, _ in found]}"
        )
    name, label = found[0]
    if label not in (str(year - 1), *accepted_labels):
        raise error(f"{source}: column {name!r} is not the year before {year}")
    return name


class BudgetRowError(ValueError):
    """A row breaks a rule of the State budget model."""


def is_empty(value: Any) -> bool:
    return value is None or (not isinstance(value, str) and bool(pd.isna(value)))


def _text(value: Any) -> str:
    """Return a code cell as text, with the spaces around it removed."""
    return "" if is_empty(value) else normalise_code(str(value))


def _label_text(value: Any) -> str | None:
    return None if is_empty(value) else str(value).strip() or None


def budget_part_of_value(value: Any) -> str:
    """Map a value of a part column to `BG`, `BA`, `CAS` or `CCF` (rule 2).

    Args:
        value: A label (`Budget général`) or a code (`BG`) as published.

    Returns:
        The budget part.

    Raises:
        BudgetRowError: If the value is not in the list; the message names it.
    """
    text = str(value).strip()
    if text not in BUDGET_PART_VALUES:
        raise BudgetRowError(f"Unknown budget part: {text!r}")
    return BUDGET_PART_VALUES[text]


def budget_part_at(value: Any, where: str) -> str:
    """Map a value of a part column with `budget_part_of_value`, naming the place of a failure.

    Args:
        value: A label or a code as published.
        where: The place of the value (`source: row 4`), the start of the message.

    Returns:
        The budget part.

    Raises:
        BudgetRowError: If the value is not in the list; the message starts with `where`.
    """
    try:
        return budget_part_of_value(value)
    except BudgetRowError as error:
        raise BudgetRowError(f"{where}: {error}") from error


def annex_records(
    table: pd.DataFrame, part_column: str, source_id: str = "", *, row_name: str
) -> pd.DataFrame:
    """Keep the rows of the annex budgets (`BA`) of a file that gives the part of every row.

    The part of every row is mapped first, so a row of an unknown part makes the step fail
    instead of being dropped by a label filter.

    Args:
        table: The file or records, as read.
        part_column: The column that holds the part.
        source_id: The manifest id, named in the error that names a row.
        row_name: The word that names the index of `table` (`record`, `line`) in an error, to
            give the place of the row.

    Returns:
        The rows whose part is `BA`.

    Raises:
        BudgetRowError: If a row has a part that is not in the list; the message names it and
            the row.
    """
    parts = parts_of_rows(table, part_column, source_id, row_name)
    kept: pd.DataFrame = table[parts == "BA"]
    return kept


def parts_of_rows(frame: pd.DataFrame, column: str, source_id: str, row_name: str | None) -> Any:
    """Map each cell of a part column with `budget_part_of_value`, naming the row of a failure.

    Args:
        frame: The rows.
        column: The column that holds the part.
        source_id: The manifest id, named in the error.
        row_name: The word that names the index of `frame` (`record`, `line`); None names no
            row.

    Returns:
        The part of each row, with the index of `frame`.

    Raises:
        BudgetRowError: If a cell is not a known part; with `row_name` the message names the
            source and the row.
    """
    if row_name is None:
        return frame[column].map(budget_part_of_value)
    parts = [
        budget_part_at(value, f"{source_id}: {row_name} {place}")
        for place, value in frame[column].items()
    ]
    return pd.Series(parts, index=frame.index, dtype=object)


def lines_of(index: pd.Index, flags: Iterable[bool]) -> str:
    """Name the lines of the rows that `flags` marks, as `3, 8`, once each."""
    marked = (line for line, flag in zip(index, flags, strict=True) if flag)
    return ", ".join(map(str, dict.fromkeys(marked)))


def budget_part_of_programme(programme_code: str) -> str:
    """Give the budget part of a programme code, for a file with no part column (rule 2).

    Args:
        programme_code: A programme code, three digits.

    Returns:
        `BA` for a code of 6xx, `CAS` for 7xx, `CCF` for 8xx, `BG` for any other.
    """
    return _PART_OF_FIRST_DIGIT.get(programme_code[:1], "BG")


def check_programme_code(code: Any, where: str) -> None:
    """Fail on a programme code that is null or not three digits.

    Args:
        code: The code, in the form that the caller checks.
        where: The place of the row, which starts the message.

    Raises:
        BudgetRowError: If the code is null or empty, or is not three digits; the message
            starts with `where`.
    """
    if is_empty(code):
        raise BudgetRowError(
            f"{where}: programme {code!r} (null or missing) is not a three-digit code"
        )
    if not PROGRAMME_CODE.fullmatch(str(code)):
        raise BudgetRowError(f"{where}: programme {code!r} is not a three-digit code")


def check_programme_codes(
    table: pd.DataFrame, source_id: str, *, row_name: str, column: str = "programme"
) -> None:
    """Fail on a row whose programme is null, missing or not a three-digit code.

    Args:
        table: The rows, indexed by their place (the record number from 1, or the line), with
            the codes in `column`.
        source_id: The manifest id of the dataset, for the message.
        row_name: The word that names the index of `table` in the message.
        column: The column of the programme code.

    Raises:
        BudgetRowError: If a row has a null programme, or a code that is not three digits, or
            no row has a programme field; the message names the row.
    """
    if column not in table.columns:
        first = f"{row_name} {table.index[0]}: " if len(table) else ""
        raise BudgetRowError(f"{source_id}: {first}no programme field in any {row_name}")
    for place, code in table[column].items():
        check_programme_code(code, f"{source_id}: {row_name} {place}")


def check_programmes(
    table: pd.DataFrame,
    part: str,
    source_id: str,
    column: str = "programme",
    *,
    row_name: str,
) -> None:
    """Fail on a programme code that is null or not three digits, or of another budget part.

    The part rule is rule 2 of the model.

    Args:
        table: The rows, with the programme codes in `column`.
        part: The budget part that the codes must belong to.
        source_id: The manifest id of the file, for the message.
        column: The column of the programme code.
        row_name: The word that names the index of `table` (`line`, `record`), for the places
            of the rows in the message.

    Raises:
        BudgetRowError: If a code is null, empty or not three digits (the message names the
            source and the row), or of another part; the message lists them and the places of
            the rows that hold them.
    """
    check_programme_codes(table, source_id, row_name=row_name, column=column)
    off = table[column].map(lambda code: budget_part_of_programme(code) != part)
    other = sorted(set(table.loc[off, column]))
    if other:
        places = f"{row_name} {lines_of(table.index, off)}"
        raise BudgetRowError(
            f"{source_id}: programmes {other} are not of the part {part} ({places})"
        )


def programme_code_of_cell(cell: str) -> str:
    """Read the programme code at the end of a `Programme` cell of the annex files.

    The cell is `label - NNN`, and some cells have spaces after the code. The code is the three
    digits at the end, not preceded by another digit, so a number in the label is not read.

    Args:
        cell: The text of a `Programme` cell, for example `ARTE France - 842`, with or
            without spaces after the code.

    Returns:
        The code, three digits as text.

    Raises:
        BudgetRowError: If the cell does not end with a code of three digits.
    """
    found = _CODE_AT_END.search(cell)
    if found is None:
        raise BudgetRowError(f"No programme code at the end of the cell {cell!r}")
    return found.group(1)


def title_group_of(title_code: Any, category_code: Any = None) -> str:
    """Map a title code, or else a category code, to a title group (rule 3).

    Args:
        title_code: The title code as read, or empty or `#N/A` where the file gives none.
            A number such as `2.0` is normalised first.
        category_code: The category code, used only where there is no title code. Its first
            digit is the title, and category `0` is title 1.

    Returns:
        `T2` for title 2, `other` for titles 1 and 3 to 7, `unsplit` with no title and no
        category.

    Raises:
        BudgetRowError: If the title is not 1 to 7.
    """
    title = _text(title_code)
    if title in _NO_TITLE:
        category = _text(category_code)
        if category in _NO_TITLE:
            return "unsplit"
        title = "1" if category[0] == "0" else category[0]
    if title == "2":
        return "T2"
    if title in _OTHER_TITLES:
        return "other"
    raise BudgetRowError(f"Unknown title code: {title!r}")


def _amount(value: Any, where: str) -> Decimal | None:
    if is_empty(value):
        return None
    if isinstance(value, str):
        return parse_euro_amount(value, where)
    if isinstance(value, (Decimal, int)) and not isinstance(value, bool):
        return check_euros(Decimal(value), where)
    raise BudgetRowError(f"{where}: amount that is not exact ({type(value).__name__}): {value!r}")


def exact_cell_amount(value: Any, where: str) -> Decimal | None:
    """Read an amount cell of a workbook exactly.

    Args:
        value: An integer, a float, a text or an empty cell, as the engine returns it.
        where: The place of the cell, named in the error.

    Returns:
        The amount from an integer, the shortest text of a float or `parse_amount` of a text;
        `None` for an empty cell.

    Raises:
        BudgetRowError: If a number has an exponent.
        AmountError: If a text is not an exact amount; the message starts with `where`.
    """
    if is_empty(value):
        return None
    if isinstance(value, str):
        return parse_amount(value, where)
    text = repr(value)
    if "e" in text.lower():
        raise BudgetRowError(f"{where}: number with an exponent, not exact: {text}")
    return Decimal(text)


def exact_euro_cell_amount(value: Any, where: str) -> Decimal | None:
    """Read an amount cell of a workbook in euros, exactly.

    Args:
        value: As in `exact_cell_amount`.
        where: The place of the cell, named in the error.

    Returns:
        As `exact_cell_amount`.

    Raises:
        BudgetRowError: If a number has an exponent.
        AmountError: If a text is not an exact amount, or an amount has more than 2 decimals or
            more than 16 digits before the point; the message starts with `where`.
    """
    amount = exact_cell_amount(value, where)
    return None if amount is None else check_euros(amount, where)


def _merge_label(old: str | None, new: str | None, key: tuple[Any, ...], column: str) -> str | None:
    """Keep one label for a key: the longer one if the shorter is its start (rule 1)."""
    if old is None or new is None:
        return new if old is None else old
    longer, shorter = (old, new) if len(old) >= len(new) else (new, old)
    if longer.startswith(shorter):
        return longer
    raise BudgetRowError(f"Two {column} for {key}: {old!r} and {new!r}")


def _labels(rows: list[dict[str, Any]]) -> pd.DataFrame:
    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in rows:
        key = tuple(row[name] for name in _LABEL_COLUMNS[:3] + _LABEL_COLUMNS[-1:])
        current = merged.setdefault(key, dict(row))
        for column in _LABEL_COLUMNS[3:6]:
            current[column] = _merge_label(current[column], row[column], key, column)
    frame = pd.DataFrame(list(merged.values()), columns=list(_LABEL_COLUMNS))
    return frame.astype({"year": "int16"}).astype({name: "string" for name in _LABEL_COLUMNS[1:]})


def map_budget_rows(
    frame: pd.DataFrame,
    *,
    year: int,
    source_id: str,
    year_column: str,
    programme_column: str,
    amount_columns: Mapping[str, tuple[str, str]],
    part_column: str | None = None,
    part: str | None = None,
    allowed_parts: Collection[str] = BUDGET_PARTS,
    title_column: str | None = None,
    category_column: str | None = None,
    programme_label_column: str | None = None,
    mission_code_column: str | None = None,
    mission_label_column: str | None = None,
    row_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Map the rows of a file to `state_budget_lines` rows and the label frame.

    The budget part comes from `part_column`, else from `part`, else from the programme code
    (rule 2). An empty amount gives no row, `0` and a negative amount give one. Amounts are
    summed, exactly, to year, part, programme, title group, stage and credit type, then
    converted by `to_euros` to exact amounts with 2 decimals.

    Args:
        frame: The rows as read: text cells, or `Decimal` amounts from `read_records`.
        year: The year of the manifest entry.
        source_id: The manifest id of the file.
        year_column: The column that holds the year of each row.
        programme_column: The column of the programme code.
        amount_columns: For each amount column, its `(stage, credit_type)`.
        part_column: The column of the budget part, as published.
        part: The budget part of the whole file, for a file that has no part column.
        allowed_parts: The parts that the file holds. A programme code of another part fails,
            because the code rule must not invent a part that the file does not hold.
        title_column: The column of the title code, if the file has one.
        category_column: The column of the category code, if the file has one.
        programme_label_column: The column of the programme label, if any.
        mission_code_column: The column of the mission code, if any.
        mission_label_column: The column of the mission label, if any.
        row_name: The word that names the index of `frame` in an error, with the index label:
            `row` for the index that the reader gives, `line` for a frame whose index is the
            line of the file.

    Returns:
        The budget rows and the label frame, which has one row for each year, part,
        programme and source id.

    Raises:
        BudgetRowError: If a named column is missing (the message names them), or a row is of
            another year (the message gives the year found), has a programme code that is not
            three digits, an unknown part or title, an amount that is not exact, or a part
            outside `allowed_parts`. The message names the source and the row.
        AmountError: If a text amount is not an exact amount, or has more than 2 decimals; the
            message names the source, the row and the column.
    """
    named = (
        year_column,
        programme_column,
        *amount_columns,
        part_column,
        title_column,
        category_column,
        programme_label_column,
        mission_code_column,
        mission_label_column,
    )
    missing = [name for name in named if name is not None and name not in frame.columns]
    if missing:
        raise BudgetRowError(f"{source_id}: no column {missing}")
    amounts: dict[tuple[Any, ...], Decimal] = {}
    labels: list[dict[str, Any]] = []
    for position, cell in frame[year_column].items():
        found = _text(cell)
        if found != str(year):
            raise BudgetRowError(
                f"{source_id}: {row_name} {position}: year {found!r}, expected {year}"
            )
    programmes = frame[programme_column].map(_text)
    check_programme_codes(
        programmes.to_frame(programme_column),
        source_id,
        row_name=row_name,
        column=programme_column,
    )
    for (position, row), programme in zip(frame.iterrows(), programmes, strict=True):
        where = f"{source_id}: {row_name} {position}"
        try:
            if part_column is not None:
                row_part = budget_part_of_value(row[part_column])
            else:
                row_part = part or budget_part_of_programme(programme)
            title = title_group_of(
                row[title_column] if title_column else None,
                row[category_column] if category_column else None,
            )
        except BudgetRowError as error:
            raise BudgetRowError(f"{where}: {error}") from error
        if row_part not in allowed_parts:
            raise BudgetRowError(
                f"{where}: programme {programme} is part {row_part}, "
                f"not one of {sorted(allowed_parts)}"
            )
        for column, (stage, credit_type) in amount_columns.items():
            amount = _amount(row[column], f"{where}, column {column!r}")
            if amount is not None:
                key = (row_part, programme, title, stage, credit_type)
                amounts[key] = amounts.get(key, Decimal(0)) + amount
        labels.append(
            {
                "year": year,
                "budget_part": row_part,
                "programme_code": programme,
                **{
                    name: _label_text(row[column]) if column else None
                    for name, column in (
                        ("programme_label", programme_label_column),
                        ("mission_code", mission_code_column),
                        ("mission_label", mission_label_column),
                    )
                },
                "source_id": source_id,
            }
        )
    rows = pd.DataFrame(
        [(year, *key, BASIS, total, source_id) for key, total in amounts.items()],
        columns=list(_COLUMNS),
    ).astype({"year": "int16"})
    rows["amount_eur"] = pd.Series(
        to_euros(rows["amount_eur"], source_id), index=rows.index, dtype=object
    )
    return rows.astype({name: "string" for name in _COLUMNS[1:7] + _COLUMNS[-1:]}), _labels(labels)


def map_annex_rows(
    annex: pd.DataFrame,
    *,
    year: int,
    stage: str,
    source_id: str,
    year_column: str,
    programme_column: str,
    part_column: str,
    t2_column: str,
    other_ae_column: str,
    other_cp_column: str,
    programme_label_column: str | None,
    mission_code_column: str | None,
    mission_label_column: str | None,
    t2_cp_column: str | None = None,
    row_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Map the annex budget rows of a file that has one wide record for each programme.

    The column `t2_column` gives `T2` in AE and, unless `t2_cp_column` is given (AE and CP of
    title 2 in two columns), in CP; `other_ae_column` and
    `other_cp_column` give `other` (the titles other than title 2) in AE and in CP. An empty
    cell gives no row. The rows must all be of the part `BA`.

    Args:
        annex: The rows of the annex budgets, as read.
        year: The year of the manifest entry.
        stage: The stage of the amounts.
        source_id: The manifest id of the file.
        year_column: The column that holds the year of each row.
        programme_column: The column of the programme code.
        part_column: The column of the budget part, as published.
        t2_column: The column of title 2 (in AE and CP, or in AE only).
        other_ae_column: The column of the other titles in AE.
        other_cp_column: The column of the other titles in CP.
        programme_label_column: The column of the programme label, if any.
        mission_code_column: The column of the mission code, if any.
        mission_label_column: The column of the mission label, if any.
        t2_cp_column: The column of title 2 in CP, if it is not `t2_column`.
        row_name: The word that names the index of `annex` in an error, as in `map_budget_rows`.

    Returns:
        The budget rows and the label frame.

    Raises:
        BudgetRowError: As `map_budget_rows`.
        AmountError: If a text amount is not an exact amount, or has more than 2 decimals.
    """
    rows, labels = [], []
    for title, column, credit_type in (
        ("2", t2_column, "AE"),
        ("2", t2_cp_column or t2_column, "CP"),
        ("1", other_ae_column, "AE"),
        ("1", other_cp_column, "CP"),
    ):
        got = map_budget_rows(
            annex.assign(title=title),
            year=year,
            source_id=source_id,
            year_column=year_column,
            programme_column=programme_column,
            amount_columns={column: (stage, credit_type)},
            part_column=part_column,
            allowed_parts={"BA"},
            title_column="title",
            programme_label_column=programme_label_column,
            mission_code_column=mission_code_column,
            mission_label_column=mission_label_column,
            row_name=row_name,
        )
        rows.append(got[0])
        labels.append(got[1])
    return (
        pd.concat(rows, ignore_index=True),
        pd.concat(labels, ignore_index=True).drop_duplicates(ignore_index=True),
    )


def empty_cells() -> pd.DataFrame:
    """Give the frame of bill cells with no cell: the columns `budget_part` and `credit_type`."""
    return pd.DataFrame({"budget_part": [], "credit_type": []})


def non_empty_amount_cells(
    table: pd.DataFrame, parts: pd.Series, amount_columns: Iterable[tuple[str, str]]
) -> pd.DataFrame:
    """List the non-empty amount cells of a file, one row for each, with the part and the credit.

    Args:
        table: The rows of the file, with the amount columns as text.
        parts: The budget part of each row of `table`, with the same index.
        amount_columns: The pairs of an amount column and its credit type (`AE` or `CP`).

    Returns:
        A frame with the columns `budget_part` and `credit_type`.
    """
    found = [empty_cells()]
    for column, credit in amount_columns:
        present = table[column].fillna("").str.strip().ne("")
        found.append(pd.DataFrame({"budget_part": parts[present], "credit_type": credit}))
    return pd.concat(found, ignore_index=True)


def loaded_total(rows: pd.DataFrame, title_group: str | None = None) -> Decimal:
    """Sum the `amount_eur` of rows, optionally of one title group, as an exact `Decimal`."""
    if title_group is not None:
        rows = rows[rows["title_group"] == title_group]
    return sum(rows["amount_eur"], Decimal(0))


def map_credit_rows(
    frame: pd.DataFrame,
    *,
    parts: Collection[str],
    part_column: str,
    amount_columns: Mapping[str, tuple[str, str]],
    **kwargs: Any,
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Map a file that holds several budget parts to rows, for each part and credit type.

    Each part and each amount column go through `map_budget_rows`, so a file that gives AE and
    CP in two columns, and several parts in one column, gives one result for each pair.

    Args:
        frame: The rows as read.
        parts: The parts that the file may hold. A row of another part fails.
        part_column: The column of the budget part, as published.
        amount_columns: For each amount column, its `(stage, credit_type)`.
        **kwargs: The other arguments of `map_budget_rows` (year, source id, columns). With
            `row_name` given, an unknown part and a part outside `parts` also name their rows.

    Returns:
        For each `(part, credit type)`, the budget rows and the label frame.

    Raises:
        BudgetRowError: As `map_budget_rows`, or if the part column is missing or a row holds a
            part outside `parts`.
    """
    if part_column not in frame.columns:
        raise BudgetRowError(f"{kwargs['source_id']}: no column {[part_column]}")
    row_parts = parts_of_rows(frame, part_column, kwargs["source_id"], kwargs.get("row_name"))
    unknown = set(row_parts) - set(parts)
    if unknown:
        places = ""
        if row_name := kwargs.get("row_name"):
            places = f" ({row_name} {lines_of(frame.index, row_parts.isin(unknown))})"
        raise BudgetRowError(
            f"{kwargs['source_id']}: the file holds the parts {sorted(unknown)}{places}"
        )
    return {
        (part, credit_type): map_budget_rows(
            frame[row_parts == part],
            amount_columns={column: (stage, credit_type)},
            part_column=part_column,
            allowed_parts={part},
            **kwargs,
        )
        for part in parts
        for column, (stage, credit_type) in amount_columns.items()
    }


def label_credit_rows(
    table: pd.DataFrame,
    programmes: Mapping[Any, str],
    missions: Mapping[Any, str],
    *,
    part_column: str,
    programme_column: str,
    mission_column: str,
    source_id: str,
    label_key: Callable[[str, str], Any] = lambda part, code: code,
    row_name: str | None = None,
) -> pd.DataFrame:
    """Add `programme_label` and `mission_label` to rows that give codes only.

    Args:
        table: The rows as read.
        programmes: The programme labels, by the key that `label_key` gives.
        missions: The mission labels, by the key that `label_key` gives.
        part_column: The column of the budget part, as published.
        programme_column: The column of the programme code.
        mission_column: The column of the mission code.
        source_id: The manifest id, named in the errors.
        label_key: Gives the key of a label from the budget part and the code. The default is
            the code alone; a file whose codes are unique only within a part gives
            `(part, code)`.
        row_name: The word that names the index of `table` (`row`, `line`) in an error, to
            give the places of the rows; None names no place.

    Returns:
        A copy of `table` with the two label columns.

    Raises:
        BudgetRowError: If a programme or a mission code has no label, or the part is unknown;
            with `row_name` the message names the rows.
    """
    parts = parts_of_rows(table, part_column, source_id, row_name)
    programme_codes = table[programme_column].map(lambda value: normalise_code(str(value)))
    mission_codes = table[mission_column].map(lambda value: str(value).strip())
    keys = {
        "programme": ([label_key(p, c) for p, c in zip(parts, programme_codes, strict=True)]),
        "mission": ([label_key(p, c) for p, c in zip(parts, mission_codes, strict=True)]),
    }
    labels = {"programme": programmes, "mission": missions}
    for name, found in keys.items():
        missing = sorted(set(found) - set(labels[name]))
        if missing:
            places = ""
            if row_name:
                places = f" ({row_name} {lines_of(table.index, [key in missing for key in found])})"
            raise BudgetRowError(f"{source_id}: no {name} label for {missing}{places}")
    return table.assign(
        programme_label=[programmes[key] for key in keys["programme"]],
        mission_label=[missions[key] for key in keys["mission"]],
    )


def map_title_credit_columns(
    frame: pd.DataFrame,
    *,
    columns: Mapping[str, tuple[str, str, str]],
    year: int,
    **kwargs: Any,
) -> dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]]:
    """Map a file whose amount columns each name a stage, a credit type and a title group.

    A file with no year column and no title code (the G4 files) gives the title group in the
    name of the amount column. Each column goes through `map_credit_rows` with the year of the
    manifest entry and its title group, and the results of the columns are joined for each
    part and credit type.

    Args:
        frame: The rows as read.
        columns: For each amount column, its `(stage, credit_type, title)`, the title being the
            code `2` for the T2 column or `1` for the column of the other titles.
        year: The year of the manifest entry.
        **kwargs: The other arguments of `map_credit_rows` (`parts`, `part_column`, source id
            and the programme and label columns).

    Returns:
        For each `(part, credit type)`, the budget rows and the label frame.

    Raises:
        BudgetRowError: As `map_credit_rows`.
        AmountError: If a text amount is not an exact amount, or has more than 2 decimals.
    """
    pairs: dict[tuple[str, str], list[tuple[pd.DataFrame, pd.DataFrame]]] = {}
    for column, (stage, credit_type, title) in columns.items():
        parsed = map_credit_rows(
            frame.assign(year=str(year), title=title),
            amount_columns={column: (stage, credit_type)},
            year=year,
            year_column="year",
            title_column="title",
            **kwargs,
        )
        for key, pair in parsed.items():
            pairs.setdefault(key, []).append(pair)
    return {
        key: (
            pd.concat([rows for rows, _ in found], ignore_index=True),
            pd.concat([labels for _, labels in found], ignore_index=True).drop_duplicates(
                ignore_index=True
            ),
        )
        for key, found in pairs.items()
    }
