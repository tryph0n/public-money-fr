"""The folders of a project: what the home page and the end of each page show of its pages.

A folder shows the question of its page, a link to it, and the summary that the page gives in its
content (`Content.summary`): its answer, with one to three small drawings or a list of counts. The
pages and their order come from the list of the project, so a page added there has its folder, and
its place after another page, with no other change.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from web.exhibits import exhibits_of
from web.model import Chart, Content, Page, PageLink, Project, SmallChart, Summary, Table


@dataclass(frozen=True)
class Folder:
    """The folder of one page of a project.

    Attributes:
        page: The page that it opens.
        number: Its number, the one of its tab.
        above: The colour key of the folder over it, which shows at each side of its tab; None on
            the desk.
        summary: What the page tells before a reader opens it; None shows the question alone.
        table: The link to the table of the drawings, on the page.
    """

    page: Page
    number: int
    above: str | None = None
    summary: Summary | None = None
    table: PageLink | None = None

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
    exhibit = summary.exhibit if summary else None
    return Folder(
        page,
        project.pages.index(page) + 1,
        above,
        summary,
        _table_link(page, content, exhibit) if exhibit else None,
    )


def _table_link(page: Page, content: Content, exhibit: Chart | Table) -> PageLink:
    """Return the link to the table of an exhibit, with the years that its rows are named by.

    Raises:
        ValueError: If the exhibit is not on the page.
    """
    try:
        box = exhibits_of(content).table_box(exhibit)
    except ValueError as error:
        raise ValueError(f"the summary of {page.path!r}: {error}") from error
    table = exhibit.table if isinstance(exhibit, Chart) else exhibit
    years = [int(row.name) for row in table.rows if row.name.isdecimal()] if table else []
    when = f" de {min(years)} à {max(years)}" if len(set(years)) > 1 else ""
    return PageLink(f"Voir le tableau{when}", f"{page.path}#{box}")
