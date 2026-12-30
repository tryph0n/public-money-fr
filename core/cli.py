"""Command line of the project: `uv run python -m core COMMAND`.

Commands: `fetch`, `build`, `extract`, `validate`, `publish`, `nomenclature-page`, `coverage`,
`version`.
Exit codes:

- 0: success; a command with nothing to do (no builder registered) also exits 0.
- 1: a source could not be fetched for another reason than an unavailable host (see 3) or a
  refusal (see 4), a builder failed, an extraction was refused (raw file missing or changed, a
  typed file that records another SHA-256 or has a row with no page or article, rows that break
  the schema, a raw file whose layout the parser refuses), or `publish` needs `HF_TOKEN` and finds
  it unset (a real run only; the dry run needs no token), or `publish` uploaded a dataset but
  could not read its tags or create the tag of its version (the data is published, only the tag is
  missing; the command goes on with the next dataset), or `coverage --check` finds a committed
  summary that differs from the built tables or cannot be read back (a missing or empty file,
  other columns, a cell that is not a count, a duplicate row); each line names the file and the
  row or cell.
- 2: a bad argument or an unknown name (a table or a parser key that `extract` cannot find), an
  invalid manifest, a missing lockfile, a table file that `validate` refuses, or a publish that
  stops (a table file that is not Parquet, two files for one table, a table that the dataset holds
  and the publish does not, a stale date of last update, a card that cannot state a licence, a
  file of versions that cannot be read, is missing or holds no version, a card whose YAML the Hub
  rejects). Nothing of that dataset is uploaded (a table file that `validate` refuses stops every
  dataset), and the command goes on with the next one. Also 2 for `nomenclature-page` when a file
  of its lists folder is missing, or when a gap of mission codes has no note (the message names
  the year and the programmes). Also 2 for `coverage` when a table file is missing or unreadable
  (the message names the file), a table has no registered builder in its dataset, two counted
  tables have one name (the message names the table and both datasets; nothing is written), or the
  built tables hold a row that the summaries cannot count (a year outside `YEARS`, a stage or
  budget part that the schema does not list, a source id that the builder does not read). Also 2
  for `build`, `validate`, `publish` and `coverage` when the file of `--blocked` is missing, is
  not JSON, has no key `blocked`, holds a value that is not a list of strings, or names an unknown
  dataset (the message names the file; nothing is built, checked or uploaded), and for `coverage
  --blocked` without `--check`. Also 2 for `version` when the file of versions cannot be used (the
  message names it), the dataset has no table, its tables equal its last version and no `--note`
  is given, or `--update-last` finds no entry to complete.
- 3: `fetch` only: every other source was fetched, but the host of at least one source did not
  answer, limits the rate of requests (HTTP 429) or asks to wait (HTTP 503 with `Retry-After`).
  When the host says how long, the fetch first waits and tries again, up to 571 seconds of waits
  for each host. The file of `--unavailable` lists these sources, and a later run can pass.
  Any other fetch error exits 1, except a refusal.
- 4: `fetch` only: a host refused the request (HTTP 401 or 403, or a web page where data was asked
  for). The fetch stops there, and a new run gets the same refusal.
"""

import argparse
import functools
import logging
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from core.fetch.fetcher import (
    DEFAULT_LOCK_PATH,
    DEFAULT_MANUAL_DIR,
    DEFAULT_RAW_DIR,
    FetchedFile,
    Fetcher,
    Origin,
    write_unavailable,
)
from core.fetch.http import FetchError, RefusalError
from core.fetch.lockfile import Lockfile
from core.parse.errors import ParserLayoutError
from core.publish.errors import PublishStop
from core.publish.hub import DATASET_NAMES
from core.publish.publisher import TagError, run
from core.publish.versions import (
    VERSIONS_DIR,
    VersionsError,
    load_entries,
    next_entries,
    write_entries,
)
from core.sources.manifest import MANIFEST_DIR, ManifestError, Source, load_manifest
from core.tables.blocked import BlockedReportError, read_blocked, with_readers, without_blocked
from core.tables.build import (
    DEFAULT_BUILD_DIR,
    Builder,
    BuildError,
    build_tables,
    registered_builders,
    select_builders,
    validate_build,
)
from core.tables.coverage import (
    COVERAGE_TABLES,
    DEFAULT_COVERAGE_DIR,
    CoverageError,
    check_distinct_names,
    check_summaries,
    load_frames,
    source_ids_of,
    write_summaries,
)
from core.tables.manual import DEFAULT_ROWS_DIR, ManualRowsError, extract_frame
from core.tables.nomenclature import Nomenclature
from core.tables.nomenclature_changes import UnexplainedGapError, nomenclature_changes_page
from core.tables.shape import dataset_shape
from core.tables.writer import TableError

REFUSAL_EXIT_CODE = 4

logger = logging.getLogger(__name__)

# The folder that holds the package `core`: the root of the repository in a clone.
_ROOT = Path(__file__).parents[1]

# The help text and the default of each path option of the commands.
_PATH_OPTIONS = {
    "--raw-dir": ("folder of the raw cache, one subfolder for each source", DEFAULT_RAW_DIR),
    "--manual-dir": (
        "folder where the files of the sources of kind manual are put by hand",
        DEFAULT_MANUAL_DIR,
    ),
    "--lock": ("lockfile that pins the size and SHA-256 of each raw file", DEFAULT_LOCK_PATH),
    "--manifest-dir": (
        "folder of the source manifest, one YAML file for each source",
        MANIFEST_DIR,
    ),
    "--build-dir": (
        "folder of the built tables, one subfolder for each dataset",
        DEFAULT_BUILD_DIR,
    ),
    "--rows-dir": ("folder of the committed rows of the sources of kind manual", DEFAULT_ROWS_DIR),
    "--lists-dir": (
        "folder of the files that `Nomenclature.to_folder` writes: the table `nomenclature` and "
        "the lists of its build (not tied to --build-dir; the command does not detect an older "
        "folder)",
        DEFAULT_BUILD_DIR / "nomenclature",
    ),
    "--coverage-dir": (
        "folder of the committed coverage summaries, one CSV file for each summary",
        DEFAULT_COVERAGE_DIR,
    ),
    "--versions-dir": (
        "folder of the files of the versions of the datasets, one JSON file for each dataset",
        VERSIONS_DIR,
    ),
    "--output": ("page to write", _ROOT / "docs" / "nomenclature_changes.md"),
}


def _add_path_options(parser: argparse.ArgumentParser, *flags: str) -> None:
    """Add path options to a command, each with a help text that gives its default.

    A default inside the package is written from the root of the repository, so that the help
    shows no folder of the machine that prints it; any other default is relative to the current
    folder.

    Args:
        parser: The parser of the command.
        flags: The options to add, keys of `_PATH_OPTIONS`, in the order of the help.
    """
    for flag in flags:
        text, default = _PATH_OPTIONS[flag]
        if default.is_absolute():
            slash = "" if default.suffix else "/"
            where = f"{default.relative_to(_ROOT).as_posix()}{slash} in the repository"
        else:
            where = f"{default.as_posix()}, relative to the current folder"
        parser.add_argument(flag, type=Path, default=default, help=f"{text} (default: {where})")


def _add_blocked_option(parser: argparse.ArgumentParser, note: str = "") -> None:
    """Add `--blocked` to a command; `note` ends its help text."""
    parser.add_argument(
        "--blocked",
        type=Path,
        metavar="REPORT",
        help="pin report of `python -m core.fetch.pins --report`: skip each dataset that its key "
        "`blocked` lists, and each dataset that reads a table of a skipped dataset, with one "
        f"line; exit 2 before any work if the file cannot be used{note}",
    )


def build_parser() -> argparse.ArgumentParser:
    """Return the argument parser of the command line."""
    parser = argparse.ArgumentParser(prog="core")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="fetch sources into the raw cache")
    fetch.add_argument("source_ids", nargs="*", help="manifest ids; all sources if omitted")
    fetch.add_argument("--offline", action="store_true", help="use the cache only")
    fetch.add_argument("--force", action="store_true", help="fetch files the cache already has")
    fetch.add_argument(
        "--skip-manual",
        action="store_true",
        help="skip sources of kind manual with a notice (for a machine with no copy of the file)",
    )
    fetch.add_argument(
        "--unavailable",
        type=Path,
        metavar="PATH",
        help="write the sources whose host did not answer or limits the rate of requests as JSON "
        "at PATH (exit 0 or 3)",
    )
    _add_path_options(fetch, "--raw-dir", "--manual-dir", "--lock", "--manifest-dir")
    publish = commands.add_parser(
        "publish", help="publish the built tables of datasets to Hugging Face"
    )
    publish.add_argument("datasets", nargs="*", help="dataset names; all four if omitted")
    _add_path_options(publish, "--build-dir")
    publish.add_argument(
        "--dry-run",
        action="store_true",
        help="print the files and the card that would be uploaded; makes no network call, so it "
        "shows neither a refusal nor an unchanged hash",
    )
    _add_path_options(publish, "--manifest-dir", "--lock")
    _add_blocked_option(publish)
    build = commands.add_parser(
        "build", help="run the table builders and write their Parquet files"
    )
    build.add_argument("targets", nargs="*", help="table or dataset names; all builders if omitted")
    _add_path_options(build, "--raw-dir", "--build-dir", "--lock", "--manifest-dir", "--rows-dir")
    _add_blocked_option(build)
    extract = commands.add_parser(
        "extract",
        help="write the committed rows of manual sources from their raw files or typed files",
    )
    extract.add_argument("targets", nargs="*", help="table names; all manual tables if omitted")
    _add_path_options(extract, "--manual-dir", "--rows-dir", "--manifest-dir")
    validate = commands.add_parser(
        "validate", help="check the Parquet files of the build folders before a publish"
    )
    validate.add_argument("datasets", nargs="*", help="dataset names; all four if omitted")
    _add_path_options(validate, "--build-dir", "--manifest-dir")
    _add_blocked_option(validate)
    page = commands.add_parser(
        "nomenclature-page",
        help="write the docs page of the programme and mission changes from the nomenclature lists",
    )
    _add_path_options(page, "--lists-dir", "--output")
    coverage = commands.add_parser(
        "coverage",
        help="write the committed row counts of the State budget tables by year, or check them",
    )
    coverage.add_argument(
        "--check",
        action="store_true",
        help="write nothing; exit 1 and name each key or cell that differs when a committed "
        "summary differs from the built tables or cannot be read back",
    )
    _add_path_options(coverage, "--build-dir", "--coverage-dir")
    _add_blocked_option(coverage, "; goes with --check only")
    version = commands.add_parser(
        "version",
        help="write the entry of a new version of a dataset, or complete the last one, from its "
        "registered tables (docs/develop.md, section Versions of a dataset)",
    )
    version.add_argument("dataset", choices=DATASET_NAMES, help="the dataset to record")
    version.add_argument(
        "--update-last",
        action="store_true",
        help="complete the last entry with the tables as they are now, because that version is "
        "not published yet (the card of the dataset on Hugging Face does not give it); its "
        "number rises only if the change needs it, and the entry is removed when its whole "
        "change is undone",
    )
    version.add_argument(
        "--note",
        help="a sentence for the entry, for what the tables do not show, for example a renamed "
        "column with its old and its new name; alone, it records a correction of the processing "
        "that changes no table, as a patch version",
    )
    _add_path_options(version, "--versions-dir")
    return parser


def commands_page() -> str:
    """Return the Markdown text of the page Commands of the docs.

    Returns:
        The help of the command line and of each command, from the parser, then the exit
        codes, read from the docstring of this module so that their text has one copy.
    """
    parser = build_parser()
    commands = next(
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    )
    parts = [
        "# Commands\n",
        "Generated from the parser and the docstring of the command line (`core/cli.py`) when "
        "the docs are built. Run a command with `uv run python -m core COMMAND`.\n",
    ]
    titled = [("core", parser)]
    titled.extend((f"core {name}", command) for name, command in commands.choices.items())
    for title, command in titled:
        # argparse wraps its help at the terminal width; fix it so that the page does not vary.
        command.formatter_class = functools.partial(argparse.HelpFormatter, width=100)
        parts.append(f"## {title}\n\n```text\n{command.format_help()}```\n")
    _, _, exit_codes = (__doc__ or "").partition("Exit codes:")
    parts.append(f"## Exit codes\n\n{exit_codes.strip()}\n")
    return "\n".join(parts)


def _build(
    args: argparse.Namespace,
    builders: Sequence[Builder],
    manifest: Mapping[str, Source],
    blocked: Mapping[str, str],
) -> int:
    """Run the `build` command."""
    try:
        chosen = select_builders(builders, args.targets)
    except BuildError as error:
        logger.error("%s", error)
        return 2
    if not chosen:
        print("no builder registered, nothing built")
        return 0
    datasets = without_blocked(list(dict.fromkeys(b.dataset for b in chosen)), blocked)
    chosen = [b for b in chosen if b.dataset in datasets]
    if not chosen:
        return 0
    try:
        written = build_tables(
            chosen,
            Lockfile.load(args.lock),
            args.raw_dir,
            args.build_dir,
            manifest,
            args.rows_dir,
            builders,
        )
    except BuildError as error:
        logger.error("%s", error)
        return 1
    for path in written:
        print(f"built {path}")
    return 0


def _extract(
    args: argparse.Namespace, builders: Sequence[Builder], manifest: Mapping[str, Source]
) -> int:
    """Run the `extract` command."""
    chosen = [
        b for b in builders if b.manual_frames and (not args.targets or b.table in args.targets)
    ]
    unknown = set(args.targets) - {b.table for b in chosen}
    if unknown:
        logger.error("no manual source to extract for: %s", ", ".join(sorted(unknown)))
        return 2
    for builder in chosen:
        missing = [
            frame.source_id
            for frame in builder.manual_frames
            if frame.source_id not in manifest
            or manifest[frame.source_id].access["kind"] != "manual"
        ]
        if missing:
            logger.error(
                "table %r: parser key %s is not a manual source of the manifest",
                builder.table,
                ", ".join(missing),
            )
            return 2
    try:
        for builder in chosen:
            for frame in builder.manual_frames:
                path = extract_frame(
                    frame, manifest[frame.source_id], args.rows_dir, args.manual_dir
                )
                print(f"extracted {path}")
    except (ManualRowsError, TableError, ParserLayoutError) as error:
        logger.error("%s", error)
        return 1
    return 0


def _nomenclature_page(args: argparse.Namespace) -> int:
    """Run the `nomenclature-page` command."""
    try:
        nomenclature = Nomenclature.from_folder(args.lists_dir)
    except FileNotFoundError as error:
        logger.error(
            "%s; run build nomenclature with the same --build-dir, or pass --lists-dir", error
        )
        return 2
    try:
        page = nomenclature_changes_page(nomenclature)
    except UnexplainedGapError as error:
        logger.error("%s", error)
        return 2
    args.output.write_text(page, encoding="utf-8")
    print(f"wrote {args.output} from the lists in {args.lists_dir}")
    return 0


def _coverage(
    args: argparse.Namespace, builders: Sequence[Builder], blocked: Mapping[str, str]
) -> int:
    """Run the `coverage` command."""
    if args.blocked is not None and not args.check:
        logger.error("--blocked goes with --check only: a write must hold every table")
        return 2
    kept = without_blocked(list(dict.fromkeys(item.dataset for item in COVERAGE_TABLES)), blocked)
    tables = tuple(item for item in COVERAGE_TABLES if item.dataset in kept)
    try:
        check_distinct_names(COVERAGE_TABLES)
        if not tables:
            return 0
        frames = load_frames(args.build_dir, tables)
        source_ids = source_ids_of(builders, tables)
        if args.check:
            problems = check_summaries(
                frames,
                tables,
                source_ids,
                args.coverage_dir,
                ignored=[item.table for item in COVERAGE_TABLES if item not in tables],
            )
            for problem in problems:
                logger.error("%s", problem)
            if not problems:
                print("the committed coverage summaries match the built tables")
            return 1 if problems else 0
        for path in write_summaries(frames, tables, source_ids, args.coverage_dir):
            print(f"wrote {path}")
    except CoverageError as error:
        logger.error("%s", error)
        return 2
    return 0


def _validate(
    args: argparse.Namespace,
    builders: Sequence[Builder],
    manifest: Mapping[str, Source],
    blocked: Mapping[str, str],
) -> int:
    """Run the `validate` command."""
    datasets = without_blocked(args.datasets or list(DATASET_NAMES), blocked)
    if not datasets:
        return 0
    try:
        problems = validate_build(builders, datasets, manifest, args.build_dir)
    except BuildError as error:
        logger.error("%s", error)
        return 2
    for problem in problems:
        logger.error("%s", problem)
    if not problems:
        print("all table files are valid")
    return 2 if problems else 0


PUBLISH_REFUSED = (
    "a table file of %s fails the checks of validate (one line below for each problem), "
    "so nothing was uploaded for any dataset"
)


def _publish(
    args: argparse.Namespace,
    builders: Sequence[Builder],
    manifest: Mapping[str, Source],
    blocked: Mapping[str, str],
) -> int:
    """Run the `publish` command: one call for each dataset, with all its built tables."""
    unknown = [name for name in args.datasets if name not in DATASET_NAMES]
    if unknown:
        logger.error("unknown dataset: %s; known: %s", ", ".join(unknown), ", ".join(DATASET_NAMES))
        return 2
    if not args.lock.is_file():
        logger.error("no lockfile at %s; run the fetch first or give --lock", args.lock)
        return 2
    lock = Lockfile.load(args.lock)
    code = 0
    named = without_blocked(args.datasets or list(DATASET_NAMES), blocked)
    to_send = [d for d in named if any(builder.dataset == d for builder in builders)]
    if to_send:
        problems = validate_build(builders, to_send, manifest, args.build_dir)
        if problems:
            logger.error(PUBLISH_REFUSED, ", ".join(to_send))
            for problem in problems:
                logger.error("%s", problem)
            return 2
    for dataset in named:
        if dataset not in to_send:
            print(f"{dataset}: no builder registered, skipped")
            continue
        paths = sorted((args.build_dir / dataset).glob("*.parquet"))
        try:
            code = max(code, run(dataset, paths, manifest, lock, dry_run=args.dry_run))
        except PublishStop as error:
            logger.error("%s", error)
            code = 2
        except TagError as error:
            logger.error("%s", error)
            code = max(code, 1)
    return code


def _version(args: argparse.Namespace, builders: Sequence[Builder]) -> int:
    """Run the `version` command: record the tables of a dataset in its file of versions."""
    try:
        before = load_entries(args.dataset, args.versions_dir)
        entries = next_entries(
            before,
            dataset_shape(args.dataset, builders),
            update_last=args.update_last,
            note=args.note,
        )
    except (VersionsError, TableError) as error:
        logger.error("%s", error)
        return 2
    path = write_entries(args.dataset, entries, args.versions_dir)
    version = entries[-1].version
    if len(entries) < len(before):
        print(
            f"wrote {path}: removed version {before[-1].version}; the tables equal {version} "
            "again; this is right only if the card of the dataset on Hugging Face does not "
            f"give {before[-1].version}"
        )
    elif args.update_last:
        print(
            f"wrote {path}: completed version {version} in place; this is right only if the "
            "card of the dataset on Hugging Face does not give it"
        )
    else:
        print(f"wrote {path}: {args.dataset} is at version {version}")
    return 0


def _register(builders: Sequence[Builder] | None) -> list[Builder] | None:
    """Return the registered builders after their check, or None after the error is logged."""
    try:
        return registered_builders(builders)
    except BuildError as error:
        logger.error("%s", error)
        return None


def fetch_summary(files: Sequence[FetchedFile]) -> str:
    """Return the summary line of `fetch`: each file counted once, by where it came from."""
    counts = Counter(item.origin for item in files)
    return (
        f"{len(files)} files, {counts[Origin.DOWNLOADED]} downloaded, "
        f"{counts[Origin.COPIED]} copied from the manual folder, "
        f"{counts[Origin.CACHED]} already in the cache"
    )


def main(argv: Sequence[str] | None = None, builders: Sequence[Builder] | None = None) -> int:
    """Run the command line.

    Args:
        argv: The arguments; the process arguments if omitted.
        builders: The table builders; those that installed packages declare if omitted.

    Returns:
        The exit code, listed in the module docstring.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    blocked: frozenset[str] = frozenset()
    if getattr(args, "blocked", None) is not None:
        try:
            blocked = read_blocked(args.blocked)
        except BlockedReportError as error:
            logger.error("%s", error)
            return 2
    if args.command == "nomenclature-page":
        return _nomenclature_page(args)
    if args.command == "version":
        registered = _register(builders)
        return 2 if registered is None else _version(args, registered)
    if args.command == "coverage":
        registered = _register(builders)
        return (
            2
            if registered is None
            else _coverage(args, registered, with_readers(registered, blocked))
        )
    try:
        manifest = load_manifest(args.manifest_dir)
    except ManifestError as error:
        logger.error("%s", error)
        return 2
    if args.command != "fetch":
        registered = _register(builders)
        if registered is None:
            return 2
        blocking = with_readers(registered, blocked)
        if args.command == "build":
            return _build(args, registered, manifest, blocking)
        if args.command == "extract":
            return _extract(args, registered, manifest)
        if args.command == "validate":
            return _validate(args, registered, manifest, blocking)
        return _publish(args, registered, manifest, blocking)
    unknown = [source_id for source_id in args.source_ids if source_id not in manifest]
    if unknown:
        logger.error("unknown source id: %s", ", ".join(unknown))
        return 2
    sources = [manifest[source_id] for source_id in args.source_ids] or list(manifest.values())
    fetcher = Fetcher(
        raw_dir=args.raw_dir,
        manual_dir=args.manual_dir,
        lock_path=args.lock,
        offline=args.offline,
        force=args.force,
        skip_manual=args.skip_manual,
    )
    if args.unavailable is not None:
        args.unavailable.unlink(missing_ok=True)
    try:
        files = fetcher.fetch_all(sources)
    except RefusalError as error:
        logger.error("%s", error)
        return REFUSAL_EXIT_CODE
    except FetchError as error:
        logger.error("%s", error)
        return 1
    print(fetch_summary(files))
    if args.unavailable is not None:
        write_unavailable(args.unavailable, fetcher.unavailable)
    return 3 if fetcher.unavailable else 0


if __name__ == "__main__":
    sys.exit(main())
