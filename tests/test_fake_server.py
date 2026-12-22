import socket
import threading
from urllib.parse import urlsplit

import pytest

from tests.fake_server import running_server


def test_leaving_the_server_stops_its_thread_and_closes_its_socket() -> None:
    threads_before = set(threading.enumerate())
    with running_server() as server:
        port = urlsplit(server.url).port

    assert set(threading.enumerate()) <= threads_before
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection(("127.0.0.1", port), timeout=1)
