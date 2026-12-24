"""The content of a page as data: no HTML, no file, no network."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Link:
    """A link to another site: `url` is absolute (`https://...`)."""

    text: str
    url: str


@dataclass(frozen=True)
class PageLink:
    """A link to a page of the site, by its path (for example `index.html`)."""

    text: str
    path: str


@dataclass(frozen=True)
class Code:
    """A short text set in code type, such as the name of a dataset."""

    text: str


@dataclass(frozen=True, init=False)
class Paragraph:
    """A paragraph made of plain text and links, in reading order."""

    parts: tuple[str | Code | Link | PageLink, ...]

    def __init__(self, *parts: str | Code | Link | PageLink) -> None:
        object.__setattr__(self, "parts", parts)


@dataclass(frozen=True, init=False)
class Note(Paragraph):
    """A paragraph that sets a remark apart (a page under construction, for example)."""


@dataclass(frozen=True)
class LinkLine:
    """A line that holds one link and nothing else."""

    link: Link


Block = Paragraph | Note | LinkLine


@dataclass(frozen=True)
class Section:
    heading: str
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Page:
    """One page of the site.

    Attributes:
        path: File name of the page, in ASCII, for example `index.html`.
        menu_label: Text of the page in the menu.
        title: Text of the `<title>` element.
        heading: Text of the first-level heading (the title when `None`).
        blocks: The content before the first section.
        sections: The sections, each with its heading.
        closing: The content after the last section.
    """

    path: str
    menu_label: str
    title: str
    blocks: tuple[Block, ...] = ()
    sections: tuple[Section, ...] = ()
    closing: tuple[Block, ...] = ()
    heading: str | None = None
