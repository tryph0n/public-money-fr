"""Say in words that pins changed, from the report of the pin check.

`python -m core.fetch.upstream REPORT OUT_DIR --run-url URL` reads the report that
`python -m core.fetch.pins --report` wrote. When the report lists no changed file and no file
that changed after its periods read, it writes nothing. When it lists only the second kind, it
writes only `summary.md`: nothing needs to be done at once, so there is no `message` (the job
`upstream-change` does not run) and no issue. Otherwise it writes three files in OUT_DIR for the
workflow:

- `message`: one line, the same for the annotation of the job and the output of the step; it holds
  only a count and dataset names, so that it has no line break.
- `summary.md`: a table with one row for each changed file, then one line for each file read by
  periods that changed outside its periods read (`later_periods` of the report), for the summary
  of the job.
- `body.md`: the body of the issue; it holds only values of the report and the link of the run,
  never a line of a log, so it needs no redaction and no code fence.

The module only reads and renders: it opens no issue and calls no network. The workflow script
`report-upstream-change.sh` does that, with `open-or-comment-issue.sh`, which another kind of
report can use with its own title and label.
"""

import argparse
import logging
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.fetch.force_pin import FORCED_SOURCE, NO_SUCH_SHA256
from core.json_file import is_str_list
from core.tables.blocked import BlockedReportError, load_report

logger = logging.getLogger(__name__)

_NO_BUILDER = "none: no registered builder reads this source"


@dataclass(frozen=True)
class Change:
    """A changed pin as the pin report lists it: a file whose SHA-256 changed upstream.

    What counts as a changed pin: docs/develop.md, section "Changed pins and the series checksum".
    """

    source: str
    file: str
    old_sha256: str
    new_sha256: str
    #: The datasets that this run did not publish because of this file.
    datasets: tuple[str, ...]
    #: Page where the date of last update is read; None if the source has no `last_update`.
    page: str | None


@dataclass(frozen=True)
class LaterPeriods:
    """A file read by periods whose SHA-256 changed but whose period checksum did not."""

    source: str
    file: str
    #: The last period that a person read.
    through: str
    #: Page where the date of last update is read; None if the source has no `last_update`.
    page: str | None


def read_later_periods(data: Mapping[str, Any], path: Path) -> list[LaterPeriods]:
    """Read the files that changed outside the periods read from a pin report.

    Args:
        data: The report, as `load_report` read it.
        path: The path of the report, for the messages.

    Returns:
        The files of the key `later_periods`.

    Raises:
        BlockedReportError: If the report has no key `later_periods` that holds a list, or an
            entry is not an object, lacks a field or holds a value of the wrong type.
    """
    entries = data.get("later_periods")
    if not isinstance(entries, list):
        raise BlockedReportError(f"{path}: has no key 'later_periods' that holds a list")
    later: list[LaterPeriods] = []
    for entry in entries:
        try:
            source, file, through, page = (
                entry["source"],
                entry["file"],
                entry["through"],
                entry["page"],
            )
        except KeyError as error:
            raise BlockedReportError(
                f"{path}: an entry of 'later_periods' lacks {error}"
            ) from error
        except TypeError as error:
            raise BlockedReportError(
                f"{path}: an entry of 'later_periods' is not an object with the fields source, "
                "file, through and page"
            ) from error
        if not all(isinstance(text, str) for text in (source, file, through)) or not (
            page is None or isinstance(page, str)
        ):
            raise BlockedReportError(
                f"{path}: an entry of 'later_periods' has a field of the wrong type"
            )
        later.append(LaterPeriods(source, file, through, page))
    return later


def read_changes(data: Mapping[str, Any], path: Path) -> list[Change]:
    """Read the changed files of a pin report.

    Args:
        data: The report, as `load_report` read it.
        path: The path of the report, for the messages.

    Returns:
        The changed files.

    Raises:
        BlockedReportError: If the report has no key `changed`, or an entry of `changed` lacks a
            field or holds a value of the wrong type.
    """
    entries = data.get("changed")
    if not isinstance(entries, list):
        raise BlockedReportError(f"{path}: has no key 'changed' that holds a list")
    changes: list[Change] = []
    for entry in entries:
        try:
            source, file = entry["source"], entry["file"]
            old_sha256, new_sha256 = entry["old_sha256"], entry["new_sha256"]
            datasets, page = entry["datasets"], entry["page"]
        except KeyError as error:
            raise BlockedReportError(f"{path}: an entry of 'changed' lacks {error}") from error
        except TypeError as error:
            raise BlockedReportError(
                f"{path}: an entry of 'changed' is not an object with the fields source, file, "
                "old_sha256, new_sha256, datasets and page"
            ) from error
        if not all(isinstance(text, str) for text in (source, file, old_sha256, new_sha256)):
            raise BlockedReportError(f"{path}: an entry of 'changed' has a field that is no text")
        if not is_str_list(datasets):
            raise BlockedReportError(f"{path}: the 'datasets' of an entry is not a list of texts")
        if page is not None and not isinstance(page, str):
            raise BlockedReportError(f"{path}: the 'page' of an entry is not a text or null")
        changes.append(Change(source, file, old_sha256, new_sha256, tuple(datasets), page))
    return changes


def message(changes: Sequence[Change]) -> str:
    """Say how many files changed and which datasets they block, on one line.

    Args:
        changes: The changed files.

    Returns:
        A text with no line break, built from a count and the sorted datasets that the changed
        files block.
    """
    noun = "file" if len(changes) == 1 else "files"
    blocked = sorted({name for change in changes for name in change.datasets})
    names = ", ".join(blocked) if blocked else "none"
    return f"{len(changes)} pinned {noun} changed upstream; blocked datasets: {names}"


def _datasets_text(change: Change) -> str:
    return ", ".join(change.datasets) if change.datasets else _NO_BUILDER


def summary(changes: Sequence[Change], later: Sequence[LaterPeriods] = ()) -> str:
    """Render the changed files as a Markdown table, and the files that changed after `through`.

    Args:
        changes: The changed files.
        later: The files read by periods that changed outside their periods read.

    Returns:
        A heading and one row for each changed file, with its source, file, blocked datasets and
        page, if there is one; then a heading and one line for each file of `later`.
    """
    lines: list[str] = []
    if changes:
        lines += [
            "### Pinned source changed upstream",
            "",
            "| Source | File | Blocked datasets | Page of the date of last update |",
            "| --- | --- | --- | --- |",
        ]
        for change in changes:
            datasets = ", ".join(change.datasets) if change.datasets else "none"
            page = change.page or "none: fill `last_update` in the manifest"
            lines.append(f"| `{change.source}` | `{change.file}` | {datasets} | {page} |")
    if later:
        if lines:
            lines.append("")
        lines += ["### Pinned file changed after the periods read", ""]
        for item in later:
            where = f"read the date at {item.page}" if item.page else "no page: no `last_update`"
            lines.append(
                f"- `{item.source}`, file `{item.file}`: changed after `{item.through}` or in a "
                f"field left out of its checksum (such as `LAST_UPDATE`); its tables stop at "
                f"`{item.through}` until a person pins later periods ({where}). This file "
                "blocks nothing."
            )
    return "\n".join(lines) + "\n"


def issue_body(changes: Sequence[Change], run_url: str, forced: bool) -> str:
    """Write the body of the issue "Pinned source changed upstream".

    Args:
        changes: The changed files.
        run_url: The link of the run.
        forced: True when a manual run forced the change to test the issue.

    Returns:
        The Markdown body, with one entry for each file, what the run did, the steps for a
        person, the link of the run and, when forced, a line that says so.
    """
    lines = ["A pinned source file changed upstream. A person has to read its date again.", ""]
    for change in changes:
        if change.page is None:
            where = (
                "the manifest entry of this source has no `last_update`: fill it (read the date "
                "of last update at the page of the source)"
            )
        else:
            where = f"read the date of last update at {change.page}"
        lines += [
            f"- Source `{change.source}`, file `{change.file}`",
            f"  - SHA-256: `{change.old_sha256}` became `{change.new_sha256}`",
            f"  - Datasets that this run did not publish: {_datasets_text(change)}",
            f"  - Date of last update: {where}",
        ]
    lines += [
        "",
        "The datasets that no changed pin and no unavailable source blocks were built and "
        "published, unless a step of the run failed.",
        "",
        "To go on:",
        "",
        "1. Read the date of last update again at the page of the source.",
        "2. Fetch the new file: `uv run python -m core fetch --force <source id>` (without "
        "`--force` the fetch keeps a cached file that matches the lockfile, so you would check and "
        "pin the old file). Check the new file.",
        "3. Update `last_update` in the manifest (the date, and the new SHA-256 of each changed "
        "file in `last_update.files`) and commit the entry of `sources.lock.json` that the fetch "
        "wrote, in one pull request. For a file read by periods, also set `through`, fetch again "
        'and copy the new `series_sha256`: the section "A changed pin" of docs/refresh_failed.md '
        "gives the steps.",
        "4. After the merge, publish the blocked datasets at once: start the workflow "
        '`data-refresh` by hand ("Run workflow"). No run starts at the merge, so otherwise the '
        "next scheduled run publishes them, unless a pinned file that they read, the same or "
        "another, changed in between.",
        "5. Close this issue after the merge: only a person knows that the date was read.",
        "",
        f"Run: {run_url}",
    ]
    if forced:
        lines += [
            "",
            f"A manual run forced the change of the source `{FORCED_SOURCE}`, to test this issue: "
            f"the old SHA-256 of its files is `{NO_SUCH_SHA256}`, a value that no file has, and "
            "so this issue does not show whether this source changed upstream: a run without the "
            "input shows it. Any other source in the list really changed.",
        ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Write the message, the summary and the body of the issue, if the report lists a change.

    Args:
        argv: The arguments; the process arguments if omitted.

    Returns:
        0 when the report is valid, whether or not it lists a changed file; 2 if it cannot be
        used. `message` and `body.md` are written only when it lists a changed file, `summary.md`
        also when it lists only files that changed after their periods read.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="core.fetch.upstream")
    parser.add_argument("report", type=Path, help="report of core.fetch.pins --report")
    parser.add_argument("out_dir", type=Path, help="folder for message, summary.md and body.md")
    parser.add_argument("--run-url", required=True, help="link of the run, for the body")
    parser.add_argument("--forced", action="store_true", help="say that the change was forced")
    args = parser.parse_args(argv)
    try:
        report = load_report(args.report)
        changes = read_changes(report, args.report)
        later = read_later_periods(report, args.report)
    except BlockedReportError as error:
        logger.error("%s", error)
        return 2
    if not changes and not later:
        return 0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "summary.md").write_text(summary(changes, later), encoding="utf-8")
    if not changes:
        return 0
    (args.out_dir / "message").write_text(message(changes) + "\n", encoding="utf-8")
    (args.out_dir / "body.md").write_text(
        issue_body(changes, args.run_url, args.forced), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
