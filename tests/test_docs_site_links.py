"""The pages of the site that the README and the overview of project 2 name and link."""

import re

import pytest

from tests.test_import_boundaries import ROOT
from web.catalog import SITE
from web.model import MenuGroup

LINK = re.compile(r"\[« ([^\]]+) »\]\(https://tryph0n\.github\.io/public-money-fr/([^)]+)\)")


@pytest.mark.parametrize("file", ["README.md", "docs/public_finance.md"])
def test_a_file_links_each_page_of_project_2_with_its_title_and_no_page_that_does_not_exist(
    file: str,
) -> None:
    links = {(path, title) for title, path in LINK.findall((ROOT / file).read_text("utf-8"))}
    [project_2] = [entry for entry in SITE.menu if isinstance(entry, MenuGroup)]
    assert links >= {(page.path, page.title) for page in project_2.pages}
    assert links <= {(page.path, page.title) for page in SITE.pages}
