"""The rows and the metadata of a published table, as `core.publish.reader.load_mart` returns them.

The type has a module of its own, so that a consumer that only takes rows (a page of the site)
names it without an import of the loader, and with it the client of the Hub.
"""

from dataclasses import dataclass

import pandas as pd

from core.tables.writer import TableMetadata


@dataclass(frozen=True)
class Mart:
    """The rows of a table and what its file says about itself."""

    dataset: str
    table: str
    rows: pd.DataFrame
    metadata: TableMetadata
