import dataclasses
import json
from pathlib import Path

import pytest

from core.fetch.lockfile import LockedFile, Lockfile, sha256_of
from core.fetch.series import series_checksum, series_lines

SERIES = ["FRA.1", "FRA.2"]
LF = b"Country;2024;2025\nFRA.1;1;2\nDEU.1;5;6\nFRA.2;3;4\nDEU.2;7;8\n"
SELECTED = b"Country;2024;2025\nFRA.1;1;2\nFRA.2;3;4\n"


def test_the_checksum_is_the_sha256_of_the_header_and_the_listed_lines_with_a_line_feed() -> None:
    assert series_checksum(LF, SERIES) == (sha256_of(SELECTED), [])


@pytest.mark.parametrize(
    ("data", "same"),
    [
        (LF.replace(b"\n", b"\r\n"), True),
        (LF.replace(b"DEU.1;5;6", b"DEU.1;9;9") + b"ITA.1;1;1\n", True),
        (LF.rstrip(b"\n"), True),
        (LF.replace(b"FRA.1;1;2", b"FRA.1;1;3"), False),
        (LF.replace(b"FRA.1;1;2", b"FRA.1;1;2\r;9"), False),
        (LF.replace(b"Country;2024;2025", b"Country;2025;2026"), False),
        (LF.replace(b"FRA.1;1;2\nDEU.1;5;6\nFRA.2;3;4", b"FRA.2;3;4\nDEU.1;5;6\nFRA.1;1;2"), False),
    ],
    ids=[
        "crlf",
        "other series changed and added",
        "no final line end",
        "selected line changed",
        "text after a lone carriage return",
        "header changed",
        "selected lines in another order",
    ],
)
def test_the_checksum_follows_the_header_and_the_selected_lines_only(
    data: bytes, same: bool
) -> None:
    checksum, missing = series_checksum(data, SERIES)
    assert missing == []
    assert (checksum == series_checksum(LF, SERIES)[0]) is same


def test_a_file_that_lacks_a_listed_series_gives_no_checksum_and_names_the_series() -> None:
    assert series_checksum(LF, ["FRA.1", "FRA.9", "FRA.8"]) == (None, ["FRA.9", "FRA.8"])


def test_the_checksum_does_not_decode_the_file() -> None:
    data = b"Country;caf\xe9\nFRA.1;1\n"
    assert series_checksum(data, ["FRA.1"]) == (sha256_of(data), [])


def entry(**changes: str | None) -> LockedFile:
    return dataclasses.replace(LockedFile("a.txt", 1, "a" * 64, "2026-12-01"), **changes)


def test_an_entry_with_no_series_checksum_has_no_key_and_one_with_it_has_the_key(
    tmp_path: Path,
) -> None:
    path = tmp_path / "lock.json"
    Lockfile({"s": {"plain": entry(), "series": entry(series_sha256="b" * 64)}}).save(path)

    files = json.loads(path.read_text(encoding="utf-8"))["sources"]["s"]
    assert "series_sha256" not in files["plain"]
    assert files["series"]["series_sha256"] == "b" * 64
    loaded = Lockfile.load(path)
    assert loaded.entries["s"]["plain"].series_sha256 is None
    assert loaded.entries["s"]["series"].series_sha256 == "b" * 64


def test_the_lines_are_the_header_and_the_listed_series_in_file_order_with_no_line_end() -> None:
    data = LF.replace(b"\n", b"\r\n")
    assert series_lines(data, ["FRA.2", "FRA.1", "FRA.9"]) == (
        [b"Country;2024;2025", b"FRA.1;1;2", b"FRA.2;3;4"],
        ["FRA.9"],
    )
