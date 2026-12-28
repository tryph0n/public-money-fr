"""Each page names its marts right, each has a fixture file, and a finance mart has a limit."""

from pathlib import Path

import pytest

from core.publish.reader import MARTS_DIR_ENV
from core.tables.build import load_builders
from core.tables.schemas import SCHEMAS
from web.build import read_marts
from web.catalog import SITE
from web.model import Content, MartRef, Page

COLUMNS = {
    builder.ref: set((builder.schema or SCHEMAS[builder.table]).columns)
    for builder in load_builders()
}


def mart_errors(page: Page) -> list[str]:
    """Say what is wrong with the marts that a page names.

    The build cannot tell these errors from a mart that is not published yet.
    """
    errors = []
    for ref, mart in read_marts(page).items():
        name = f"{ref.dataset}/{ref.table}"
        columns = COLUMNS.get((ref.dataset, ref.table))
        if columns is None:
            errors.append(f"{name}: no builder makes this table")
        elif unknown := sorted(set(ref.columns) - columns):
            errors.append(f"{name}: not in its schema: {', '.join(unknown)}")
        elif mart is None:
            errors.append(f"{name}: add its file to `fixture_marts` (tests/conftest.py)")
    return errors


def test_each_mart_of_the_site_is_a_registered_table_with_a_fixture_mart() -> None:
    assert [error for page in SITE.pages for error in mart_errors(page)] == []


def test_each_mart_of_the_finance_dataset_has_a_size_limit() -> None:
    marts = [builder for builder in load_builders() if builder.dataset == "finance"]
    assert marts != []
    assert [mart.table for mart in marts if mart.max_rows is None] == [], (
        'set `max_rows` in the builder (docs/develop.md, "Size limit of a mart")'
    )


@pytest.mark.parametrize(
    ("ref", "error"),
    [
        pytest.param(
            MartRef("core", "macro_rf", ("year",)),
            "core/macro_rf: no builder makes this table",
            id="table-typo",
        ),
        pytest.param(
            MartRef("core", "macro_fr", ("year", "valeu")),
            "core/macro_fr: not in its schema: valeu",
            id="column-typo",
        ),
        pytest.param(
            MartRef("core", "macro_fr", ("year", "value")),
            "core/macro_fr: add its file to `fixture_marts` (tests/conftest.py)",
            id="no-fixture-mart",
        ),
    ],
)
def test_a_page_that_names_a_wrong_mart_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ref: MartRef, error: str
) -> None:
    monkeypatch.setenv(MARTS_DIR_ENV, str(tmp_path))
    page = Page("essai.html", "Essai", content=lambda marts: Content(), marts=(ref,))

    assert mart_errors(page) == [error]
