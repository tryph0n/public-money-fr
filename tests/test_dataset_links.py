from pathlib import Path

import pytest

from core.publish.hub import dataset_url, repo_id
from core.tables.build import load_builders
from web.model import LinkLine
from web.pages.a_propos_des_donnees import PAGE

ROOT = Path(__file__).resolve().parents[1]
DATASETS = sorted({builder.dataset for builder in load_builders()})


@pytest.mark.parametrize("dataset", DATASETS)
@pytest.mark.parametrize("path", ["README.md", "docs/index.md"])
def test_docs_link_to_the_hub_page_of_each_dataset_that_a_builder_writes(
    dataset: str, path: str
) -> None:
    assert dataset_url(repo_id(dataset)) in (ROOT / path).read_text(encoding="utf-8")


@pytest.mark.parametrize("dataset", DATASETS)
def test_site_page_links_the_file_list_of_each_dataset_that_a_builder_writes(dataset: str) -> None:
    urls = {block.link.url for block in PAGE.blocks if isinstance(block, LinkLine)}
    assert f"{dataset_url(repo_id(dataset))}/tree/main" in urls
