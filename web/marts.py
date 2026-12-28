"""The blocks of a part of a page that reads marts, or a message while one is not published yet."""

import dataclasses
from collections.abc import Callable
from typing import Any

import pandas as pd

from web.model import Block, MartRef, Marts, Paragraph

NOT_PUBLISHED = Paragraph("Les données de cette partie ne sont pas encore publiées.")


def mart_blocks(
    marts: Marts, make: Callable[..., tuple[Block, ...]], *refs: MartRef
) -> tuple[Block, ...]:
    """Return the blocks that `make` gives for the marts, or the message that they are not there.

    Args:
        marts: The marts that the build gave to the page.
        make: Called with the `Mart` of each reference, in the order of `refs`. The rows are its
            own copy, so a column that it changes stays the same in the other parts of the page.
        refs: The marts that this part of the page reads, each one named in `Page.marts`.
    """
    # pandas copies the values of a shallow copy only when one side changes them.
    published = [
        dataclasses.replace(mart, rows=mart.rows.copy(deep=False))
        for ref in refs
        if (mart := marts[ref]) is not None
    ]
    return make(*published) if len(published) == len(refs) else (NOT_PUBLISHED,)


def none_if_missing(value: Any) -> Any:
    """Return `None` for the missing value of a mart (`NaN`, `pd.NA`, `NaT`, `None`), else `value`.

    A table takes `None` for a value that the source lacks, and refuses `NaN` and `pd.NA`.
    """
    return None if pd.isna(value) else value


def latest_with(rows: pd.DataFrame, *columns: str) -> dict[Any, Any] | None:
    """Return the latest row that has a value in each column, or `None`."""
    kept = rows.dropna(subset=list(columns)).sort_values("year")
    return None if kept.empty else kept.to_dict("records")[-1]
