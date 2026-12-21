"""Notes on the cells of the coverage summary by stage, read from a committed file.

The summary gives row counts. A note says why the cells it names are 0, or where their rows come
from, and who can change that: the producer of a file (`SourceGap`) or the project
(`ProjectChoice`). A note is written by hand, because the count does not say its cause and
`source_id` names a manifest entry, which can hold several files.

A note also says whether its cells have rows. `notes_by_cell` refuses a note that the summary
contradicts, so a note on an empty cell does not stay when a new source fills the cell.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from core.tables.coverage import STAGES_FILE, CoverageError, counts_by_key
from core.yaml_file import (
    YamlFileError,
    check_keys,
    check_mapping,
    check_text,
    check_text_list,
    check_years,
    read_mapping,
)

NOTES_FILE = "cell_notes.yaml"
_FIELDS = ("table", "stages", "budget_parts", "years", "has_rows", "text")
_ORIGINS = ("source_gap", "project_choice")
_NOTE_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

#: The table, stage, budget part and year of a cell.
Cell = tuple[str, str, str, int]


@dataclass(frozen=True)
class SourceGap:
    """The files of a producer lack something."""

    producer: str
    #: The file or the dataset where it was looked for.
    looked_in: str


@dataclass(frozen=True)
class ProjectChoice:
    """The project decided it."""

    reason: str


@dataclass(frozen=True)
class CellNote:
    """A note on each cell of a block: stages by budget parts by years of one table."""

    #: Stable name of the note, for the errors and the links.
    id: str
    table: str
    stages: tuple[str, ...]
    budget_parts: tuple[str, ...]
    first_year: int
    last_year: int
    #: True if the cells have rows, False if they are 0.
    has_rows: bool
    text: str
    origin: SourceGap | ProjectChoice

    def cells(self) -> Iterator[Cell]:
        """Give each cell of the note."""
        for stage in self.stages:
            for part in self.budget_parts:
                for year in range(self.first_year, self.last_year + 1):
                    yield self.table, stage, part, year


def _origin(data: dict[Any, Any], where: str, path: Path) -> SourceGap | ProjectChoice:
    given = [key for key in _ORIGINS if key in data]
    if len(given) != 1:
        raise YamlFileError(f"{path.name}: {where}: must have one of {' or '.join(_ORIGINS)}")
    where = f"{where}.{given[0]}"
    origin = check_mapping(data[given[0]], where, path)
    if given[0] == "source_gap":
        check_keys(origin, ("producer", "looked_in"), (), where, path)
        return SourceGap(
            producer=check_text(origin["producer"], f"{where}.producer", path),
            looked_in=check_text(origin["looked_in"], f"{where}.looked_in", path),
        )
    check_keys(origin, ("reason",), (), where, path)
    return ProjectChoice(reason=check_text(origin["reason"], f"{where}.reason", path))


def _note(note_id: Any, value: Any, path: Path) -> CellNote:
    if not isinstance(note_id, str) or not _NOTE_ID.fullmatch(note_id):
        raise YamlFileError(
            f"{path.name}: {note_id}: a note id must be lowercase letters and digits, in words "
            "joined by hyphens"
        )
    data = check_mapping(value, note_id, path)
    check_keys(data, _FIELDS, _ORIGINS, note_id, path)
    if not isinstance(data["has_rows"], bool):
        raise YamlFileError(f"{path.name}: {note_id}.has_rows: must be true or false")
    first_year, last_year = check_years(data["years"], f"{note_id}.years", path)
    return CellNote(
        id=note_id,
        table=check_text(data["table"], f"{note_id}.table", path),
        stages=check_text_list(data["stages"], f"{note_id}.stages", path),
        budget_parts=check_text_list(data["budget_parts"], f"{note_id}.budget_parts", path),
        first_year=first_year,
        last_year=last_year,
        has_rows=data["has_rows"],
        text=check_text(data["text"], f"{note_id}.text", path),
        origin=_origin(data, note_id, path),
    )


def read_cell_notes(path: Path) -> list[CellNote]:
    """Read the notes on cells.

    Args:
        path: The YAML file: a mapping from the id of a note to its fields `table`, `stages`,
            `budget_parts`, `years` (`first` and `last`), `has_rows`, `text`, and one of
            `source_gap` (`producer`, `looked_in`) or `project_choice` (`reason`).

    Returns:
        The notes, in the order of the file.

    Raises:
        CoverageError: If the file is not valid YAML or a note breaks a rule. The message starts
            with the file name and names the note and the field.
    """
    try:
        return [_note(note_id, value, path) for note_id, value in read_mapping(path).items()]
    except YamlFileError as error:
        raise CoverageError(str(error)) from error


def notes_by_cell(notes: Sequence[CellNote], stages: pd.DataFrame) -> dict[Cell, list[CellNote]]:
    """Give the notes of each cell, after a check that they fit the summary.

    Args:
        notes: The notes.
        stages: The summary by stage and budget part.

    Returns:
        The notes of each cell that has one, in the order given.

    Raises:
        CoverageError: If a note names a cell that is not in the summary, or a cell whose count
            contradicts its `has_rows`. The message names the note and the cell.
    """
    counts = counts_by_key(stages)
    by_cell: dict[Cell, list[CellNote]] = {}
    for note in notes:
        for cell in note.cells():
            table, stage, part, year = cell
            label = f"note {note.id!r}: cell {table}, {stage}, {part}, {year}"
            count = counts.get((table, stage, part), {}).get(year)
            if count is None:
                raise CoverageError(f"{label} is not in the summary {STAGES_FILE}")
            if (count > 0) != note.has_rows:
                expected = "has rows" if note.has_rows else "is empty"
                raise CoverageError(
                    f"{label} has the count {count} in {STAGES_FILE}, but the note says that "
                    f"it {expected}; change or remove the note"
                )
            by_cell.setdefault(cell, []).append(note)
    return by_cell
