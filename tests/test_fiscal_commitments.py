import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from core.sources.manifest import load_manifest
from core.tables.fiscal_commitments import assemble
from core.tables.fiscal_commitments_finance_laws import SOURCE_IDS as FINANCE_LAW_IDS
from core.tables.fiscal_commitments_finance_laws import finance_law_rows
from core.tables.fiscal_commitments_laws import SOURCE_IDS as LAW_IDS
from core.tables.fiscal_commitments_laws import law_rows
from core.tables.fiscal_commitments_rows import TABLE, frame_of
from core.tables.fiscal_commitments_scp import (
    DOCUMENT,
    LEFT_OUT,
    SHEET,
    SOURCE_ID,
    ScpFileError,
    parse_workbook,
    publication_date,
    scp_rows,
)
from core.tables.fiscal_commitments_typed import SOURCE_IDS, typed_rows
from core.tables.manual import DEFAULT_ROWS_DIR, rows_path
from core.tables.schemas import KEYS, SCHEMAS
from tests.workbook import write_workbook

HEADER = ["country", "year", "Publication_date", "net_lending", "gross_debt", "real_growth"]


def read(tmp_path: Path, *records: list[str], header: list[str] = HEADER) -> pd.DataFrame:
    path = tmp_path / "scp.xlsx"
    write_workbook(path, dict(enumerate([header, *records], start=1)), SHEET)
    return parse_workbook([path])


def values(frame: pd.DataFrame) -> list[tuple[object, ...]]:
    columns = ["target_year", "indicator", "value", "unit"]
    return list(frame[columns].itertuples(index=False, name=None))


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
    assert publication_date(text, "here") == expected


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("2014", id="no-month"),
        pytest.param("April", id="no-year"),
        pytest.param("Smarch 2014", id="unknown-month"),
        pytest.param("", id="empty"),
    ],
)
def test_publication_date_without_month_or_year_stops_with_its_place_and_the_text(
    text: str,
) -> None:
    message = rf"^here: Publication_date '{text}': no month and year$"
    with pytest.raises(ScpFileError, match=message):
        publication_date(text, "here")


def test_a_sheet_without_a_column_stops_with_the_file_the_sheet_and_the_column(
    tmp_path: Path,
) -> None:
    header = ["country", "year", "Publication_date", "net_lending", "debt", "real_growth"]
    message = r"^scp\.xlsx, sheet SCPs database: no column gross_debt$"
    with pytest.raises(ScpFileError, match=message):
        read(tmp_path, ["FR", "2015", "April 2014", "-3", "95", "1"], header=header)


def test_a_year_that_is_not_a_whole_number_stops_with_its_row(tmp_path: Path) -> None:
    with pytest.raises(ScpFileError, match=r"^scp\.xlsx, sheet SCPs database, row 2: 'x' is not a"):
        read(tmp_path, ["FR", "x", "April 2014", "-3", "95", "1"])


def test_france_rows_of_three_indicators_are_kept_with_na_giving_no_row(tmp_path: Path) -> None:
    rows = read(
        tmp_path,
        ["FR", "1998", "December 1998", "-2.900000095367", "58.20000076293945", "3"],
        ["FR", "1999", "December 1998", "NA", "58.7", "2.25"],
        ["DE", "1999", "December 1998", "-1", "60", "2"],
    )
    assert values(rows) == [
        (1998, "net_lending", -2.9, "pct_gdp"),
        (1998, "gross_debt", 58.2, "pct_gdp"),
        (1998, "real_growth", 3.0, "pct"),
        (1999, "gross_debt", 58.7, "pct_gdp"),
        (1999, "real_growth", 2.25, "pct"),
    ]
    first = rows.iloc[0]
    assert first["document"] == DOCUMENT
    assert first["document_date"] == datetime.date(1998, 12, 1)
    assert first["commitment_type"] == "stability_programme"
    assert first["entry_method"] == "file"
    assert first["source_id"] == "scp-database"
    assert rows["reference"].isna().all()


def test_a_text_that_is_not_a_number_stops_with_its_place(tmp_path: Path) -> None:
    message = r"^scp\.xlsx, sheet SCPs database, row 2: April 2014, 2015, gross_debt: not a number"
    with pytest.raises(ScpFileError, match=message):
        read(tmp_path, ["FR", "2015", "April 2014", "-3", "abc", "1"])


def test_a_value_with_three_decimals_stops_instead_of_being_rounded(tmp_path: Path) -> None:
    with pytest.raises(ScpFileError, match="is not a number with two decimals"):
        read(tmp_path, ["FR", "2015", "April 2014", "-3.123", "90", "1"])


def test_a_listed_surplus_becomes_a_deficit_and_an_unlisted_one_keeps_its_sign(
    tmp_path: Path,
) -> None:
    rows = read(
        tmp_path,
        ["FR", "1999", "March 2000", "2.0999999046325684", "60.3", "2.8"],
        ["FR", "2001", "March 2000", "0.4", "58", "3"],
    )
    assert values(rows) == [
        (1999, "net_lending", -2.1, "pct_gdp"),
        (1999, "gross_debt", 60.3, "pct_gdp"),
        (1999, "real_growth", 2.8, "pct"),
        (2001, "net_lending", 0.4, "pct_gdp"),
        (2001, "gross_debt", 58.0, "pct_gdp"),
        (2001, "real_growth", 3.0, "pct"),
    ]


@pytest.mark.parametrize(
    ("cell", "held"),
    [
        pytest.param("-2.1", "-2.1", id="already-a-deficit"),
        pytest.param("2.2", "2.2", id="another-number"),
        pytest.param("NA", "None", id="missing"),
    ],
)
def test_a_listed_cell_that_changed_stops_with_its_place_and_both_values(
    tmp_path: Path, cell: str, held: str
) -> None:
    message = (
        rf"March 2000, 1999, net_lending: the file holds {held}, "
        r"not the printed value 2\.1 of the sign correction"
    )
    with pytest.raises(ScpFileError, match=message):
        read(tmp_path, ["FR", "1999", "March 2000", cell, "60", "2"])


def test_committed_rows_give_the_four_deficits_that_the_file_prints_as_surpluses() -> None:
    rows = scp_rows(committed_files())
    net_lending = {
        (r.document_date, r.target_year): r.value for r in rows if r.indicator == "net_lending"
    }
    december, march = datetime.date(1998, 12, 1), datetime.date(2000, 3, 1)
    assert [net_lending[december, 2002]] + [net_lending[march, y] for y in (1999, 2000, 2003)] == [
        -1.2,
        -2.1,
        -1.7,
        -0.5,
    ]
    assert not [key for key, value in net_lending.items() if value > 0]


JANUARY_2001 = [
    ["FR", "2000", "January2001", "NA", "NA", "3.2"],
    ["FR", "2001", "January2001", "NA", "NA", "3"],
    ["FR", "2004", "January2001", "NA", "53", "2.5"],
]


@pytest.mark.parametrize("date", LEFT_OUT, ids=lambda d: f"{d:%Y-%m}")
def test_a_vintage_left_out_with_the_rows_expected_gives_no_row_and_the_others_stay(
    tmp_path: Path, date: datetime.date
) -> None:
    left_out = [
        ["FR", str(year), f"{date:%B %Y}", *(cell if cell is not None else "NA" for cell in cells)]
        for year, cells in LEFT_OUT[date].items()
    ]
    kept = ["FR", "2015", "April 2014", "-3", "95", "1"]
    rows = read(tmp_path, *left_out, kept)
    assert values(rows) == [
        (2015, "net_lending", -3.0, "pct_gdp"),
        (2015, "gross_debt", 95.0, "pct_gdp"),
        (2015, "real_growth", 1.0, "pct"),
    ]


@pytest.mark.parametrize(
    ("records", "message"),
    [
        pytest.param(
            [*JANUARY_2001[:2], ["FR", "2004", "January2001", "NA", "54", "2.5"]],
            r"January 2001, 2004, gross_debt: the file holds 54\.0, "
            r"where the vintage left out has 53\.0",
            id="a-value-changed",
        ),
        pytest.param(
            [JANUARY_2001[0], ["FR", "2001", "January2001", "-1", "NA", "3"], JANUARY_2001[2]],
            r"January 2001, 2001, net_lending: the file holds -1\.0, "
            r"where the vintage left out has no value",
            id="a-missing-cell-is-filled",
        ),
        pytest.param(
            [*JANUARY_2001[:2], ["FR", "2004", "January2001", "NA", "NA", "2.5"]],
            r"January 2001, 2004, gross_debt: the file holds no value, "
            r"where the vintage left out has 53\.0",
            id="a-cell-is-emptied",
        ),
        pytest.param(
            [*JANUARY_2001, ["FR", "2002", "January2001", "NA", "56", "2.5"]],
            r"January 2001, 2002, net_lending: the file holds no value, "
            r"where the vintage left out has no row",
            id="a-year-is-added",
        ),
        pytest.param(
            JANUARY_2001[1:],
            r"January 2001, 2000, net_lending: the file holds no row, "
            r"where the vintage left out has no value",
            id="a-year-is-removed",
        ),
        pytest.param(
            [*JANUARY_2001, JANUARY_2001[1]],
            r"January 2001, 2001: the file gives this year twice",
            id="a-year-is-given-twice",
        ),
    ],
)
def test_a_vintage_left_out_whose_rows_changed_stops_with_the_year_the_indicator_and_both_values(
    tmp_path: Path, records: list[list[str]], message: str
) -> None:
    with pytest.raises(ScpFileError, match=rf"^scp\.xlsx, sheet SCPs database: {message}"):
        read(tmp_path, *records)


def test_committed_rows_give_185_rows_of_12_vintages_with_two_decimals() -> None:
    whole = assemble(committed_files(), load_manifest())
    SCHEMAS["fiscal_commitments"].validate(whole)
    assert not whole.duplicated(list(KEYS["fiscal_commitments"])).any()
    frame = whole[whole["source_id"] == SOURCE_ID]
    assert len(frame) == 185
    assert frame["document_date"].nunique() == 12
    assert not set(frame["document_date"]) & set(LEFT_OUT)
    assert frame.groupby("indicator").size().to_dict() == {
        "gross_debt": 60,
        "net_lending": 61,
        "real_growth": 64,
    }
    assert all(Decimal(repr(value)).as_tuple().exponent >= -2 for value in frame["value"])


BASE = ("net_lending", "gross_debt", "real_growth")
PATH = "net_primary_expenditure_growth"
COUNCIL = "net_primary_expenditure_growth_council"
UNITS = {"net_lending": "pct_gdp", "gross_debt": "pct_gdp"}


def span(first: int, last: int, *indicators: str) -> dict[str, range]:
    return {indicator: range(first, last + 1) for indicator in indicators}


#: Source id -> (commitment type, date of the vintage, target years of each indicator) of each
#: typed document.
DOCUMENTS = {
    "stability-programme-france-2001-01": (
        "stability_programme",
        datetime.date(2001, 1, 1),
        {
            "net_lending": [2001, 2004],
            **span(2001, 2004, "gross_debt", "real_growth"),
        },
    ),
    **{
        f"stability-programme-france-{ym}": (
            "stability_programme",
            datetime.date(int(ym[:4]), int(ym[5:]), 1),
            span(first, last, *BASE),
        )
        for ym, first, last in [
            ("2004-12", 2004, 2008),
            ("2006-12", 2006, 2010),
            ("2007-11", 2007, 2012),
        ]
    },
    **{
        f"stability-programme-france-{year}": (
            "stability_programme",
            datetime.date(year, month, 1),
            span(first, last, *BASE),
        )
        for year, first, last, month in [
            (2015, 2015, 2018, 4),
            (2016, 2016, 2019, 4),
            (2017, 2017, 2020, 4),
            (2018, 2018, 2022, 4),
            (2019, 2019, 2022, 4),
            (2020, 2020, 2020, 4),
            (2021, 2021, 2027, 4),
            (2022, 2022, 2027, 7),
            (2023, 2023, 2027, 4),
            (2024, 2024, 2027, 4),
        ]
    },
    "medium-term-plan-france-2024": (
        "medium_term_plan",
        datetime.date(2024, 10, 1),
        span(2024, 2029, *BASE, PATH),
    ),
    "progress-report-france-2025": (
        "medium_term_plan",
        datetime.date(2025, 4, 1),
        span(2025, 2029, *BASE, PATH, COUNCIL),
    ),
    "progress-report-france-2026": (
        "medium_term_plan",
        datetime.date(2026, 4, 1),
        {
            **span(2026, 2026, "net_lending", "gross_debt", PATH, COUNCIL),
            **span(2026, 2029, "real_growth"),
        },
    ),
}


def committed_files() -> dict[str, list[Path]]:
    return {
        i: [rows_path(DEFAULT_ROWS_DIR, i, TABLE)]
        for i in (SOURCE_ID, *SOURCE_IDS, *LAW_IDS, *FINANCE_LAW_IDS)
    }


@pytest.mark.parametrize("source_id", DOCUMENTS)
def test_typed_document_gives_its_indicators_from_its_year_with_its_page(source_id: str) -> None:
    commitment_type, document_date, years = DOCUMENTS[source_id]
    frame = frame_of(typed_rows(committed_files()))
    rows = frame[frame["source_id"] == source_id]
    assert {i: sorted(g["target_year"]) for i, g in rows.groupby("indicator")} == {
        i: list(r) for i, r in years.items()
    }
    assert set(rows["commitment_type"]) == {commitment_type}
    assert set(rows["document"]) == {load_manifest()[source_id].title}
    assert set(rows["document_date"]) == {document_date}
    assert set(rows["entry_method"]) == {"hand"}
    assert rows["reference"].str.match(r"^p\. \d+, (tableau|table|texte)[ ;]").all()
    assert rows.groupby("indicator")["unit"].first().to_dict() == {
        i: UNITS.get(i, "pct") for i in years
    }


@pytest.mark.parametrize(
    ("source_id", "target_year", "net_lending", "gross_debt", "real_growth"),
    [
        pytest.param("stability-programme-france-2001-01", 2002, None, 56.3, 2.5, id="jan-2001"),
        pytest.param("stability-programme-france-2004-12", 2006, -2.2, 64.6, 2.5, id="dec-2004"),
        pytest.param("stability-programme-france-2006-12", 2008, -1.8, 62.6, 2.25, id="dec-2006"),
        pytest.param("stability-programme-france-2007-11", 2009, -1.7, 63.2, 2.5, id="nov-2007"),
    ],
)
def test_a_typed_old_programme_gives_the_plan_that_its_document_prints(
    source_id: str,
    target_year: int,
    net_lending: float | None,
    gross_debt: float,
    real_growth: float,
) -> None:
    frame = frame_of(typed_rows(committed_files()))
    rows = frame[(frame["source_id"] == source_id) & (frame["target_year"] == target_year)]
    assert rows.set_index("indicator")["value"].to_dict() == {
        k: v
        for k, v in {
            "net_lending": net_lending,
            "gross_debt": gross_debt,
            "real_growth": real_growth,
        }.items()
        if v is not None
    }


#: Source id -> (law date, article of the balance, article of the debt, balance, debt) of each
#: programming law, read in the pinned text; the year before the period has no row.
LAWS = {
    "programming-law-2009-2012": (
        datetime.date(2009, 2, 9),
        "art. 2, 1°",
        "art. 2, 2°",
        {2009: -4.4, 2010: -3.1, 2011: -2.3, 2012: -1.5},
        {2009: 69.9, 2010: 70.5, 2011: 70.0, 2012: 68.6},
    ),
    "programming-law-2011-2014": (
        datetime.date(2010, 12, 28),
        "art. 3, 1°",
        "art. 3, 2°",
        {2011: -6.0, 2012: -4.6, 2013: -3.0, 2014: -2.0},
        {2011: 86.2, 2012: 87.4, 2013: 86.8, 2014: 85.3},
    ),
    "programming-law-2012-2017": (
        datetime.date(2012, 12, 31),
        "art. 2, 1°",
        "art. 4",
        {2012: -4.5, 2013: -3.0, 2014: -2.2, 2015: -1.3, 2016: -0.6, 2017: -0.3},
        {2012: 89.9, 2013: 91.3, 2014: 90.5, 2015: 88.5, 2016: 85.8, 2017: 82.9},
    ),
    "programming-law-2014-2019": (
        datetime.date(2014, 12, 29),
        "art. 3, 1°",
        "art. 3, 1°",
        {2014: -4.4, 2015: -4.1, 2016: -3.6, 2017: -2.7, 2018: -1.7, 2019: -0.7},
        {2014: 95.2, 2015: 97.1, 2016: 97.7, 2017: 97.0, 2018: 95.1, 2019: 92.4},
    ),
    "programming-law-2018-2022": (
        datetime.date(2018, 1, 22),
        "art. 3, 1°",
        "art. 3, 1°",
        {2018: -2.8, 2019: -2.9, 2020: -1.5, 2021: -0.9, 2022: -0.3},
        {2018: 96.9, 2019: 97.1, 2020: 96.1, 2021: 94.2, 2022: 91.4},
    ),
    "programming-law-2023-2027": (
        datetime.date(2023, 12, 18),
        "art. 3",
        "art. 3",
        {2023: -4.9, 2024: -4.4, 2025: -3.7, 2026: -3.2, 2027: -2.7},
        {2023: 109.7, 2024: 109.7, 2025: 109.6, 2026: 109.1, 2027: 108.1},
    ),
}


@pytest.mark.parametrize("source_id", LAWS)
def test_programming_law_gives_its_planned_balance_and_debt_with_their_article(
    source_id: str,
) -> None:
    law_date, net_article, debt_article, net, debt = LAWS[source_id]
    rows = frame_of(law_rows(committed_files()))
    rows = rows[rows["source_id"] == source_id]
    by_indicator = {i: g.set_index("target_year") for i, g in rows.groupby("indicator")}
    assert by_indicator["net_lending"]["value"].to_dict() == net
    assert by_indicator["gross_debt"]["value"].to_dict() == debt
    assert set(by_indicator["net_lending"]["reference"]) == {net_article}
    assert set(by_indicator["gross_debt"]["reference"]) == {debt_article}
    assert set(rows["commitment_type"]) == {"programming_law"}
    assert set(rows["entry_method"]) == {"hand"}
    assert set(rows["unit"]) == {"pct_gdp"}
    assert set(rows["document_date"]) == {law_date}
    assert set(rows["document"]) == {load_manifest()[source_id].title}


#: Year -> (law date, planned effective balance) of each initial finance law, read in the
#: "Solde effectif" line of the column of the law for its own year, on page 3 of the pinned text.
FINANCE_LAWS = {
    2014: (datetime.date(2013, 12, 29), -3.6),
    2015: (datetime.date(2014, 12, 29), -4.1),
    2016: (datetime.date(2015, 12, 29), -3.3),
    2017: (datetime.date(2016, 12, 29), -2.7),
    2018: (datetime.date(2017, 12, 30), -2.8),
    2019: (datetime.date(2018, 12, 28), -3.2),
    2020: (datetime.date(2019, 12, 28), -2.2),
    2021: (datetime.date(2020, 12, 29), -8.5),
    2022: (datetime.date(2021, 12, 30), -5.0),
    2023: (datetime.date(2022, 12, 30), -5.0),
    2024: (datetime.date(2023, 12, 29), -4.4),
    2025: (datetime.date(2025, 2, 14), -5.4),
    2026: (datetime.date(2026, 2, 19), -5.0),
}


def test_finance_law_gives_one_planned_balance_for_its_year_with_its_article_and_page() -> None:
    rows = frame_of(finance_law_rows(committed_files()))
    by_year = rows.set_index("target_year")
    assert by_year["value"].to_dict() == {y: v for y, (_, v) in FINANCE_LAWS.items()}
    assert by_year["document_date"].to_dict() == {y: d for y, (d, _) in FINANCE_LAWS.items()}
    assert by_year["source_id"].to_dict() == {y: f"finance-law-{y}" for y in FINANCE_LAWS}
    assert set(rows["commitment_type"]) == {"finance_law"}
    assert set(rows["indicator"]) == {"net_lending"}
    assert set(rows["unit"]) == {"pct_gdp"}
    assert set(rows["entry_method"]) == {"hand"}
    assert set(rows["reference"]) == {"art. liminaire, p. 3"}
    titles = load_manifest()
    assert by_year["document"].to_dict() == {
        y: titles[f"finance-law-{y}"].title for y in FINANCE_LAWS
    }


def test_assemble_joins_the_typed_rows_of_every_document_to_the_commission_file() -> None:
    whole = assemble(committed_files(), load_manifest())
    assert set(whole["source_id"]) == {SOURCE_ID, *SOURCE_IDS, *LAW_IDS, *FINANCE_LAW_IDS}
    assert (whole["commitment_type"] == "medium_term_plan").sum() == 57
