"""Write the page "Coverage and quality" of the documentation.

The page shows the committed row counts of the State budget tables, the notes on their cells and,
for each registered builder and each source of its table (those that it uses of the tables that it
reads included), the producer, the traps of the manifest and the change note of the code. The Sphinx
build writes it before it reads the sources, so a change of the summaries, of a note, of a trap
or of a builder shows on the page with no edit of the documentation, and an entry that a reader
could not use stops the build.
"""

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import pandas as pd

from core.markdown import escape, year_range
from core.publish.hub import DATASET_NAMES, dataset_url, repo_id
from core.sources.manifest import Source, load_manifest
from core.tables.build import (
    Builder,
    BuildError,
    TableRef,
    TableSources,
    check_builders,
    load_builders,
    manifest_entry,
    table_sources,
)
from core.tables.coverage import (
    COVERAGE_TABLES,
    DEFAULT_COVERAGE_DIR,
    SOURCES_FILE,
    STAGES_FILE,
    YEARS,
    CoverageError,
    CoverageTable,
    check_distinct_names,
    counted_builders,
    counts_by_key,
    read_summaries,
)
from core.tables.coverage_notes import (
    NOTES_FILE,
    Cell,
    CellNote,
    ProjectChoice,
    notes_by_cell,
    read_cell_notes,
)
from core.tables.writer import TableError, check_changes

#: The page that gives the file of each year and stage of a table, from the folder of this page.
_SOURCE_PAGES = {
    TableRef("core", "state_revenue_lines"): "[Revenue sources](../revenue_sources.md)",
    TableRef("core", "state_employment"): "[Staff sources](../staff_sources.md)",
}

#: The counts of a summary by its key columns, then by year (`counts_by_key`).
Counts = Mapping[tuple[str, ...], Mapping[int, int]]


def _note_target(note: CellNote) -> str:
    return f"coverage-note-{note.id}"


def source_target(ref: TableRef, source_id: str) -> str:
    """Give the anchor of the block of a source under a table on the page."""
    return f"coverage-source-{ref.dataset}-{ref.table}-{source_id}"


def _table_target(ref: TableRef) -> str:
    return f"coverage-table-{ref.dataset}-{ref.table}"


def _table_name(ref: TableRef) -> str:
    return f"{ref.dataset}/{ref.table}"


def _dataset_link(dataset: str) -> str:
    return f"[{repo_id(dataset)}]({dataset_url(repo_id(dataset))})"


def _page_order(
    builders: Sequence[Builder], tables: Sequence[CoverageTable], counted: Iterable[str]
) -> tuple[list[Builder], set[TableRef]]:
    """Give the builders in page order, and the refs of the counted tables.

    The builders of the counted tables come first, in the order of the summary, then the others.

    A table of the summaries is looked up by its name in `tables`, which gives its dataset, and
    a builder of another dataset with the same name stays among the others.
    """
    if not builders:
        raise CoverageError(
            "no table builder is registered; install the project, so that its entry points exist"
        )
    check_distinct_names(tables)
    by_name = {item.table: item for item in tables}
    first = [by_name[table] for table in dict.fromkeys(counted) if table in by_name]
    unknown = [table for table in dict.fromkeys(counted) if table not in by_name]
    if unknown:
        raise CoverageError(
            f"table {', '.join(map(repr, unknown))} of the summaries is not a counted table; "
            "run the coverage command to write the summaries again"
        )
    found = counted_builders(builders, first)
    ordered = [*found.values(), *(builder for builder in builders if builder.ref not in found)]
    return ordered, set(found)


def _intro(builders: Sequence[Builder]) -> list[str]:
    tables = ", ".join(
        f"[{_table_name(builder.ref)}](#{_table_target(builder.ref)})" for builder in builders
    )
    cards = ", ".join(_dataset_link(dataset) for dataset in DATASET_NAMES)
    return [
        "# Coverage and quality",
        "",
        "Which years, stages and budget parts the tables hold, why the other cells are empty, and "
        "what to know about a source before you use its rows. The page is generated when the docs "
        "are built, from the committed row counts, the notes on them, the source manifest and the "
        "code that builds the tables.",
        "",
        f"Tables: {tables}.",
        "",
        "How to read the page:",
        "",
        "- **Stage** and **Part**: the step of the budget and the budget part. BG is the general "
        "budget, BA the annex budgets, CAS the special allocation accounts and CCF the financial "
        "loan accounts. The stages are defined on the page [State budget model]"
        "(../state_budget_model.md) for `state_budget_lines`, on [Revenue sources]"
        "(../revenue_sources.md) for `state_revenue_lines` and on [Staff sources]"
        "(../staff_sources.md) for `state_employment`.",
        "- **AE**, **CP** and **ETPT**: AE are the commitment credits (autorisations "
        "d'engagement) and CP the payment credits (crédits de paiement); ETPT are the "
        "full-time equivalents worked.",
        "- **Count**: a number of rows, not an amount. 0 means that the table has no row there, "
        "not that the amount is zero. The counts are those of the last committed summaries.",
        "- **Note**: a small number beside a count opens a note under the same table. A note names "
        "its origin: a gap of the source, with the producer and the files or datasets where the "
        "data was looked for, or a choice of the project, with its reason.",
        "- **Trap**: a limit or an oddity of the files of the producer. A trap can also say which "
        "file or sheet the project does not read, or how it corrects a value: that part is a "
        "choice of the project.",
        "- **Change note**: what the code does to the data of a source, which is a choice of the "
        "project. It also describes the files where that explains the choice. A passage that "
        'starts with "Source gap" (something is missing, such as a column), "Source limit" (the '
        'data is there, but its form or its figure restricts its use) or "Source error" (a value '
        "is wrong) is a limit of the source, and names the producer and the file, dataset or "
        "site.",
        "",
        "The change notes are the notes of the code that builds the tables, in the version of "
        "this documentation, which follows the branch `main`. They are not the published notes: "
        "the card of a dataset on Hugging Face keeps the notes of its last publish until the next "
        f"publish of that dataset. The cards: {cards}.",
        "",
        "[Revenue sources](../revenue_sources.md) and [Staff sources](../staff_sources.md) name "
        "the file of each year and stage of `state_revenue_lines` and `state_employment`.",
        "",
    ]


def _count_table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    """Give a wide table: the key columns, then one column for each year."""
    lines = [
        [*headers, *map(str, YEARS)],
        [*(["---"] * len(headers)), *(["--:"] * len(YEARS))],
        *rows,
    ]
    return [*(f"| {' | '.join(line)} |" for line in lines), ""]


def _note_lines(number: int, note: CellNote) -> list[str]:
    stages = ", ".join(f"`{stage}`" for stage in note.stages)
    parts = ", ".join(note.budget_parts)
    if isinstance(note.origin, ProjectChoice):
        origin = f"**Choice of the project.** Reason: {escape(note.origin.reason)}"
    else:
        origin = (
            f"**Gap of the source.** Producer: {escape(note.origin.producer)}. Looked for in: "
            f"{escape(note.origin.looked_in)}."
        )
    return [
        f"({_note_target(note)})=",
        "",
        f"**Note {number}** ({stages}; {parts}; {year_range(note.first_year, note.last_year)}). "
        f"{escape(note.text)} {origin}",
        "",
    ]


def _stage_section(
    table: str,
    counts: Counts,
    numbers: Mapping[str, int],
    notes: Sequence[CellNote],
    by_cell: Mapping[Cell, Sequence[CellNote]],
) -> list[str]:
    """Give the counts by stage and budget part of a table, then the notes on its cells."""
    rows = []
    for (name, stage, part), years in counts.items():
        if name != table:
            continue
        row = [f"`{stage}`", part]
        for year, count in years.items():
            links = ", ".join(
                f"[{numbers[note.id]}](#{_note_target(note)})"
                for note in by_cell.get((table, stage, part, year), ())
            )
            row.append(f"{count}<sup>{links}</sup>" if links else str(count))
        rows.append(row)
    lines = ["### Rows by stage and budget part", "", *_count_table(["Stage", "Part"], rows)]
    for note in notes:
        if note.table == table:
            lines.extend(_note_lines(numbers[note.id], note))
    return lines


def _count_section(builder: Builder, counts: Counts, source_ids: Sequence[str]) -> list[str]:
    """Give the counts by source of a table."""
    rows = []
    counted = set()
    for (table, source_id), years in counts.items():
        if table != builder.table:
            continue
        if source_id not in source_ids:
            raise CoverageError(
                f"{SOURCES_FILE}: table {table!r}: source {source_id} is not a source of the "
                "table; run the coverage command to write the summary again"
            )
        counted.add(source_id)
        rows.append(
            [f"[{source_id}](#{source_target(builder.ref, source_id)})", *map(str, years.values())]
        )
    uncounted = sorted(set(source_ids) - counted)
    if uncounted:
        raise CoverageError(
            f"{SOURCES_FILE}: table {builder.table!r}: source {uncounted[0]} has no row in the "
            "summary; run the coverage command to write the summary again"
        )
    return [
        "### Rows by source",
        "",
        "0 means that the table takes no row of that year from the source.",
        "",
        *_count_table(["Source"], rows),
    ]


def _source_lines(ref: TableRef, source: Source, change: str | None) -> list[str]:
    """Give the block of a source: its producer, then its traps and change note, folded."""
    traps = f"{len(source.traps)} trap{'s' if len(source.traps) > 1 else ''}"
    summary = f"{traps}, no change note" if change is None else f"{traps} and the change note"
    return [
        f"({source_target(ref, source.id)})=",
        "",
        f"[{source.id}](catalogue/{source.id}.md). Producer: {escape(source.producer)}.",
        "",
        "<details>",
        f"<summary>{summary}</summary>",
        "",
        "**Traps** of the files of the producer:",
        "",
        *(f"- {escape(trap)}" for trap in source.traps),
        "",
        *([] if change is None else [f"**Change note** of the code: {escape(change)}", ""]),
        "</details>",
        "",
    ]


def _source_section(
    builder: Builder, manifest: Mapping[str, Source], own: TableSources
) -> list[str]:
    """Give each source of a table, those that it uses of the tables that it reads included.

    The sources are given by source id.
    """
    try:
        changes = check_changes(builder.table, own.source_ids, own.changes)
        sources = [manifest_entry(builder, item, manifest) for item in sorted(own.source_ids)]
    except (BuildError, TableError) as error:
        raise CoverageError(str(error)) from error
    lines = ["### Sources: traps and change notes", ""]
    for source in sources:
        lines.extend(_source_lines(builder.ref, source, changes.get(source.id)))
    return lines


def render_coverage_page(
    summaries: Mapping[str, pd.DataFrame],
    notes: Sequence[CellNote],
    builders: Sequence[Builder],
    manifest: Mapping[str, Source],
    tables: Sequence[CoverageTable] = COVERAGE_TABLES,
) -> str:
    """Render the Markdown text of the page.

    Args:
        summaries: The two summaries by file name, as `read_summaries` gives them.
        notes: The notes on the cells of the summary by stage.
        builders: The registered builders.
        manifest: The sources by id.
        tables: The counted tables, which give the dataset of each table of the summaries.

    Returns:
        The text of the page, with an introduction on how to read it, then one section for each
        builder, titled `<dataset>/<table>`. The tables of the summaries come first, with their
        counts and the notes on them. Each section ends with the sources of the table.

    Raises:
        CoverageError: If no builder is registered, a table of the summaries is not a counted
            table, two counted tables have one name, a counted table has no builder in its
            dataset, a source of the summary is not a source of its table or a source of a
            counted table has no row in the summary, a note does not fit the summary, a change
            note names a source that is not a source of its table or is empty, a source has no
            entry in the manifest, or `check_builders` refuses the builders (a table name outside
            its rule, an unknown dataset, two builders of one table, a table read that no builder
            makes, tables that read each other). The message names the note, or the table and the
            source.
    """
    stages = counts_by_key(summaries[STAGES_FILE])
    sources = counts_by_key(summaries[SOURCES_FILE])
    by_cell = notes_by_cell(notes, summaries[STAGES_FILE])
    counted = [table for table, *_ in stages]
    ordered, counted_refs = _page_order(builders, tables, counted)
    numbers = {note.id: number for number, note in enumerate(notes, start=1)}
    lines = _intro(ordered)
    try:
        check_builders(builders)
    except BuildError as error:
        raise CoverageError(str(error)) from error
    for builder in ordered:
        own = table_sources(builder, builders)
        lines.extend([f"({_table_target(builder.ref)})=", "", f"## {_table_name(builder.ref)}", ""])
        if builder.ref in _SOURCE_PAGES:
            lines.extend([f"The file of each year and stage: {_SOURCE_PAGES[builder.ref]}.", ""])
        if builder.ref in counted_refs:
            lines.extend(_stage_section(builder.table, stages, numbers, notes, by_cell))
            lines.extend(_count_section(builder, sources, own.source_ids))
        else:
            lines.extend(["The committed summaries do not count the rows of this table.", ""])
        lines.extend(_source_section(builder, manifest, own))
    return "\n".join(lines)


def coverage_page(coverage_dir: Path = DEFAULT_COVERAGE_DIR) -> str:
    """Return the page for the committed summaries and notes and the registered builders.

    Args:
        coverage_dir: The folder of the summaries and of the file of the notes.

    Returns:
        The text of the page.

    Raises:
        CoverageError: If a summary cannot be read back, a note breaks a rule of the notes file,
            or for a reason that `render_coverage_page` gives.
        ManifestError: If an entry of the source manifest is not valid.
    """
    return render_coverage_page(
        read_summaries(coverage_dir),
        read_cell_notes(coverage_dir / NOTES_FILE),
        load_builders(),
        load_manifest(),
    )
