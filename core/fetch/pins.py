"""Check that a fetch left the pinned files as the committed lockfile has them.

A fetch rewrites the lockfile with the checksum of what a host served. Comparing that file with
itself finds nothing, so the check compares it with the lockfile committed to the repository.
`python -m core.fetch.pins COMMITTED CURRENT` names each source, file and the page where its
date of last update is read, when a pin changed or has no committed entry. A source with
no `last_update` in the manifest gets the step to fill it instead of a page. A file whose
SHA-256 changed but whose series checksum (`series_sha256`, see `core.fetch.series`, or the
period checksum of a file read by periods, `core.sources.periods`) did not is
no change: the check logs an `INFO` line and blocks nothing. A file of a source of kind `archive`
is then not in the report; a file read by periods is listed in the key `later_periods`, so that
the summary of the run tells a person that its tables stop at `through`. An entry with no
series checksum on one side is compared by the SHA-256 of the file. A changed pin is
logged as a `WARNING` line and does not fail the check: a person only has to read a date again,
and the datasets that read the source are blocked (see `--report`). A file with no committed
entry is logged as an `ERROR` line and exits 1, because nothing changed upstream and the lockfile
of the repository is incomplete.

With `--report PATH`, the check also writes a JSON file at PATH each time it has read the
manifest, both lockfiles, the builders and the list of `--unavailable`, also when it exits 1. The
file holds the key `changed` (each changed pin: a file whose SHA-256 differs between the two
lockfiles, except a file whose series checksum is the same in both; with the datasets of the
builders that read its source, and those that read a table of those datasets), the key
`later_periods` (a file read by periods whose SHA-256 changed and whose period checksum did not:
source, file, `through`, both SHA-256 and page; it blocks nothing) and the key
`blocked` (the sorted union of the datasets of the builders that read a changed or an unavailable
source, not their readers).
`build`, `validate`, `publish` and `coverage --check` read `blocked` with `--blocked PATH` and
skip those datasets, and also each dataset that reads a table of a blocked dataset
(`core.tables.blocked.with_readers`), so that the skip line names the table. A file with no
committed entry is not in the report: it is an error of the repository. Each run removes an old
file at PATH first, so a report that exists was written by this run. A lockfile that is missing, an
invalid manifest and invalid builders give exit 2 and no report.

With `--unavailable LIST`, the check reads the file that `python -m core fetch --unavailable`
wrote: the sources whose host did not answer or limits the rate of requests. The report then also
holds the key `unavailable`: for each listed source, sorted by source, its `host`, `source`, `url`
and `limit` as the list gives them, and the `datasets` of the builders that read it and those that
read a table of those (empty when none does, so such a source blocks nothing). A list that is
missing, is not JSON or does not have the form of that file gives exit 2 and no report, because
the check cannot tell which datasets to block. Without the option, the report has no key
`unavailable` and `blocked` holds only the datasets that read the source of a changed pin.
"""

import argparse
import dataclasses
import json
import logging
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from core.fetch.fetcher import UnavailableListError, UnavailableSource, read_unavailable
from core.fetch.lockfile import LockedFile, Lockfile
from core.sources.manifest import (
    MANIFEST_DIR,
    ManifestError,
    Source,
    file_periods,
    load_manifest,
)
from core.tables.blocked import datasets_reading, with_readers
from core.tables.build import Builder, BuildError, registered_builders

logger = logging.getLogger(__name__)

_FILL_LAST_UPDATE = (
    "the manifest entry of this source has no last_update and must get one, because the "
    "lockfile entry and the date of last update are added together"
)


@dataclass(frozen=True)
class PinFinding:
    """A changed pin, a file with no committed entry, or a later-periods signal."""

    source_id: str
    key: str
    message: str
    #: SHA-256 of the committed lockfile; None for a file with no committed entry.
    old_sha256: str | None
    new_sha256: str
    #: `through` of a file read by periods whose SHA-256 changed but whose period checksum did
    #: not: a signal for the summary, not a changed pin; None for any other finding.
    later_through: str | None = None


def _same_series(old: LockedFile, new: LockedFile) -> bool:
    """Tell whether two entries hold the same series checksum; False if one has none."""
    return old.series_sha256 is not None and old.series_sha256 == new.series_sha256


def pin_findings(
    committed: Lockfile, current: Lockfile, manifest: Mapping[str, Source]
) -> list[PinFinding]:
    """List the changed pins, the files with no committed entry and the later-periods signals.

    Args:
        committed: The lockfile on `main`.
        current: The lockfile after the fetch.
        manifest: The sources, for the page of the date of last update.

    Returns:
        One finding for each changed file or file with no committed entry, sorted by source and
        file; empty if none. A file read by periods whose SHA-256 changed and whose period
        checksum did not is a finding with `later_through` set: `pin_report` lists it apart.
    """
    findings: list[PinFinding] = []
    for source_id, files in sorted(current.entries.items()):
        source = manifest.get(source_id)
        update = source.last_update if source is not None else None
        for key, entry in sorted(files.items()):
            old = committed.entries.get(source_id, {}).get(key)
            if old is None:
                head = f"{source_id}: {key} has no entry in the committed lockfile; "
                if update is None:
                    action = _FILL_LAST_UPDATE + ", then add the entry in a pull request"
                else:
                    action = (
                        f"read the date of last update at {update.url}, then add the entry in a "
                        "pull request"
                    )
                findings.append(PinFinding(source_id, key, head + action, None, entry.sha256))
            elif old.sha256 != entry.sha256:
                if _same_series(old, entry):
                    periods = file_periods(source, key) if source is not None else None
                    covers = "selected series" if periods is None else periods.covers
                    text = (
                        f"{source_id}: {key} changed upstream but its {covers} did not "
                        f"(series checksum {entry.series_sha256}); nothing is blocked"
                    )
                    logger.info("%s", text)
                    if periods is not None and periods.through is not None:
                        findings.append(
                            PinFinding(
                                source_id, key, text, old.sha256, entry.sha256, periods.through
                            )
                        )
                    continue
                head = (
                    f"{source_id}: {key} changed upstream (SHA-256 {old.sha256} became "
                    f"{entry.sha256}); "
                )
                if update is None:
                    action = _FILL_LAST_UPDATE + ", then update the lockfile in a pull request"
                else:
                    action = (
                        f"read the date of last update again at {update.url}, then update the "
                        "manifest and the lockfile in a pull request"
                    )
                findings.append(PinFinding(source_id, key, head + action, old.sha256, entry.sha256))
    return findings


def pin_report(
    findings: Sequence[PinFinding],
    manifest: Mapping[str, Source],
    builders: Sequence[Builder],
    unavailable: Sequence[UnavailableSource] | None = None,
) -> dict[str, object]:
    """Build the report of the changed files, the unavailable sources and what they block.

    Args:
        findings: The result of `pin_findings`.
        manifest: The sources, for the page of the date of last update.
        builders: The registered builders.
        unavailable: The sources whose host did not answer or limits the rate of requests; None
            leaves the key `unavailable` out of the report.

    Returns:
        The report, with `changed` holding one entry for each finding that has a committed entry,
        `unavailable` (unless None was given) one entry for each unavailable source, sorted by
        source, and `blocked` the sorted union of the datasets that read the source of an entry
        (`datasets_reading`). The `datasets` of an entry also hold the datasets that read a table
        of those (`with_readers`): the datasets that the run does not publish because of it.
        `blocked` leaves those out, so that a command can name the table that blocks a reader.
        A finding of a file read by periods whose period checksum did not change goes in
        `later_periods` (source, file, `through`, both SHA-256, page), blocks nothing and is not
        in `changed`.
    """
    changed: list[dict[str, object]] = []
    blocked: set[str] = set()
    later: list[dict[str, object]] = []
    for finding in findings:
        if finding.old_sha256 is None:
            continue
        source = manifest.get(finding.source_id)
        update = source.last_update if source is not None else None
        if finding.later_through is not None:
            later.append(
                {
                    "file": finding.key,
                    "new_sha256": finding.new_sha256,
                    "old_sha256": finding.old_sha256,
                    "page": update.url if update is not None else None,
                    "source": finding.source_id,
                    "through": finding.later_through,
                }
            )
            continue
        direct = datasets_reading(builders, finding.source_id)
        blocked.update(direct)
        datasets = sorted(with_readers(builders, direct))
        changed.append(
            {
                "datasets": datasets,
                "file": finding.key,
                "message": finding.message,
                "new_sha256": finding.new_sha256,
                "old_sha256": finding.old_sha256,
                "page": update.url if update is not None else None,
                "source": finding.source_id,
            }
        )
    report: dict[str, object] = {"changed": changed, "later_periods": later}
    if unavailable is not None:
        rows: list[dict[str, object]] = []
        for item in sorted(unavailable, key=lambda item: item.source):
            direct = datasets_reading(builders, item.source)
            blocked.update(direct)
            datasets = sorted(with_readers(builders, direct))
            rows.append({"datasets": datasets, **dataclasses.asdict(item)})
        report["unavailable"] = rows
    report["blocked"] = sorted(blocked)
    return report


def main(argv: Sequence[str] | None = None, builders: Sequence[Builder] | None = None) -> int:
    """Run the check.

    Args:
        argv: The arguments; the process arguments if omitted.
        builders: The table builders; those that installed packages declare if omitted.

    Returns:
        0 if no pin changed or only changed ones did (one `WARNING` line for each), 1 if
        a file has no committed entry (an `ERROR` line; the changed files are still logged), 2
        if a lockfile is missing, the manifest or the builders are invalid, or the list of
        `--unavailable` cannot be used. Exit 2 writes no report.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="core.fetch.pins")
    parser.add_argument("committed", type=Path, help="lockfile from the repository")
    parser.add_argument("current", type=Path, help="lockfile after the fetch")
    parser.add_argument("--manifest-dir", type=Path, default=MANIFEST_DIR)
    parser.add_argument(
        "--report",
        type=Path,
        metavar="PATH",
        help="write the changed files and the blocked datasets as JSON at PATH",
    )
    parser.add_argument(
        "--unavailable",
        type=Path,
        metavar="LIST",
        help="list of `core fetch --unavailable`: block the datasets of its sources too",
    )
    args = parser.parse_args(argv)
    if args.report is not None:
        args.report.unlink(missing_ok=True)
    for path in (args.committed, args.current):
        if not path.is_file():
            logger.error("no lockfile at %s", path)
            return 2
    try:
        manifest = load_manifest(args.manifest_dir)
        registered = registered_builders(builders)
    except (ManifestError, BuildError) as error:
        logger.error("%s", error)
        return 2
    unavailable: list[UnavailableSource] | None = None
    if args.unavailable is not None:
        try:
            unavailable = read_unavailable(args.unavailable)
        except UnavailableListError as error:
            logger.error("%s", error)
            return 2
    findings = pin_findings(Lockfile.load(args.committed), Lockfile.load(args.current), manifest)
    if args.report is not None:
        report = pin_report(findings, manifest, registered, unavailable)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    for finding in findings:
        if finding.old_sha256 is None:
            logger.error("%s", finding.message)
        elif finding.later_through is None:
            logger.warning("%s", finding.message)
    if not any(finding.later_through is None for finding in findings):
        print("no changed pin")
    return 1 if any(finding.old_sha256 is None for finding in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
