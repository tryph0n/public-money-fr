import dataclasses
import ipaddress
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from core.publish import card_check, publisher
from core.publish.dataset_text import DATASET_TEXTS
from core.publish.reader import MARTS_DIR_ENV

if TYPE_CHECKING:
    from playwright.sync_api import Browser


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
    from projects.public_finance import three_way
    from tests.budget_flows_marts_support import publish as publish_flows
    from tests.commitment_marts_support import publish as publish_commitments
    from tests.debt_arithmetic_marts_support import publish as publish_debt_arithmetic
    from tests.general_government_support import write_fixture_mart
    from tests.growth_forecasts_marts_support import publish as publish_growth_forecasts
    from tests.highlights_marts_support import publish as publish_highlights
    from tests.revenue_marts_support import publish
    from tests.state_stock_marts_support import publish as publish_state_stock
    from tests.three_way_marts_support import publish as publish_three_way
    from tests.voted_executed_support import publish as publish_spending

    publish(folder)
    publish_state_stock(folder)
    source = "situations-mensuelles-budgetaires-series-longues"
    publish_three_way(folder, {three_way.TABLE}, source_id=source)
    publish_flows(folder, source_id=source)
    publish_spending(folder, source_id=source)
    write_fixture_mart(folder)
    publish_debt_arithmetic(folder)
    publish_commitments(folder)
    publish_growth_forecasts(folder)
    publish_highlights(folder)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(MARTS_DIR_ENV, str(folder))
        yield


@pytest.fixture(scope="session")
def site(tmp_path_factory: pytest.TempPathFactory, fixture_marts: None) -> Path:
    """The site that `web.build` writes from the fixture marts: one build for the run."""
    from web.build import main

    folder = tmp_path_factory.mktemp("site")
    assert main([str(folder)]) == 0
    return folder


def refuse_another_machine(host: str | None) -> None:
    """Fail the test unless the host is this machine.

    `pytest.fail` raises an exception that is not an `Exception`, so the code under test cannot
    catch it with its own network errors and go on.
    """
    if host is None or host == "localhost":
        return
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback:
        pytest.fail(
            f"connection to {host!r}: the tests run with the network blocked (`no_network` in "
            "tests/conftest.py). A page of the site reads no network: it names its marts in "
            "`Page.marts`, and the build gives it their rows"
        )


def no_network(config: pytest.Config) -> None:
    """Fail a test that reaches another machine, for example through a page that the build calls.

    It covers the whole run, for the reason that `fixture_marts` gives. It starts before pytest
    imports the test modules, because they import the pages, and a page can open a connection at
    its import; a fixture would start after that. The modules that this file imports load before the
    block, so it must not import `web`.

    Three calls are guarded: `connect` and `connect_ex` of a socket, through which every client
    written in Python passes (TLS and `asyncio` included), and `getaddrinfo`, because the lookup of
    a name already sends a request, and comes first, so the message names the host and not its
    address.

    The loopback addresses stay open, because tests start a server on 127.0.0.1 and read it.

    Not covered: another process (a browser, `curl`), a library that opens its sockets outside
    Python (Arrow, `hf_xet`), a proxy that listens on this machine, a lookup by
    `socket.gethostbyname`, a datagram (`sendto`), and code that hides the failure with a bare
    `except` or `except BaseException`, does not read the result of a thread pool or of an
    `asyncio` task, or leaves a thread that ends after the last test.
    """
    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host: str | None, *args: Any, **kwargs: Any) -> Any:
        refuse_another_machine(host)
        return real_getaddrinfo(host, *args, **kwargs)

    def guard(real: Callable[..., Any]) -> Callable[..., Any]:
        def connect(self: socket.socket, address: Any) -> Any:
            if self.family in (socket.AF_INET, socket.AF_INET6):
                refuse_another_machine(address[0])
            return real(self, address)

        return connect

    patch = pytest.MonkeyPatch()
    config.add_cleanup(patch.undo)
    patch.setattr(socket, "getaddrinfo", getaddrinfo)
    patch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    patch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))


def pytest_configure(config: pytest.Config) -> None:
    no_network(config)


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


BROWSER_FIXTURES = frozenset({"browser"})


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Give the marker `browser` to each test that asks for a browser.

    A test author does not add it, so `-m 'not browser'` leaves out every test that needs a browser
    (the job `test` of `data-refresh` installs none), also one that a later ticket adds.
    """
    for item in items:
        if BROWSER_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.browser)


@pytest.fixture(scope="session")
def browser() -> "Iterator[Browser]":
    """One headless Chromium for the run: each test opens its own context in it."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()
