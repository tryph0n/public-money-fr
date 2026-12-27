"""The opening of a data page: the ids of its sections and the contents that the site makes of them.

A page gives its question, its key points, its key figures and its facts as fields of its content
(`web.model`); their place is a rule of the layout, the same on each data page, set by the template
and the style sheet. The contents are never written by a page: they are the headings of its
sections, and each section gets an id made from its heading.
"""

import re
import unicodedata
from dataclasses import dataclass

from web.exhibits import Exhibits, sentences
from web.model import Chart, Content, SectionLink, Table

SOURCES_ID = "sources"
SOURCES_HEADING = "Sources et méthode"
"""The id and the heading of the block that the build adds at the end of a page with marts."""

RESERVED_IDS = frozenset({"contenu", "points", "chiffres", "sommaire", SOURCES_ID, "sources-titre"})
"""The ids that the layout sets itself, which no section takes."""


@dataclass(frozen=True)
class Opening:
    """What the top of a data page shows.

    Attributes:
        lead: Whether there are key points or key figures.
        margin: Whether the margin column has facts or contents.
        contents: The id and the heading of each section, which the contents list; empty when the
            page has no opening, or fewer than two sections.
    """

    lead: bool
    margin: bool
    contents: tuple[tuple[str, str], ...]

    @property
    def shown(self) -> bool:
        """Whether the page has an opening."""
        return self.lead or self.margin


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
        ValueError: If two sections give one id, or an id is one that the page already has (the id
            of an exhibit, of its caption, of a control of a chart or of a part of the layout), or
            a `SectionLink` names a section that is not on the page.
    """
    taken = {*RESERVED_IDS}
    every: list[Chart | Table] = [*exhibits.charts, *exhibits.tables]
    for exhibit in every:
        anchor = exhibits.anchor(exhibit)
        taken |= {anchor, f"legende-{anchor}", f"legende-{anchor}-tableau"}
    taken |= {control.element_id for chart in exhibits.charts for control in chart.controls}
    ids: list[str] = []
    for section in content.sections:
        found = section_id(section.heading)
        if found in taken or found in ids:
            raise ValueError(
                f"the section {section.heading!r} gives the id {found!r}, which is not new"
            )
        ids.append(found)
    for part in sentences(content):
        if isinstance(part, SectionLink) and part.section not in content.sections:
            raise ValueError(
                f"the page links to the section {part.section.heading!r}, which is not on the page"
            )
    return tuple(ids)


def opening_of(content: Content, ids: tuple[str, ...], has_sources: bool = False) -> Opening:
    """Return the opening of a page: what its top shows, and the contents made from its sections.

    The block « Sources et méthode » is a section of the page, so the contents end with it when the
    page has one.
    """
    lead = bool(content.key_points or content.key_figures)
    shown = lead or bool(content.facts)
    headings = [section.heading for section in content.sections]
    contents = tuple(zip(ids, headings, strict=True)) if shown and len(ids) > 1 else ()
    if contents and has_sources:
        contents += ((SOURCES_ID, SOURCES_HEADING),)
    return Opening(lead, bool(content.facts or contents), contents)
