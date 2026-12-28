"""What the README and the overview of project 2 say of the pages of the site."""

import re

import pytest

from core.tables.build import TableRef, load_builders
from tests.test_import_boundaries import ROOT
from web.catalog import SITE
from web.model import MenuGroup

LINK = re.compile(r"\[« ([^\]]+) »\]\(https://tryph0n\.github\.io/public-money-fr/([^)]+)\)")
TABLES_ROW = re.compile(r"^\| « (.+) » \| (`.+`) \| (`.+`) \|$", re.MULTILINE)
READS = {TableRef(builder.dataset, builder.table): builder.reads for builder in load_builders()}


def shared_tables(table: TableRef) -> set[str]:
    """Return the tables of `core` that a table is computed from, itself for a table of `core`."""
    if table.dataset == "core":
        return {table.table}
    return {name for read in READS[table] for name in shared_tables(read)}


@pytest.mark.parametrize("file", ["README.md", "docs/public_finance.md"])
def test_a_file_links_each_page_of_project_2_with_its_title_and_no_page_that_does_not_exist(
    file: str,
) -> None:
    links = {(path, title) for title, path in LINK.findall((ROOT / file).read_text("utf-8"))}
    [project_2] = [entry for entry in SITE.menu if isinstance(entry, MenuGroup)]
    assert links >= {(page.path, page.title) for page in project_2.pages}
    assert links <= {(page.path, page.title) for page in SITE.pages}


def test_the_overview_gives_the_tables_that_each_page_reads_and_the_shared_tables_behind() -> None:
    [project_2] = [entry for entry in SITE.menu if isinstance(entry, MenuGroup)]
    text = (ROOT / "docs/public_finance.md").read_text("utf-8")
    rows = {
        title: (set(re.findall("`(.+?)`", tables)), set(re.findall("`(.+?)`", shared)))
        for title, tables, shared in TABLES_ROW.findall(text)
    }
    assert rows == {
        page.title: (
            {mart.table for mart in page.marts},
            {t for mart in page.marts for t in shared_tables(TableRef(mart.dataset, mart.table))},
        )
        for page in project_2.pages
        if page.marts
    }
