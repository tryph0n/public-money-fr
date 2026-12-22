import logging
from pathlib import Path

import pytest

from core.fetch.fetcher import UnavailableSource, write_unavailable
from core.fetch.unavailable import main
from tests.blocked_support import LOCK, NO_BUILDER, X, run_pins


def report_listing(tmp_path: Path, items: list[UnavailableSource]) -> Path:
    listing = tmp_path / "unavailable.json"
    write_unavailable(listing, items)
    code, report = run_pins(tmp_path, LOCK, unavailable=listing)
    assert code == 0
    return report


def error_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.levelno == logging.ERROR]


def test_each_unavailable_source_gives_an_error_line_with_its_blocked_datasets_and_exit_1(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    report = report_listing(
        tmp_path,
        [
            UnavailableSource("www.data.gouv.fr", NO_BUILDER, "https://www.data.gouv.fr/r/cp"),
            UnavailableSource("ec.europa.eu", X, "https://ec.europa.eu/ameco.zip"),
        ],
    )
    caplog.clear()

    assert main([str(report)]) == 1

    assert error_lines(caplog) == [
        "ec.europa.eu: source ameco-net-lending is unavailable; blocked datasets: finance",
        "www.data.gouv.fr: source execution-2010-bg-cp is unavailable; blocked datasets: none",
    ]


def test_an_empty_list_gives_no_error_line_and_exit_0(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    report = report_listing(tmp_path, [])
    caplog.clear()

    assert main([str(report)]) == 0

    assert error_lines(caplog) == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("absent.json", '{"blocked": [], "unavailable": []}'),
        ("report.json", '{"blocked": [], "changed": []}'),
        (
            "report.json",
            '{"blocked": [], "unavailable": [{"host": "h", "source": "s", "url": "u", '
            '"datasets": "finance"}]}',
        ),
    ],
    ids=["missing report", "report made without the list", "datasets that is no list"],
)
def test_a_report_that_cannot_tell_the_unavailable_sources_exits_2_and_names_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str, text: str
) -> None:
    (tmp_path / "report.json").write_text(text, encoding="utf-8")
    report = tmp_path / name

    assert main([str(report)]) == 2

    [line] = error_lines(caplog)
    assert line.startswith(f"{report}: ")
