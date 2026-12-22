"""A clock that moves only when the code waits, and hosts whose addresses do not answer."""

import socket

import pytest


class FakeTime:
    """Stands for the module `time` of the HTTP client: only `sleep` moves the clock."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def silence_hosts(monkeypatch: pytest.MonkeyPatch, clock: FakeTime, addresses: int) -> list[float]:
    """Give every host `addresses` addresses, each of whose connects waits its timeout and fails.

    The name lookup and the sockets of the module `socket` are replaced, so that the code that
    connects, `socket.create_connection` included, meets the silent addresses.

    Returns:
        The timeout of each connect, in order; the list grows as the code connects.
    """
    waits: list[float] = []

    def getaddrinfo(
        host: str, port: int, family: int = 0, kind: int = 0, proto: int = 0, flags: int = 0
    ) -> list[tuple[socket.AddressFamily, socket.SocketKind, int, str, tuple[str, int]]]:
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (f"192.0.2.{n}", port))
            for n in range(1, addresses + 1)
        ]

    class SilentSocket:
        def __init__(
            self, family: int = -1, kind: int = -1, proto: int = -1, fileno: int | None = None
        ) -> None:
            self.timeout = 0.0

        def settimeout(self, timeout: float) -> None:
            self.timeout = timeout

        def connect(self, address: tuple[str, int]) -> None:
            waits.append(self.timeout)
            clock.sleep(self.timeout)
            raise TimeoutError("timed out")

        def close(self) -> None:
            pass

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket, "socket", SilentSocket)
    return waits
