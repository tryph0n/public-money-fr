import dataclasses
from collections.abc import Iterator

import pytest

from core.publish import card_check, publisher
from core.publish.dataset_text import DATASET_TEXTS
from core.publish.reader import MARTS_DIR_ENV


@pytest.fixture(scope="session", autouse=True)
def fixture_marts(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Make every test read the marts of the site from a local folder, never from the Hub.

    It covers the whole run, because a test module builds the site once in a fixture of its own
    scope, and a new one that forgot the setting would read the Hub without notice.

    Each mart that a page of the site names needs its file here, at `<dataset>/<table>.parquet`,
    written by `write_table`, which checks the schema. The tests then run the function of each part
    of the page, which the build does not call while a mart is not published.
    `tests/test_page_marts.py` fails when a file is missing.
    """
    folder = tmp_path_factory.mktemp("marts")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder))
        yield


def refuse_check(repo_id: str, content: str) -> None:
    raise AssertionError("a request was sent to the Hub card check")


def refuse_session() -> object:
    raise AssertionError("a request was sent to the Hub")


def accept_check(repo_id: str, content: str) -> None:
    return None


@pytest.fixture(autouse=True)
def no_hub_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make a test that reaches the Hub card check without saying so fail, not send a request."""
    monkeypatch.setattr(publisher, "check_card", refuse_check)
    monkeypatch.setattr(card_check, "get_session", refuse_session)


@pytest.fixture
def hub_check_accepts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(publisher, "check_card", accept_check)


def refuse_hub_client() -> object:
    raise AssertionError("a Hub client was built")


@pytest.fixture
def no_hub_client(monkeypatch: pytest.MonkeyPatch, hub_check_accepts: None) -> None:
    """Accept the card check, fail when a test builds a Hub client, and give a token."""
    monkeypatch.setattr(publisher, "HfApi", refuse_hub_client)
    monkeypatch.setenv("HF_TOKEN", "test")


@pytest.fixture
def test_tables_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give `core` a default table that the test tables hold, for tests that publish them."""
    core = dataclasses.replace(DATASET_TEXTS["core"], default_table="macro_fr")
    monkeypatch.setitem(DATASET_TEXTS, "core", core)
