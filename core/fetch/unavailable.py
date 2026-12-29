"""Fail the run when the pin report lists sources whose host was unavailable.

`python -m core.fetch.unavailable REPORT` reads the report that
`python -m core.fetch.pins --report REPORT --unavailable LIST` wrote. It logs one `ERROR` line for
each source of the key `unavailable`, with its host, its id and the datasets that it blocks
("none" when no registered builder reads it), and exits 1 when the key lists a source. The
workflow runs it after `publish`: the datasets that no unavailable source blocks are published
first, then the run ends red and the issue "Data refresh failed" names the host.

When the host limits the rate of requests or asks to wait, the line ends with its answer as
the cause. These lines come first: the issue shows the first line only, and a new run at once is
wrong for these hosts.

A report that is missing, cannot be used or has no key `unavailable` gives exit 2, because the
step `pins` passed, so the report must exist, and a check that cannot read it must not let the run
end green.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from core.fetch.fetcher import UnavailableListError, UnavailableSource, unavailable_sources
from core.json_file import is_str_list
from core.tables.blocked import BlockedReportError, load_report

logger = logging.getLogger(__name__)


def blocking_sources(path: Path) -> list[tuple[UnavailableSource, list[str]]]:
    """Read the unavailable sources of a pin report, each with the datasets that it blocks.

    Args:
        path: The report of `python -m core.fetch.pins --report --unavailable`.

    Returns:
        One pair for each row of the key `unavailable`, in the order of the report.

    Raises:
        BlockedReportError: If the report cannot be used (see `load_report`).
        UnavailableListError: If the report has no key `unavailable`, or a row of it lacks a text
            `host`, `source` or `url`, a `limit`, or a list of texts `datasets`.
    """
    data = load_report(path)
    if "unavailable" not in data:
        raise UnavailableListError(f"{path}: has no key 'unavailable'")
    rows = data["unavailable"]
    items = unavailable_sources(rows, path)
    pairs: list[tuple[UnavailableSource, list[str]]] = []
    for item, row in zip(items, rows, strict=True):
        datasets = row.get("datasets")
        if not is_str_list(datasets):
            raise UnavailableListError(
                f"{path}: the 'datasets' of a row of 'unavailable' is not a list of texts"
            )
        pairs.append((item, datasets))
    return pairs


def main(argv: Sequence[str] | None = None) -> int:
    """Log each unavailable source of a pin report.

    Args:
        argv: The arguments; the process arguments if omitted.

    Returns:
        0 if the report lists no unavailable source, 1 if it lists one or more (one `ERROR`
        line for each), 2 if the report cannot be used.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="core.fetch.unavailable")
    parser.add_argument("report", type=Path, help="report of core.fetch.pins --unavailable")
    args = parser.parse_args(argv)
    try:
        pairs = blocking_sources(args.report)
    except (BlockedReportError, UnavailableListError) as error:
        logger.error("%s", error)
        return 2
    for item, datasets in sorted(pairs, key=lambda pair: pair[0].limit is None):
        logger.error(
            "%s: source %s is unavailable; blocked datasets: %s%s",
            item.host,
            item.source,
            ", ".join(datasets) or "none",
            "" if item.limit is None else f"; cause: {item.limit}",
        )
    return 1 if pairs else 0


if __name__ == "__main__":
    sys.exit(main())
