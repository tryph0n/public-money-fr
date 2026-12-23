import re
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from core.parse.numbers import AmountError
from core.sources.manifest import load_manifest
from core.tables.build import BuildError
from core.tables.schemas import KEYS, SCHEMAS
from core.tables.state_balance_sheet import (
    BALANCE_SHEET,
    FILE,
    INCOME_STATEMENT,
    SOURCE_ID,
    assemble,
    check_net_position,
    check_total_jumps,
    parse_statement,
    to_euros_amount,
    totals_by_year,
)
from tests.raw import RAW, require_pinned

NAN = np.nan


def balance_sheet_frame(rows: list[list]) -> pd.DataFrame:
    """Cells of a Bilan sheet: a blank row, the title, the header row, then the given rows."""
    header = [NAN, "En millions d'euros", "31/12/2024 publié net", "31/12/2023 publié net "]
    return pd.DataFrame([[NAN] * 4, [NAN, "Bilan", NAN, NAN], header, *rows], dtype=object)


BALANCE_ROWS = [
    [NAN, "ACTIF IMMOBILISÉ", NAN, NAN],
    [NAN, "Stocks", 5_000_000_000.5, 4_000],
    [NAN, "TOTAL ACTIF (I)", 10_000_000_000.0, 9_000],
    [NAN, "TRÉSORERIE", NAN, NAN],
    [NAN, "Autres", 1_000_000_000.0, NAN],
    [NAN, "TOTAL PASSIF (hors situation nette) (II)", 12_000_000_000.0, 10_000],
    [NAN, "Report", -2_000_000_000.0, -1_000],
    [NAN, "SITUATION NETTE (III = I - II)", -2_000_000_000.0, -1_000],
]


def test_balance_sheet_lines_get_a_section_and_a_value_in_euros_for_each_year() -> None:
    frame = balance_sheet_frame(BALANCE_ROWS)
    rows = parse_statement(frame, BALANCE_SHEET)
    got = {(row.year, row.line_label): (row.section, row.amount_eur) for row in rows.itertuples()}
    assert got == {
        (2024, "Stocks"): ("assets", Decimal("5000000000.50")),
        (2023, "Stocks"): ("assets", Decimal("4000000000.00")),
        (2024, "TOTAL ACTIF (I)"): ("assets", Decimal("10000000000.00")),
        (2023, "TOTAL ACTIF (I)"): ("assets", Decimal("9000000000.00")),
        (2024, "Autres"): ("liabilities", Decimal("1000000000.00")),
        (2024, "TOTAL PASSIF (hors situation nette) (II)"): (
            "liabilities",
            Decimal("12000000000.00"),
        ),
        (2023, "TOTAL PASSIF (hors situation nette) (II)"): (
            "liabilities",
            Decimal("10000000000.00"),
        ),
        (2024, "Report"): ("net_position", Decimal("-2000000000.00")),
        (2023, "Report"): ("net_position", Decimal("-1000000000.00")),
        (2024, "SITUATION NETTE (III = I - II)"): ("net_position", Decimal("-2000000000.00")),
        (2023, "SITUATION NETTE (III = I - II)"): ("net_position", Decimal("-1000000000.00")),
    }


def test_a_balance_sheet_without_a_total_liabilities_line_is_refused() -> None:
    frame = balance_sheet_frame(BALANCE_ROWS[:5])
    with pytest.raises(BuildError, match="TOTAL PASSIF"):
        parse_statement(frame, BALANCE_SHEET)


def test_a_year_column_with_no_unit_is_refused_and_named() -> None:
    frame = balance_sheet_frame(BALANCE_ROWS)
    frame.iloc[2, 2] = "31/12/2030 publié net"
    with pytest.raises(BuildError, match="2030"):
        parse_statement(frame, BALANCE_SHEET)


def income_frame(rows: list[list]) -> pd.DataFrame:
    header = [NAN, "En millions d'euros", NAN, "2024 publié", "2023 publié  "]
    return pd.DataFrame([[NAN] * 5, [NAN, "Compte", NAN, NAN, NAN], header, *rows], dtype=object)


def test_income_statement_carries_the_group_down_and_gives_none_to_a_row_with_only_a_group() -> (
    None
):
    frame = income_frame(
        [
            [NAN, "CHARGES", "Dotations  ", 3.0, 2.0],
            [NAN, NAN, "Reprises", 1.0, NAN],
            [NAN, "TOTAL DES CHARGES (V)", NAN, 4.0, 2.0],
            [NAN, NAN, "Divers", 7.0, NAN],
            [NAN, "PRODUITS", "Reprises", 5.0, 6.0],
        ]
    )
    rows = parse_statement(frame, INCOME_STATEMENT)
    got = {
        (r.year, None if pd.isna(r.section) else r.section, r.line_label): r.amount_eur
        for r in rows.itertuples()
    }
    assert got == {
        (2024, "CHARGES", "Dotations"): Decimal("3.00"),
        (2023, "CHARGES", "Dotations"): Decimal("2.00"),
        (2024, "CHARGES", "Reprises"): Decimal("1.00"),
        (2024, None, "Divers"): Decimal("7.00"),
        (2024, None, "TOTAL DES CHARGES (V)"): Decimal("4.00"),
        (2023, None, "TOTAL DES CHARGES (V)"): Decimal("2.00"),
        (2024, "PRODUITS", "Reprises"): Decimal("5.00"),
        (2023, "PRODUITS", "Reprises"): Decimal("6.00"),
    }


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (42736601628.03, "euros", "42736601628.03"),
        (39398, "millions", "39398000000.00"),
        (28532.937445640004, "millions", "28532937445.64"),
    ],
    ids=["euros", "millions-integer", "millions-with-float-noise"],
)
def test_amounts_convert_to_euros_by_unit(value: float, unit: str, expected: str) -> None:
    assert to_euros_amount(value, unit, "cell") == Decimal(expected)


def test_a_text_cell_in_a_year_column_is_refused_with_its_place() -> None:
    with pytest.raises(AmountError, match="cell: 'n/a' is not a number"):
        to_euros_amount("n/a", "euros", "cell")


def rows_of(*lines: tuple) -> pd.DataFrame:
    return pd.DataFrame(lines, columns=["year", "statement", "section", "line_label", "amount_eur"])


def total(year: int, label: str, amount: str, section: str | None = "assets") -> tuple:
    return (year, BALANCE_SHEET, section, label, Decimal(amount))


@pytest.mark.parametrize(
    ("label", "section", "before", "after", "years"),
    [
        ("Total actif immobilisé", "assets", "1000.00", "100000.01", "2022 and 2023"),
        ("Total actif immobilisé", "assets", "1000000000.00", "1000.00", "2022 and 2023"),
        (
            "SITUATION NETTE (III = I - II)",
            "net_position",
            "-1000000000.00",
            "-1000.00",
            "2022 and 2023",
        ),
    ],
    ids=["up", "down", "net-position-line-is-a-total"],
)
def test_a_total_line_that_moves_by_more_than_100_either_way_stops_the_build_and_names_it(
    label: str, section: str, before: str, after: str, years: str
) -> None:
    rows = rows_of(total(2022, label, before, section), total(2023, label, after, section))
    with pytest.raises(BuildError, match=rf"'{re.escape(label)}'.*{years}"):
        check_total_jumps(rows)


@pytest.mark.parametrize(
    ("before", "after"),
    [("1000.00", "100000.00"), ("100000.00", "1000.00")],
    ids=["exactly-x100", "exactly-x0.01"],
)
def test_a_total_line_that_moves_by_exactly_100_is_not_refused(before: str, after: str) -> None:
    check_total_jumps(
        rows_of(
            total(2022, "Total actif immobilisé", before),
            total(2023, "Total actif immobilisé", after),
        )
    )


def test_a_detail_line_that_moves_by_more_than_100_is_not_compared() -> None:
    check_total_jumps(
        rows_of(
            total(2022, "Fonds bancaires", "-6900000.00"),
            total(2023, "Fonds bancaires", "11500000000.00"),
        )
    )


def test_the_same_total_label_in_two_sections_is_compared_within_its_section() -> None:
    rows = rows_of(
        total(2022, "Total trésorerie", "1000000000.00", "assets"),
        total(2023, "Total trésorerie", "1000000000.00", "assets"),
        total(2022, "Total trésorerie", "1000.00", "liabilities"),
        total(2023, "Total trésorerie", "1000.00", "liabilities"),
    )
    check_total_jumps(rows)


def balance(year: int, assets: str, liabilities: str, net: str) -> list[tuple]:
    return [
        total(year, "TOTAL ACTIF (I)", assets),
        total(year, "TOTAL PASSIF (hors situation nette) (II)", liabilities, "liabilities"),
        total(year, "SITUATION NETTE (III = I - II)", net, "net_position"),
    ]


def test_net_position_off_by_more_than_a_million_euros_stops_the_build_and_names_the_year() -> None:
    good = balance(2022, "100000000.00", "300000000.00", "-200000000.00")
    bad = balance(2023, "100000000.00", "300000000.00", "-198999999.00")
    check_net_position(rows_of(*good))
    with pytest.raises(BuildError, match="balance sheet 2023"):
        check_net_position(rows_of(*good, *bad))


def test_a_year_with_no_net_position_line_is_refused_and_named() -> None:
    rows = rows_of(*balance(2022, "100000000.00", "300000000.00", "-200000000.00")[:2])
    with pytest.raises(BuildError, match="balance sheet 2022: 0 line"):
        check_net_position(rows)


def test_net_position_off_by_exactly_a_million_euros_passes() -> None:
    check_net_position(rows_of(*balance(2022, "100000000.00", "300000000.00", "-199000000.00")))


def test_totals_by_year_gives_the_three_totals() -> None:
    table = totals_by_year(rows_of(*balance(2022, "1.00", "3.00", "-2.00")))
    assert table.loc[2022].to_dict() == {
        "total_assets": Decimal("1.00"),
        "total_liabilities": Decimal("3.00"),
        "net_position": Decimal("-2.00"),
    }


def test_the_pinned_workbook_builds_a_table_that_keeps_its_key() -> None:
    require_pinned(SOURCE_ID)
    path = RAW / SOURCE_ID / FILE
    table = assemble({SOURCE_ID: [path]}, load_manifest())
    key = list(KEYS["state_balance_sheet"])
    assert not table.duplicated(key).any()
    assert sorted(table["year"].unique()) == list(range(2006, 2025))
    SCHEMAS["state_balance_sheet"].validate(table)
    totals = totals_by_year(table)
    assert totals.loc[2024, "net_position"] == Decimal("-1987192129076.46")
    assert totals.loc[2023, "total_assets"] == Decimal("1294468000000.00")
    assert totals.loc[2006, "total_liabilities"] == Decimal("1131158999404.12")
