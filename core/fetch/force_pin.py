"""Force a changed pin in a copy of the committed lockfile, to test the report of a change.

`python -m core.fetch.force_pin COMMITTED` sets the SHA-256 of each file of `FORCED_SOURCE` in
the file COMMITTED to a value that no file has, and removes its series checksum. The pin check
then compares it with the lockfile that the fetch wrote and reports a changed pin, whatever
the source did upstream. The manual input `force_pin_change` of `data-refresh.yml` runs it on
the copy of the lockfile in the job `refresh`.
"""

import argparse
import dataclasses
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from core.fetch.lockfile import Lockfile

logger = logging.getLogger(__name__)

#: The source of the builder of the table `state_revenue_lines`, so that the run shows a blocked
#: dataset (`core`).
FORCED_SOURCE = "plrg-2024-execution"
NO_SUCH_SHA256 = "0" * 64


def force_change(lock: Lockfile, source_id: str = FORCED_SOURCE) -> Lockfile:
    """Return a lockfile where each file of a source has a SHA-256 that no file has.

    Args:
        lock: The lockfile; it is not changed.
        source_id: The source to change.

    Returns:
        The new lockfile.

    Raises:
        KeyError: If the lockfile has no entry for the source.
    """
    entries = {key: dict(files) for key, files in lock.entries.items()}
    entries[source_id] = {
        key: dataclasses.replace(item, sha256=NO_SUCH_SHA256, series_sha256=None)
        for key, item in entries[source_id].items()
    }
    return Lockfile(entries)


def main(argv: Sequence[str] | None = None) -> int:
    """Rewrite a lockfile with the forced change.

    Args:
        argv: The arguments; the process arguments if omitted.

    Returns:
        0, or 2 if the file is missing or has no entry for the source, so that a forced run
        never goes on with no change.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="core.fetch.force_pin")
    parser.add_argument("committed", type=Path, help="copy of the committed lockfile")
    args = parser.parse_args(argv)
    if not args.committed.is_file():
        logger.error("no lockfile at %s", args.committed)
        return 2
    try:
        forced = force_change(Lockfile.load(args.committed))
    except KeyError:
        logger.error("%s has no entry for %s", args.committed, FORCED_SOURCE)
        return 2
    forced.save(args.committed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
