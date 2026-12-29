"""Generate the dataset card of a Hugging Face dataset from the source manifest.

The card gives the summary of the dataset, its tables, the licence of the tables, how to read the
tables with DuckDB and pandas (the section Use the data, with an example query that the dataset
text may give), the inputs they come from with their producers, licences and the date of their
last update that the producer states, and the build date. It also carries what the licences ask
for: for an input
under CC BY 4.0, the credit, the notice of the licensor and the link to the material; for an
input with no declared licence, the basis of its reuse and the date of its last update; and
the change notes that the code of each table stores in the table, once for each table, and the
disclaimer of each licence that asks for one. The duties of a licence (a change note for each
table that uses the input, a disclaimer) are recorded once for each licence in
`core/publish/licence_duties.py`; this module names no licence for them.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby

import yaml

from core.fetch.adapters import DATA_GOUV, DEFAULT_BASE_URLS
from core.markdown import escape, join_spaces, year_range
from core.publish import hub
from core.publish.dataset_text import DatasetText
from core.publish.errors import PublishStop
from core.publish.licence_duties import (
    CC_BY_4,
    CC_BY_4_URL,
    CHANGE_NOTE,
    DISCLAIMER,
    DUTIES,
    KNOWN_DUTIES,
    LICENCE_URL,
)
from core.sources.manifest import NOT_DECLARED, LastUpdate, Source, is_not_declared
from core.tables.schemas import KEYS, SCHEMAS
from core.tables.writer import TableMetadata

REPOSITORY_URL = "https://github.com/tryph0n/public-money-fr"
DOCS_URL = "https://public-money-fr.readthedocs.io/en/latest/"
CATALOGUE_URL = "https://public-money-fr.readthedocs.io/en/latest/catalogue.html"
ISSUES_URL = "https://github.com/tryph0n/public-money-fr/issues"
DATA_ERROR_FORM = "data-error.yml"
DATA_ERROR_URL = f"{ISSUES_URL}/new?template={DATA_ERROR_FORM}"
COVERAGE_URL = "https://public-money-fr.readthedocs.io/en/latest/_generated/coverage.html"
DICTIONARY_URL = "https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html"
CARD_LICENCE = "etalab-2.0"
#: The headings of the sections of the card that hold the ready credit text; the page "Licences
#: and attributions" names them too.
INPUTS_HEADING = "Inputs"
CC_BY_HEADING = f"Inputs under {CC_BY_4}"
CHANGES_HEADING = "Changes made by this project"
NO_LICENCE = "No licence declared"


class CardError(PublishStop):
    """The tables or the manifest lack what the card must state."""


def card_header(
    pretty_name: str, tables: Sequence[str] = (), default_table: str | None = None
) -> str:
    """Return the YAML metadata block of a dataset card.

    Args:
        pretty_name: Name of the dataset for readers.
        tables: Table names; each gets a viewer configuration that reads
            `data/<table>.parquet`, so tables with different columns are shown apart.
        default_table: The table that the viewer shows first; its configuration gets
            `default: true`. It must be one of `tables`.

    Returns:
        The YAML between two `---` lines, each line ending with a newline.
    """
    metadata: dict[str, object] = {
        "license": CARD_LICENCE,
        "language": ["fr"],
        "pretty_name": pretty_name,
    }
    if tables:
        configs: list[dict[str, object]] = [
            {"config_name": table, "data_files": hub.table_file(table)} for table in tables
        ]
        for config in configs:
            if config["config_name"] == default_table:
                config["default"] = True
        metadata["configs"] = configs
    return "---\n" + yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True) + "---\n"


def is_cc_by(source: Source) -> bool:
    """Tell whether an input is under CC BY 4.0.

    Args:
        source: The manifest entry.

    Returns:
        True if the licence name says CC BY 4.0.
    """
    return CC_BY_4 in source.licence.name


def source_page(source: Source) -> str:
    """Give the page that the files of an input come from.

    Args:
        source: The manifest entry.

    Returns:
        The page of the dataset on its portal, the page of a manual file or of a file at a URL,
        or the download URL of an archive.
    """
    access = source.access
    if access["kind"] in ("manual", "url_file"):
        return str(access["page_url"])
    if access["kind"] == "archive":
        return str(access["download_url"])
    if access["kind"] == "data_gouv":
        return f"{DEFAULT_BASE_URLS[DATA_GOUV]}/datasets/{access['dataset_id']}/"
    return f"https://{access['portal']}/explore/dataset/{access['dataset_id']}/"


def licence_label(source: Source) -> str:
    """Give the licence of an input as a reader would name it.

    Args:
        source: The manifest entry.

    Returns:
        The licence name, or a plain statement when the producer declares none.
    """
    return NO_LICENCE if is_not_declared(source.licence.name) else source.licence.name


def group_changes(
    tables: Sequence[TableMetadata],
) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
    """Group the change notes of each table by text.

    Args:
        tables: What each table says about itself.

    Returns:
        For each table that has notes, in table name order, each distinct note (its text with
        spaces and line breaks joined) with the sorted ids of the inputs it applies to, in the
        order of the note texts. The result does not depend on the order of the arguments.
    """
    grouped: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for item in sorted(tables, key=lambda table: table.table):
        by_text: dict[str, set[str]] = {}
        for source_id, note in item.changes.items():
            by_text.setdefault(join_spaces(note), set()).add(source_id)
        if by_text:
            grouped[item.table] = [(text, tuple(sorted(by_text[text]))) for text in sorted(by_text)]
    return grouped


@dataclass(frozen=True)
class Duties:
    """What the licence of an input asks of the card."""

    change_note: bool
    disclaimer: str | None


def licence_key(source: Source) -> str:
    """Give the key of the licence of an input in the records of duties.

    Args:
        source: The manifest entry.

    Returns:
        The licence name, or `NOT_DECLARED` for an input that its producer gives no licence for.
    """
    name = source.licence.name
    return NOT_DECLARED if is_not_declared(name) else name


def duties_of(source: Source, records: Mapping[str, Mapping[str, str | bool]] = DUTIES) -> Duties:
    """Read the duties that the licence of an input puts on the card.

    Args:
        source: The manifest entry.
        records: The duties of each licence name (`DUTIES`).

    Returns:
        The duties of the licence of the input.

    Raises:
        CardError: If the licence has no record, the record holds a duty that is not a known
            one, or its disclaimer is missing or blank.
    """
    name = source.licence.name
    key = licence_key(source)
    if key not in records:
        raise CardError(
            f"{source.id} is under the licence {name!r}, whose duties are not recorded; record "
            "them in core/publish/licence_duties.py (DUTIES)"
        )
    record = records[key]
    unknown = sorted(set(record) - set(KNOWN_DUTIES))
    if unknown:
        raise CardError(
            f"the record of the licence {name!r} holds duties that are not known: "
            f"{', '.join(unknown)}; the known duties are {', '.join(KNOWN_DUTIES)}"
        )
    change_note = record.get(CHANGE_NOTE, False)
    if not isinstance(change_note, bool):
        raise CardError(
            f"the record of the licence {name!r} gives {CHANGE_NOTE} {change_note!r}, "
            "not True or False"
        )
    disclaimer = record.get(DISCLAIMER)
    if DISCLAIMER in record and (not isinstance(disclaimer, str) or not disclaimer.strip()):
        raise CardError(f"the record of the licence {name!r} gives a disclaimer with no text")
    return Duties(
        change_note=change_note,
        disclaimer=disclaimer.strip() if isinstance(disclaimer, str) else None,
    )


def _check_changes(
    sources: Sequence[Source], tables: Sequence[TableMetadata], duties: Mapping[str, Duties]
) -> None:
    for source in sources:
        if not duties[source.id].change_note:
            continue
        missing = [
            item.table
            for item in tables
            if source.id in item.source_ids and source.id not in item.changes
        ]
        if missing:
            raise CardError(
                f"{source.id} is under {source.licence.name}, which asks that changes be "
                "indicated, but these tables give no change note for it: "
                f"{', '.join(sorted(missing))}"
            )


def group_disclaimers(
    sources: Sequence[Source], duties: Mapping[str, Duties]
) -> list[tuple[str, tuple[str, ...]]]:
    """Group the disclaimers that the licences of the inputs ask the card to print.

    Args:
        sources: The inputs on the card.
        duties: Their duties by source id.

    Returns:
        Each distinct disclaimer text, in text order, with the sorted ids of the inputs that it
        covers.
    """
    by_text: dict[str, set[str]] = {}
    for source in sources:
        text = duties[source.id].disclaimer
        if text:
            by_text.setdefault(text, set()).add(source.id)
    return [(text, tuple(sorted(by_text[text]))) for text in sorted(by_text)]


def _key_of(item: TableMetadata) -> tuple[str, ...]:
    if item.table in SCHEMAS:
        return KEYS[item.table]
    if item.key is None:
        raise CardError(
            f"table {item.table} is not a shared table and its file gives no key, so the card "
            "cannot say what one row is; build the table again "
            "(`uv run python -m core build <table>`)"
        )
    return item.key


def _tables_section(ordered: Sequence[TableMetadata]) -> list[str]:
    lines = [
        "## Tables",
        "",
        "| Table | File | Built on | Rows |",
        "| --- | --- | --- | --- |",
    ]
    for item in ordered:
        key = _key_of(item)
        rows = f"One row for each combination of {', '.join(f'`{c}`' for c in key)}"
        lines.append(
            f"| {item.table} | {hub.table_file(item.table)} | {item.build_date} | {rows} |"
        )
    lines.extend(
        [
            "",
            f"The columns of each table are described in the [data dictionary]({DICTIONARY_URL}).",
            "",
        ]
    )
    return lines


def _licence_section(repo_name: str, url: str) -> list[str]:
    return [
        "## Licence",
        "",
        f"The tables of this dataset are under the [Licence Ouverte 2.0 (Etalab)]({LICENCE_URL}). "
        f"A reuser names this dataset, [{repo_name}]({url}), as the source, and the build date "
        'of the table (column "Built on" of Tables). A reuser who changes the data of a table also '
        "says so, as CC BY 4.0 and Eurostat ask, and adds that Eurostat bears no responsibility "
        "for the change if the table reads its data. The link to this card can give the credit "
        "that the inputs ask.",
        "",
        'The column "Licence of the input" of Inputs gives the licence of each input, not the '
        "licence of the tables.",
        "",
        "This card is not an official publication of the producers of the inputs.",
        "",
    ]


def _use_section(repo_id: str, text: DatasetText) -> list[str]:
    file = hub.table_file(text.default_table)
    path = hub.hf_path(repo_id, file)
    query = text.example_query
    sql = f"SELECT * FROM '{path}' LIMIT 10;"
    if query:
        sql = f"WITH lines AS (\n    SELECT * FROM '{path}'\n)\n{query.sql}"
    lines = [
        "## Use the data",
        "",
        f"The examples read the default table, `{text.default_table}`. Each table has its own "
        "file, so read one file at a time: a path with `*` mixes tables that have different "
        "columns.",
        "",
        "With DuckDB, one query answers a question about a table with no download:",
        "",
        "```sql",
        sql,
        "```",
        "",
    ]
    if query:
        lines.extend([query.note.strip(), ""])
    lines.extend(
        [
            "The `hf://` path works from DuckDB 0.10.3. A public dataset needs no Hugging Face "
            "account and no token; the page [DuckDB on the Hub]"
            "(https://huggingface.co/docs/hub/datasets-duckdb) gives more.",
            "",
            "With pandas:",
            "",
            "```python",
            "import pandas as pd",
            "",
            f'df = pd.read_parquet("{path}", dtype_backend="pyarrow")',
            "```",
            "",
            "This needs `pandas`, `pyarrow` and `huggingface_hub`: pandas reads an `hf://` path "
            'through fsspec. With `dtype_backend="pyarrow"`, each column keeps its Parquet type, '
            "for example an exact amount in `decimal128(18, 2)`; without it, such an amount comes "
            "as Python `Decimal` objects.",
            "",
            "Polars 1.2.0 or later reads the same path. The `datasets` library loads a table by "
            "its name as the subset (config), and loads "
            f'`{text.default_table}` when no subset is given; the "Use this dataset" button '
            "of this page gives that code.",
            "",
            "The branch `main` changes at each refresh.",
            "",
        ]
    )
    if text.version:
        tagged = hub.hf_path(repo_id, file, hub.tag_of(text.version))
        lines.extend(
            [
                f"To read one version, put its tag, `@v<version>`, after the dataset name in the "
                f"path (`{tagged}` reads version {text.version}). A version keeps the rows and "
                "values of its first publish, so it does not get the later refreshes. The "
                "[Versions](#versions) section below lists the versions.",
                "",
            ]
        )
    lines.extend(
        [
            "To read the state of one refresh, put its commit after the dataset name in the same "
            "way (`@<commit>`) and pick the commit in the "
            f"[commit history]({hub.dataset_url(repo_id)}/commits/main) of the dataset.",
            "",
        ]
    )
    return lines


def _cc_by_section(sources: Sequence[Source], changed: Mapping[str, list[str]]) -> list[str]:
    blocks = [source for source in sources if is_cc_by(source)]
    if not blocks:
        return []
    lines = [f"## {CC_BY_HEADING}", ""]
    for source in blocks:
        lines.extend([f"### {source.id}", "", f"- Credit: {escape(source.producer)}"])
        if source.licence.notice:
            lines.append(f"- Notice of the licensor: {escape(source.licence.notice)}")
        lines.extend(
            [
                f"- Material: [{escape(source.title)}]({source_page(source)})",
                f"- Licence: [{CC_BY_4}]({CC_BY_4_URL}), stated at {source.licence.url}",
                "- Modified by this project: see Changes made by this project, "
                f"{', '.join(changed[source.id])}",
                "",
            ]
        )
    return lines


def _no_licence_section(dated: Sequence[tuple[Source, LastUpdate]]) -> list[str]:
    undeclared = [(s, u) for s, u in dated if is_not_declared(s.licence.name)]
    if not undeclared:
        return []
    lines = ["## Inputs with no declared licence", ""]
    ordered = sorted(
        undeclared, key=lambda pair: (join_spaces(pair[0].licence.basis or ""), pair[0].id)
    )
    for basis, group in groupby(ordered, key=lambda pair: join_spaces(pair[0].licence.basis or "")):
        lines.extend([f"{NO_LICENCE} by the producer. Basis of the reuse: {escape(basis)}", ""])
        for source, last_update in group:
            lines.append(
                f"- {source.id}: date of its last update {last_update.date.isoformat()}, "
                f"stated at {last_update.url} ({escape(last_update.where)})"
            )
        lines.append("")
    return lines


#: The rule of the numbers, one text for each paragraph of the section Versions.
VERSIONS_RULE = (
    "A version has three numbers, MAJOR.MINOR.PATCH, for example 2.1.0. It follows "
    "[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html), where the public "
    "interface is the tables and their columns. The tag of a version keeps the files of the "
    "dataset as they are at this version, for good.",
    "Before version 1.0.0, the tables and columns can still change, and each such change gets a "
    "new version. When the second number rises, for example from 0.9.0 to 0.10.0, code that reads "
    "the tables may need a change: this is for each change that needs a major version from 1.0.0 "
    "on (next paragraph). The third number rises for each other change: an addition, a column "
    "that no longer holds empty cells, or a correction.",
    "From version 1.0.0 on, code that reads the tables may need a change when the first number "
    "rises. A major version removes or renames a table or a column, changes the type, the unit or "
    "the meaning of a column, lets a column hold empty cells, removes or renames an allowed "
    "value, or changes the key of a table. A minor version adds a table, a column or an allowed "
    "value, or stops a column from holding empty cells. A patch version corrects what this "
    "project's own processing made wrong, with the same tables, columns and allowed values.",
    "Rows that a source adds, corrects or removes, a new source and new texts of this card never "
    "give a new version: the date of the last update of each source is in the table Inputs.",
)


def _version_line(text: DatasetText) -> list[str]:
    if text.version is None:
        return []
    return [f"Version: {text.version} ([what changed in each version](#versions))", ""]


def _versions_section(text: DatasetText) -> list[str]:
    if not text.versions:
        return []
    lines = ["## Versions", "", "\n\n".join(VERSIONS_RULE), ""]
    for entry in reversed(text.versions):
        lines.extend([f"### {entry.version}", ""])
        lines.extend(f"- {escape(change)}" for change in entry.changes)
        lines.append("")
    return lines


def _links_section() -> list[str]:
    return [
        "## Links",
        "",
        f"- Repository: {REPOSITORY_URL}",
        f"- Documentation: {DOCS_URL}",
        f"- Data catalogue: {CATALOGUE_URL}",
        f"- Coverage and quality: {COVERAGE_URL}",
        "",
    ]


def _contact_section() -> list[str]:
    return [
        "## Contact",
        "",
        f'To report an error in the data, open an issue with the "Data error" form: '
        f"{DATA_ERROR_URL}",
        "",
        f"The other issues are on the issues page: {ISSUES_URL}",
        "",
    ]


def _glossary_section(text: DatasetText) -> list[str]:
    if not text.glossary:
        return []
    lines = ["## Glossary", ""]
    lines.extend(f"- **{escape(e.term)}**: {escape(e.meaning)}" for e in text.glossary)
    lines.append("")
    if text.glossary_footer:
        lines.extend([text.glossary_footer.strip(), ""])
    return lines


def _changes_section(
    grouped: Mapping[str, list[tuple[str, tuple[str, ...]]]],
    disclaimed: Sequence[tuple[str, tuple[str, ...]]],
) -> list[str]:
    if not grouped and not disclaimed:
        return []
    lines = [f"## {CHANGES_HEADING}", ""]
    for text, ids in disclaimed:
        lines.extend([f"Disclaimer for {', '.join(ids)}: {escape(text)}", ""])
    for table, notes in grouped.items():
        lines.extend([f"### {table}", ""])
        for text, ids in notes:
            lines.extend([f"Inputs: {', '.join(ids)}", "", f"- {escape(text)}", ""])
    return lines


def build_card(
    repo_id: str,
    tables: Sequence[TableMetadata],
    manifest: Mapping[str, Source],
    text: DatasetText | None,
    records: Mapping[str, Mapping[str, str | bool]] = DUTIES,
) -> str:
    """Build the dataset card.

    Args:
        repo_id: Repository that the publish uploads to, `<namespace>/public-money-<dataset>`; the
            name of the dataset, the link to its page and the `hf://` paths come from it.
        tables: What each published table says about itself.
        manifest: The sources by id.
        text: The display name, summary, default table, example query, glossary, versions and
            extra statements of the dataset. A dataset whose `versions` are empty gets no line
            `Version:` and no section Versions.
        records: The duties of each licence name; `DUTIES`, except in a test of a made-up
            licence.

    Returns:
        The text of `README.md`: YAML metadata, the summary, the line `Version:`, the links, the
        tables, the licence of the tables, the section Use the data (DuckDB and pandas), the
        section Versions, the extra statements, the
        inputs with their licences and the date of their last update, what the licences of the
        inputs ask for, the change notes of each table with the disclaimers of the licences of the
        inputs, the glossary and the contact.

    Raises:
        CardError: If the dataset has no summary or display name, its default table is not one
            of the tables, a project table has no key in its file, a table names a source id that
            the manifest does not have, an input has no date of last update stated by its producer,
            the duties of the licence of an input are not recorded or not valid (`duties_of`), or
            a table that uses an input whose licence asks for change notes gives none for it.
    """
    repo_name = hub.repo_name(repo_id)
    if text is None or not text.summary.strip():
        raise CardError(f"dataset {repo_name} has no summary (core/publish/dataset_text.py)")
    if not text.display_name.strip():
        raise CardError(f"dataset {repo_name} has no display name (core/publish/dataset_text.py)")
    ordered = sorted(tables, key=lambda item: item.table)
    if text.default_table not in {item.table for item in ordered}:
        raise CardError(
            f"dataset {repo_name} has default table {text.default_table!r}, which is not one of "
            f"its tables: {', '.join(item.table for item in ordered)}"
        )
    ids = sorted({source_id for item in ordered for source_id in item.source_ids})
    unknown = [source_id for source_id in ids if source_id not in manifest]
    if unknown:
        raise CardError(f"source ids not in the manifest: {', '.join(unknown)}")
    sources = [manifest[source_id] for source_id in ids]
    dated = [(source, source.last_update) for source in sources if source.last_update]
    undated = [source.id for source in sources if source.last_update is None]
    if undated:
        raise CardError(
            "inputs with no date of last update stated by their producer (manifest field "
            f"last_update): {', '.join(undated)}"
        )
    duties = {source.id: duties_of(source, records) for source in sources}
    _check_changes(sources, ordered, duties)
    changed = {
        source.id: [item.table for item in ordered if source.id in item.source_ids]
        for source in sources
    }
    lines = [
        card_header(
            text.display_name.strip(), [item.table for item in ordered], text.default_table
        ),
        f"# {text.display_name.strip()}",
        "",
        text.summary.strip(),
        "",
        *_version_line(text),
        *_links_section(),
        *_tables_section(ordered),
        *_licence_section(repo_name, hub.dataset_url(repo_id)),
        *_use_section(repo_id, text),
        *_versions_section(text),
    ]
    for statement in text.statements:
        lines.extend([f"## {statement.heading}", "", statement.text.strip(), ""])
    lines.extend(
        [
            f"## {INPUTS_HEADING}",
            "",
            "The date of the last update is the one that the producer states, with a link to "
            "where it is stated.",
            "",
            "| Input | Producer | Years | Licence of the input | Last update |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for source, last_update in dated:
        lines.append(
            f"| [{escape(source.title)}]({source_page(source)}) ({source.id}) | "
            f"{escape(source.producer)} | {year_range(source.first_year, source.last_year)} | "
            f"[{escape(licence_label(source))}]({source.licence.url}) | "
            f"[{last_update.date.isoformat()}]({last_update.url}) |"
        )
    lines.append("")
    lines.extend(_cc_by_section(sources, changed))
    lines.extend(_no_licence_section(dated))
    lines.extend(_changes_section(group_changes(ordered), group_disclaimers(sources, duties)))
    lines.extend(_glossary_section(text))
    lines.extend(_contact_section())
    return "\n".join(lines).rstrip("\n") + "\n"
