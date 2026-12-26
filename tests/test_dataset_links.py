import re
from pathlib import Path

import pytest

from core.publish.hub import dataset_url, files_url, repo_id
from core.tables.build import load_builders
from web.model import Code, LinkLine, Paragraph
from web.pages.a_propos_des_donnees import PAGE

ROOT = Path(__file__).resolve().parents[1]
DATASETS = sorted({builder.dataset for builder in load_builders()})


def readme_links_section() -> str:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"^## Links\n(.*?)(?=^## )", text, re.DOTALL | re.MULTILINE)
    assert match is not None
    return match.group(1)


def links_in(text: str) -> set[str]:
    return set(re.findall(r"https://huggingface\.co/datasets/[\w-]+/[\w-]+", text))


@pytest.mark.parametrize("dataset", DATASETS)
def test_readme_section_links_has_the_hub_page_of_each_dataset_that_a_builder_writes(
    dataset: str,
) -> None:
    assert dataset_url(repo_id(dataset)) in links_in(readme_links_section())


@pytest.mark.parametrize("dataset", DATASETS)
def test_docs_index_links_the_hub_page_of_each_dataset_that_a_builder_writes(
    dataset: str,
) -> None:
    text = (ROOT / "docs/index.md").read_text(encoding="utf-8")
    assert dataset_url(repo_id(dataset)) in links_in(text)


@pytest.mark.parametrize("dataset", DATASETS)
def test_site_page_names_and_links_the_file_list_of_each_dataset_that_a_builder_writes(
    dataset: str,
) -> None:
    blocks = PAGE.content({}).blocks
    urls = {block.link.url for block in blocks if isinstance(block, LinkLine)}
    named = {
        part.text
        for block in blocks
        if isinstance(block, Paragraph)
        for part in block.parts
        if isinstance(part, Code)
    }
    assert files_url(repo_id(dataset)) in urls
    assert repo_id(dataset) in named
