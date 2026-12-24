import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from core.sources.manifest import load_manifest
from core.tables.fiscal_commitments import assemble
from core.tables.fiscal_commitments_scp import (
    DOCUMENT,
    SHEET,
    SOURCE_ID,
    publication_date,
    scp_rows,
)
from core.tables.schemas import KEYS, SCHEMAS
from tests.raw import RAW, require_pinned
from tests.workbook import write_workbook

HEADER = ["country", "year", "Publication_date", "net_lending", "gross_debt", "real_growth"]


def read(tmp_path: Path, *records: list[str]):
    path = tmp_path / "scp.xlsx"
    write_workbook(path, dict(enumerate([HEADER, *records], start=1)), SHEET)
    return scp_rows({SOURCE_ID: [path]}, {})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("April 2014", datetime.date(2014, 4, 1), id="plain"),
        pytest.param("January2001", datetime.date(2001, 1, 1), id="no-space"),
        pytest.param("Deccember 2003", datetime.date(2003, 12, 1), id="typo-in-month"),
        pytest.param("MARCH 2000", datetime.date(2000, 3, 1), id="upper-case"),
    ],
)
def test_publication_date_is_the_first_day_of_the_month_it_names(
    text: str, expected: datetime.date
) -> None:
    assert publication_date(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("2014", id="no-month"),
        pytest.param("April", id="no-year"),
        pytest.param("Smarch 2014", id="unknown-month"),
        pytest.param("", id="empty"),
    ],
)
def test_publication_date_without_month_or_year_stops_with_the_text(text: str) -> None:
    with pytest.raises(ValueError, match=rf"Publication_date '{text}': no month and year"):
        publication_date(text)


def test_france_rows_of_three_indicators_are_kept_with_na_giving_no_row(tmp_path: Path) -> None:
    rows = read(
        tmp_path,
        ["FR", "1998", "December 1998", "-2.900000095367", "58.20000076293945", "3"],
        ["FR", "1999", "December 1998", "NA", "58.7", "2.25"],
        ["DE", "1999", "December 1998", "-1", "60", "2"],
    )
    assert [(r.target_year, r.indicator, r.value, r.unit) for r in rows] == [
        (1998, "net_lending", -2.9, "pct_gdp"),
        (1998, "gross_debt", 58.2, "pct_gdp"),
        (1998, "real_growth", 3.0, "pct"),
        (1999, "gross_debt", 58.7, "pct_gdp"),
        (1999, "real_growth", 2.25, "pct"),
    ]
    first = rows[0]
    assert first.document == DOCUMENT
    assert first.document_date == datetime.date(1998, 12, 1)
    assert (first.commitment_type, first.entry_method, first.reference, first.source_id) == (
        "stability_programme",
        "file",
        None,
        "scp-database",
    )


def test_a_text_that_is_not_a_number_stops_with_its_place(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"April 2014, 2015, gross_debt: not a number: 'abc'"):
        read(tmp_path, ["FR", "2015", "April 2014", "-3", "abc", "1"])


def test_a_value_with_three_decimals_stops_instead_of_being_rounded(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="is not a number with two decimals"):
        read(tmp_path, ["FR", "2015", "April 2014", "-3.123", "90", "1"])


def test_a_publication_date_with_no_year_stops_the_read(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Publication_date 'April'"):
        read(tmp_path, ["FR", "2015", "April", "-3", "90", "1"])


def test_pinned_file_gives_237_rows_of_16_vintages_with_two_decimals() -> None:
    require_pinned(SOURCE_ID)
    frame = assemble({SOURCE_ID: [RAW / SOURCE_ID / "scp_database.xlsx"]}, load_manifest())
    SCHEMAS["fiscal_commitments"].validate(frame)
    assert not frame.duplicated(list(KEYS["fiscal_commitments"])).any()
    assert len(frame) == 237
    assert frame["document_date"].nunique() == 16
    assert frame.groupby("indicator").size().to_dict() == {
        "gross_debt": 77,
        "net_lending": 77,
        "real_growth": 83,
    }
    assert all(Decimal(repr(value)).as_tuple().exponent >= -2 for value in frame["value"])
