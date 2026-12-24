import pytest

from core.sources.canonical import CanonicalFormError, insee_sdmx


def answer(identifier: str, prepared: str, value: str = "100") -> bytes:
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        '<message:StructureSpecificData xmlns:message="urn:m">'
        f"<message:Header><message:ID>DEMO_{identifier}</message:ID><message:Test>false</message:Test>"
        f"<message:Prepared>{prepared}</message:Prepared></message:Header>"
        f'<message:DataSet><Obs TIME_PERIOD="2026-10" OBS_VALUE="{value}"/></message:DataSet>'
        "</message:StructureSpecificData>"
    ).encode()


def test_two_answers_that_differ_only_in_the_request_time_give_the_same_bytes() -> None:
    first = insee_sdmx(answer("1798037277756", "2026-12-23T15:47:57"))
    second = insee_sdmx(answer("1798037999999", "2026-12-23T15:58:19"))
    assert first == second
    assert b"<message:ID>" not in first
    assert b"message:Prepared" not in first


def test_a_changed_value_gives_other_bytes() -> None:
    first = insee_sdmx(answer("1", "2026-12-23T15:47:57", "100"))
    second = insee_sdmx(answer("1", "2026-12-23T15:47:57", "101"))
    assert first != second
    assert b'OBS_VALUE="100"' in first


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"series;value\n1;2\n", "the answer is not readable XML"),
        (b"<a><Obs/></a>", "no message:ID element in the header"),
        (b'<?xml version="1.0" encoding="x-nope"?><a/>', "the answer is not readable XML"),
        (b'<?xml version="1.0" encoding="utf-32"?><a/>', "the answer is not readable XML"),
    ],
    ids=["not xml", "xml without the header", "unknown encoding", "multi-byte encoding"],
)
def test_an_answer_that_is_not_the_insee_sdmx_stops_with_the_reason(
    data: bytes, message: str
) -> None:
    with pytest.raises(CanonicalFormError, match=f"^{message}"):
        insee_sdmx(data)
