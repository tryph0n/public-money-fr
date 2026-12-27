"""The facts of the block « Sources et méthode » of a page: its sources, one value, no HTML.

The build makes `SourcesNote` once for each page that has a published mart, from what the mart
says about itself (`Mart.metadata`: its source ids and its change notes) and from the manifest
(`core.sources.manifest`). The writer turns it into HTML, and the credit lines of the download read
the same value, so the block and the file give one credit. The credit rules (which licence is CC BY,
the page of a source, the name of a licence, the grouping of the change notes) are those of the
dataset card, which `core.publish.card` decides once.

The manifest and the metadata are read when the site is built, never a Parquet file: the source
ids of a mart of project 2 are those of the tables that it was built from, and the mart holds them.
"""

import datetime
from collections.abc import Mapping
from dataclasses import dataclass

from core.publish import hub
from core.publish.card import (
    CATALOGUE_URL,
    CC_BY_4_URL,
    DOCS_URL,
    CardError,
    duties_of,
    group_changes,
    is_cc_by,
    licence_label,
    source_page,
)
from core.publish.mart import Mart
from core.sources.manifest import Source, is_not_declared
from web.model import Marts, MethodPage


class SourceError(ValueError):
    """A mart gives no usable source: no source id, or an id that the manifest does not hold.

    The build stops on it as on a `MartError`. It is not one, so that this module does not import
    the loader, which no page may reach (`docs/import_boundary.md`).
    """

    def __init__(self, mart: Mart, message: str) -> None:
        super().__init__(
            f"dataset {mart.dataset!r}, file {hub.table_file(mart.table)!r}: "
            f"mart {mart.table!r}: {message}"
        )


@dataclass(frozen=True)
class SourceFacts:
    """What a reader and a reuser need to know about one source of a page.

    Attributes:
        id: The id of the source in the manifest.
        producer: Who publishes the data.
        title: Title of the source in the manifest.
        page_url: The page that the files of the source come from.
        licence: The licence as a reader names it (`licence_label`).
        licence_url: The page of the licence: the text of CC BY 4.0 for a source under it, else the
            page of the producer that states the licence. None when the producer declares none.
        cc_by: Whether the source is under CC BY 4.0, which asks for the credit and the changes.
        notice: The notice of the licensor, for a source under CC BY 4.0 that has one.
        changes: The change notes that the marts of the page declare for the source, in English, for
            a source whose licence asks that changes be indicated (CC BY 4.0, Eurostat).
        disclaimer: The disclaimer that the licence asks to print, in English.
        last_update: The date of the last update that the producer states, for a source with no
            declared licence.
        last_update_url: The page that states that date.
    """

    id: str
    producer: str
    title: str
    page_url: str
    licence: str
    licence_url: str | None
    cc_by: bool
    notice: str | None = None
    changes: tuple[str, ...] = ()
    disclaimer: str | None = None
    last_update: datetime.date | None = None
    last_update_url: str | None = None

    @property
    def credit(self) -> str | None:
        """The credit that a CC BY 4.0 licence asks for: the producer; None for another licence."""
        return self.producer if self.cc_by else None

    @property
    def group_key(self) -> tuple[object, ...]:
        """What two sources share when the block lists them together: one line, the ids in a row.

        The pages that state the licence and the date are left out: each file of a producer has
        its own, and the block links them once for a line only when they are the same.
        """
        return (
            self.producer,
            self.licence,
            self.notice,
            self.changes,
            self.disclaimer,
            self.last_update,
        )


@dataclass(frozen=True)
class SourcesNote:
    """The block « Sources et méthode » of a page.

    Attributes:
        sources: Each source of the marts of the page once, in the order of producer then id.
        method: The method page that the block links.
    """

    sources: tuple[SourceFacts, ...]
    method: MethodPage

    @property
    def method_url(self) -> str:
        """The address of the method page."""
        return f"{DOCS_URL}{self.method.stem}.html"

    @property
    def catalogue_url(self) -> str:
        """The address of the data catalogue, which lists each source."""
        return CATALOGUE_URL

    @property
    def in_english(self) -> bool:
        """Whether the block shows a text that is in English: a notice, a disclaimer or a note."""
        return any(source.notice or source.disclaimer or source.changes for source in self.sources)

    @property
    def groups(self) -> tuple[tuple[SourceFacts, ...], ...]:
        """The sources by producer and licence, the ones that share every fact together.

        A page of about twenty execution files then gives a few lines, with their ids in a row.
        """
        groups: dict[tuple[object, ...], list[SourceFacts]] = {}
        for source in self.sources:
            groups.setdefault(source.group_key, []).append(source)
        return tuple(tuple(group) for group in groups.values())


def _facts(mart: Mart, source: Source, changes: list[str]) -> SourceFacts:
    declared = not is_not_declared(source.licence.name)
    cc_by = is_cc_by(source)
    try:
        duties = duties_of(source)
    except CardError as error:
        raise SourceError(mart, str(error)) from error
    update = source.last_update
    if not declared and update is None:
        raise SourceError(
            mart,
            f"the source {source.id!r} declares no licence and no date of last update, "
            "which its reuse asks for",
        )
    return SourceFacts(
        id=source.id,
        producer=source.producer,
        title=source.title,
        page_url=source_page(source),
        licence=licence_label(source),
        licence_url=CC_BY_4_URL if cc_by else (source.licence.url if declared else None),
        cc_by=cc_by,
        notice=source.licence.notice if cc_by else None,
        changes=tuple(changes) if duties.change_note else (),
        disclaimer=duties.disclaimer,
        last_update=update.date if update is not None and not declared else None,
        last_update_url=update.url if update is not None and not declared else None,
    )


def sources_note(
    marts: Marts, manifest: Mapping[str, Source], method: MethodPage
) -> SourcesNote | None:
    """Return the block of a page, or None when none of its marts is published.

    Args:
        marts: The marts of the page, with None for a mart that is not published yet.
        manifest: The sources by id (`core.sources.manifest.load_manifest`).
        method: The method page that the block links (`Page.method`).

    Raises:
        SourceError: If a published mart has no source id, or one that the manifest does not hold,
            or a source with no declared licence has no date of last update. The message names
            the mart and, for an unknown id, the source id.
    """
    published = [mart for mart in marts.values() if mart is not None]
    changes: dict[str, list[str]] = {}
    for mart in published:
        if not mart.metadata.source_ids:
            raise SourceError(mart, "its metadata holds no source id")
        for source_id in mart.metadata.source_ids:
            if source_id not in manifest:
                raise SourceError(mart, f"the source {source_id!r} is not in the manifest")
        for entries in group_changes([mart.metadata]).values():
            for text, source_ids in entries:
                for source_id in source_ids:
                    notes = changes.setdefault(source_id, [])
                    if text not in notes:
                        notes.append(text)
    if not published:
        return None
    facts: dict[str, SourceFacts] = {}
    for mart in published:
        for source_id in mart.metadata.source_ids:
            if source_id not in facts:
                facts[source_id] = _facts(mart, manifest[source_id], changes.get(source_id, []))
    ordered = sorted(facts.values(), key=lambda source: (source.producer, source.id))
    return SourcesNote(tuple(ordered), method)
