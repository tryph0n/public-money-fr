"""Tests of the table `highlights` (project 2, dataset `finance`)."""

from decimal import Decimal

from projects.public_finance import highlights as h
from projects.public_finance.highlights_entries import Entry
from projects.public_finance.highlights_rules import PAGES
from tests.highlights_marts_support import tables
from web.catalog import SITE


def test_the_entries_are_in_the_order_of_the_page() -> None:
    def entry(rule: int, gap: str | None, year: int = 2020, **values: object) -> Entry:
        amount = None if gap is None else Decimal(gap)
        return {
            "rule": rule,
            "first_year": year,
            "last_year": year,
            "figures_year": year,
            "gap_eur": amount,
        } | values

    disagree = {"commitment_deviation_points": 0.0}
    rows = h.ordered(
        [
            entry(4, "-9.00"),
            entry(5, "7.00", programme_code="356"),
            entry(
                3, None, 2011, **disagree, stable_balance_gap_points=2.0, growth_error_points=-0.6
            ),
            entry(
                3, None, 2010, **disagree, stable_balance_gap_points=0.6, growth_error_points=-2.5
            ),
            entry(1, "5.00", programme_code="203"),
            entry(1, "-6.00", programme_code="821"),
            entry(1, "-5.00", 2015, programme_code="177"),
            entry(1, "5.00", 2010, programme_code="177"),
        ]
    )

    found = rows[["rule", "rank", "programme_code", "first_year"]].astype(object)
    assert found.where(found.notna(), None).values.tolist() == [
        [1, 1, "821", 2020],
        [1, 2, "177", 2010],
        [1, 3, "177", 2015],
        [1, 4, "203", 2020],
        [3, 1, None, 2010],
        [3, 2, None, 2011],
        [5, 1, "356", 2020],
        [4, 1, None, 2020],
    ]


def test_the_table_names_the_kind_and_the_files_of_each_entry() -> None:
    rows = h.assemble({}, {}, tables()).set_index(["rule", "rank"]).sort_index()

    assert rows.loc[[1, 5], "programme_kind"].dropna().to_dict() == {
        (1, 2): "guarantees",
        (1, 3): "loans_and_advances",
        (5, 2): "loans_and_advances",
        (5, 3): "loans_and_advances",
    }
    monthly = "situations-mensuelles-budgetaires-series-longues"
    assert rows["source_ids"].to_dict() == {
        (1, 1): "execution-2023; voted-2023-credits",
        (1, 2): "rap-synthese-2022; voted-2022",
        (1, 3): "execution-2012-cp; voted-2012-ccf",
        (2, 1): f"ameco-gdp; {monthly}",
        (2, 2): monthly,
        (3, 1): "ameco-gdp; ameco-net-lending; insee-debt-sector; resf-plf-2022; "
        "stability-programme-france-2021",
        (4, 1): monthly,
        (5, 1): "execution-2020",
        (5, 2): "execution-2010-ccf-cp; voted-2011-ccf",
        (5, 3): "execution-2020",
    }


def test_the_table_gives_the_year_of_the_figures_of_each_entry() -> None:
    rows = h.assemble({}, {}, tables()).set_index(["rule", "rank"]).sort_index()

    assert rows["figures_year"].to_dict() == {
        (1, 1): 2023,
        (1, 2): 2022,
        (1, 3): 2012,
        (2, 1): 2022,
        (2, 2): 2022,
        (3, 1): 2022,
        (4, 1): 2020,
        (5, 1): 2020,
        (5, 2): 2010,
        (5, 3): 2020,
    }
    assert rows.loc[(5, 1), ["first_year", "last_year"]].to_list() == [2020, 2021]


def test_each_rule_names_a_page_of_the_site() -> None:
    assert {f"{page}.html" for page in PAGES.values()} <= {page.path for page in SITE.pages}
