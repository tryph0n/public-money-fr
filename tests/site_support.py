"""What the tests of the built site share: the list of its pages and the reader of a page.

The built site itself is the fixture `site` of `tests/conftest.py`.
"""

import dataclasses
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from web.model import (
    Block,
    Break,
    Chart,
    Column,
    Content,
    MartRef,
    MethodPage,
    Page,
    PageFunction,
    Project,
    Reading,
    Row,
    Site,
    Table,
)
from web.page_weight import is_built_relative_path
from web.small_chart import small_bars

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


DRAWING = small_bars(
    [(2022, 1.0), (2023, 2.0)],
    "spending",
    "Dépensé",
    unit="Md€",
    system="comptabilité budgétaire de l’État",
    broken=Break(2023),
)
"""A small drawing with a break, as the summary of a page holds it."""


def page_of(name: str, content: PageFunction = lambda _: Content(), *marts: MartRef) -> Page:
    """Return a page of a project, whose folder has the colour `name`."""
    return Page(
        f"{name}.html",
        name,
        content,
        marts,
        heading=f"Question {name} ?",
        method=MethodPage.COMMON_RULES,
        folder=name,
    )


def site_of(*pages: Page) -> Site:
    """Return a site with a home page and one project, which holds `pages`."""
    return Site(Page("index.html", "Accueil", lambda _: Content()), (Project("Essai", pages),))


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
"""The table that `completed` gives a chart that has none."""


def default_readings(chart: Chart) -> tuple[Reading, ...]:
    """Return one reading, or one for each option of the first control of the chart."""
    said = "De 120,5 M€ en 2023 à 200,0 M€ en 2024."
    if not chart.controls:
        return (Reading(said),)
    first = chart.controls[0]
    return tuple(Reading(said, keys={first.name: option.value}) for option in first.options)


def complete(chart: Chart, file: str = "") -> Chart:
    """Return the chart with each part that the build asks for: those of the chart, or a default."""
    return dataclasses.replace(
        chart,
        table=chart.table or CHART_TABLE,
        system=chart.system or "comptabilité budgétaire de l’État",
        sources=chart.sources or ("Insee",),
        readings=chart.readings or default_readings(chart),
        file=chart.file or file,
    )


def completed(content: Content) -> Content:
    """Return the content of a page where no chart lacks a part (`complete`).

    The build refuses a chart with no table, no source, no accounting system or no reading
    (`web.exhibits`), and most tests of charts are about the drawing, so they build their pages
    through this. A chart that names no file takes the first one of the page.
    """
    file = content.downloads[0].name if content.downloads else ""

    def give(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
        return tuple(complete(b, file) if isinstance(b, Chart) else b for b in blocks)

    return dataclasses.replace(
        content,
        blocks=give(content.blocks),
        sections=tuple(dataclasses.replace(s, blocks=give(s.blocks)) for s in content.sections),
        closing=give(content.closing),
    )
