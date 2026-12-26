"""Read the rows and the metadata of a published table, from the Hub or from a local folder.

`load_mart` is the one place that reads a table of a dataset for a consumer of the published
data (the build of the site today). It knows nothing of HTML or pages, so a later server
application can call it too. The repository and the file come from `core.publish.hub`, and the
local layout from `core.tables.build.table_path`, so no name is written twice.

With no setting the file is downloaded from the Hub with no token (the datasets are public),
once per process. When the environment variable `PUBLIC_MONEY_MARTS_DIR` is set, the file is read
from `<folder>/<dataset>/<table>.parquet`, and a missing file never falls back to the Hub.

Two failures are told apart, because a caller does different things with them:

- `MartNotPublished`: the file is not there yet. A deploy that runs before the monthly publish
  meets it, and the caller may go on without the mart. It covers a missing file, repository or
  commit (`RemoteEntryNotFoundError`, `RepositoryNotFoundError`, `RevisionNotFoundError`), a
  missing local file, and a file that lacks a column that the caller reads. An anonymous reader
  cannot tell a private repository from a missing one, so a private one gives it too.
- `HubUnreachable`: the Hub gave no usable answer (no network, a timeout, a 5xx, a 429 after the
  retries of the library, a 401, a gated repository). The caller should stop: a site built now
  would show no data. `LocalEntryNotFoundError`, which the library raises for the network cases,
  is a sibling of `RemoteEntryNotFoundError` under `EntryNotFoundError`, so a catch of
  `EntryNotFoundError` would take it for a missing file.

A file that is unreadable, or whose metadata is missing or incomplete, is a plain `MartError`.

Limits (`huggingface_hub` 2.7.0):

- When the file is in the local cache and the Hub does not answer, the library returns the
  cached file with no error.
- A proxy that refuses the connection with a 407 raises `httpx2.ProxyError`, which is not caught
  here (`httpx2` is not a runtime dependency of the project): the build stops with that error. A
  proxy that is down gives `HubUnreachable`.
"""

import functools
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import (
    GatedRepoError,
    RemoteEntryNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)

from core.publish import hub
from core.tables.build import table_path
from core.tables.writer import TableError, TableMetadata, read_metadata

logger = logging.getLogger(__name__)

MARTS_DIR_ENV = "PUBLIC_MONEY_MARTS_DIR"


class MartError(Exception):
    """A mart cannot be read; the message names the dataset and the file."""

    def __init__(self, dataset: str, file: str, message: str) -> None:
        super().__init__(f"dataset {dataset!r}, file {file!r}: {message}")
        self.dataset = dataset
        self.file = file


class MartNotPublished(MartError):
    """The dataset does not hold the file of the mart yet, or the file lacks a column."""

    def __init__(
        self, dataset: str, file: str, message: str, missing_columns: Sequence[str] = ()
    ) -> None:
        super().__init__(dataset, file, message)
        self.missing_columns = tuple(missing_columns)


class HubUnreachable(MartError):
    """The Hub gave no usable answer (no answer, an error, a refusal), so the mart is unknown."""


@dataclass(frozen=True)
class Mart:
    """The rows of a table and what its file says about itself."""

    dataset: str
    table: str
    rows: pd.DataFrame
    metadata: TableMetadata


@functools.cache
def _download(dataset: str, table: str) -> Path:
    """Download the file of a table from the Hub once per process; the cache keeps errors out."""
    file = hub.table_file(table)
    try:
        path = hf_hub_download(hub.repo_id(dataset), file, repo_type="dataset", token=False)
    except GatedRepoError as error:
        raise HubUnreachable(
            dataset, file, "the Hub refuses the access (gated repository)"
        ) from error
    except (RemoteEntryNotFoundError, RepositoryNotFoundError, RevisionNotFoundError) as error:
        raise MartNotPublished(
            dataset, file, f"the Hub does not hold it yet ({type(error).__name__})"
        ) from error
    except OSError as error:
        raise HubUnreachable(
            dataset, file, f"the Hub gave no usable answer ({type(error).__name__}: {error})"
        ) from error
    return Path(path)


def _local_file(dataset: str, table: str, folder: Path) -> Path:
    path = table_path(folder, dataset, table)
    if not path.is_file():
        raise MartNotPublished(
            dataset, str(path), f"the local folder {MARTS_DIR_ENV}={folder} does not hold it"
        )
    return path


def load_mart(dataset: str, table: str, columns: Sequence[str] = ()) -> Mart:
    """Read a table of a dataset: its rows and its metadata.

    Args:
        dataset: Name of the dataset, one of `core.publish.hub.DATASET_NAMES`.
        table: Name of the table, for example `budget_growth_forecasts`.
        columns: Columns that the caller reads; the file must hold each of them.

    Returns:
        The rows and the metadata of the published file.

    Raises:
        ValueError: If the dataset name is unknown.
        MartNotPublished: If the file is not in the dataset (or in the local folder named by
            `PUBLIC_MONEY_MARTS_DIR`, with no fall back to the Hub), or lacks a column of
            `columns`; `missing_columns` lists them.
        HubUnreachable: If the Hub gave no usable answer.
        MartError: If the file is not readable Parquet, or its metadata is missing or incomplete.
    """
    if dataset not in hub.DATASET_NAMES:
        raise ValueError(f"unknown dataset {dataset!r}; known: {', '.join(hub.DATASET_NAMES)}")
    folder = os.environ.get(MARTS_DIR_ENV)
    if folder:
        path = _local_file(dataset, table, Path(folder))
        file = str(path)
    else:
        path = _download(dataset, table)
        file = hub.table_file(table)
    try:
        names = pq.read_schema(path).names
        missing = [name for name in columns if name not in names]
        if missing:
            raise MartNotPublished(
                dataset, file, f"the file lacks the columns {', '.join(missing)}", missing
            )
        return Mart(dataset, table, pd.read_parquet(path), read_metadata(path))
    except (pa.ArrowException, TableError, ValueError, KeyError, OSError) as error:
        raise MartError(
            dataset, file, f"the file cannot be read ({type(error).__name__}: {error})"
        ) from error
