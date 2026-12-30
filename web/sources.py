"""The facts of the block « Sources et méthode » of a page: its sources, one value, no HTML.

The build makes `SourcesNote` once for each page that has a published mart, from what the mart
says about itself (`Mart.metadata`: its source ids and its change notes) and from the manifest
(`core.sources.manifest`). The writer turns it into HTML, and the credit lines of the download read
the same value, so the block and the file give one credit. The credit rules (which licence is CC BY,
the page of a source, the name of a licence, the grouping of the change notes) are those of the
dataset card, which `core.publish.card` decides once.

The source ids of a mart of project 2 are its own and those that it uses of the tables that it
reads. They come from the metadata of each mart, which the loader returns with its rows (this
module opens no file), and not from the `core` tables. The producers and the licences are named in
French (`web.source_names`), because the manifest is in English.
"""

import datetime
from collections.abc import Mapping
from dataclasses import dataclass

from core.publish import hub
from core.publish.card import (
    CATALOGUE_URL,
    DOCS_URL,
    CardError,
    duties_of,
    group_changes,
    is_cc_by,
    source_page,
)
from core.publish.mart import Mart
from core.sources.manifest import Source, is_not_declared
from web.model import Marts, MethodPage
from web.source_names import (
    ENGLISH_TITLES,
    LICENCES,
    NO_LICENCE_LABEL,
    PRODUCERS,
    file_name,
)


class SourceError(ValueError):
    """A page gives no usable source for its credit, or no method page.

    The cases: a mart with no source id, an id that the manifest does not hold, a licence that the
    card does not record or that the site does not name, a producer with no French name, a source
    with no declared licence and no date of last update, a source whose licence asks for the
    changes and that the mart declares none for, a page that names marts and no method page. The
    build stops on it as on a `MartError`. It is not one, so that this module does not import the
    loader, which no page may reach (`docs/import_boundary.md`).
    """


def _mart_error(mart: Mart, message: str) -> SourceError:
    return SourceError(
        f"dataset {mart.dataset!r}, file {hub.table_file(mart.table)!r}: "
        f"mart {mart.table!r}: {message}"
    )


@dataclass(frozen=True)
class SourceFacts:
    """What a reader and a reuser need to know about one source of a page.

    Attributes:
        id: The id of the source in the manifest.
        producer: Who publishes the data, by its French name (`web.source_names.PRODUCERS`).
        title: Title of the source in the manifest.
        page_url: The page that the files of the source come from.
        licence: The licence as a reader names it, in French (`web.source_names.LICENCES`).
        licence_url: The page of the licence, the same for each source under it. None when the
            producer declares none.
        licence_english: Whether the name of the licence is its English name.
        title_english: Whether the title is in English (`web.source_names.ENGLISH_TITLES`).
        cc_by: Whether the source is under CC BY 4.0, which asks for the credit and the changes.
        notice: The notice of the licensor, for a source under CC BY 4.0 that has one.
        changes: The change notes that the marts of the page declare for the source, in English, for
            a source whose licence asks that changes be indicated (CC BY 4.0, Eurostat).
        disclaimer: The disclaimer that the licence asks to print, in English.
        last_update: The date of the last update that the producer states, for a source with no
            declared licence: the block gives it with the id, since each file has its own.
        last_update_url: The page that states that date.
    """

    id: str
    producer: str
    title: str
    page_url: str
    licence: str
    licence_url: str | None
    licence_english: bool
    title_english: bool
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

        The date of the last update is left out: each id of a line carries its own.
        """
        return (
            self.producer,
            self.licence,
            self.notice,
            self.changes,
            self.disclaimer,
        )


@dataclass(frozen=True)
class SourceFile:
    """The link to the files of one source inside the text of a page.

    Attributes:
        name: What the files are, in French (`web.source_names.file_name`).
        page_url: The page that the files come from.
    """

    name: str
    page_url: str


MOST_TITLES = 3
"""The most sources of one producer that its line names one by one."""


@dataclass(frozen=True)
class ProducerLine:
    """What a reader sees at once of the sources of one producer.

    Attributes:
        producer: Who publishes the data, by its French name.
        sources: The sources of the page from this producer.
    """

    producer: str
    sources: tuple[SourceFacts, ...]

    @property
    def titled(self) -> tuple[SourceFacts, ...]:
        """The sources that the line names; none when they are too many, and it counts them."""
        return self.sources if len(self.sources) <= MOST_TITLES else ()

    @property
    def updates(self) -> tuple[datetime.date, ...]:
        """The first and the last date of update, for sources that the line counts.

        Empty when a source has no date: the two would then speak for a file that they do not date.
        """
        dates = [source.last_update for source in self.sources if source.last_update]
        if self.titled or len(dates) < len(self.sources):
            return ()
        return min(dates), max(dates)


@dataclass(frozen=True)
class SourcesNote:
    """The block « Sources et méthode » of a page.

    Attributes:
        sources: Each source of the marts of the page once, in the order of producer then id.
        method: The method page that the block links.
        about_path: The path of the method section of « À propos des données », from the build.
    """

    sources: tuple[SourceFacts, ...]
    method: MethodPage
    about_path: str

    @property
    def method_url(self) -> str:
        """The address of the method page."""
        return f"{DOCS_URL}{self.method.stem}.html"

    @property
    def catalogue_url(self) -> str:
        """The address of the data catalogue, which lists each source."""
        return CATALOGUE_URL

    @property
    def english_texts(self) -> tuple[str, ...]:
        """What the block shows in English, as French nouns, each kind once, in a fixed order."""
        kinds = (
            ("titres", any(source.title_english for source in self.sources)),
            ("noms de licences", any(source.licence_english for source in self.sources)),
            ("avis demandés par la licence", any(source.notice for source in self.sources)),
            ("avis de non-responsabilité", any(source.disclaimer for source in self.sources)),
            ("notes de modification", any(source.changes for source in self.sources)),
        )
        return tuple(name for name, shown in kinds if shown)

    def file_of(self, source_id: str) -> SourceFile:
        """Return the link to the files of a source of the page (`web.model.SourceLink`).

        Raises:
            SourceError: If the page does not credit the source, or the source has no name.
        """
        facts = next((source for source in self.sources if source.id == source_id), None)
        if facts is None:
            raise SourceError(
                f"a page links the source {source_id!r}, which none of its marts credits"
            )
        name = file_name(source_id)
        if name is None:
            raise SourceError(
                f"a page links the source {source_id!r}, which has no name: add it to FILE_NAMES "
                "in web/source_names.py"
            )
        return SourceFile(name, facts.page_url)

    @property
    def producers(self) -> tuple[ProducerLine, ...]:
        """The sources by producer, for the short list that stays visible."""
        by_producer: dict[str, list[SourceFacts]] = {}
        for source in self.sources:
            by_producer.setdefault(source.producer, []).append(source)
        return tuple(ProducerLine(name, tuple(found)) for name, found in by_producer.items())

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
        raise _mart_error(mart, str(error)) from error
    if source.producer not in PRODUCERS:
        raise _mart_error(
            mart,
            f"the producer {source.producer!r} of the source {source.id!r} has no French name: "
            "add it to PRODUCERS in web/source_names.py",
        )
    licence = LICENCES.get(source.licence.name)
    if declared and licence is None:
        raise _mart_error(
            mart,
            f"the licence {source.licence.name!r} of the source {source.id!r} has no French name: "
            "add it to LICENCES in web/source_names.py",
        )
    update = source.last_update
    if not declared and update is None:
        raise _mart_error(
            mart,
            f"the source {source.id!r} declares no licence and no date of last update, "
            "which its reuse asks for",
        )
    if duties.change_note and not changes:
        raise _mart_error(
            mart,
            f"the source {source.id!r} is under a licence that asks for the changes to be "
            "indicated, and the mart declares none for it",
        )
    return SourceFacts(
        id=source.id,
        producer=PRODUCERS[source.producer],
        title=source.title,
        page_url=source_page(source),
        licence=licence.label if licence else NO_LICENCE_LABEL,
        licence_url=licence.url if licence else None,
        licence_english=licence.english if licence else False,
        title_english=source.id in ENGLISH_TITLES,
        cc_by=cc_by,
        notice=source.licence.notice if cc_by else None,
        changes=tuple(changes) if duties.change_note else (),
        disclaimer=duties.disclaimer,
        last_update=update.date if update is not None and not declared else None,
        last_update_url=update.url if update is not None and not declared else None,
    )


def sources_note(
    marts: Marts, manifest: Mapping[str, Source], method: MethodPage, about_path: str
) -> SourcesNote | None:
    """Return the block of a page, or None when none of its marts is published.

    Args:
        marts: The marts of the page, with None for a mart that is not published yet.
        manifest: The sources by id (`core.sources.manifest.load_manifest`).
        method: The method page that the block links (`Page.method`).
        about_path: The path of the method section of « À propos des données ».

    Raises:
        SourceError: If a published mart has no source id, or one that the manifest does not hold,
            or a source has a licence that the card does not record or that the site does not
            name, a producer with no French name, no declared licence and no date of last update,
            or a licence that asks for the changes and no change note in the marts. The message
            names the mart and the source id.
    """
    published = [mart for mart in marts.values() if mart is not None]
    changes: dict[str, list[str]] = {}
    for mart in published:
        if not mart.metadata.source_ids:
            raise _mart_error(mart, "its metadata holds no source id")
        for source_id in mart.metadata.source_ids:
            if source_id not in manifest:
                raise _mart_error(mart, f"the source {source_id!r} is not in the manifest")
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
    return SourcesNote(tuple(ordered), method, about_path)
