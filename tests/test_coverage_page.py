from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from core.sources.manifest import MANIFEST_DIR, Source, load_source
from core.tables.build import Builder, load_builders
from core.tables.coverage import (
    SOURCES_FILE,
    STAGES_FILE,
    CoverageError,
    CoverageTable,
    source_matrix,
    stage_matrix,
)
from core.tables.coverage_notes import CellNote, ProjectChoice, SourceGap
from core.tables.coverage_page import coverage_page, render_coverage_page

TABLES = (CoverageTable("lines", "core", ("voted",)), CoverageTable("staff", "core", ("voted",)))
GAP = CellNote(
    "gap", "lines", ("voted",), ("BA",), 2010, 2010, False, "No file.", SourceGap("Office", "x.csv")
)
CHOICE = CellNote(
    "choice", "staff", ("voted",), ("BG",), 2010, 2010, True, "One file.", ProjectChoice("Tests.")
)


COLUMNS = ["year", "budget_part", "stage", "source_id"]


def never_run(files: Mapping[str, list[Path]], sources: Mapping[str, Source]) -> pd.DataFrame:
    raise AssertionError("the page builds no table")


def builder(
    table: str,
    *source_ids: str,
    changes: Mapping[str, str] | None = None,
    dataset: str = "core",
) -> Builder:
    return Builder(table, dataset, source_ids, never_run, changes=changes or {})


def source(source_id: str, producer: str = "Office", trap: str = "A trap.") -> Source:
    model = load_source(MANIFEST_DIR / "voted-2018.yaml")
    return replace(model, id=source_id, producer=producer, traps=(trap,))


def render(**changes: Any) -> str:
    """Render the page of the tables `lines` (sources a and b) and `staff` (source a)."""
    frames = {
        "lines": pd.DataFrame([(2010, "BG", "voted", "a")] * 3, columns=COLUMNS),
        "staff": pd.DataFrame([(2010, "BG", "voted", "a")], columns=COLUMNS),
    }
    ids = {"lines": ("a", "b"), "staff": ("a",)}
    inputs = {
        "summaries": {
            STAGES_FILE: stage_matrix(frames, TABLES),
            SOURCES_FILE: source_matrix(frames, TABLES, ids),
        },
        "notes": [],
        "builders": [builder("lines", "a", "b"), builder("staff", "a")],
        "manifest": {"a": source("a"), "b": source("b")},
        "tables": TABLES,
    }
    return render_coverage_page(**{**inputs, **changes})


def section(page: str, table: str, dataset: str = "core") -> str:
    return page.split(f"\n## {dataset}/{table}\n")[1].split("\n## ")[0]


def test_a_note_shows_beside_its_cell_and_under_its_table_with_its_origin() -> None:
    page = render(notes=[GAP, CHOICE])

    lines, staff = section(page, "lines"), section(page, "staff")
    assert "| `voted` | BG | 3 | 0 |" in lines
    assert "| `voted` | BA | 0<sup>[1](#coverage-note-gap)</sup> | 0 |" in lines
    assert "(coverage-note-gap)=\n\n**Note 1** (`voted`; BA; 2010). No file. **Gap of" in lines
    assert "Producer: Office. Looked for in: x.csv." in lines
    assert "| `voted` | BG | 1<sup>[2](#coverage-note-choice)</sup> | 0 |" in staff
    assert "One file. **Choice of the project.** Reason: Tests." in staff
    assert "coverage-note-choice" not in lines


def test_a_trap_and_a_change_note_show_under_their_table_and_source_with_the_producer() -> None:
    page = render(
        builders=[
            builder("lines", "a", "b", changes={"a": "Summed by programme."}),
            builder("staff", "a", changes={"a": "Rounded."}),
        ],
        manifest={"a": source("a", "Treasury", "Two shapes."), "b": source("b", "Court", "Late.")},
    )

    first, second = section(page, "lines").split("(coverage-source-core-lines-b)=")
    assert "| [a](#coverage-source-core-lines-a) | 3 | 0 |" in first
    assert "(coverage-source-core-lines-a)=\n\n[a](catalogue/a.md). Producer: Treasury." in first
    assert "- Two shapes." in first
    assert "**Change note** of the code: Summed by programme." in first
    assert "Producer: Court." in second
    assert "1 trap, no change note" in second
    assert "**Change note**" not in second
    assert "**Change note** of the code: Rounded." in section(page, "staff")


def test_a_builder_whose_table_is_not_counted_is_listed_after_the_counted_tables() -> None:
    page = render(
        builders=[builder("labels", "b"), builder("staff", "a"), builder("lines", "a", "b")]
    )

    titles = [line for line in page.splitlines() if line.startswith("## ")]
    assert titles == ["## core/lines", "## core/staff", "## core/labels"]
    assert "do not count the rows of this table" in section(page, "labels")
    assert "(coverage-source-core-labels-b)=" in section(page, "labels")


@pytest.mark.parametrize("counted_first", [True, False], ids=["counted-first", "counted-last"])
def test_a_builder_of_another_dataset_with_the_name_of_a_counted_table_gets_its_own_section(
    counted_first: bool,
) -> None:
    table = CoverageTable("state_employment", "core", ("voted",))
    frames = {"state_employment": pd.DataFrame([(2010, "BG", "voted", "a")], columns=COLUMNS)}
    counted = builder("state_employment", "a")
    other = builder("state_employment", "a", dataset="finance")

    page = render_coverage_page(
        {
            STAGES_FILE: stage_matrix(frames, (table,)),
            SOURCES_FILE: source_matrix(frames, (table,), {"state_employment": ("a",)}),
        },
        [],
        [counted, other] if counted_first else [other, counted],
        {"a": source("a")},
        (table,),
    )

    titles = [line for line in page.splitlines() if line.startswith("## ")]
    assert titles == ["## core/state_employment", "## finance/state_employment"]
    core_section = section(page, "state_employment")
    other_section = section(page, "state_employment", "finance")
    assert "| `voted` | BG | 1 |" in core_section
    assert "[Staff sources](../staff_sources.md)" in core_section
    assert "The committed summaries do not count the rows of this table." in other_section
    assert "Rows by stage" not in other_section
    assert "staff_sources" not in other_section
    targets = [line for line in page.splitlines() if line.startswith("(") and line.endswith(")=")]
    assert len(targets) == len(set(targets))
    assert "(coverage-source-core-state_employment-a)=" in core_section
    assert "(coverage-source-finance-state_employment-a)=" in other_section


def test_markup_in_a_note_a_trap_or_a_change_note_shows_as_text() -> None:
    gap = replace(GAP, text="text <b>", origin=SourceGap("office <b>", "place <b>"))
    page = render(
        notes=[gap, replace(CHOICE, origin=ProjectChoice("reason <b>"))],
        builders=[builder("lines", "a", "b", changes={"a": "change <b>"}), builder("staff", "a")],
        manifest={"a": source("a", "producer <b>", "trap <b>"), "b": source("b")},
    )

    assert "<b>" not in page
    for label in ("text", "office", "place", "reason", "change", "producer", "trap"):
        assert rf"{label} \<b\>" in page


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        pytest.param({"builders": []}, "no table builder is registered", id="no-builder"),
        pytest.param(
            {"builders": [builder("lines", "a", "b"), builder("staff", "a", changes={"b": "x"})]},
            "table 'staff': change notes for sources it does not use: b",
            id="change-note-of-another-source",
        ),
        pytest.param(
            {"builders": [builder("lines", "a", "b"), builder("staff", "a", changes={"a": " "})]},
            "table 'staff': empty change notes for: a",
            id="blank-change-note",
        ),
        pytest.param(
            {"manifest": {"a": source("a")}},
            "table 'lines': source b has no entry in the manifest",
            id="source-not-in-the-manifest",
        ),
        pytest.param(
            {"notes": [replace(GAP, budget_parts=("XX",))]},
            "note 'gap': cell lines, voted, XX, 2010 is not in the summary",
            id="note-on-a-cell-that-is-not-in-the-summary",
        ),
        pytest.param(
            {"builders": [builder("lines", "a", "b")]},
            "no registered builder for table 'staff' of core",
            id="counted-table-with-no-builder-in-its-dataset",
        ),
        pytest.param(
            {"tables": TABLES[:1]},
            "table 'staff' of the summaries is not a counted table",
            id="summary-table-that-is-not-counted",
        ),
        pytest.param(
            {"tables": (*TABLES, CoverageTable("lines", "finance", ("voted",)))},
            "two counted tables are named 'lines', of core and of finance",
            id="two-counted-tables-of-one-name",
        ),
        pytest.param(
            {"builders": [builder("lines", "a"), builder("staff", "a")]},
            "table 'lines': source b is not a source of the table",
            id="counted-source-that-the-builder-does-not-read",
        ),
        pytest.param(
            {
                "builders": [builder("lines", "a", "b", "c"), builder("staff", "a")],
                "manifest": {"a": source("a"), "b": source("b"), "c": source("c")},
            },
            "table 'lines': source c has no row in the summary",
            id="builder-source-that-the-summary-lacks",
        ),
        pytest.param(
            {"builders": [builder("lines", "a", "b"), builder("staff", "a"), builder("x-b", "a")]},
            "table 'x-b'",
            id="builder-table-name-outside-the-rule",
        ),
    ],
)
def test_an_entry_that_the_page_cannot_show_right_is_an_error_that_names_it(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(CoverageError, match=message):
        render(**changes)


def test_the_page_of_the_committed_files_has_a_section_for_each_registered_builder() -> None:
    page = coverage_page()

    titles = {line.removeprefix("## ") for line in page.splitlines() if line.startswith("## ")}
    assert titles == {f"{item.dataset}/{item.table}" for item in load_builders()}
