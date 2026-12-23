"""Where the datasets live on the Hugging Face Hub: repository ids, page addresses and file paths.

The card, the publish and the check of the repositories all name these places, so they are built
here and nowhere else. A version tag of the published data (`@v<version>`) changes `hf_path`.
"""

NAMESPACE = "sam-bot"
TABLE_DIR = "data"


def repo_id(dataset: str) -> str:
    """Returns the repository identifier of a dataset, for example `sam-bot/public-money-core`."""
    return f"{NAMESPACE}/public-money-{dataset}"


def dataset_url(repo_id: str) -> str:
    """Returns the address of the page of a dataset on the Hub, which shows its card."""
    return f"https://huggingface.co/datasets/{repo_id}"


def table_file(table: str) -> str:
    """Returns the path of the file of a table inside its dataset, `data/<table>.parquet`."""
    return f"{TABLE_DIR}/{table}.parquet"


def hf_path(repo_id: str, file: str, revision: str | None = None) -> str:
    """Returns the `hf://` path that DuckDB, pandas and Polars read a file of a dataset by.

    Args:
        repo_id: Repository identifier, for example `sam-bot/public-money-core`.
        file: Path of the file inside the dataset, for example `data/state_budget_lines.parquet`.
        revision: A commit, branch or tag to read at; none reads the default branch.

    Returns:
        The path, `hf://datasets/<repo id>/<file>`, with `@<revision>` after the repo id when a
        revision is given.
    """
    at = f"@{revision}" if revision else ""
    return f"hf://datasets/{repo_id}{at}/{file}"
