"""A page as data: what it is, the marts it reads, its content. No HTML, no file, no network."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    # For the annotations only: the module of `Mart` loads pandas, which a page with no mart
    # does not need.
    from core.publish.mart import Mart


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
class Content:
    """What a page shows under its first-level heading.

    Attributes:
        blocks: The content before the first section.
        sections: The sections, each with its heading.
        closing: The content after the last section.
    """

    blocks: tuple[Block, ...] = ()
    sections: tuple[Section, ...] = ()
    closing: tuple[Block, ...] = ()


@dataclass(frozen=True)
class MartRef:
    """A mart that a page reads.

    Attributes:
        dataset: Name of the dataset, one of `core.publish.hub.DATASET_NAMES`.
        table: Name of the table.
        columns: Each column that the page reads. The page gets these columns and no other, so a
            column that is missing here fails on the first build and not only after a change of
            the published file.
    """

    dataset: str
    table: str
    columns: tuple[str, ...]


type Marts = Mapping[MartRef, Mart | None]
"""The marts of a page by their reference; None for a mart that is not published yet."""


class PageFunction(Protocol):
    """The function of a page module that makes the content of the page."""

    def __call__(self, marts: Marts, /) -> Content:
        """Return the content of the page.

        A page names its marts in `Page.marts`, one `MartRef` for each: the dataset, the table
        and the columns that the page reads. The build (`web.build`) reads them and calls this
        function with them, so a page never calls the loader. A page that reads no mart names
        none and gets an empty mapping.

        A part of the page that reads marts takes its blocks from `web.marts.mart_blocks`, which
        writes the message of a mart that is not published yet in place of that part only.

        Args:
            marts: The marts that the page names. Its parts share the rows of a mart, so none
                changes them in place.
        """


@dataclass(frozen=True)
class Page:
    """One page of the site.

    The menu and the home page read the path, the label and the title without the marts.

    Attributes:
        path: File name of the page, in ASCII, for example `index.html`.
        menu_label: Text of the page in the menu.
        title: Text of the `<title>` element.
        content: The function that makes the content of the page from its marts.
        marts: The marts that the page reads.
        heading: Text of the first-level heading (the title when `None`).
    """

    path: str
    menu_label: str
    title: str
    content: PageFunction
    marts: tuple[MartRef, ...] = ()
    heading: str | None = None
