"""What the tests of the built site share: the list of its pages and the reader of a page.

The built site itself is the fixture `site` of `tests/conftest.py`.
"""

import dataclasses
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from web.model import Block, Chart, Column, Content, Page, Project, Row, Site, Table
from web.page_weight import is_built_relative_path

EXPECTED_PATHS = [
    "index.html",
    "finances-publiques.html",
    "recettes-et-solde.html",
    "depenses.html",
    "ce-que-l-etat-possede-et-doit.html",
    "administrations-publiques.html",
    "budget-vote.html",
    "budget-execute.html",
    "ecarts-marquants.html",
    "securite.html",
    "election-2027.html",
    "a-propos-des-donnees.html",
]


def project_site(page: Page) -> Site:
    """Return a site whose one page is in a project, so that it has the frame of a data page."""
    held = dataclasses.replace(
        page, heading=page.heading or page.title, folder=page.folder or "overview"
    )
    return Site(held, (Project("Projet", (held,)),))


class PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.text: list[str] = []
        self.prose: list[str] = []
        self.title = ""
        self.headings: list[str] = []
        self.scripts: list[str] = []
        self._stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))
        self._stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._stack:
            while self._stack.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        if self._stack and self._stack[-1] == "script":
            self.scripts.append(data)
        elif "title" in self._stack:
            self.title += data
        elif "head" not in self._stack:
            self.text.append(data)
            if "code" not in self._stack:
                self.prose.append(data)
            if "h2" in self._stack:
                self.headings.append(data)

    def attrs_of(self, tag: str) -> list[dict[str, str | None]]:
        return [attrs for name, attrs in self.tags if name == tag]


def read(site: Path, path: str) -> PageReader:
    reader = PageReader()
    reader.feed((site / path).read_text(encoding="utf-8"))
    return reader


def ids_of(page: PageReader) -> set[str | None]:
    """Return the ids of a page, which a link names after a `#`."""
    return {attrs["id"] for _, attrs in page.tags if "id" in attrs}


def link_problems(folder: Path, path: str) -> list[str]:
    """Return the `a` links of the page at `path` that break the rules of the site."""
    page = read(folder, path)
    ids = ids_of(page)
    problems = []
    for attrs in page.attrs_of("a"):
        href = attrs.get("href") or ""
        if href.startswith("https://"):
            continue
        if href.startswith("#"):
            if href[1:] not in ids:
                problems.append(f"no id for {href}")
            continue
        target, _, fragment = href.partition("#")
        if not is_built_relative_path(folder, target):
            problems.append(f"link to {href}")
        elif fragment and fragment not in ids_of(read(folder, target)):
            problems.append(f"no id for {href}")
    return problems


CHART_TABLE = Table(
    "Année", (Column("Montant (M€)", 1),), (Row("2023", (120.5,)), Row("2024", (Decimal("200"),)))
)
"""The table that `tabled` gives a chart that has none."""


def tabled(content: Content) -> Content:
    """Return the content of a page with `CHART_TABLE` in each chart that has no table.

    The build refuses a chart with no table (`web.exhibits`), and most tests of charts are about
    the drawing, so they build their pages through this and write no table each.
    """

    def give(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
        return tuple(
            dataclasses.replace(block, table=CHART_TABLE)
            if isinstance(block, Chart) and block.table is None
            else block
            for block in blocks
        )

    return dataclasses.replace(
        content,
        blocks=give(content.blocks),
        sections=tuple(dataclasses.replace(s, blocks=give(s.blocks)) for s in content.sections),
        closing=give(content.closing),
    )
