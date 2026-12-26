"""The seam of the site: a build that reads no network."""

import contextlib
import re
import socket
from collections.abc import Callable
from pathlib import Path

import pytest

from core.fetch.http import HttpClient
from web.build import build_site
from web.model import Content, Marts, Page
from web.pages import home

# Reserved by RFC 2606 and RFC 5737: no machine answers there, also when the block is gone.
NAME = "data.example.invalid"
ADDRESS = "192.0.2.1"


def look_up_a_name() -> None:
    HttpClient(max_attempts=1).get(f"https://{NAME}/")


def connect_to_an_address() -> None:
    with socket.socket() as connection:
        connection.settimeout(1)
        connection.connect((ADDRESS, 443))


def connect_with_an_error_code() -> None:
    with socket.socket() as connection:
        connection.settimeout(1)
        connection.connect_ex((ADDRESS, 443))


@pytest.mark.parametrize(
    ("reach", "host"),
    [
        pytest.param(look_up_a_name, NAME, id="name-lookup-by-the-client-of-core"),
        pytest.param(connect_to_an_address, ADDRESS, id="connect"),
        pytest.param(connect_with_an_error_code, ADDRESS, id="connect-ex"),
    ],
)
def test_a_page_that_opens_a_connection_fails_the_build_even_when_it_catches_the_error(
    tmp_path: Path, reach: Callable[[], None], host: str
) -> None:
    def content(marts: Marts) -> Content:
        with contextlib.suppress(Exception):
            reach()
        return Content()

    page = Page("essai.html", "Essai", "Essai", content=content)

    with pytest.raises(pytest.fail.Exception, match=re.escape(host)):
        build_site([home.PAGE, page], tmp_path)
