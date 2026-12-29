"""The opening of a data page: the ids of its sections and the contents that the site makes of them.

A page gives its question, its key points, its key figures and its facts as fields of its content
(`web.model`); their place is a rule of the layout, the same on each data page, set by the template
and the style sheet. The contents are never written by a page: they are the headings of its
sections, and each section gets an id made from its heading.
"""

import re
import unicodedata
from dataclasses import dataclass

from web.exhibits import Exhibits, blocks_of, sentences
from web.model import BeforeComparing, Chart, Content, Fold, SectionLink, Table

SOURCES_ID = "sources"
SOURCES_HEADING = "Sources et méthode"
"""The id and the heading of the block that the build adds at the end of a page with marts."""

RESERVED_IDS = frozenset(
    {
        "contenu",
        "points",
        "chiffres",
        "sommaire",
        "avant-de-comparer",
        SOURCES_ID,
        "sources-titre",
    }
)
"""The ids that the layout sets itself, which no section and no fold takes."""

NEXT_FOLDER_ID = "pour-aller-plus-loin"
"""The id of the folder of the next page, which took the place of the section « Pour aller plus
loin ». A page whose section or fold has this id keeps it there (`next_folder_id`)."""


@dataclass(frozen=True)
class Opening:
    """What the top of a data page shows.

    Attributes:
        lead: Whether there are key points or key figures.
        contents: The id and the heading of each section, which the contents list; empty when the
            page is not in a project, or has fewer than two sections.
    """

    lead: bool
    contents: tuple[tuple[str, str], ...]


def section_id(heading: str) -> str:
    """Return an ASCII id made from a heading: « Dépenses de l’État » gives `depenses-de-l-etat`.

    Raises:
        ValueError: If no ASCII letter or digit is left once the accents are taken off.
    """
    decomposed = unicodedata.normalize(
        "NFKD", heading.lower().replace("œ", "oe").replace("æ", "ae")
    )
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if not slug:
        raise ValueError(f"the heading {heading!r} gives no id: it holds no ASCII letter or digit")
    return slug


def section_ids(content: Content, exhibits: Exhibits) -> tuple[str, ...]:
    """Return the id of each section of the page, in order.

    Raises:
        ValueError: If two sections or folds have one id, or an id is one that the page already has
            (the id of an exhibit, of its caption, of a control of a chart or of a part of the
            layout), the page has the block « Avant de comparer » twice, or a `SectionLink`
            names a section that is not on the page.
    """
    if sum(isinstance(block, BeforeComparing) for block in blocks_of(content)) > 1:
        raise ValueError("the page has the block « Avant de comparer » twice")
    taken = {*RESERVED_IDS}
    every: list[Chart | Table] = [*exhibits.charts, *exhibits.tables]
    for exhibit in every:
        anchor = exhibits.anchor(exhibit)
        taken |= {anchor, f"legende-{anchor}", f"legende-{anchor}-tableau", f"valeurs-{anchor}"}
    taken |= {control.element_id for chart in exhibits.charts for control in chart.controls}
    named = [
        *((f"section {each.heading!r}", section_id(each.heading)) for each in content.sections),
        *((f"fold {fold.line!r}", found) for fold, found in _fold_ids(content)),
    ]
    for name, found in named:
        if found in taken:
            raise ValueError(f"the {name} has the id {found!r}, which is not new")
        taken.add(found)
    for part in sentences(content):
        if isinstance(part, SectionLink) and part.section not in content.sections:
            raise ValueError(
                f"the page links to the section {part.section.heading!r}, which is not on the page"
            )
    return tuple(section_id(section.heading) for section in content.sections)


def next_folder_id(content: Content, ids: tuple[str, ...]) -> str | None:
    """Return the id of the folder of the next page, or None when the page uses it elsewhere.

    Args:
        content: What the page shows.
        ids: The ids of its sections (`section_ids`).
    """
    used = {*ids, *(found for _, found in _fold_ids(content))}
    return None if NEXT_FOLDER_ID in used else NEXT_FOLDER_ID


def _fold_ids(content: Content) -> list[tuple[Fold, str]]:
    """Return each fold of the page that has an id, with its id."""
    return [
        (block, block.id)
        for block in blocks_of(content)
        if isinstance(block, Fold) and block.id is not None
    ]


def opening_of(
    content: Content, ids: tuple[str, ...], *, in_project: bool, has_sources: bool
) -> Opening:
    """Return the opening of a page: what its top shows, and the contents made from its sections.

    The block « Sources et méthode » is a section of the page, so the contents end with it when the
    page has one.
    """
    headings = [section.heading for section in content.sections]
    contents = tuple(zip(ids, headings, strict=True)) if in_project and len(ids) > 1 else ()
    if contents and has_sources:
        contents += ((SOURCES_ID, SOURCES_HEADING),)
    return Opening(bool(content.key_points or content.key_figures), contents)
