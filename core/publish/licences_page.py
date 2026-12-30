"""Write the page "Licences and attributions" of the documentation.

The page starts with the licence of each part of the project (the section "Licence" of the
README), then groups the sources of the manifest by licence. Each group says what a person who
takes an input does (`REUSER_ASKS`, next to the records of duties) and where the ready credit text
is on the cards. Under a licence that asks for a change note it names each table that reads the
input, with a link to its note on the page "Coverage and quality".

The Sphinx build writes it before it reads the sources, from the manifest, the records of duties
and the registered builders, so a new source or table shows on the page with no edit. What the
card must show is decided by the functions of the dataset card (`duties_of`, `licence_label`,
`is_cc_by`), never by a second rule here.
"""

import re
from collections.abc import Mapping, Sequence
from itertools import groupby

from core.markdown import escape, join_spaces
from core.publish import hub
from core.publish.card import (
    CC_BY_HEADING,
    CHANGES_HEADING,
    INPUTS_HEADING,
    CardError,
    Duties,
    duties_of,
    is_cc_by,
    licence_key,
    licence_label,
)
from core.publish.licence_duties import DUTIES, REUSER_ASKS, ReuserAsk
from core.sources.manifest import Source, is_not_declared
from core.tables.build import Builder, TableRef, manifest_entry, table_sources
from core.tables.coverage_page import source_target

#: The path of the page of a source of the catalogue, from the folder of this page.
CATALOGUE_FOLDER = "catalogue/"
#: The licence of each part of the project is written once, in the README, and the page includes
#: it, because two copies of a licence statement can disagree. The path is from the folder of
#: the page.
README_INCLUDE = (
    "```{include} ../../README.md",
    ":start-after: <!-- docs/licences.md includes from here -->",
    ":end-before: <!-- docs/licences.md includes up to here -->",
    "```",
)
NOT_PUBLISHED = "no table publishes this source"


def _table_name(ref: TableRef) -> str:
    return f"{ref.dataset}/{ref.table}"


def _readers(
    builders: Sequence[Builder], manifest: Mapping[str, Source]
) -> dict[str, list[TableRef]]:
    """Give the tables that read each source, as `table_sources` decides them."""
    readers: dict[str, list[TableRef]] = {}
    for builder in builders:
        for source_id in table_sources(builder, builders).source_ids:
            manifest_entry(builder, source_id, manifest)
            readers.setdefault(source_id, []).append(builder.ref)
    return {source_id: sorted(refs) for source_id, refs in readers.items()}


_BARE_URL = re.compile(r"https?://[^\s<>]+")


def _duties(
    source: Source,
    read: bool,
    records: Mapping[str, Mapping[str, str | bool]],
) -> Duties | None:
    """Give the duties of a source, or None for one that no table reads and no record covers.

    A source that a table reads and whose licence has no record stops the build (`duties_of`):
    a page that shows a published input with no duty would hide what its licence asks.
    """
    if not read and licence_key(source) not in records:
        return None
    return duties_of(source, records)


def _link(source: Source, readers: Mapping[str, Sequence[TableRef]]) -> str:
    link = f"[{escape(source.id)}]({CATALOGUE_FOLDER}{source.id}.md)"
    return link if source.id in readers else f"{link} ({NOT_PUBLISHED})"


def _ask_line(ask: ReuserAsk) -> str:
    where = escape(ask.where)
    cited = f"[{where}]({ask.url})" if ask.url else where
    # A bare URL is a link on the Hub but not in the docs build: write it as an autolink.
    asks = _BARE_URL.sub(r"<\g<0>>", escape(ask.asks))
    return f"**What you do.** {asks} Source: {cited}."


def _card_lines(
    group: Sequence[Source], duties: Duties | None, datasets: Sequence[str]
) -> list[str]:
    """Say where the ready credit text is: the sections of the card of each dataset."""
    sections = [INPUTS_HEADING]
    if is_cc_by(group[0]):
        sections.append(CC_BY_HEADING)
    if duties is not None and (duties.change_note or duties.disclaimer):
        sections.append(CHANGES_HEADING)
    if len(sections) == 1 or not datasets:
        return []
    cards = ", ".join(
        f"[{hub.repo_name(hub.repo_id(name))}]({hub.dataset_url(hub.repo_id(name))})"
        for name in datasets
    )
    *first, last = (f'"{name}"' for name in sections)
    names = f"{', '.join(first)} and {last}"
    return [f"The ready credit text is in the sections {names} of the card of {cards}.", ""]


def _change_table(
    reading: Sequence[Source], readers: Mapping[str, Sequence[TableRef]]
) -> list[str]:
    lines = ["| Source | Tables that change it, with their note |", "| --- | --- |"]
    for source in reading:
        tables = ", ".join(
            f"[`{_table_name(ref)}`]({source_target(ref, source.id)})" for ref in readers[source.id]
        )
        lines.append(f"| [{escape(source.id)}]({CATALOGUE_FOLDER}{source.id}.md) | {tables} |")
    return [*lines, ""]


def _ask_of(source: Source, asks: Mapping[str, ReuserAsk]) -> ReuserAsk:
    key = licence_key(source)
    if key not in asks:
        raise CardError(
            f"the licence {source.licence.name!r} has no text of what a reuser must do; add it "
            "to core/publish/licence_duties.py (REUSER_ASKS)"
        )
    return asks[key]


def _licence_section(
    group: Sequence[Source],
    ask: ReuserAsk,
    duties: Duties | None,
    readers: Mapping[str, Sequence[TableRef]],
) -> list[str]:
    names = " and ".join(sorted({licence_label(source) for source in group}))
    reading = [source for source in group if source.id in readers]
    datasets = sorted({ref.dataset for source in reading for ref in readers[source.id]})
    lines = [f"### {escape(names)}", "", _ask_line(ask), ""]
    if duties is not None and duties.disclaimer:
        lines.extend(
            [
                f"Disclaimer for the changes of this project only: {escape(duties.disclaimer)} "
                "If you change the data, write your own for your changes.",
                "",
            ]
        )
    lines.extend(_card_lines(group, duties, datasets))
    label, listed = "Sources", group
    if duties is not None and duties.change_note and reading:
        lines.extend(_change_table(reading, readers))
        label, listed = "Other sources", [s for s in group if s.id not in readers]
    if listed:
        lines.extend([f"{label}: " + ", ".join(_link(s, readers) for s in listed), ""])
    return lines


def _no_licence_section(
    group: Sequence[Source],
    readers: Mapping[str, Sequence[TableRef]],
    records: Mapping[str, Mapping[str, str | bool]],
    asks: Mapping[str, ReuserAsk],
) -> list[str]:
    for source in group:
        _duties(source, source.id in readers, records)
    lines = [
        f"### {licence_label(group[0])}",
        "",
        "These producers declare no licence. The project reuses each source on a legal basis, "
        "decided once and given below.",
        "",
        _ask_line(_ask_of(group[0], asks)),
        "",
    ]

    def basis(source: Source) -> tuple[str, str]:
        return join_spaces(source.licence.basis or ""), join_spaces(source.licence.decision or "")

    for (reason, decision), same in groupby(sorted(group, key=lambda s: (basis(s), s.id)), basis):
        lines.extend([f"Basis of the reuse: {escape(reason)}", ""])
        if decision:
            lines.extend([f"Decision: {escape(decision)}", ""])
        lines.extend(["Sources: " + ", ".join(_link(s, readers) for s in same), ""])
    return lines


def licences_page(
    builders: Sequence[Builder],
    manifest: Mapping[str, Source],
    records: Mapping[str, Mapping[str, str | bool]] = DUTIES,
    asks: Mapping[str, ReuserAsk] = REUSER_ASKS,
) -> str:
    """Render the Markdown text of the page.

    Args:
        builders: The registered builders.
        manifest: The sources by id.
        records: The duties of each licence name; `DUTIES`, except in a test of a made-up
            licence.
        asks: What each licence name asks of a reuser; `REUSER_ASKS`, except in a test.

    Returns:
        The Markdown text of the page. It has the licence of each part of the project, included
        from the README, then one section for each licence of the manifest, with the sources
        under it, and last the section of the sources with no declared licence. Licence names
        that ask the same, by the same text, share one section, whose heading gives each name. A
        source that no builder reads says that no table publishes it.

    Raises:
        CardError: If a source that a builder reads is under a licence with no record of duties
            or with an invalid one (`duties_of`), or a licence of the manifest has no text of
            what a reuser must do; the message names the licence.
        BuildError: If a builder reads a source that the manifest lacks, or reads a table that
            no builder makes.
    """
    readers = _readers(builders, manifest)
    lines = ["# Licences and attributions", "", *README_INCLUDE, ""]
    lines.extend(
        [
            "## Licence of each input",
            "",
            "A reuser of a table follows the instruction at the top of this page. The sections "
            "below are for a person who takes an input itself, from its producer or as a row of "
            "`core/sources/rows/` or `core/sources/typed/`. Each one says in short what the "
            "licence asks, with a link to its text or to its notice, then lists the sources "
            "under it.",
            "",
        ]
    )
    ordered = sorted(manifest.values(), key=lambda source: (licence_label(source), source.id))
    undeclared = [source for source in ordered if is_not_declared(source.licence.name)]
    groups: dict[tuple[Duties | None, ReuserAsk], list[Source]] = {}
    for source in ordered:
        if not is_not_declared(source.licence.name):
            terms = _duties(source, source.id in readers, records), _ask_of(source, asks)
            groups.setdefault(terms, []).append(source)
    for (duties, ask), group in groups.items():
        by_id = sorted(group, key=lambda source: source.id)
        lines.extend(_licence_section(by_id, ask, duties, readers))
    if undeclared:
        lines.extend(_no_licence_section(undeclared, readers, records, asks))
    return "\n".join(lines).rstrip("\n") + "\n"
