import math
from datetime import UTC, datetime

import pytest

from core.fetch.host_limit import HostLimit, wait_seconds


@pytest.mark.parametrize(
    ("header", "seconds"),
    [
        pytest.param("120", 120.0, id="seconds"),
        pytest.param("9" * 5000, math.inf, id="more digits than an int accepts"),
        pytest.param("Sun, 06 Nov 1994 08:51:07 GMT", 90.0, id="date"),
        pytest.param("Sun Nov  6 08:51:07 1994", 90.0, id="date with no time zone"),
        pytest.param("Sun, 06 Nov 1994 08:49:36 GMT", 0.0, id="date in the past"),
        pytest.param("soon", None, id="neither form"),
        pytest.param("\u00b2", None, id="digit that is not ASCII"),
        pytest.param(None, None, id="absent"),
    ],
)
def test_the_wait_is_read_from_a_number_of_seconds_or_a_date(
    header: str | None, seconds: float | None
) -> None:
    assert wait_seconds(header, datetime(1994, 11, 6, 8, 49, 37, tzinfo=UTC)) == seconds


@pytest.mark.parametrize(
    ("header", "shown"),
    [
        pytest.param("Sun, 06 Nov 1994 08:49:37 GMT", "Sun, 06 Nov 1994 08:49:37 GMT", id="date"),
        pytest.param("60\r\n ::error::x", "60?? ::error::x", id="line break of a folded header"),
        pytest.param("\x1b[31m60\x00", "??31m60?", id="control characters"),
        pytest.param("##[error]x", "???error?x", id="workflow command inside a line"),
        pytest.param("$(id) `id`; [a](b)", "??id? ?id?? ?a??b?", id="shell and markup"),
        pytest.param("9" * 80, "9" * 80, id="longest text"),
        pytest.param("9" * 81, "9" * 80 + "...", id="too long"),
        pytest.param("", None, id="empty, as an absent header"),
    ],
)
def test_the_value_of_retry_after_is_shown_as_sent_except_what_could_act_on_its_reader(
    header: str, shown: str | None
) -> None:
    assert HostLimit.from_answer(429, header).retry_after == shown
