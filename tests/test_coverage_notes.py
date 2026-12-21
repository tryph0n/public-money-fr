from pathlib import Path

import pandas as pd
import pytest

from core.tables.coverage import (
    DEFAULT_COVERAGE_DIR,
    STAGES_FILE,
    CoverageError,
    CoverageTable,
    counts_by_key,
    read_summary,
    stage_matrix,
)
from core.tables.coverage_notes import (
    NOTES_FILE,
    CellNote,
    ProjectChoice,
    SourceGap,
    notes_by_cell,
    read_cell_notes,
)

NOTE = """\
no-file:
  table: lines
  stages: [voted, executed]
  budget_parts: [BA]
  years: {first: 2010, last: 2011}
  has_rows: false
  text: No file.
"""
GAP = "  source_gap: {producer: Office, looked_in: file x.csv}\n"
CHOICE = "  project_choice: {reason: not described yet}\n"


def note(part: str = "BG", year: int = 2010, has_rows: bool = False) -> CellNote:
    origin = ProjectChoice("not described yet")
    return CellNote("a-note", "lines", ("voted",), (part,), year, year, has_rows, "Text.", origin)


def summary() -> pd.DataFrame:
    """Two rows in voted, BG, 2010, and none in the other cells."""
    rows = [(2010, "BG", "voted", "a")] * 2
    frame = pd.DataFrame(rows, columns=["year", "budget_part", "stage", "source_id"])
    return stage_matrix({"lines": frame}, [CoverageTable("lines", "core", ("voted",))])


def test_a_note_file_gives_the_cells_and_the_origin_of_each_note(tmp_path: Path) -> None:
    path = tmp_path / NOTES_FILE
    path.write_text(NOTE + GAP + NOTE.replace("no-file", "not-loaded") + CHOICE, encoding="utf-8")

    gap, choice = read_cell_notes(path)

    assert (gap.id, gap.text, gap.has_rows) == ("no-file", "No file.", False)
    assert gap.origin == SourceGap(producer="Office", looked_in="file x.csv")
    assert (choice.id, choice.origin) == ("not-loaded", ProjectChoice("not described yet"))
    assert list(gap.cells()) == [
        ("lines", "voted", "BA", 2010),
        ("lines", "voted", "BA", 2011),
        ("lines", "executed", "BA", 2010),
        ("lines", "executed", "BA", 2011),
    ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        pytest.param(NOTE, "no-file: must have one of source_gap or", id="no-origin"),
        pytest.param(NOTE + GAP + CHOICE, "no-file: must have one of", id="two-origins"),
        pytest.param(
            NOTE + "  source_gap: {producer: Office}\n",
            "no-file.source_gap.looked_in: missing",
            id="gap-with-no-place",
        ),
        pytest.param(
            NOTE + "  project_choice: {reason: ' '}\n",
            "no-file.project_choice.reason",
            id="choice-with-no-reason",
        ),
        pytest.param(
            (NOTE + GAP).replace("has_rows: false", "has_rows: 0"),
            "no-file.has_rows: must be true or false",
            id="has-rows-not-a-boolean",
        ),
        pytest.param(
            (NOTE + GAP).replace("no-file", "No file"), "No file: a note id must be", id="bad-id"
        ),
    ],
)
def test_a_note_that_does_not_say_its_cells_or_origin_is_refused(
    tmp_path: Path, text: str, message: str
) -> None:
    path = tmp_path / NOTES_FILE
    path.write_text(text, encoding="utf-8")

    with pytest.raises(CoverageError, match=f"^{NOTES_FILE}: {message}"):
        read_cell_notes(path)


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        pytest.param(note(part="XX"), "XX, 2010 is not in the summary", id="unknown-part"),
        pytest.param(note(year=2009), "BG, 2009 is not in the summary", id="year-out-of-range"),
        pytest.param(note(), "has the count 2 .* the note says that it is empty", id="now-filled"),
        pytest.param(
            note(year=2011, has_rows=True), "has the count 0 .* it has rows", id="now-empty"
        ),
    ],
)
def test_a_note_that_the_summary_contradicts_is_refused(wrong: CellNote, message: str) -> None:
    with pytest.raises(CoverageError, match=f"note 'a-note': cell lines, voted, .*{message}"):
        notes_by_cell([wrong], summary())


def test_every_empty_cell_of_the_committed_summary_has_a_note() -> None:
    stages = read_summary(DEFAULT_COVERAGE_DIR, STAGES_FILE)
    by_cell = notes_by_cell(read_cell_notes(DEFAULT_COVERAGE_DIR / NOTES_FILE), stages)

    unexplained = [
        (*key, year)
        for key, years in counts_by_key(stages).items()
        for year, count in years.items()
        if count == 0 and (*key, year) not in by_cell
    ]

    assert unexplained == []


@pytest.mark.parametrize(
    ("table", "stage", "parts", "year", "origin", "text"),
    [
        pytest.param(
            "state_budget_lines",
            "voted",
            ["BA"],
            2018,
            SourceGap,
            "LFI_2018_T2_HT2-ETPT-BG_CAS_CCF_BA_PROG_MIN.csv",
            id="voted-2018-from-the-staff-file",
        ),
        pytest.param(
            "state_budget_lines",
            "executed",
            ["BA"],
            2017,
            SourceGap,
            "PLR2017-Exec-Min_T2_HT2_ETPT-BG_BA.csv",
            id="executed-2017-from-the-staff-file",
        ),
        pytest.param(
            "state_revenue_lines",
            "collected",
            ["BA", "CAS", "CCF"],
            2024,
            ProjectChoice,
            "general budget",
            id="revenue-of-the-general-budget-only",
        ),
    ],
)
def test_the_committed_notes_give_the_origin_of_the_cells_that_mislead_a_reader(
    table: str, stage: str, parts: list[str], year: int, origin: type, text: str
) -> None:
    stages = read_summary(DEFAULT_COVERAGE_DIR, STAGES_FILE)
    by_cell = notes_by_cell(read_cell_notes(DEFAULT_COVERAGE_DIR / NOTES_FILE), stages)

    found = [by_cell[table, stage, part, year] for part in parts]

    assert [[type(item.origin) for item in notes] for notes in found] == [[origin]] * len(parts)
    assert all(text in item.text for notes in found for item in notes)
