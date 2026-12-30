"""The version of each dataset, what each version changed, and the check that the version is right.

A dataset has one version, and it follows Semantic Versioning 2.0.0 (https://semver.org/spec/v2.0.0.html,
items 1, 4, 6, 7 and 8), where the public API is the tables and their columns. The file
`core/publish/versions/<dataset>.json` is the one place of the version: the entries of the
versions, oldest first, each with the text of what changed for a reader and the shape of the
tables at that version (`core.tables.shape`). The version of the dataset is the one of its last
entry. The card and the check read it from there.

`diff_shapes` compares two shapes and gives each change with the least number it needs, and
`check_entries` checks the entries and the tables of the code against that. A dataset with no
table has no file; one that gets its first tables later starts at `FIRST_VERSION` like the others.

Before 1.0.0, *"Anything MAY change at any time"* (item 4), so the tables can still change with no
new major version, but not in silence: a change that can break the code of a reader needs a new
minor number (0.9.0, then 0.10.0), and every other change a new patch number (0.9.1). An addition
does not raise the minor number, so that a new minor number always tells a reader to look at their
code; Cargo reads the versions before 1.0.0 in the same way
(https://doc.rust-lang.org/cargo/reference/semver.html). Version 1.0.0 is a decision of the
project, not the result of a change, so it may follow a version with the same tables.

The check sees the tables, the keys, the columns, their types in the Parquet file, their empty
cells and their allowed values. It does not see a change of the meaning or of the unit of a
column that keeps its name and its type, a correction of values, a change of the path of a file,
or a rewrite of the entry of a published version; the developer raises the number for the first
two, and the review sees the others in the diff.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

from core.tables.shape import ColumnShape, TableShape

VERSIONS_DIR = Path(__file__).parent / "versions"
#: The first version of each dataset. It is before 1.0.0, so its tables can still change.
FIRST_VERSION = "0.9.0"
FIRST_TEXT = (
    f"First version, before version 1.0.0. The tag v{FIRST_VERSION} keeps the files as they are "
    "at this version, for good. The tables and columns can still change until version 1.0.0, and "
    "such a change gets a new version."
)
_VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


class VersionsError(ValueError):
    """The file of the versions of a dataset cannot be used."""


class Level(IntEnum):
    """How much of the version a change raises, from 1.0.0 on; `bump` gives the rule before it."""

    PATCH = 0
    MINOR = 1
    MAJOR = 2


@dataclass(frozen=True)
class Change:
    """One difference between two shapes, with the level that it needs."""

    level: Level
    text: str


@dataclass(frozen=True)
class Entry:
    """One version of a dataset."""

    version: str
    #: What changed for a reader, one sentence each; for a renamed column, the old and the new
    #: name.
    changes: tuple[str, ...]
    #: The tables of the dataset at this version.
    tables: Mapping[str, TableShape]


def versions_path(dataset: str, folder: Path = VERSIONS_DIR) -> Path:
    """Return the file of the versions of a dataset."""
    return folder / f"{dataset}.json"


def parse_version(text: str) -> tuple[int, int, int]:
    """Return the three numbers of a version `MAJOR.MINOR.PATCH`.

    Args:
        text: The version, with no pre-release and no build part.

    Raises:
        VersionsError: If the text is not three numbers with no leading zero.
    """
    found = _VERSION.fullmatch(text)
    if found is None:
        raise VersionsError(f"version {text!r} is not MAJOR.MINOR.PATCH, for example 1.0.0")
    major, minor, patch = (int(part) for part in found.groups())
    return major, minor, patch


def bump(version: str, level: Level) -> str:
    """Return the least version above `version` that a change of this level needs.

    Before 1.0.0, a major change raises the minor number, and a minor change the patch number.
    """
    major, minor, patch = parse_version(version)
    if major == 0:
        level = Level.MINOR if level is Level.MAJOR else Level.PATCH
    if level is Level.MAJOR:
        return f"{major + 1}.0.0"
    if level is Level.MINOR:
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def _listed(values: set[str]) -> str:
    return ", ".join(sorted(values))


def _column_changes(table: str, name: str, old: ColumnShape, new: ColumnShape) -> list[Change]:
    where = f"table {table}, column {name}"
    changes = []
    if old.type != new.type:
        text = f"{where}: the type changes from {old.type} to {new.type}"
        changes.append(Change(Level.MAJOR, text))
    if old.nullable != new.nullable:
        if new.nullable:
            changes.append(Change(Level.MAJOR, f"{where}: now accepts empty cells"))
        else:
            changes.append(Change(Level.MINOR, f"{where}: no longer accepts empty cells"))
    if old.allowed != new.allowed:
        if old.allowed is None or new.allowed is None:
            what = "now lists" if new.allowed is not None else "no longer lists"
            changes.append(Change(Level.MINOR, f"{where}: {what} its allowed values"))
        else:
            removed = set(old.allowed) - set(new.allowed)
            added = set(new.allowed) - set(old.allowed)
            if removed:
                text = f"{where}: allowed values removed: {_listed(removed)}"
                changes.append(Change(Level.MAJOR, text))
            if added:
                text = f"{where}: allowed values added: {_listed(added)}"
                changes.append(Change(Level.MINOR, text))
    return changes


def diff_shapes(old: Mapping[str, TableShape], new: Mapping[str, TableShape]) -> list[Change]:
    """Compare the tables of two versions of a dataset.

    The order of the columns and the order of the key are not compared. A renamed table or
    column shows as a removal and an addition, so it needs a major version.

    Args:
        old: The tables of the earlier version, by table name.
        new: The tables of the later version.

    Returns:
        Each change, with the level that it needs, ordered by table and column; empty when the
        shapes are equal.
    """
    changes = []
    for table in sorted(old.keys() | new.keys()):
        if table not in new:
            changes.append(Change(Level.MAJOR, f"table {table} removed"))
        elif table not in old:
            changes.append(Change(Level.MINOR, f"table {table} added"))
        else:
            before, after = old[table], new[table]
            if set(before.key) != set(after.key):
                text = (
                    f"table {table}: the key changes from ({', '.join(before.key)}) to "
                    f"({', '.join(after.key)})"
                )
                changes.append(Change(Level.MAJOR, text))
            for name in sorted(before.columns.keys() | after.columns.keys()):
                if name not in after.columns:
                    changes.append(Change(Level.MAJOR, f"table {table}, column {name}: removed"))
                elif name not in before.columns:
                    changes.append(Change(Level.MINOR, f"table {table}, column {name}: added"))
                else:
                    changes.extend(
                        _column_changes(table, name, before.columns[name], after.columns[name])
                    )
    return changes


def required_level(changes: list[Change]) -> Level:
    """Return the level that a set of changes needs: the highest, patch for none."""
    return max((change.level for change in changes), default=Level.PATCH)


def check_entries(
    dataset: str, entries: tuple[Entry, ...], current: Mapping[str, TableShape]
) -> list[str]:
    """Check the versions of a dataset against its tables.

    Args:
        dataset: The dataset name, for the messages.
        entries: Its versions, oldest first.
        current: The tables that the code makes now (`core.tables.shape.dataset_shape`).

    Returns:
        One message for each problem. A problem is a first version that is not
        `FIRST_VERSION`, a version that does not rise, a number too small for the change that its
        entry records, an entry with no text, a dataset with tables and no version, or a change of
        the tables that no version records. The list is empty when all is right. Each message says
        what to do and which file to edit.
    """
    path = f"core/publish/versions/{dataset}.json"
    if not entries:
        if current:
            return [
                f"{dataset}: {len(current)} tables and no version; run "
                f"`uv run python -m core version {dataset}` to write version {FIRST_VERSION} "
                f"in {path}"
            ]
        return []
    problems = []
    if entries[0].version != FIRST_VERSION:
        problems.append(
            f"{dataset}: the first version is {entries[0].version}, not {FIRST_VERSION}"
        )
    for earlier, later in zip(entries, entries[1:], strict=False):
        changes = diff_shapes(earlier.tables, later.tables)
        smallest = bump(earlier.version, required_level(changes))
        if parse_version(later.version) < parse_version(smallest):
            seen = "; ".join(change.text for change in changes) or "no change of the tables"
            problems.append(
                f"{dataset}: version {later.version} follows {earlier.version} but needs at "
                f"least {smallest} for: {seen}. Raise `version` of that entry in {path}"
            )
    for entry in entries:
        if not any(text.strip() for text in entry.changes):
            problems.append(
                f"{dataset}: version {entry.version} says nothing of what changed; "
                f"write it under `changes` in {path}"
            )
    last = entries[-1]
    unrecorded = diff_shapes(last.tables, current)
    if unrecorded:
        smallest = bump(last.version, required_level(unrecorded))
        for change in unrecorded:
            problems.append(f"{dataset}: {change.text}")
        if not current:
            problems.append(
                f"{dataset}: no builder makes a table of this dataset any more, but {path} "
                f"records version {last.version}. A published table is never removed, so restore "
                "the builders (the publish refuses to drop a table)"
            )
            return problems
        problems.append(
            f"{dataset}: the tables differ from version {last.version} and no version records "
            f"it. If the card of the dataset on Hugging Face gives {last.version}, run "
            f"`uv run python -m core version {dataset}` to add version {smallest}; if it does "
            f"not, run it with `--update-last` to complete that entry instead. Then write what "
            f"changed for a reader in {path}"
        )
    return problems


def _texts(changes: Sequence[Change]) -> tuple[str, ...]:
    """Return the sentence of each change, for the list of an entry."""
    return tuple(f"{change.text[0].upper()}{change.text[1:]}." for change in changes)


def next_entries(
    entries: tuple[Entry, ...],
    current: Mapping[str, TableShape],
    *,
    update_last: bool = False,
    note: str | None = None,
) -> tuple[Entry, ...]:
    """Return the versions of a dataset with the change of its tables recorded.

    Args:
        entries: The versions now, oldest first.
        current: The tables that the code makes now.
        update_last: Complete the last entry with the new shape, because that version is not
            published. Its texts say what changed since the version before it, which is the only
            one that a reader saw: a sentence that the new shape makes false goes, a sentence
            that the developer wrote stays, and a new change adds its sentence. The first
            version keeps its texts. The number rises only if the change needs it, as compared
            with the version before, and never falls. When the tables equal the version before
            again and no sentence is left, the entry is removed, because no reader saw it.
        note: A sentence for the entry; a correction of the processing that changes no table
            needs one, and gives a patch version.

    Returns:
        The versions with the new or completed entry; one entry fewer when `update_last` undoes
        the whole change of the last entry.

    Raises:
        VersionsError: If the dataset has no table, there is nothing to record (the tables equal
            the last entry and no note is given), or `update_last` has no entry to complete.
    """
    if not current:
        raise VersionsError("the dataset has no table, so it has no version")
    extra = () if note is None else (note,)
    if not entries:
        if update_last:
            raise VersionsError("the dataset has no version to complete")
        return (Entry(FIRST_VERSION, (FIRST_TEXT, *extra), dict(current)),)
    last = entries[-1]
    changes = diff_shapes(last.tables, current)
    if not changes and not extra:
        raise VersionsError(
            f"the tables equal version {last.version}; for a correction of the processing "
            "that changes no table, give a sentence with `--note`"
        )
    if not update_last:
        version = bump(last.version, required_level(changes))
        return (*entries, Entry(version, (*_texts(changes), *extra), dict(current)))
    if len(entries) == 1:
        return (Entry(last.version, (*last.changes, *extra), dict(current)),)
    before = entries[-2]
    since = diff_shapes(before.tables, current)
    old = _texts(diff_shapes(before.tables, last.tables))
    new = _texts(since)
    texts = (
        *(text for text in last.changes if text not in old or text in new),
        *(text for text in new if text not in old),
        *extra,
    )
    if not since and not texts:
        return entries[:-1]
    version = max(last.version, bump(before.version, required_level(since)), key=parse_version)
    return (*entries[:-1], Entry(version, texts, dict(current)))


def _column_json(column: ColumnShape) -> str:
    data: dict[str, object] = {"type": column.type, "nullable": column.nullable}
    if column.allowed is not None:
        data["allowed"] = list(column.allowed)
    return json.dumps(data, ensure_ascii=False)


def _table_json(table: TableShape) -> str:
    columns = ",\n".join(
        f"            {json.dumps(name)}: {_column_json(column)}"
        for name, column in table.columns.items()
    )
    return (
        f'{{\n          "key": {json.dumps(list(table.key))},\n'
        f'          "columns": {{\n{columns}\n          }}\n        }}'
    )


def dump_entries(entries: tuple[Entry, ...]) -> str:
    """Return the text of the file of versions: one line for each column, so a diff is short."""
    blocks = []
    for entry in entries:
        tables = ",\n".join(
            f"        {json.dumps(name)}: {_table_json(table)}"
            for name, table in entry.tables.items()
        )
        changes = ",\n".join(
            f"        {json.dumps(text, ensure_ascii=False)}" for text in entry.changes
        )
        blocks.append(
            f'    {{\n      "version": {json.dumps(entry.version)},\n'
            f'      "changes": [\n{changes}\n      ],\n'
            f'      "tables": {{\n{tables}\n      }}\n    }}'
        )
    return '{\n  "versions": [\n' + ",\n".join(blocks) + "\n  ]\n}\n"


def _column_from(data: object) -> ColumnShape:
    if not isinstance(data, dict):
        raise TypeError("a column is an object")
    allowed = data.get("allowed")
    return ColumnShape(
        type=str(data["type"]),
        nullable=bool(data["nullable"]),
        allowed=None if allowed is None else tuple(str(value) for value in allowed),
    )


def load_entries(dataset: str, folder: Path = VERSIONS_DIR) -> tuple[Entry, ...]:
    """Read the versions of a dataset.

    Args:
        dataset: The dataset name.
        folder: The folder of the files; the one of the repository by default.

    Returns:
        The versions, oldest first; empty when the dataset has no file, because it has no table.

    Raises:
        VersionsError: If the file cannot be read or does not have the form that
            `dump_entries` writes; the message names the file.
    """
    path = versions_path(dataset, folder)
    if not path.is_file():
        return ()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = tuple(
            Entry(
                version=str(item["version"]),
                changes=tuple(str(text) for text in item["changes"]),
                tables={
                    name: TableShape(
                        key=tuple(str(column) for column in table["key"]),
                        columns={
                            column: _column_from(shape)
                            for column, shape in table["columns"].items()
                        },
                    )
                    for name, table in item["tables"].items()
                },
            )
            for item in data["versions"]
        )
        for item in entries:
            parse_version(item.version)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise VersionsError(f"{path}: cannot be used: {error!r}") from error
    return entries


def write_entries(dataset: str, entries: tuple[Entry, ...], folder: Path = VERSIONS_DIR) -> Path:
    """Write the file of versions of a dataset, and return its path."""
    path = versions_path(dataset, folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_entries(entries), encoding="utf-8")
    return path
