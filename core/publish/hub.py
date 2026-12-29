"""The dataset names, and where they live on the Hugging Face Hub: ids, addresses and paths.

The card, the publish and the check of the repositories all name these places, so they are built
here and nowhere else. A read at a version tag (`@v<version>`) passes the tag to `hf_path` as
its revision.
"""

NAMESPACE = "sam-bot"
DATASET_NAMES = ("core", "finance", "security", "election")
TABLE_DIR = "data"
DEFAULT_BRANCH = "main"


def repo_id(dataset: str) -> str:
    """Returns the repository identifier of a dataset, for example `sam-bot/public-money-core`."""
    return f"{NAMESPACE}/public-money-{dataset}"


def repo_name(repo_id: str) -> str:
    """Returns the name of a repository without its namespace, for example `public-money-core`."""
    return repo_id.split("/", 1)[1]


def files_url(repo_id: str) -> str:
    """Returns the address of the file list of a dataset on the Hub."""
    return f"{dataset_url(repo_id)}/tree/{DEFAULT_BRANCH}"


def tag_of(version: str) -> str:
    """Returns the name of the tag of a version of a dataset, for example `v0.9.0`."""
    return f"v{version}"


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
