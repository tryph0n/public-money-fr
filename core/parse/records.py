"""Read the records export of a dataset of data.economie.gouv.fr.

The fetcher stores a `records` source as `records.json`. The reader returns one row for each
record, with the field names as published. Every JSON number is read from its text, so an
amount is an exact `Decimal`, never a float. A number written with an exponent has lost
digits and makes the reader fail.
"""

import json
from collections.abc import Collection
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from core.parse.errors import ParserLayoutError
from core.parse.numbers import AmountError, normalise_code, parse_amount


class RecordsError(ParserLayoutError):
    """A records file holds a value that cannot be read exactly."""


class _Exponent:
    """Stands for a JSON number written with an exponent, until its record is known."""

    def __init__(self, text: str) -> None:
        self.text = text


def _parse_float(text: str) -> Decimal | _Exponent:
    return _Exponent(text) if "e" in text.lower() else Decimal(text)


def _exponent_in(value: Any) -> _Exponent | None:
    """Find a number with an exponent in a value, however deep it is nested."""
    if isinstance(value, _Exponent):
        return value
    children = (
        value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    )
    return next((found for child in children if (found := _exponent_in(child))), None)


def read_records(
    path: Path,
    source_id: str,
    *,
    amount_fields: Collection[str],
    code_fields: Collection[str],
) -> pd.DataFrame:
    """Read the records of a source as a table.

    Args:
        path: The `records.json` file written by the fetcher.
        source_id: The manifest id, named in the errors.
        amount_fields: The fields that hold amounts. A number stays an exact `Decimal`, a text
            goes through `parse_amount`, a null stays null (an empty amount gives no row).
        code_fields: The fields that hold codes. Each one becomes text through
            `normalise_code`, so `200.0` gives `200` and `07` stays `07`; a null stays null.

    Returns:
        One row for each record, in file order, indexed by the record number (from 1, as in the
        errors), with the fields as published. Every other field keeps its JSON value, and a
        JSON number there is a `Decimal`.

    Raises:
        RecordsError: If a number has an exponent (at any depth of a field), an amount is not an
            exact amount, or an amount or code field holds a boolean. The
            message gives the source id, the record number (counting from 1) and the field.
    """
    with path.open(encoding="utf-8") as file:
        records = json.load(file, parse_float=_parse_float, parse_int=Decimal)
    amounts, codes = set(amount_fields), set(code_fields)
    rows = []
    for number, record in enumerate(records, start=1):
        row: dict[str, Any] = {}
        for field, value in record.items():
            where = f"{source_id}: record {number}, field {field!r}"
            if exponent := _exponent_in(value):
                raise RecordsError(f"{where}: number with an exponent, not exact: {exponent.text}")
            if isinstance(value, bool) and (field in amounts or field in codes):
                raise RecordsError(f"{where}: a boolean is neither an amount nor a code")
            if value is not None and field in amounts and isinstance(value, str):
                try:
                    value = parse_amount(value)
                except AmountError as error:
                    raise RecordsError(f"{where}: {error}") from error
            elif value is not None and field in codes:
                value = normalise_code(str(value))
            row[field] = value
        rows.append(row)
    return pd.DataFrame(rows, dtype=object, index=pd.RangeIndex(1, len(rows) + 1))
