"""Builders of tables, and the `build` and `validate` commands that run them.

A builder makes one table from the local files of the sources it reads. A project makes its
builders known through the entry point group `public_money_fr.builders` of its package
metadata: each entry point loads a callable that returns a sequence of `Builder`, so `core`
never names a project. The shared tables register the same way.

`build_tables` writes each table to `<build dir>/<dataset>/<table>.parquet`. `validate_build`
reads those files back and checks them before a publish.
"""

import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from importlib.metadata import entry_points
from pathlib import Path
from typing import NamedTuple, Protocol, cast

import pandas as pd
import pandera.pandas as pandera_pd
import pyarrow as pa
import pyarrow.parquet as pq

from core.fetch.lockfile import Lockfile
from core.markdown import join_spaces
from core.publish.hub import DATASET_NAMES
from core.sources.manifest import Source, file_periods
from core.sources.periods import PeriodsRead
from core.tables.manual import (
    DEFAULT_ROWS_DIR,
    ManualFrame,
    ManualRowsError,
    check_header,
    rows_path,
)
from core.tables.schemas import SCHEMAS, source_columns
from core.tables.writer import (
    TableError,
    check_row_sources,
    named_sources,
    read_metadata,
    validate_table,
    write_table,
)

BUILDER_GROUP = "public_money_fr.builders"
DEFAULT_BUILD_DIR = Path("data/build")


class BuildError(ValueError):
    """A build cannot run: an unknown name, a source that is not fetched, or a failed builder."""


@contextmanager
def naming_file(path: Path) -> Iterator[None]:
    """Name a raw file in the error of the read or the parse of it, which the block runs.

    A parser that maps a frame knows the row and the column of a wrong cell, not the file that
    the frame comes from; the loader of the source knows the file.

    Args:
        path: The file that the block reads.

    Raises:
        BuildError: If the block raises a `ValueError` (the errors of the parsers) or a
            `KeyError` (a missing column or file); the message starts with the file name,
            unless it already names the file.
    """
    try:
        yield
    except (ValueError, KeyError) as error:
        if path.name in str(error):
            raise
        raise BuildError(f"{path.name}: {error}") from error


def read_through(source: Source, key: str, path: Path) -> PeriodsRead:
    """Read a file by periods through the form that its manifest entry gives, up to `through`.

    Args:
        source: The manifest entry.
        key: The file key in `access.periods` and `last_update.through`.
        path: The local file.

    Returns:
        The labels and the periods that the form read, up to `last_update.through`.

    Raises:
        BuildError: If the entry gives no form or no `through` for the key, or the file breaks
            its form; the message names the file.
    """
    periods = file_periods(source, key)
    if periods is None or periods.through is None:
        raise BuildError(f"{key}: the manifest gives no form and no last_update.through")
    with naming_file(path):
        return periods.form.read(path.read_bytes(), periods.through)


class BuildFunction(Protocol):
    """A function that makes the rows of a table from the local files and entries of its sources."""

    def __call__(
        self, files: Mapping[str, list[Path]], sources: Mapping[str, Source], /
    ) -> pd.DataFrame: ...


class ListsBuildFunction(Protocol):
    """A function that makes the rows of a table and writes the lists of its build."""

    def __call__(
        self, files: Mapping[str, list[Path]], sources: Mapping[str, Source], lists_dir: Path, /
    ) -> pd.DataFrame: ...


class TableRef(NamedTuple):
    """A table of the build: the dataset it goes to and its name."""

    dataset: str
    table: str


class ReaderBuildFunction(Protocol):
    """A function that makes the rows of a table from other tables of the same build."""

    def __call__(
        self,
        files: Mapping[str, list[Path]],
        sources: Mapping[str, Source],
        tables: Mapping[TableRef, pd.DataFrame],
        /,
    ) -> pd.DataFrame: ...


@dataclass(frozen=True)
class Builder:
    """One table, the dataset it goes to, the sources it reads and the function that makes it."""

    table: str
    #: One of `DATASET_NAMES`.
    dataset: str
    source_ids: tuple[str, ...]
    #: Gets the local files of each source (by source id, in the order of the manifest) and the
    #: manifest entry of each source, taken from the manifest of the build and from no other.
    #: With `lists_folder` set, it also gets that folder of the build folder, where it writes
    #: the lists of its build.
    #: With `reads` set, it also gets, as its last argument, the frame of each table that it
    #: reads. `reads` and `lists_folder` cannot both be set: `check_builders` refuses it.
    build: BuildFunction | ListsBuildFunction | ReaderBuildFunction
    #: Schema and key of a project table; both None for a shared table.
    schema: pandera_pd.DataFrameSchema | None = None
    key: tuple[str, ...] | None = None
    #: The committed files of the manual sources that this builder declares; `extract` runs
    #: each parser or reads each typed file. A builder gets every file declared for a source that
    #: it reads, also those of another builder: one source gives the rows of a table and the
    #: labels of another.
    manual_frames: tuple[ManualFrame, ...] = ()
    #: What the code of the builder changes in the data of each source, by source id; empty
    #: if it changes nothing. The card prints the note, and a table that reads a source whose
    #: licence asks that changes be stated (`core/publish/licence_duties.py`) must give one. A
    #: note is static text of the code and does not depend on the rows of a build, because the
    #: documentation build has no built table and lists the notes from the code. A fact of the
    #: rows goes to a summary of the quality report or to a test. A count measured once on the
    #: pinned file and typed into a note is allowed: a changed pin blocks the publish of the
    #: datasets that read its source until a pull request pins it, and that pull request reads
    #: the note again. `write_table` refuses a note for a source id that is not a source of the
    #: table (`table_sources`: its `source_ids` and those of the tables that it reads, less the
    #: ones that `uses_sources` leaves out), and an empty note.
    changes: Mapping[str, str] = field(default_factory=dict)
    #: Name of a folder of the build folder, beside the dataset folders, for the lists that the
    #: builder writes next to its table; None if it writes none.
    lists_folder: str | None = None
    #: The tables of the same build that the builder reads, each as a dataset and a table. The
    #: builder gets a frame of each, read back from the file that the build wrote, and a copy:
    #: a change of the frame cannot reach another reader. `build_tables` builds a table that is
    #: read before each reader, and builds it too when it runs the reader alone. Its `source_ids`
    #: list only the sources that the builder reads from raw files; `table_sources` adds those of
    #: the tables that it reads, for the metadata and the page "Coverage and quality" (less the
    #: sources that `uses_sources` leaves out).
    reads: tuple[TableRef, ...] = ()
    #: For a table of `reads`, the source ids of that table that the builder uses: the
    #: metadata then lists these ones and their notes, and no other source of that table. A
    #: table with no entry keeps its full list. The list is written in the code, because the
    #: page "Coverage and quality" has no built table. `build_tables` stops when a source that
    #: is left out gives a value (CC BY 4.0 and the Licence Ouverte 2.0 ask for the credit):
    #: the table built without the rows and the values of the left-out sources must equal the
    #: table built from all of them (`check_declared_sources`). `core/tables/blocked.py` and
    #: `core/fetch/pins.py` ignore it: a changed source blocks each reader of its dataset.
    uses_sources: Mapping[TableRef, tuple[str, ...]] = field(default_factory=dict)
    #: Whether the source columns of this table (`core.tables.schemas.source_columns`) name the
    #: source of every value that a source gives. If True, a source that the table lists and no
    #: cell names gave no value, so a mart that reads the table does not have to declare it in
    #: `uses_sources`. If False (the default, the safe side), such a source can hide behind a
    #: row that names another one, and a mart with a declaration must declare it. Set it only
    #: when the code of this builder writes the source next to each value that it takes.
    names_every_source: bool = False
    #: The most rows that the table may have; None for no limit. A page of the site carries the
    #: rows of its marts, so the project that owns a mart sets the limit, with its reason, and
    #: the page weight check builds each page on marts of this size (`docs/develop.md`, "Size
    #: limit of a mart"). `build_tables` refuses a table above it.
    max_rows: int | None = None

    @property
    def ref(self) -> TableRef:
        """The identity of the table of this builder."""
        return TableRef(self.dataset, self.table)

    @property
    def source_columns(self) -> dict[str, tuple[str, ...]]:
        """The columns of the table that name a source, each with the columns that it covers."""
        return source_columns(SCHEMAS[self.table] if self.schema is None else self.schema)


def check_size(builder: Builder, rows: int) -> None:
    """Refuse a table with more rows than the limit of its builder.

    Args:
        builder: The builder of the table.
        rows: The number of rows that it made.

    Raises:
        BuildError: If the table is above `Builder.max_rows`. The message gives the size, the
            limit and what to do, because the issue of a failed refresh holds this line only.
    """
    if builder.max_rows is not None and rows > builder.max_rows:
        raise BuildError(
            f"{rows} rows, above the limit of {builder.max_rows} rows (`max_rows` of its "
            "builder). Look first for rows that should not be there; if they are right, raise "
            'the limit in a pull request (docs/develop.md, "Size limit of a mart")'
        )


def manifest_entry(builder: Builder, source_id: str, manifest: Mapping[str, Source]) -> Source:
    """Return the manifest entry of a source that a builder reads.

    Args:
        builder: The builder.
        source_id: One of its source ids.
        manifest: The sources by id.

    Returns:
        The entry.

    Raises:
        BuildError: If the manifest has no such entry; the message names the table and the
            source.
    """
    source = manifest.get(source_id)
    if source is None:
        raise BuildError(
            f"table {builder.table!r}: source {source_id} has no entry in the manifest"
        )
    return source


def load_builders() -> list[Builder]:
    """Load the builders that installed packages declare.

    Returns:
        The builders of every entry point of the group `public_money_fr.builders`.
    """
    builders: list[Builder] = []
    for entry in entry_points(group=BUILDER_GROUP):
        builders.extend(entry.load()())
    return builders


TABLE_NAME = re.compile(r"[a-z][a-z0-9_]*")


def check_builders(builders: Sequence[Builder]) -> None:
    """Refuse builders that cannot work together.

    Args:
        builders: The registered builders.

    Raises:
        BuildError: If a table name is not lowercase letters, digits and underscores starting
            with a letter, or is a dataset name, a dataset name is unknown, two builders make the
            same table of a dataset, a builder reads a table that no builder makes, tables read
            each other, a builder sets both `reads` and `lists_folder`, or `uses_sources` names
            a table that the builder does not read or an id that is not a source of that table.
    """
    seen: set[TableRef] = set()
    for builder in builders:
        if TABLE_NAME.fullmatch(builder.table) is None:
            raise BuildError(
                f"table {builder.table!r}: a table name is lowercase letters, digits and "
                "underscores, and starts with a letter"
            )
        if builder.table in DATASET_NAMES:
            raise BuildError(f"table {builder.table!r}: a table cannot take the name of a dataset")
        if builder.dataset not in DATASET_NAMES:
            raise BuildError(
                f"table {builder.table!r}: unknown dataset {builder.dataset!r}; "
                f"known: {', '.join(DATASET_NAMES)}"
            )
        if builder.reads and builder.lists_folder is not None:
            raise BuildError(
                f"table {builder.table!r}: a builder that reads tables cannot also write a "
                "folder of lists"
            )
        identity = builder.ref
        if identity in seen:
            raise BuildError(f"two builders make table {builder.table!r} of {builder.dataset}")
        seen.add(identity)
    build_order(builders, builders)
    check_uses_sources(builders)


def check_uses_sources(builders: Sequence[Builder]) -> None:
    """Refuse the declarations of `Builder.uses_sources` that the code alone shows to be wrong.

    Args:
        builders: The registered builders, with no unknown table and no cycle in `reads`.

    Raises:
        BuildError: If a declaration names a table that the builder does not read, or an id that
            is not a source of that table (the message names the mart, the table and the id).
    """
    makers = table_makers(builders)
    for builder in builders:
        for read, declared in builder.uses_sources.items():
            if read not in builder.reads:
                raise BuildError(
                    f"table {builder.table!r}: uses_sources names table {read.table!r} of "
                    f"{read.dataset}, which the builder does not read"
                )
            listed = table_sources(makers[read], builders).source_ids
            unknown = [source_id for source_id in declared if source_id not in listed]
            if unknown:
                raise BuildError(
                    f"table {builder.table!r}: uses_sources for table {read.table!r} of "
                    f"{read.dataset} names {', '.join(unknown)}, not a source of that table"
                )


def registered_builders(builders: Sequence[Builder] | None = None) -> list[Builder]:
    """Return the builders to use, after `check_builders`.

    Args:
        builders: The builders; those that installed packages declare if omitted.

    Returns:
        The checked builders.

    Raises:
        BuildError: See `check_builders`.
    """
    registered = load_builders() if builders is None else list(builders)
    check_builders(registered)
    return registered


def select_builders(builders: Sequence[Builder], names: Sequence[str]) -> list[Builder]:
    """Pick the builders of the named tables or datasets.

    Args:
        builders: The registered builders.
        names: Table names or dataset names; all builders if empty.

    Returns:
        The selected builders.

    Raises:
        BuildError: If a name is neither a dataset nor a registered table.
    """
    if not names:
        return list(builders)
    known = set(DATASET_NAMES) | {builder.table for builder in builders}
    unknown = [name for name in names if name not in known]
    if unknown:
        raise BuildError(
            f"unknown table or dataset: {', '.join(unknown)}; "
            f"datasets: {', '.join(DATASET_NAMES)}; "
            f"tables: {', '.join(sorted({b.table for b in builders})) or 'none registered'}"
        )
    return [b for b in builders if b.table in names or b.dataset in names]


def table_makers(registered: Sequence[Builder]) -> dict[TableRef, Builder]:
    """Return the builder of each table, by `Builder.ref`."""
    return {builder.ref: builder for builder in registered}


def builders_read(builder: Builder, makers: Mapping[TableRef, Builder]) -> list[Builder]:
    """Return the builders of the tables that a builder reads, in the order of `reads`.

    Args:
        builder: The reader.
        makers: The result of `table_makers`.

    Returns:
        The builder of each table in `builder.reads`.

    Raises:
        BuildError: If no builder makes one of the tables; the message names both tables.
    """
    found: list[Builder] = []
    for read in builder.reads:
        maker = makers.get(read)
        if maker is None:
            raise BuildError(
                f"table {builder.table!r} reads table {read.table!r} of {read.dataset}, "
                "which no builder makes"
            )
        found.append(maker)
    return found


class TableSources(NamedTuple):
    """The sources of a table and what the code changes in their data."""

    #: The ids of the sources that the builder reads from raw files, then those that come only
    #: from the tables that it reads, with no repeat.
    source_ids: tuple[str, ...]
    #: One note for each source that has one; see `table_sources`.
    changes: dict[str, str]


def table_sources(builder: Builder, registered: Sequence[Builder]) -> TableSources:
    """Return the source ids and the change notes of the table of a builder.

    This is the one place that decides them: the metadata of the table (`build_tables`), the
    coverage counts and the page "Coverage and quality" (from the code, with no built table) all
    call it, so that they cannot disagree. A table built from other tables lists its own sources
    and those of each table that it reads, and the notes of those tables. The notes of a source
    are joined by a space, because the metadata holds one text for each source: first the note
    of the builder, with no label, then each note of the tables that it reads, in the order of
    `reads`, as `From the table <dataset>/<table>: <note>`, so that a note does not read as a
    statement on this table. A text that repeats another (spaces and line breaks apart) is kept
    once, with the label of the first.

    For a table of `Builder.uses_sources`, only the declared ids and their notes are taken, and
    the tables that it reads in turn are already short: a mart that reads a mart gets the short
    list. A table with no declaration keeps its full list.

    Args:
        builder: The builder.
        registered: All the builders: where the tables that are read come from.

    Returns:
        The source ids and the notes of the table.

    Raises:
        BuildError: If a builder reads a table that no registered builder makes.
    """
    makers = table_makers(registered)

    def gather(item: Builder) -> tuple[dict[str, None], dict[str, list[tuple[TableRef, str]]]]:
        ids = dict.fromkeys(item.source_ids)
        notes = {source_id: [(item.ref, text)] for source_id, text in item.changes.items()}
        for read in builders_read(item, makers):
            read_ids, read_notes = gather(read)
            if read.ref in item.uses_sources:
                kept = set(item.uses_sources[read.ref])
                read_ids = {source_id: None for source_id in read_ids if source_id in kept}
                read_notes = {i: found for i, found in read_notes.items() if i in kept}
            ids.update(read_ids)
            for source_id, found in read_notes.items():
                notes.setdefault(source_id, []).extend(found)
        return ids, notes

    ids, notes = gather(builder)
    texts: dict[str, str] = {}
    for source_id, found in notes.items():
        seen: set[str] = set()
        kept: list[str] = []
        for origin, text in found:
            if join_spaces(text) in seen:
                continue
            seen.add(join_spaces(text))
            label = f"From the table {origin.dataset}/{origin.table}: "
            kept.append(text if origin == builder.ref else label + text)
        texts[source_id] = " ".join(kept)
    return TableSources(tuple(ids), texts)


def build_order(builders: Sequence[Builder], registered: Sequence[Builder]) -> list[Builder]:
    """Order builders so that each table that is read comes before its readers.

    The tables that the builders read are added, with those that they read in turn, so that a
    reader never runs on a file left from an earlier build. Otherwise the order of `builders`
    is kept: a builder comes after the tables that it reads and before the next one of the list.

    Args:
        builders: The builders to run.
        registered: All the builders: where the tables that are read come from.

    Returns:
        The builders to run, the tables that are read included, each once.

    Raises:
        BuildError: If a builder reads a table that no registered builder makes (the message
            names both tables), or tables read each other (the message names them in order).
    """
    makers = table_makers(registered)
    ordered: list[Builder] = []
    done: set[TableRef] = set()

    def visit(builder: Builder, path: tuple[TableRef, ...]) -> None:
        ref = builder.ref
        if ref in path:
            cycle = " -> ".join(f"{r.dataset}/{r.table}" for r in (*path[path.index(ref) :], ref))
            raise BuildError(f"tables read each other: {cycle}")
        if ref in done:
            return
        for maker in builders_read(builder, makers):
            visit(maker, (*path, ref))
        done.add(ref)
        ordered.append(builder)

    for builder in builders:
        visit(builder, ())
    return ordered


def table_path(build_dir: Path, dataset: str, table: str) -> Path:
    """Return the file of a table in the build folder."""
    return build_dir / dataset / f"{table}.parquet"


class MissingRawError(BuildError):
    """A source of a builder has no file, or an incomplete set of files, in the raw cache."""


def raw_cache_files(
    source_id: str, lock: Lockfile, raw_dir: Path, table: str | None = None
) -> list[Path]:
    """Return the raw files of a downloaded source, from the entries of the lockfile.

    This is the one place that knows where the raw cache keeps the files of a source.

    Args:
        source_id: Id of the source.
        lock: The lockfile that lists the files of the raw cache.
        raw_dir: The raw cache.
        table: The table whose builder needs the source, named in the error. Default: none.

    Returns:
        The path of each file that the lockfile lists for the source.

    Raises:
        MissingRawError: If the lockfile has no entry for the source, or a file is not in the
            raw cache; the message names the source and says to run `fetch`.
    """
    entries = lock.entries.get(source_id)
    paths = [raw_dir / source_id / entry.path for entry in entries.values()] if entries else []
    if not paths or not all(path.is_file() for path in paths):
        origin = f"table {table!r}: " if table is not None else ""
        raise MissingRawError(
            f"{origin}source {source_id} has no file in the raw cache {raw_dir}; "
            f"run fetch {source_id}"
        )
    return paths


def declared_manual_frames(builders: Sequence[Builder]) -> dict[str, list[tuple[ManualFrame, str]]]:
    """Return the committed files that the builders declare, by manual source id.

    Args:
        builders: All the builders: one builder reads the files that another declares.

    Returns:
        For each manual source, its declared frames with the table of the builder that extracts it.
    """
    declared: dict[str, list[tuple[ManualFrame, str]]] = {}
    for builder in builders:
        for manual in builder.manual_frames:
            declared.setdefault(manual.source_id, []).append((manual, builder.table))
    return declared


def builder_files(
    builder: Builder,
    lock: Lockfile,
    raw_dir: Path,
    manifest: Mapping[str, Source],
    declared: Mapping[str, Sequence[tuple[ManualFrame, str]]],
    rows_dir: Path = DEFAULT_ROWS_DIR,
) -> dict[str, list[Path]]:
    """Return the input files that `build_tables` gives to a builder, by source id.

    A downloaded source gives its raw files; a manual source gives its committed files in place of
    the raw file. A test that runs a builder on the real files calls this function, so it gets the
    files as `build` does.

    Args:
        builder: The builder.
        lock: The lockfile that lists the files of the raw cache.
        raw_dir: The raw cache.
        manifest: The sources by id.
        declared: The result of `declared_manual_frames` for all the builders.
        rows_dir: The folder of the committed rows of manual sources.

    Returns:
        The files of each source of the builder.

    Raises:
        MissingRawError: If a downloaded source has no file in the raw cache.
        BuildError: If a source has no entry in the manifest, a manual source has no declared
            file, or its committed rows are missing or come from another file than the pinned one.
    """
    files: dict[str, list[Path]] = {}
    for source_id in builder.source_ids:
        source = manifest_entry(builder, source_id, manifest)
        if source.access["kind"] == "manual":
            if source_id not in declared:
                raise BuildError(
                    f"table {builder.table!r}: manual source {source_id} has no committed "
                    "file declared by a builder"
                )
            files[source_id] = []
            for declared_frame, extract in declared[source_id]:
                committed = rows_path(rows_dir, source_id, declared_frame.name)
                try:
                    check_header(committed, source, declared_frame.name, extract)
                except ManualRowsError as error:
                    raise BuildError(f"table {builder.table!r}: {error}") from error
                files[source_id].append(committed)
            continue
        files[source_id] = raw_cache_files(source_id, lock, raw_dir, builder.table)
    return files


def read_frames(builder: Builder, built: Mapping[TableRef, Path]) -> dict[TableRef, pd.DataFrame]:
    """Read back the frame of each table that a builder reads: new copies at each call."""
    return {read: pq.read_table(built[read]).to_pandas() for read in builder.reads}


def without_sources(
    frame: pd.DataFrame, columns: Mapping[str, tuple[str, ...]], source_ids: Collection[str]
) -> pd.DataFrame:
    """Take out of a table what some sources gave.

    Args:
        frame: The rows of the table.
        columns: The source columns of the table, each with the columns that it covers
            (`Builder.source_columns`).
        source_ids: The ids of the sources to take out.

    Returns:
        The rows that `source_id` gives to another source, with a new index. Where another source
        column names one of the ids, that cell and the cells that it covers are null.
    """
    kept = frame
    if "source_id" in columns:
        kept = frame[~frame["source_id"].isin(source_ids)]
    kept = kept.reset_index(drop=True)
    for column, covered in columns.items():
        if column != "source_id":
            given = kept[column].isin(source_ids)
            for name in (column, *covered):
                kept[name] = kept[name].mask(given)
    return kept


def check_declared_sources(
    builder: Builder,
    registered: Sequence[Builder],
    run: Callable[[dict[TableRef, pd.DataFrame]], pd.DataFrame],
    result: pd.DataFrame,
    built: Mapping[TableRef, Path],
) -> None:
    """Stop when a source that `Builder.uses_sources` leaves out gives a value of the table.

    Runs the builder a second time on fresh copies of the frames, without the rows and the values
    of the left-out sources (`without_sources`), and compares the result with the full one. A
    builder that fails on those frames counts as a difference.

    Args:
        builder: The builder, with a declaration.
        registered: All the builders.
        run: Calls the builder function on the frames that it gets.
        result: What `run` gave on all the rows.
        built: The file of each table that the build wrote, where the frames are read back.

    Raises:
        BuildError: If a declared table has no source column, or lists a source that no source
            column names and that is not declared (allowed when the builder of that table sets
            `Builder.names_every_source`), or if the result changes without the left-out
            sources. The message names the table that is read and the ids to declare (those
            that change the result alone, else all the left-out ones), and the first error of
            the builder if it failed without some values. The caller adds the name of the mart.
    """
    makers = table_makers(registered)
    frames = read_frames(builder, built)
    left_out: dict[TableRef, list[str]] = {}
    for read, declared in builder.uses_sources.items():
        label = f"table {read.table!r} of {read.dataset}"
        maker = makers[read]
        if not maker.source_columns:
            raise BuildError(f"{label} has no source column: it cannot have a declaration")
        named = named_sources(frames[read], maker.source_columns)
        listed = table_sources(maker, registered).source_ids
        unseen = [i for i in listed if i not in named and i not in declared]
        if unseen and not maker.names_every_source:
            raise BuildError(
                f"{label} lists {', '.join(unseen)}, which no row names: the rows cannot show if "
                "the mart uses it, so declare it in uses_sources"
            )
        ids = [i for i in listed if i in named and i not in declared]
        if ids:
            left_out[read] = ids

    failures: list[Exception] = []

    def differs(skipped: Mapping[TableRef, Sequence[str]]) -> bool:
        tables = read_frames(builder, built)
        for read, ids in skipped.items():
            tables[read] = without_sources(tables[read], makers[read].source_columns, ids)
        try:
            again = run(tables).reset_index(drop=True)
        except Exception as error:
            failures.append(error)
            return True
        return not result.reset_index(drop=True).equals(again)

    if not left_out or not differs(left_out):
        return
    alone = {read: [i for i in ids if differs({read: [i]})] for read, ids in left_out.items()}
    needed = {read: ids for read, ids in alone.items() if ids}
    parts = []
    for read, ids in (needed or left_out).items():
        if not needed:
            reason = "these sources, none of which changes it alone"
        else:
            reason = "each of these sources" if len(ids) > 1 else "this source"
        parts.append(
            f"table {read.table!r} of {read.dataset}: declare {', '.join(ids)} in uses_sources, "
            f"because the table of the mart changes without the rows and the values of {reason}"
        )
    cause = failures[0] if failures else None
    if cause is not None:
        parts.append(
            "without the undeclared sources the builder failed with "
            f"{type(cause).__name__}: {cause}"
        )
    raise BuildError("; ".join(parts)) from cause


def build_tables(
    builders: Sequence[Builder],
    lock: Lockfile,
    raw_dir: Path,
    build_dir: Path,
    manifest: Mapping[str, Source],
    rows_dir: Path = DEFAULT_ROWS_DIR,
    registered: Sequence[Builder] | None = None,
) -> list[Path]:
    """Run the builders and write their tables.

    All sources are checked before the first builder runs: each source of a builder needs an
    entry in the manifest, which the builder gets with its files. For a source of kind `manual`, the
    builder gets the committed files of the source (those that the builders declare in
    `manual_frames`) in place of the raw file, whether or
    not the raw file is on the machine, so that a local build and a runner build agree; it
    reads the file with `core.tables.manual.read_rows`. A table is written to a
    temporary file and moved into place, so a failed run leaves no partial file.

    Args:
        builders: The builders to run. A table that they read is built too, before its readers,
            whatever the order of the list.
        lock: The lockfile that lists the files of the raw cache.
        raw_dir: The raw cache.
        build_dir: The build folder; one sub-folder for each dataset.
        manifest: The sources by id.
        rows_dir: The folder of the committed rows of manual sources.
        registered: All the builders, when `builders` is a choice among them: a chosen builder
            reads the files that another one declares. Default: `builders`.

    Returns:
        The files written, in the order of the builds.

    Raises:
        BuildError: If a builder reads a table that no registered builder makes, or tables read
            each other (see `build_order`), a source has no entry in the manifest (the message
            names the table and the source), a source has no file in the raw cache (the message
            names it and says to run `fetch`), the committed rows of a manual source are
            missing or come from another file than the one the manifest pins (the message names
            the source and both checksums), a builder fails (the message names the table), a
            table is above its limit (see `check_size`), or a source that
            `Builder.uses_sources` leaves out gives a value (see `check_declared_sources`).
    """
    all_builders = registered or builders
    builders = build_order(builders, all_builders)
    declared = declared_manual_frames(all_builders)
    inputs = {
        builder.ref: builder_files(builder, lock, raw_dir, manifest, declared, rows_dir)
        for builder in builders
    }
    written: list[Path] = []
    built: dict[TableRef, Path] = {}
    for builder in builders:
        path = table_path(build_dir, builder.dataset, builder.table)
        temporary = path.with_name(path.name + ".part")
        try:
            given = inputs[builder.ref]
            entries = {source_id: manifest[source_id] for source_id in builder.source_ids}
            arguments: list[object] = [given, entries]
            if builder.lists_folder is not None:
                arguments.append(build_dir / builder.lists_folder)
            call = cast(Callable[..., pd.DataFrame], builder.build)
            if builder.reads:
                frame = call(*arguments, read_frames(builder, built))
                if builder.uses_sources:
                    check_declared_sources(
                        builder,
                        all_builders,
                        partial(call, *arguments),
                        frame,
                        built,
                    )
            else:
                frame = call(*arguments)
            check_size(builder, len(frame))
            sources_of_table = table_sources(builder, all_builders)
            write_table(
                frame,
                builder.table,
                temporary,
                list(sources_of_table.source_ids),
                changes=sources_of_table.changes,
                schema=builder.schema,
                key=builder.key,
            )
            temporary.replace(path)
            built[builder.ref] = path
        except Exception as error:
            temporary.unlink(missing_ok=True)
            raise BuildError(f"table {builder.table!r}: {error}") from error
        written.append(path)
    return written


def _check_file(
    path: Path,
    registered: Mapping[str, Builder],
    manifest: Mapping[str, Source],
) -> list[str]:
    """Return the problems of one table file; each one names the file."""
    try:
        metadata = read_metadata(path)
    except TableError as error:
        return [str(error)]
    problems: list[str] = []
    builder = registered.get(metadata.table)
    if builder is None:
        problems.append(
            f"{path}: table {metadata.table!r} has no registered builder in this dataset; "
            "delete the file"
        )
    else:
        try:
            frame = pq.read_table(path).to_pandas()
            validate_table(frame, metadata.table, schema=builder.schema, key=builder.key)
            check_row_sources(frame, metadata.table, metadata.source_ids, builder.schema)
        except (TableError, pa.ArrowException, OSError) as error:
            problems.append(f"{path}: {error}")
    for source_id in metadata.source_ids:
        source = manifest.get(source_id)
        if source is None:
            problems.append(f"{path}: source {source_id} is not in the manifest")
        elif source.last_update is None:
            problems.append(f"{path}: source {source_id} has no last_update in the manifest")
    return problems


def validate_build(
    builders: Sequence[Builder],
    datasets: Sequence[str],
    manifest: Mapping[str, Source],
    build_dir: Path,
) -> list[str]:
    """Read back the table files of the build folders and check them.

    Args:
        builders: All registered builders.
        datasets: The datasets to check; all four if empty.
        manifest: The sources by id.
        build_dir: The build folder.

    Returns:
        One line for each problem, each naming the file; empty if all is well.

    Raises:
        BuildError: If a dataset name is unknown.
    """
    unknown = [name for name in datasets if name not in DATASET_NAMES]
    if unknown:
        raise BuildError(
            f"unknown dataset: {', '.join(unknown)}; known: {', '.join(DATASET_NAMES)}"
        )
    problems: list[str] = []
    for dataset in datasets or DATASET_NAMES:
        registered = {b.table: b for b in builders if b.dataset == dataset}
        for path in sorted((build_dir / dataset).glob("*.parquet")):
            problems.extend(_check_file(path, registered, manifest))
        problems.extend(
            f"{table_path(build_dir, dataset, table)}: missing; build table {table!r}"
            for table in registered
            if not table_path(build_dir, dataset, table).is_file()
        )
    return problems
