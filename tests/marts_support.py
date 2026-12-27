"""The helper that each page support module of `tests/` calls to write its fixture marts."""

from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

import pandas as pd

from core.tables.build import Builder
from core.tables.writer import write_table


def write_marts(
    folder: Path,
    builders: Iterable[Builder],
    frames: Mapping[str, pd.DataFrame],
    sources: Mapping[str, list[str]],
    tables: Collection[str] | None = None,
) -> None:
    """Write the fixture mart of each builder, as the build writes it, into `<folder>/<dataset>/`.

    Args:
        folder: The folder that `PUBLIC_MONEY_MARTS_DIR` names.
        builders: The builders of the marts; each gives its dataset, schema and key.
        frames: The rows of each mart, by table.
        sources: The source ids of the files of each mart, by table.
        tables: The tables to write; None writes all of them.
    """
    for builder in builders:
        if tables is not None and builder.table not in tables:
            continue
        target = folder / builder.dataset
        target.mkdir(parents=True, exist_ok=True)
        write_table(
            frames[builder.table],
            builder.table,
            target / f"{builder.table}.parquet",
            sources[builder.table],
            schema=builder.schema,
            key=builder.key,
            changes=builder.changes,
        )
