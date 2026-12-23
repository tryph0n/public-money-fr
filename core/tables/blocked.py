"""The datasets that the pin report blocks: which they are, and the report that lists them.

The pin check (`core.fetch.pins`) writes a JSON report with the key `blocked`: the datasets that
hold a table whose builder reads a source that changed upstream or that the fetch found
unavailable. `build`, `validate`, `publish` and `coverage --check` read that key with
`--blocked REPORT` and skip those datasets. A dataset that holds a table that reads a table of a
blocked dataset (`Builder.reads`, also through another reader) is blocked too (`with_readers`).
"""

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from core.json_file import JsonFileError, is_str_list, read_object
from core.publish.hub import DATASET_NAMES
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
        data = read_object(path, "blocked")
    except JsonFileError as error:
        raise BlockedReportError(str(error)) from error
    blocked = data["blocked"]
    if not is_str_list(blocked):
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


REPORT_REASON = "the pin report blocks it"


def with_readers(builders: Sequence[Builder], blocked: Collection[str]) -> dict[str, str]:
    """Add the datasets that read a table of a blocked dataset, until no more is added.

    The pin report blocks a whole dataset, and a table built from a table of a blocked dataset
    would hold rows that no check saw, so its dataset is blocked in the same run. The tables are
    taken as `TableRef` (dataset and table), not by name: two datasets can hold the same name.

    Args:
        builders: The registered builders.
        blocked: The datasets that the pin report blocks.

    Returns:
        Each blocked dataset with its reason, which is `REPORT_REASON` for those of the report,
        else the table that blocks it (`it reads the table <dataset>/<table> of the blocked
        dataset <dataset>`).
    """
    reasons = dict.fromkeys(blocked, REPORT_REASON)
    changed = True
    while changed:
        changed = False
        for builder in builders:
            if builder.dataset in reasons:
                continue
            for read in builder.reads:
                if read.dataset in reasons:
                    reasons[builder.dataset] = (
                        f"it reads the table {read.dataset}/{read.table} "
                        f"of the blocked dataset {read.dataset}"
                    )
                    changed = True
                    break
    return reasons


def without_blocked(datasets: Sequence[str], blocked: Mapping[str, str]) -> list[str]:
    """Drop the blocked datasets, with one printed line for each.

    Args:
        datasets: The datasets that a command would work on.
        blocked: The blocked datasets with the reason of each (`with_readers`).

    Returns:
        The datasets that are not blocked, in the same order.
    """
    for dataset in datasets:
        if dataset in blocked:
            print(f"{dataset}: skipped, {blocked[dataset]}")
    return [dataset for dataset in datasets if dataset not in blocked]
