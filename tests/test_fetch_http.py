import gzip
import socket
import ssl
import subprocess
import urllib.request
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from core.fetch.host_limit import HostLimit
from core.fetch.http import (
    EmptyBodyError,
    FetchError,
    HostUnavailableError,
    HttpClient,
    RefusalError,
    _ConnectHandler,
    unpack,
)
from tests.fake_server import Behaviour, FakeServer, body, limited, reset, running_server
from tests.silent_host_support import FakeTime, silence_hosts


@pytest.fixture
def server() -> Iterator[FakeServer]:
    with running_server() as fake:
        yield fake


@pytest.fixture
def self_signed(tmp_path: Path) -> Path:
    """A key and a certificate for 127.0.0.1 that no client trusts, in one file."""
    pem = tmp_path / "server.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1"]
        + ["-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"]
        + ["-keyout", str(pem), "-out", str(pem)],
        check=True,
        capture_output=True,
    )
    return pem


def client(attempts: int = 4) -> HttpClient:
    return HttpClient(max_attempts=attempts, backoff=0, sleep=lambda _: None)


def test_reset_then_success(server: FakeServer) -> None:
    server.serve("/f.csv", [reset, reset, body(b"a;b\n1;2\n")])
    assert client().get(server.url + "/f.csv") == b"a;b\n1;2\n"
    assert server.hits["/f.csv"] == 3


@pytest.mark.parametrize("retry_after", [None, "soon"], ids=["no header", "unreadable header"])
def test_a_503_that_does_not_say_how_long_to_wait_is_retried_after_the_usual_delay(
    server: FakeServer, retry_after: str | None
) -> None:
    delays: list[float] = []
    server.serve("/f.csv", [limited(retry_after, 503), body(b"ok")])
    assert HttpClient(sleep=delays.append).get(server.url + "/f.csv") == b"ok"
    assert delays == [1.0]


def test_backoff_doubles_and_is_capped(server: FakeServer) -> None:
    delays: list[float] = []
    server.serve("/f.csv", reset)
    slow = HttpClient(max_attempts=5, backoff=1.0, max_delay=3.0, sleep=delays.append)
    with pytest.raises(FetchError):
        slow.get(server.url + "/f.csv")
    assert delays == [1.0, 2.0, 3.0, 3.0]


@pytest.mark.parametrize(
    ("addresses", "connect_waits", "message"),
    [
        pytest.param(
            1,
            [10.0, 10.0, 10.0],
            "silent.test: gave up after 3 tries (URLError: <urlopen error timed out>): "
            "https://silent.test/f.csv",
            id="one address: each try gets its timeout",
        ),
        pytest.param(
            3,
            [10.0, 10.0, 10.0, 2.0],
            "silent.test: gave up after 2 tries "
            "(URLError: <urlopen error the time budget of the URL ran out>); "
            "the time budget of the URL ran out: https://silent.test/f.csv",
            id="three addresses: cut at the budget",
        ),
    ],
)
def test_a_host_that_does_not_answer_costs_its_time_budget_whatever_its_addresses(
    monkeypatch: pytest.MonkeyPatch, addresses: int, connect_waits: list[float], message: str
) -> None:
    clock = FakeTime()
    waits = silence_hosts(monkeypatch, clock, addresses)
    http = HttpClient(
        max_attempts=3, timeout=10.0, backoff=1.0, sleep=clock.sleep, clock=clock.monotonic
    )

    with pytest.raises(HostUnavailableError) as error:
        http.get("https://silent.test/f.csv")

    assert waits == connect_waits
    assert clock.now == 33.0
    assert str(error.value) == message


def test_refusal_is_not_retried_and_names_the_host(server: FakeServer) -> None:
    server.serve("/f.csv", body(b"denied", "text/plain", 403))
    with pytest.raises(RefusalError, match="127.0.0.1") as error:
        client().get(server.url + "/f.csv")
    assert "403" in str(error.value)
    assert server.hits["/f.csv"] == 1


@pytest.mark.parametrize(
    ("status", "header", "cause", "reason"),
    [
        pytest.param(
            429,
            "571",
            "HTTP 429, Retry-After: 571; the host limits the rate of requests, so run again later",
            "; the wait passes the time left for this host",
            id="wait that reaches the budget",
        ),
        pytest.param(
            429,
            None,
            "HTTP 429, no Retry-After header; the host limits the rate of requests, "
            "so run again later",
            "",
            id="no header",
        ),
        pytest.param(
            503,
            "571",
            "HTTP 503, Retry-After: 571; the host asks to wait, so run again later",
            "; the wait passes the time left for this host",
            id="503",
        ),
    ],
)
def test_a_host_whose_wait_is_too_long_or_unknown_gets_no_other_request_and_the_errors_say_why(
    server: FakeServer, status: int, header: str | None, cause: str, reason: str
) -> None:
    server.serve("/a.csv", limited(header, status))
    server.serve("/b.csv", body(b"b"))
    clock = FakeTime()
    http = HttpClient(sleep=clock.sleep, clock=clock.monotonic)
    with pytest.raises(HostUnavailableError) as first:
        http.get(server.url + "/a.csv")
    with pytest.raises(HostUnavailableError) as second:
        http.get(server.url + "/b.csv")
    assert str(first.value) == (
        f"127.0.0.1: gave up after 1 try ({cause}){reason}: {server.url}/a.csv"
    )
    assert str(second.value) == (
        f"127.0.0.1: gave up earlier in this run ({cause}), not tried again: {server.url}/b.csv"
    )
    assert first.value.limit == second.value.limit == HostLimit(status, header)
    assert (server.hits["/a.csv"], server.hits["/b.csv"]) == (1, 0)
    assert clock.now == 0


@pytest.mark.parametrize(
    ("status", "retry_after", "wait"),
    [
        pytest.param(429, "570", 570.0, id="longest wait inside the budget"),
        pytest.param(429, "Sun, 06 Nov 1994 08:51:07 GMT", 90.0, id="date"),
        pytest.param(503, "120", 120.0, id="503"),
    ],
)
def test_a_host_that_says_how_long_to_wait_is_asked_again_after_this_time(
    server: FakeServer, status: int, retry_after: str, wait: float
) -> None:
    server.serve("/f.csv", [limited(retry_after, status), body(b"ok")])
    clock = FakeTime()
    http = HttpClient(
        sleep=clock.sleep,
        clock=clock.monotonic,
        now=lambda: datetime(1994, 11, 6, 8, 49, 37, tzinfo=UTC),
    )
    assert http.get(server.url + "/f.csv") == b"ok"
    assert clock.now == wait


def test_a_host_that_asks_for_no_wait_gets_the_usual_tries_and_delays(server: FakeServer) -> None:
    delays: list[float] = []
    server.serve("/f.csv", limited("0"))
    with pytest.raises(HostUnavailableError, match="gave up after 4 tries"):
        HttpClient(max_attempts=4, sleep=delays.append).get(server.url + "/f.csv")
    assert delays == [1.0, 2.0, 4.0]
    assert server.hits["/f.csv"] == 4


def test_the_waits_that_one_host_asks_for_on_several_files_add_up_to_one_time_budget_at_most(
    server: FakeServer,
) -> None:
    server.serve("/a.csv", [limited("300"), body(b"a")])
    server.serve("/b.csv", [limited("270"), body(b"b")])
    server.serve("/c.csv", [limited("1"), body(b"c")])
    server.serve("/d.csv", [limited("1"), body(b"d")])
    clock = FakeTime()
    http = HttpClient(sleep=clock.sleep, clock=clock.monotonic)
    assert http.get(server.url + "/a.csv") == b"a"
    assert http.get(server.url + "/b.csv") == b"b"
    assert http.get(server.url + "/c.csv") == b"c"
    with pytest.raises(HostUnavailableError, match="the wait passes the time left for this host"):
        http.get(server.url + "/d.csv")
    assert clock.now == 571.0
    assert server.hits["/d.csv"] == 1


def test_robot_page_is_a_refusal(server: FakeServer) -> None:
    server.serve("/f.csv", body(b"<html><body>Are you a robot?</body></html>", "text/html"))
    with pytest.raises(RefusalError, match="127.0.0.1"):
        client().get(server.url + "/f.csv")
    assert server.hits["/f.csv"] == 1


def test_robot_page_under_a_data_content_type_is_a_refusal(server: FakeServer) -> None:
    server.serve("/f.csv", body(b"  <!DOCTYPE html><title>wall</title>", "text/csv"))
    with pytest.raises(RefusalError):
        client().get(server.url + "/f.csv")


def test_html_can_be_allowed(server: FakeServer) -> None:
    server.serve("/page", body(b"<html></html>", "text/html"))
    assert client().get(server.url + "/page", allow_html=True) == b"<html></html>"


def test_other_client_error_is_not_retried(server: FakeServer) -> None:
    with pytest.raises(FetchError, match="HTTP 404"):
        client().get(server.url + "/missing")
    assert server.hits["/missing"] == 1


def test_gzip_body_is_unpacked_by_its_first_bytes(server: FakeServer) -> None:
    server.serve("/f.csv", body(b"a;b\n1;2\n", gzipped=True))
    assert client().get(server.url + "/f.csv") == b"a;b\n1;2\n"


def test_zero_byte_body_is_rejected(server: FakeServer) -> None:
    server.serve("/f.csv", body(b""))
    with pytest.raises(EmptyBodyError, match="127.0.0.1"):
        client().get(server.url + "/f.csv")


def test_gzip_of_nothing_is_rejected() -> None:
    with pytest.raises(EmptyBodyError):
        unpack(gzip.compress(b""), "http://example.org/f")


def test_broken_gzip_is_rejected() -> None:
    with pytest.raises(FetchError, match="invalid gzip"):
        unpack(b"\x1f\x8bnot a stream", "http://example.org/f")


@pytest.mark.parametrize("failure", [body(b"oops", "text/plain", 503), reset], ids=["5xx", "reset"])
def test_a_host_that_gave_up_gets_no_other_request_in_the_run(
    server: FakeServer, failure: Behaviour
) -> None:
    server.serve("/a.csv", failure)
    server.serve("/b.csv", body(b"b"))
    other = server.url.replace("127.0.0.1", "localhost")
    http = client(3)
    with pytest.raises(HostUnavailableError, match="gave up after 3 tries") as first:
        http.get(server.url + "/a.csv")
    assert (first.value.host, first.value.url) == ("127.0.0.1", server.url + "/a.csv")
    assert server.hits["/a.csv"] == 3
    with pytest.raises(HostUnavailableError, match="not tried again") as second:
        http.get(server.url + "/b.csv")
    assert (second.value.host, second.value.url) == ("127.0.0.1", server.url + "/b.csv")
    assert server.hits["/b.csv"] == 0
    assert http.get(other + "/b.csv") == b"b"


@pytest.mark.parametrize(
    ("url_of", "answer"),
    [
        (lambda base: base + "/a.csv", body(b"missing", "text/plain", 404)),
        (lambda base: base + "/a.csv", body(b"denied", "text/plain", 403)),
        (lambda base: base + "/a.csv", body(b"<html></html>", "text/html")),
        (lambda base: base + "/a b.csv", body(b"unused")),
        (lambda base: base.replace("http://", "ftps://") + "/a.csv", body(b"unused")),
    ],
    ids=["404", "403", "web-page", "space-in-url", "scheme"],
)
def test_an_answer_that_is_not_a_give_up_leaves_the_host_available(
    server: FakeServer, url_of: Callable[[str], str], answer: Behaviour
) -> None:
    server.serve("/a.csv", answer)
    server.serve("/b.csv", body(b"b"))
    http = client()
    with pytest.raises(FetchError) as error:
        http.get(url_of(server.url))
    assert not isinstance(error.value, HostUnavailableError)
    assert http.get(server.url + "/b.csv") == b"b"


def test_a_certificate_that_fails_the_check_is_not_retried_and_leaves_the_host_available(
    server: FakeServer, self_signed: Path
) -> None:
    server.serve("/b.csv", body(b"b"))
    delays: list[float] = []
    http = HttpClient(max_attempts=4, backoff=1.0, sleep=delays.append)
    with running_server(self_signed) as secure:
        with pytest.raises(FetchError, match="certificate not accepted") as error:
            http.get(secure.url + "/a.csv")
    assert not isinstance(error.value, HostUnavailableError)
    assert delays == []
    assert http.get(server.url + "/b.csv") == b"b"


def test_the_https_connection_gets_the_tls_context_of_the_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = ssl.create_default_context()
    handler = _ConnectHandler(socket.socket, context)
    options: dict[str, Any] = {}

    def do_open(http_class: Any, req: Any, **http_conn_args: Any) -> None:
        options.update(http_conn_args)

    monkeypatch.setattr(handler, "do_open", do_open)
    handler.https_open(urllib.request.Request("https://example.test/"))
    assert options["context"] is context
