"""The folders of a project: what the home page and the end of each page show of its pages.

A folder shows the question of its page, a link to it, and the summary that the page gives in its
content (`Content.summary`): its answer, with one to three small drawings. The
pages and their order come from the list of the project, so a page added there has its folder, and
its place after another page, with no other change.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from web.exhibits import exhibits_of
from web.model import Chart, Content, Page, PageLink, Project, SmallChart, Summary, Table
from web.typography import list_of


@dataclass(frozen=True)
class Folder:
    """The folder of one page of a project.

    Attributes:
        page: The page that it opens.
        number: Its number, the one of its tab.
        above: The colour key of the folder over it, which shows at each side of its tab; None on
            the desk.
        summary: What the page tells before a reader opens it; None shows the question alone.
        tables: The links to the tables of the drawings, on the page.
    """

    page: Page
    number: int
    above: str | None = None
    summary: Summary | None = None
    tables: tuple[PageLink, ...] = ()

    @property
    def shared_notes(self) -> tuple[str, ...]:
        """The sentences that hold for each drawing, when there are several: written once."""
        drawings = self.summary.drawings if self.summary else ()
        if len(drawings) < 2:
            return ()
        return tuple(note for note in drawings[0].notes if all(note in d.notes for d in drawings))

    def own_notes(self, drawing: SmallChart) -> tuple[str, ...]:
        """Return the sentences that hold for this drawing only."""
        return tuple(note for note in drawing.notes if note not in self.shared_notes)


def folders_of(project: Project, contents: Mapping[str, Content]) -> list[Folder]:
    """Return the folders of the pages of a project, one under the other.

    Args:
        project: The project.
        contents: The content of the pages of the site, by path. A page that it lacks shows its
            question alone.
    """
    above = (None, *(page.folder for page in project.pages))
    return [
        _folder(project, page, contents, over)
        for page, over in zip(project.pages, above, strict=False)
    ]


def next_folder(project: Project, page: Page, contents: Mapping[str, Content]) -> Folder | None:
    """Return the folder of the page after this one, the first after the last.

    A project of one page has no next page.
    """
    after = project.pages[(project.pages.index(page) + 1) % len(project.pages)]
    return None if after is page else _folder(project, after, contents)


def _folder(
    project: Project, page: Page, contents: Mapping[str, Content], above: str | None = None
) -> Folder:
    content = contents.get(page.path, Content())
    summary = content.summary
    return Folder(
        page,
        project.pages.index(page) + 1,
        above,
        summary,
        _table_links(page, content, summary) if summary else (),
    )


def _table_links(page: Page, content: Content, summary: Summary) -> tuple[PageLink, ...]:
    """Return a link to each table of the exhibits of a summary, once, with the years of its rows.

    One link says « Voir le tableau »; of several, each starts with the names of its drawings, for
    a number (« tableau 2 ») means nothing on another page.

    Raises:
        ValueError: If an exhibit is not on the page.
    """
    if not summary.exhibits:
        return ()
    on_page = exhibits_of(content)
    holders: list[Chart | Table] = []
    holder_of: list[int] = []
    for exhibit in summary.exhibits:
        try:
            holder = on_page.table_holder(exhibit)
        except ValueError as error:
            raise ValueError(f"the summary of {page.path!r}: {error}") from error
        if holder not in holders:
            holders.append(holder)
        holder_of.append(holders.index(holder))
    links = []
    for place, holder in enumerate(holders):
        text = "Voir le tableau"
        if len(holders) > 1:
            pairs = zip(summary.drawings, holder_of, strict=True)
            names = list_of([drawing.name for drawing, at in pairs if at == place])
            text = f"{names} : voir le tableau"
        years = _years(holder)
        when = f" de {min(years)} à {max(years)}" if len(years) > 1 else ""
        links.append(PageLink(f"{text}{when}", f"{page.path}#{on_page.table_box(holder)}"))
    return tuple(links)


def _years(holder: Chart | Table) -> set[int]:
    """Return the years that the rows of the table of an exhibit are named by."""
    table = holder.table if isinstance(holder, Chart) else holder
    return {int(row.name) for row in table.rows if row.name.isdecimal()} if table else set()
