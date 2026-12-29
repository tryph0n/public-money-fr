import pytest

from core.fetch.host_limit import HostLimit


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
