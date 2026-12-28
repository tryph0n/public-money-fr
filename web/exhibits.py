"""The exhibits of a page: its charts and the tables that stand alone, numbered in reading order.

A report cites its exhibits by number, and a number written by hand goes false when an exhibit is
added above it. So a page never writes a number or an id: it puts a `Cite` of the block in a
paragraph, a key point or the sentence of a key figure, and this module gives the number
(« Graphique 2 », « Tableau 1 ») and the id (`graphique-2`) that the writer sets on the exhibit and
on the link. The table of a chart is a part of the exhibit of the chart and has no number of
its own.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from web.model import (
    Block,
    Chart,
    Cite,
    Content,
    Entries,
    Fold,
    Inline,
    JsOnly,
    Paragraph,
    Table,
)
from web.typography import NO_BREAK_SPACE

KINDS = ((Chart, "Graphique"), (Table, "Tableau"))


def blocks_of(content: Content) -> list[Block]:
    """Return the blocks of a page in reading order: before the sections, in them, then after."""
    in_sections = [block for section in content.sections for block in section.blocks]
    return [*content.blocks, *in_sections, *content.closing]


@dataclass(frozen=True)
class Exhibits:
    """The numbered exhibits of one page.

    Attributes:
        charts: The charts in reading order.
        tables: The tables that stand alone, in reading order.
    """

    charts: tuple[Chart, ...]
    tables: tuple[Table, ...]

    def number(self, exhibit: Chart | Table) -> int:
        """Return the number of an exhibit, counted among the exhibits of its kind."""
        exhibits = self.charts if isinstance(exhibit, Chart) else self.tables
        return exhibits.index(exhibit) + 1

    def label(self, exhibit: Chart | Table) -> str:
        """Return « Graphique 2 » or « Tableau 1 », its number kept with its name on one line."""
        name = next(name for kind, name in KINDS if isinstance(exhibit, kind))
        return f"{name}{NO_BREAK_SPACE}{self.number(exhibit)}"

    def anchor(self, exhibit: Chart | Table) -> str:
        """Return the id of an exhibit (`graphique-2`), which a link names after a `#`."""
        return self.label(exhibit).lower().replace(NO_BREAK_SPACE, "-")


def exhibits_of(content: Content) -> Exhibits:
    """Number the exhibits of a page and check the rules that rest on them.

    Raises:
        ValueError: If a chart has no table or one with a caption of its own, a table that stands
            alone has no caption, an exhibit is on the page twice (a citation would not tell which
            one), or a `Cite` names an exhibit that is not on the page.
    """
    blocks = blocks_of(content)
    charts = tuple(block for block in blocks if isinstance(block, Chart))
    tables = tuple(block for block in blocks if isinstance(block, Table))
    every: list[Chart | Table] = [*charts, *tables]
    for place, exhibit in enumerate(every):
        if exhibit in every[:place]:
            raise ValueError(f"the page has {_name(exhibit)} twice")
    for chart in charts:
        if chart.table is None:
            raise ValueError(
                f"the page has {_name(chart)} with no table: the drawing is hidden from screen "
                "readers and absent without JavaScript, so its table gives the values"
            )
        if chart.table.caption is not None:
            raise ValueError(f"the table of {_name(chart)} has a caption: the title is its caption")
    for table in tables:
        if table.caption is None:
            raise ValueError(f"a table that stands alone needs a caption (header {table.header!r})")
    exhibits = Exhibits(charts, tables)
    for part in sentences(content):
        if isinstance(part, Cite) and not _holds(exhibits, part.target):
            raise ValueError(f"the page cites {_name(part.target)}, which is not on the page")
    return exhibits


def sentences(content: Content) -> Iterator[Inline]:
    """Yield each inline part of the page that can hold a citation: paragraphs and key content.

    The parts of a `JsOnly` come out one by one, as if they stood in the paragraph.
    """
    for block in blocks_of(content):
        if isinstance(block, Paragraph):
            yield from _flat(block.parts)
        elif isinstance(block, Entries):
            for entry in block.entries:
                yield from _flat(entry.links.parts)
                yield from _flat(entry.note.parts) if entry.note else ()
        elif isinstance(block, Fold):
            for paragraph in block.paragraphs:
                yield from _flat(paragraph.parts)
    for point in content.key_points:
        yield from _flat(point.parts)
    for figure in content.key_figures:
        yield from _flat(figure.sentence.parts)


def _flat(parts: tuple[Inline, ...]) -> Iterator[Inline]:
    for part in parts:
        if isinstance(part, JsOnly):
            yield from _flat(part.parts)
        else:
            yield part


def _holds(exhibits: Exhibits, target: Chart | Table) -> bool:
    return target in (exhibits.charts if isinstance(target, Chart) else exhibits.tables)


def _name(exhibit: Chart | Table) -> str:
    if isinstance(exhibit, Chart):
        return f"the chart {exhibit.title!r}"
    return f"the table {exhibit.caption or exhibit.header!r}"
