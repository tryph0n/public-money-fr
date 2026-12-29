import gzip
import ssl
import threading
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

POLL_INTERVAL = 0.02

Behaviour = Callable[[BaseHTTPRequestHandler], None]


def body(
    data: bytes,
    content_type: str = "text/csv",
    status: int = 200,
    gzipped: bool = False,
    headers: Mapping[str, str] | None = None,
) -> Behaviour:
    """Answer with a fixed body; `gzipped` sends a gzip stream under a plain name."""

    def respond(handler: BaseHTTPRequestHandler) -> None:
        payload = gzip.compress(data) if gzipped else data
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(payload)))
        for name, value in (headers or {}).items():
            handler.send_header(name, value)
        handler.end_headers()
        handler.wfile.write(payload)

    return respond


def limited(retry_after: str | None, status: int = 429) -> Behaviour:
    """Answer that the host limits the rate of requests, with this `Retry-After` if any."""
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    return body(b"slow down", "text/plain", status, headers=headers)


def reset(handler: BaseHTTPRequestHandler) -> None:
    """Close the connection without an answer."""
    handler.close_connection = True
    handler.connection.close()


class FakeServer:
    """Routes a path to a behaviour, or to a list of behaviours used one per request."""

    def __init__(self) -> None:
        self.routes: dict[str, Behaviour | list[Behaviour]] = {}
        self.hits: Counter[str] = Counter()
        self.url = ""

    def serve(self, path: str, behaviour: Behaviour | list[Behaviour]) -> None:
        self.routes[path] = behaviour

    def handle(self, handler: BaseHTTPRequestHandler) -> None:
        path = handler.path
        index = self.hits[path]
        self.hits[path] += 1
        route = self.routes.get(path)
        if route is None:
            body(b"not found", "text/plain", 404)(handler)
        elif isinstance(route, list):
            route[min(index, len(route) - 1)](handler)
        else:
            route(handler)


@contextmanager
def running_server(certificate: Path | None = None) -> Iterator[FakeServer]:
    """Serve over plain HTTP, or over HTTPS with the key and certificate of one PEM file."""
    fake = FakeServer()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fake.handle(self)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    scheme = "http"
    if certificate is not None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        scheme = "https"
    fake.url = f"{scheme}://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": POLL_INTERVAL}, daemon=True
    )
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
