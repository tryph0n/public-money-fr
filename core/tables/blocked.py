"""The datasets that a changed pin blocks: which they are, and the report that lists them.

The pin check (`core.fetch.pins`) writes a JSON report with the key `blocked`: the datasets that
hold a table whose builder reads a changed source. `build`, `validate`, `publish` and
`coverage --check` read that key with `--blocked REPORT` and skip those datasets.
"""

import json
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

from core.publish.hf_check import DATASET_NAMES
from core.tables.build import Builder


class BlockedReportError(ValueError):
    """A pin report cannot be used; the message names the file."""


def datasets_reading(builders: Sequence[Builder], source_id: str) -> list[str]:
    """Return the datasets that hold a table whose builder reads a source.

    Args:
        builders: The registered builders.
        source_id: The source id.

    Returns:
        The dataset names, sorted and without repeats; empty if no builder reads the source.
    """
    return sorted({builder.dataset for builder in builders if source_id in builder.source_ids})


def load_report(path: Path) -> dict[str, Any]:
    """Read a pin report and check its key `blocked`.

    Args:
        path: The report.

    Returns:
        The whole report, so that a caller can read its other keys.

    Raises:
        BlockedReportError: If the file is missing or unreadable, is not JSON, has no key
            `blocked`, holds a value that is not a list of strings, or names a dataset that is
            not in `DATASET_NAMES`.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise BlockedReportError(f"{path}: cannot be read: {error}") from error
    except json.JSONDecodeError as error:
        raise BlockedReportError(f"{path}: is not JSON: {error}") from error
    if not isinstance(data, dict) or "blocked" not in data:
        raise BlockedReportError(f"{path}: has no key 'blocked'")
    blocked = data["blocked"]
    if not isinstance(blocked, list) or not all(isinstance(name, str) for name in blocked):
        raise BlockedReportError(f"{path}: the value of 'blocked' is not a list of strings")
    unknown = sorted(set(blocked) - set(DATASET_NAMES))
    if unknown:
        raise BlockedReportError(
            f"{path}: unknown dataset in 'blocked': {', '.join(unknown)}; "
            f"known: {', '.join(DATASET_NAMES)}"
        )
    return data


def read_blocked(path: Path) -> frozenset[str]:
    """Read the key `blocked` of a pin report, and nothing else.

    Args:
        path: The report.

    Returns:
        The blocked dataset names.

    Raises:
        BlockedReportError: See `load_report`.
    """
    return frozenset(load_report(path)["blocked"])


def without_blocked(datasets: Sequence[str], blocked: Collection[str]) -> list[str]:
    """Drop the blocked datasets, with one printed line for each.

    Args:
        datasets: The datasets that a command would work on.
        blocked: The blocked datasets.

    Returns:
        The datasets that are not blocked, in the same order.
    """
    for dataset in datasets:
        if dataset in blocked:
            print(f"{dataset}: skipped, a changed pin blocked it")
    return [dataset for dataset in datasets if dataset not in blocked]
