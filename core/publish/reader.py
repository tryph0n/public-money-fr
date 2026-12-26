"""Read the rows and the metadata of a published table, from the Hub or from a local folder.

`load_mart` is the one place that reads a table of a dataset for a consumer of the published
data (the build of the site today). It knows nothing of HTML or pages, so a later server
application can call it too. The repository and the file come from `core.publish.hub`, and the
local layout from `core.tables.build.table_path`, so no name is written twice.

With no setting the file is downloaded from the Hub with no token (the datasets are public),
once per process. When the environment variable `PUBLIC_MONEY_MARTS_DIR` is set, the file is read
from `<folder>/<dataset>/<table>.parquet`, and a missing file never falls back to the Hub.

Two failures are told apart, because a caller does different things with them:

- `MartNotPublished`: the dataset, its main branch or the file is not on the Hub (or not in the
  local folder), or the file lacks a column that the caller reads. A deploy that runs before the
  monthly publish meets it; the caller may go on without the mart.
- `HubUnreachable`: the Hub did not answer (no network, timeout, a 5xx, a 429, a refusal such
  as 401). The caller should stop: a site built now would show no data.

What `hf_hub_download` of `huggingface_hub` 2.7.0 raises for each case:

- missing file: `RemoteEntryNotFoundError`; missing repository: `RepositoryNotFoundError`; a
  repository with no commit: `RevisionNotFoundError`. All three give `MartNotPublished`.
- no network, timeout, a 5xx or a 429 (also after one retry): `LocalEntryNotFoundError`. It
  subclasses `EntryNotFoundError`, as `RemoteEntryNotFoundError` does, so a catch of
  `EntryNotFoundError` would take a Hub that does not answer for a mart not published yet.
  It gives `HubUnreachable`, like any other `OSError` (a 401, a corrupt answer, a cache error).
- the file is in the local cache while the Hub does not answer: the call returns the cached
  file with no error, so the build reads the last file that this machine downloaded.
- a proxy error (`httpx2.ProxyError`) is not caught by the library, nor here: it stops the build.
"""

import functools
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import (
    RemoteEntryNotFoundError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
)

from core.publish import hub
from core.tables.build import table_path
from core.tables.writer import TableMetadata, read_metadata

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
    """The Hub did not answer, so nothing is known about the mart."""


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
    except (RemoteEntryNotFoundError, RepositoryNotFoundError, RevisionNotFoundError) as error:
        raise MartNotPublished(
            dataset, file, f"the Hub does not hold it yet ({type(error).__name__})"
        ) from error
    except OSError as error:
        raise HubUnreachable(
            dataset, file, f"the Hub did not answer ({type(error).__name__}: {error})"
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
        HubUnreachable: If the Hub did not answer.
        TableError: If the file has no metadata of this project.
    """
    if dataset not in hub.DATASET_NAMES:
        raise ValueError(f"unknown dataset {dataset!r}; known: {', '.join(hub.DATASET_NAMES)}")
    folder = os.environ.get(MARTS_DIR_ENV)
    path = _local_file(dataset, table, Path(folder)) if folder else _download(dataset, table)
    missing = [name for name in columns if name not in pq.read_schema(path).names]
    if missing:
        raise MartNotPublished(
            dataset,
            hub.table_file(table),
            f"the file lacks the columns {', '.join(missing)}",
            missing,
        )
    return Mart(dataset, table, pd.read_parquet(path), read_metadata(path))
