"""HTTP client for the source portals.

A reset connection or a server error is retried with a growing delay. When every try fails, or
when the time budget of the tries runs out, the host is unavailable: the client raises
`HostUnavailableError` and sends no other request to that host for the rest of its life (one
command run), so a host that does not answer costs one series of tries, within a time budget
that holds whatever the number of addresses of the host (see `HttpClient.get`). A host that limits
the rate of requests (HTTP 429) or that asks to wait (HTTP 503 with `Retry-After`) gets another try
after the time that it asks for, when that time is inside the budgets; else it is unavailable too.
A refusal is never retried and never worked around: HTTP 401 or 403, or a web page where a data file
was asked for (a robot wall), stops the run with an error that names the host.
"""

import functools
import gzip
import http.client
import logging
import socket
import ssl
import time
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from core.fetch.host_limit import HostLimit, wait_seconds
from core.parse.decoding import GZIP_MAGIC

logger = logging.getLogger(__name__)

USER_AGENT = "public-money-fr (+https://github.com/tryph0n/public-money-fr)"

#: Status codes of a refusal. A retry cannot change the answer and could worsen it.
REFUSAL_STATUSES = (401, 403)
#: The answers whose `Retry-After` the client follows (RFC 6585, section 4; RFC 9110, section
#: 15.6.4).
WAIT_STATUSES = (http.HTTPStatus.TOO_MANY_REQUESTS, http.HTTPStatus.SERVICE_UNAVAILABLE)

_HTML_STARTS = (b"<!doctype html", b"<html")


class FetchError(Exception):
    """A file could not be fetched or registered."""


class HostUnavailableError(FetchError):
    """A host cannot serve in this run: it did not answer, or it limits the rate or asks to wait.

    Every try failed or their time budget ran out, or the host was unavailable earlier.

    Attributes:
        host: The host name.
        url: The URL that failed, or that was not tried.
        limit: The answer of a host that limits the rate of requests or asks to wait; None if it
            did not answer.
    """

    def __init__(self, message: str, host: str, url: str, limit: HostLimit | None) -> None:
        """Keep the host, the URL and the limit next to the message."""
        super().__init__(message)
        self.host = host
        self.url = url
        self.limit = limit


class RefusalError(FetchError):
    """A host refused the request. The message names the host."""


class EmptyBodyError(FetchError):
    """The server sent a body of zero bytes."""


class OfflineError(FetchError):
    """The offline mode needs a file that is not in the cache."""


def host_of(url: str) -> str:
    """Return the host name of a URL, for error messages.

    Args:
        url: An absolute URL.

    Returns:
        The host name without the port, or the URL itself if it has no host.
    """
    return urlsplit(url).hostname or url


def unpack(body: bytes, url: str) -> bytes:
    """Decompress a body that starts with the gzip signature and reject an empty result.

    The signature is tested on the first bytes, not on a header or a file name: a server may
    send a gzip stream under a plain name.

    Args:
        body: The bytes received, or the bytes of a file.
        url: Where they come from, for the error message.

    Returns:
        The bytes, decompressed if they were a gzip stream.

    Raises:
        EmptyBodyError: If the result has zero bytes.
        FetchError: If the bytes start like gzip but are not a valid stream.
    """
    if body.startswith(GZIP_MAGIC):
        try:
            body = gzip.decompress(body)
        except (OSError, EOFError) as error:
            raise FetchError(f"{host_of(url)}: invalid gzip body from {url}: {error}") from error
    if not body:
        raise EmptyBodyError(f"{host_of(url)}: zero-byte body from {url}")
    return body


def _looks_like_web_page(body: bytes, content_type: str) -> bool:
    if content_type.lower().startswith("text/html"):
        return True
    return body.lstrip()[:15].lower().startswith(_HTML_STARTS)


def _wait_limit(timeout: float, deadline: float, clock: Callable[[], float]) -> float:
    left = deadline - clock()
    if left <= 0:
        raise TimeoutError("the time budget of the URL ran out")
    return min(timeout, left)


def _connect(
    address: tuple[str, int],
    timeout: float,
    source_address: tuple[str, int] | None = None,
    *,
    deadline: float,
    clock: Callable[[], float],
) -> socket.socket:
    """Connect to the first address of a host that accepts, before a deadline.

    It stands for `socket.create_connection`, which gives each address of the host the whole
    timeout in turn: a try to a host with three addresses that do not answer lasts three
    timeouts. Here each address gets the timeout or the time left before the deadline, whichever
    is shorter, and each later wait of the connected socket gets the timeout or the time that
    was left when it connected.

    Args:
        address: The host name and the port.
        timeout: Longest wait in seconds for one address, and for each later wait.
        source_address: The local address to bind to, if any.
        deadline: The time on `clock` after which no wait starts.
        clock: Gives the time in seconds.

    Returns:
        The connected socket.

    Raises:
        OSError: The error of the last address: a `TimeoutError` when it did not answer in
            time or when the deadline had passed, or the error of the name lookup.
    """
    host, port = address
    error = OSError(f"no address found for {host}")
    for family, kind, proto, _, sockaddr in socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM):
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(_wait_limit(timeout, deadline, clock))
            if source_address is not None:
                sock.bind(source_address)
            sock.connect(sockaddr)
            sock.settimeout(_wait_limit(timeout, deadline, clock))
        except OSError as failure:
            sock.close()
            error = failure
        else:
            return sock
    raise error


class _ConnectHandler(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    """Open http and https URLs with the connections of `http.client` and a connect function.

    `build_opener` puts it in place of both default handlers.
    """

    def __init__(
        self, connect: Callable[..., socket.socket], context: ssl.SSLContext | None = None
    ) -> None:
        super().__init__(context=context)
        # HTTPSHandler keeps the context that it got or built (the default of http.client, with
        # ALPN http/1.1) in an attribute that its type stubs do not declare.
        self._tls_context: ssl.SSLContext = vars(self)["_context"]
        self._connect = connect

    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(self._connection(http.client.HTTPConnection), req)

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(
            self._connection(http.client.HTTPSConnection), req, context=self._tls_context
        )

    def _connection(
        self, kind: type[http.client.HTTPConnection]
    ) -> Callable[..., http.client.HTTPConnection]:
        def make(host: str, **options: Any) -> http.client.HTTPConnection:
            connection = kind(host, **options)
            # http.client opens the socket of a connection through this attribute, which its
            # type stubs do not declare.
            connection._create_connection = self._connect  # type: ignore[attr-defined]
            return connection

        return make


class HttpClient:
    """Fetch URLs with retries on resets and server errors."""

    def __init__(
        self,
        *,
        max_attempts: int = 8,
        backoff: float = 1.0,
        max_delay: float = 30.0,
        timeout: float = 60.0,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        """Set the retry policy.

        Args:
            max_attempts: Number of tries for one URL, the first one included.
            backoff: Delay in seconds before the first retry; it doubles at each retry.
            max_delay: Longest delay in seconds between two tries.
            timeout: Seconds to wait for one address of the server, and for each later wait.
            sleep: Function that waits; `time.sleep` if omitted. Tests replace it.
            clock: Function that gives the time in seconds, for the time budget;
                `time.monotonic` if omitted. Tests replace it.
            now: Function that gives the current date, for a `Retry-After` that is a date; the
                time in UTC if omitted. Tests replace it.
        """
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.max_delay = max_delay
        self.timeout = timeout
        self._sleep = sleep if sleep is not None else time.sleep
        self._clock = clock if clock is not None else time.monotonic
        self._now = now if now is not None else lambda: datetime.now(UTC)
        #: The seconds that the client waited because a host asked for it, for each host.
        self._asked_waits: defaultdict[str, float] = defaultdict(float)
        #: The hosts that get no other request, each with its limit if it gave one.
        self._unavailable_hosts: dict[str, HostLimit | None] = {}

    def _delay(self, attempt: int) -> float:
        return min(self.backoff * 2.0 ** (attempt - 1), self.max_delay)

    def _time_budget(self) -> float:
        delays = sum(self._delay(attempt) for attempt in range(1, self.max_attempts))
        return self.max_attempts * self.timeout + delays

    def get(self, url: str, *, allow_html: bool = False) -> bytes:
        """Return the body of a URL, decompressed if it is a gzip stream.

        The tries of one URL share a time budget: the time of `max_attempts` tries that each
        end at one timeout, plus the delays between them. Each address of the host gets the
        timeout or the time left, whichever is shorter; each later wait of a connected socket
        gets the timeout or the time that was left when it connected; and no retry starts when
        its delay reaches the end of the budget. So a host that does not answer, or that
        accepts a connection and sends nothing, costs at most the budget plus the time of one
        name lookup, whatever its number of addresses. A host with one address that asked
        for no wait, and whose tries each end within one timeout, gets all its tries.

        A host that answers HTTP 429, or HTTP 503 with a readable `Retry-After`, gets its next try
        after the time that it asks for, or after the delay above when that is longer: a host that
        asks for 0 seconds is not asked again at once. These waits add up to at most the budget of
        one URL in the run, and they shorten the budget of each later URL of the host, down to one
        timeout, so a host that asks for waits and then stops answering costs at most one timeout
        more than a host that never answers. There is no other try when a wait passes what is
        left, or when HTTP 429 comes with no readable `Retry-After`.

        Args:
            url: The absolute URL.
            allow_html: Accept a web page as the answer. Leave it false for data files and
                for JSON: a web page there is a robot wall or an error page.

        Returns:
            The bytes of the body. Never empty.

        Raises:
            RefusalError: On HTTP 401 or 403, or on a web page that was not allowed. It
                is raised at the first try and names the host.
            EmptyBodyError: If the body has zero bytes.
            HostUnavailableError: When every try failed (timeout, connection error or HTTP
                5xx) or the time budget ran out, when a host that limits the rate of requests or
                asks to wait gets no other try, or at once, with no request, when the host was
                unavailable earlier. A redirect is followed by `urllib`: when a host that is up
                redirects to a host that is down or that limits the rate of requests, the error
                names the first host.
            FetchError: On any other HTTP error, on a URL that is not valid or not http(s),
                or on a certificate that fails the check. None of these is retried, and none
                makes the host unavailable.
        """
        host = host_of(url)
        if urlsplit(url).scheme not in ("http", "https"):
            raise FetchError(f"{host}: not an http or https URL: {url}")
        if host in self._unavailable_hosts:
            limit = self._unavailable_hosts[host]
            cause = "" if limit is None else f" ({limit})"
            raise HostUnavailableError(
                f"{host}: gave up earlier in this run{cause}, not tried again: {url}",
                host,
                url,
                limit,
            )
        budget = self._time_budget()
        deadline = self._clock() + max(self.timeout, budget - self._asked_waits[host])
        last_error = ""
        attempt = 0
        reason = ""
        limit = None
        for attempt in range(1, self.max_attempts + 1):
            limit = None
            asked = None
            try:
                body, content_type = self._once(url, deadline)
            except urllib.error.HTTPError as error:
                if error.code in REFUSAL_STATUSES:
                    raise RefusalError(
                        f"{host} refused the request (HTTP {error.code}): {url}"
                    ) from error
                if error.code in WAIT_STATUSES:
                    header = error.headers.get("Retry-After")
                    asked = wait_seconds(header, self._now())
                    answer = HostLimit.from_answer(error.code, header)
                    last_error = answer.answer
                    if error.code == http.HTTPStatus.TOO_MANY_REQUESTS or asked is not None:
                        limit = answer
                elif error.code < 500:
                    raise FetchError(f"{host}: HTTP {error.code} for {url}") from error
                else:
                    last_error = f"HTTP {error.code}"
            except http.client.InvalidURL as error:
                raise FetchError(f"{host}: not a valid URL: {url} ({error})") from error
            except urllib.error.URLError as error:
                if isinstance(error.reason, ssl.SSLCertVerificationError):
                    raise FetchError(
                        f"{host}: certificate not accepted ({error.reason}): {url}"
                    ) from error
                last_error = f"{type(error).__name__}: {error}"
            except (http.client.HTTPException, OSError) as error:
                last_error = f"{type(error).__name__}: {error}"
            else:
                if not allow_html and _looks_like_web_page(body, content_type):
                    raise RefusalError(
                        f"{host} answered with a web page instead of data (robot wall?): {url}"
                    )
                return unpack(body, url)
            if attempt == self.max_attempts:
                break
            delay = self._delay(attempt)
            if limit is not None:
                if asked is None:
                    break
                delay = max(asked, delay)
            asked_waits = self._asked_waits[host] + (0.0 if limit is None else delay)
            if self._clock() + delay >= deadline or asked_waits > budget:
                reason = (
                    "; the time budget of the URL ran out"
                    if limit is None
                    else "; the wait passes the time left for this host"
                )
                break
            self._asked_waits[host] = asked_waits
            logger.warning(
                "%s: %s (try %d of %d), retrying in %.1f s",
                host,
                last_error,
                attempt,
                self.max_attempts,
                delay,
            )
            self._sleep(delay)
        self._unavailable_hosts[host] = limit
        cause = last_error if limit is None else str(limit)
        tries = "1 try" if attempt == 1 else f"{attempt} tries"
        raise HostUnavailableError(
            f"{host}: gave up after {tries} ({cause}){reason}: {url}", host, url, limit
        )

    def _once(self, url: str, deadline: float) -> tuple[bytes, str]:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        connect = functools.partial(_connect, deadline=deadline, clock=self._clock)
        opener = urllib.request.build_opener(_ConnectHandler(connect))
        with opener.open(request, timeout=self.timeout) as response:
            return response.read(), response.headers.get("Content-Type", "")
