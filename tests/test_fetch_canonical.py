import re

import pytest

from core.fetch.canonical import insee_sdmx
from core.fetch.http import FetchError

URL = "https://bdm.insee.fr/series/sdmx/data/DEMO?lastNObservations=1"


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
    first = insee_sdmx(answer("1798037277756", "2026-12-23T15:47:57"), URL)
    second = insee_sdmx(answer("1798037999999", "2026-12-23T15:58:19"), URL)
    assert first == second
    assert b"<message:ID>" not in first
    assert b"message:Prepared" not in first


def test_a_changed_value_gives_other_bytes() -> None:
    first = insee_sdmx(answer("1", "2026-12-23T15:47:57", "100"), URL)
    second = insee_sdmx(answer("1", "2026-12-23T15:47:57", "101"), URL)
    assert first != second
    assert b'OBS_VALUE="100"' in first


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"series;value\n1;2\n", "the answer is not XML"),
        (b"<a><b></a>", "the answer is not XML"),
        (b"<a><Obs/></a>", "no message:ID element in the header"),
    ],
    ids=["csv", "broken xml", "xml without the header"],
)
def test_an_answer_that_is_not_the_insee_sdmx_stops_with_the_host_and_the_url(
    data: bytes, message: str
) -> None:
    with pytest.raises(FetchError, match=re.escape(f"bdm.insee.fr: {message}: {URL}")):
        insee_sdmx(data, URL)
