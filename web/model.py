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


@dataclass(frozen=True)
class Strong:
    """A short text set in bold, such as the state of a page."""

    text: str


Inline = str | Code | Link | PageLink | Strong


@dataclass(frozen=True, init=False)
class Paragraph:
    """A paragraph made of plain text, links and bold text, in reading order."""

    parts: tuple[Inline, ...]

    def __init__(self, *parts: Inline) -> None:
        object.__setattr__(self, "parts", parts)


@dataclass(frozen=True)
class Question:
    """The question that a project answers, set in the serif larger than the body."""

    text: str


@dataclass(frozen=True)
class LinkLine:
    """A line that holds one link and nothing else."""

    link: Link


Block = Paragraph | Question | LinkLine


@dataclass(frozen=True)
class Section:
    """A part of a page under its own heading.

    Attributes:
        heading: Text of the second-level heading.
        blocks: The content of the section.
        path: File name of the page that the heading links to, when it has one.
    """

    heading: str
    blocks: tuple[Block, ...]
    path: str | None = None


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
