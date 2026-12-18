"""Generate the dataset card of a Hugging Face dataset from the source manifest.

The card gives the summary of the dataset, its tables, the licence of the tables, the inputs
they come from with their producers, licences and the date of their last update that the
producer states, and the build date. It also carries what the licences ask for: for an input
under CC BY 4.0, the credit, the notice of the licensor and the link to the material; for an
input with no declared licence, the basis of its reuse and the date of its last update; and
the change notes that the code of each table stores in the table, once for each table.
"""

import re
from collections.abc import Mapping, Sequence
from itertools import groupby

import yaml

from core.fetch.adapters import DATA_GOUV, DEFAULT_BASE_URLS
from core.publish.dataset_text import DatasetText
from core.sources.manifest import LastUpdate, Source, is_not_declared
from core.tables.schemas import KEYS
from core.tables.writer import TableMetadata

REPOSITORY_URL = "https://github.com/tryph0n/public-money-fr"
DOCS_URL = "https://public-money-fr.readthedocs.io/en/latest/"
CATALOGUE_URL = "https://public-money-fr.readthedocs.io/en/latest/catalogue.html"
ISSUES_URL = "https://github.com/tryph0n/public-money-fr/issues"
DATA_ERROR_FORM = "data-error.yml"
DATA_ERROR_URL = f"{ISSUES_URL}/new?template={DATA_ERROR_FORM}"
DICTIONARY_URL = "https://public-money-fr.readthedocs.io/en/latest/_generated/data_dictionary.html"
LICENCE_URL = "https://github.com/etalab/licence-ouverte/blob/master/LO.md"
CARD_LICENCE = "etalab-2.0"
CC_BY_4 = "CC BY 4.0"
CC_BY_4_URL = "https://creativecommons.org/licenses/by/4.0/"
NO_LICENCE = "No licence declared"

_MARKUP = re.compile(r"([\\|\[\]<>*_#`&~])")
_URL = re.compile(r"https?://[^\s<>]+")


class CardError(ValueError):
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
            {"config_name": table, "data_files": f"data/{table}.parquet"} for table in tables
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
        The page of the dataset on its portal, the page of a manual file, or the download
        URL of an archive.
    """
    access = source.access
    if access["kind"] == "manual":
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


def _cell(text: str) -> str:
    """Escape the Markdown of a text, but not the URLs in it.

    The Hub makes a link of a bare URL, and an escape character inside the URL or right after it
    would become part of its address, so a URL (`http://` or `https://` up to the next space,
    `<` or `>`) stays as written. A character glued to the end of a URL is not handled: it
    stays in the URL, so write a space after a URL, or end the text with it.
    """
    normal = " ".join(text.split())
    parts: list[str] = []
    end = 0
    for match in _URL.finditer(normal):
        parts.append(_MARKUP.sub(r"\\\1", normal[end : match.start()]))
        parts.append(match.group())
        end = match.end()
    parts.append(_MARKUP.sub(r"\\\1", normal[end:]))
    return "".join(parts)


def _years(source: Source) -> str:
    if source.first_year == source.last_year:
        return str(source.first_year)
    return f"{source.first_year} to {source.last_year}"


def _normal(text: str) -> str:
    return " ".join(text.split())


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
            by_text.setdefault(_normal(note), set()).add(source_id)
        if by_text:
            grouped[item.table] = [(text, tuple(sorted(by_text[text]))) for text in sorted(by_text)]
    return grouped


def _check_changes_of_cc_by(sources: Sequence[Source], tables: Sequence[TableMetadata]) -> None:
    for source in sources:
        if not is_cc_by(source):
            continue
        missing = [
            item.table
            for item in tables
            if source.id in item.source_ids and source.id not in item.changes
        ]
        if missing:
            raise CardError(
                f"{source.id} is under {CC_BY_4}, which asks that changes be indicated, but "
                f"these tables give no change note for it: {', '.join(sorted(missing))}"
            )


def _tables_section(ordered: Sequence[TableMetadata]) -> list[str]:
    lines = [
        "## Tables",
        "",
        "| Table | File | Built on | Rows |",
        "| --- | --- | --- | --- |",
    ]
    for item in ordered:
        key = KEYS.get(item.table)
        rows = f"One row for each combination of {', '.join(f'`{c}`' for c in key)}" if key else ""
        lines.append(f"| {item.table} | data/{item.table}.parquet | {item.build_date} | {rows} |")
    lines.extend(
        [
            "",
            f"The columns of each table are described in the [data dictionary]({DICTIONARY_URL}).",
            "",
        ]
    )
    return lines


def _licence_section(repo_name: str, hub: str) -> list[str]:
    return [
        "## Licence",
        "",
        f"The tables of this dataset are under the [Licence Ouverte 2.0 (Etalab)]({LICENCE_URL}). "
        f"A reuser names this dataset, [{repo_name}]({hub}), as the source, and the build date "
        'of the table (column "Built on" of Tables).',
        "",
        'The column "Licence of the input" of Inputs gives the licence of each input, not the '
        "licence of the tables.",
        "",
        "This card is not an official publication of the producers of the inputs.",
        "",
    ]


def _cc_by_section(sources: Sequence[Source], changed: Mapping[str, list[str]]) -> list[str]:
    blocks = [source for source in sources if is_cc_by(source)]
    if not blocks:
        return []
    lines = ["## Inputs under CC BY 4.0", ""]
    for source in blocks:
        lines.extend([f"### {source.id}", "", f"- Credit: {_cell(source.producer)}"])
        if source.licence.notice:
            lines.append(f"- Notice of the licensor: {_cell(source.licence.notice)}")
        lines.extend(
            [
                f"- Material: [{_cell(source.title)}]({source_page(source)})",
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
        undeclared, key=lambda pair: (_normal(pair[0].licence.basis or ""), pair[0].id)
    )
    for basis, group in groupby(ordered, key=lambda pair: _normal(pair[0].licence.basis or "")):
        lines.extend([f"{NO_LICENCE} by the producer. Basis of the reuse: {_cell(basis)}", ""])
        for source, last_update in group:
            lines.append(
                f"- {source.id}: date of its last update {last_update.date.isoformat()}, "
                f"stated at {last_update.url} ({_cell(last_update.where)})"
            )
        lines.append("")
    return lines


def _links_section() -> list[str]:
    return [
        "## Links",
        "",
        f"- Repository: {REPOSITORY_URL}",
        f"- Documentation: {DOCS_URL}",
        f"- Data catalogue: {CATALOGUE_URL}",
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
    lines.extend(f"- **{_cell(e.term)}**: {_cell(e.meaning)}" for e in text.glossary)
    lines.append("")
    if text.glossary_footer:
        lines.extend([text.glossary_footer.strip(), ""])
    return lines


def _changes_section(grouped: Mapping[str, list[tuple[str, tuple[str, ...]]]]) -> list[str]:
    if not grouped:
        return []
    lines = ["## Changes made by this project", ""]
    for table, notes in grouped.items():
        lines.extend([f"### {table}", ""])
        for text, ids in notes:
            lines.extend([f"Inputs: {', '.join(ids)}", "", f"- {_cell(text)}", ""])
    return lines


def build_card(
    repo_name: str,
    tables: Sequence[TableMetadata],
    manifest: Mapping[str, Source],
    text: DatasetText | None,
    hub_url: str,
) -> str:
    """Build the dataset card.

    Args:
        repo_name: Name of the dataset on the Hub, for example `public-money-core`.
        tables: What each published table says about itself.
        manifest: The sources by id.
        text: The display name, summary, default table, glossary and extra statements of the
            dataset.
        hub_url: Address of the dataset on the Hub, for the link of the Licence section.

    Returns:
        The text of `README.md`: YAML metadata, the summary, the links, the tables, the licence
        of the tables, the inputs with their licences and the date of their last update, what
        the licences of the inputs ask for, the change notes of each table, the glossary and
        the contact.

    Raises:
        CardError: If the dataset has no summary or display name, its default table is not one
            of the tables, a table names a source id that the manifest does not have, an input
            has no date of last update stated by its producer, or a table that uses an input
            under CC BY 4.0 gives no change note for it.
    """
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
    _check_changes_of_cc_by(sources, ordered)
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
        *_links_section(),
        *_tables_section(ordered),
        *_licence_section(repo_name, hub_url),
    ]
    for statement in text.statements:
        lines.extend([f"## {statement.heading}", "", statement.text.strip(), ""])
    lines.extend(
        [
            "## Inputs",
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
            f"| [{_cell(source.title)}]({source_page(source)}) ({source.id}) | "
            f"{_cell(source.producer)} | {_years(source)} | "
            f"[{_cell(licence_label(source))}]({source.licence.url}) | "
            f"[{last_update.date.isoformat()}]({last_update.url}) |"
        )
    lines.append("")
    lines.extend(_cc_by_section(sources, changed))
    lines.extend(_no_licence_section(dated))
    lines.extend(_changes_section(group_changes(ordered)))
    lines.extend(_glossary_section(text))
    lines.extend(_contact_section())
    return "\n".join(lines).rstrip("\n") + "\n"
