import dataclasses

import pytest

from core.publish import card_check, publisher
from core.publish.dataset_text import DATASET_TEXTS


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
