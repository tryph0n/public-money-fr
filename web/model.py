"""The site and its pages as data: what a page is, the marts it reads, its content, the menu.

No HTML, no file, no network.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from core.publish.mart import Mart

SITE_NAME = "Argent public"
"""The name of the site: the title of the home page, the end of the other titles, the wordmark and
the footer."""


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


@dataclass(frozen=True)
class Option:
    """One choice of a control: the value that the charts and the tables read, and its text."""

    value: str | float
    text: str


@dataclass(frozen=True)
class Select:
    """A filter control of a page: a list with one choice.

    The control stands on its own in the page, not in a chart, so a table, a download and a chart
    drawn by another tool read it too: by its element, on the `input` event.

    Attributes:
        name: Name of the control and of the chart parameter that reads it, an ASCII identifier.
        label: Text of the label.
        options: The choices, all with a number or all with a text as their value.
        chosen: The value chosen when the page opens.
    """

    name: str
    label: str
    options: tuple[Option, ...]
    chosen: str | float

    def __post_init__(self) -> None:
        if not (self.name.isascii() and self.name.isidentifier()):
            raise ValueError(f"control {self.name!r}: Vega needs an ASCII identifier as the name")
        values = [option.value for option in self.options]
        if self.chosen not in values:
            raise ValueError(f"control {self.name}: {self.chosen!r} is not one of its options")
        if len({isinstance(value, str) for value in values}) > 1:
            raise ValueError(f"control {self.name}: its values mix texts and numbers")

    @property
    def element_id(self) -> str:
        """The id of the HTML element of the control."""
        return f"filtre-{self.name}"

    @property
    def is_numeric(self) -> bool:
        """Whether the values are numbers, which the HTML element gives back as texts."""
        return not isinstance(self.chosen, str)


@dataclass(frozen=True)
class Chart:
    """A chart with its title and its controls, made by `web.charts.chart`.

    Attributes:
        title: Text of the caption.
        spec: The spec, as the JSON object that vega-embed draws.
        options: The options of vega-embed.
        texts: The French form of each string of the spec that is not in French typography. The
            page shows it in place of the string, which stays the key of the rows.
        controls: The controls that the chart reads.
    """

    title: str
    spec: Mapping[str, Any]
    options: Mapping[str, Any]
    texts: Mapping[str, str]
    controls: tuple[Select, ...] = ()


Block = Paragraph | Question | LinkLine | Chart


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
            marts: The marts that the page names.
        """


@dataclass(frozen=True)
class Page:
    """One page of the site.

    The menu and the home page read the path and the title without the marts.

    Attributes:
        path: File name of the page, in ASCII, for example `index.html`.
        title: The name of the page: its text in the menu, in the links of the other pages and in
            the `<title>` element, so a page has no name that the site does not show.
        content: The function that makes the content of the page from its marts.
        marts: The marts that the page reads.
        heading: Text of the first-level heading (the title when `None`).
    """

    path: str
    title: str
    content: PageFunction
    marts: tuple[MartRef, ...] = ()
    heading: str | None = None


@dataclass(frozen=True)
class MenuGroup:
    """Pages that the menu shows under one heading, in a list that the reader opens."""

    heading: str
    pages: tuple[Page, ...]


@dataclass(frozen=True)
class Site:
    """The pages of the site and their place in the menu.

    Attributes:
        home: The home page, which the site name links on each page. The menu leaves it out.
        menu: The entries of the menu in order: a page, or a group of pages under a heading.
    """

    home: Page
    menu: tuple[Page | MenuGroup, ...]

    @property
    def pages(self) -> tuple[Page, ...]:
        """The home page, then each page of the menu in the order of the menu."""
        in_menu = (
            page
            for entry in self.menu
            for page in (entry.pages if isinstance(entry, MenuGroup) else (entry,))
        )
        return (self.home, *in_menu)
