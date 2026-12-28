"""Tests of the table `commitment_deviations` (project 2, dataset `finance`): rule A."""

import dataclasses
import datetime
import logging

import pandas as pd
import pytest

from core.sources.manifest import Source, load_manifest
from core.tables import fiscal_commitments
from core.tables.manual import DEFAULT_ROWS_DIR, rows_path
from core.tables.writer import validate_table
from projects.public_finance.commitment_deviations import (
    BALANCE,
    BALANCE_PLANS,
    COMMITMENTS,
    KEY,
    MACRO,
    SCHEMA,
    TABLE,
    assemble,
    planned_values,
    release_date_of,
)

RELEASE = datetime.date(2025, 5, 19)


def commitment(
    document_date: str,
    target_year: int,
    value: float,
    *,
    indicator: str = "net_lending",
    commitment_type: str = "stability_programme",
    unit: str = "pct_gdp",
    source_id: str = "plan",
) -> dict[str, object]:
    return {
        "commitment_type": commitment_type,
        "document": f"{commitment_type} of {document_date}",
        "document_date": datetime.date.fromisoformat(document_date),
        "reference": None,
        "target_year": target_year,
        "indicator": indicator,
        "value": value,
        "unit": unit,
        "source_id": source_id,
    }


def macro(
    year: int,
    value: float,
    indicator: str = "net_lending",
    source_id: str = "ameco-net-lending",
    *,
    is_forecast: bool = False,
) -> dict[str, object]:
    return {
        "year": year,
        "month": None,
        "indicator": indicator,
        "sector": "S13",
        "value": value,
        "unit": "pct_gdp",
        "is_forecast": is_forecast,
        "source_id": source_id,
    }


def released(source: Source, day: datetime.date) -> Source:
    """Return the manifest entry with another date of last update."""
    assert source.last_update is not None
    return dataclasses.replace(
        source, last_update=dataclasses.replace(source.last_update, date=day)
    )


def build(commitments: list[dict[str, object]], outturns: list[dict[str, object]]) -> pd.DataFrame:
    """Return the table by its key, checked against its schema as the build does."""
    tables = {COMMITMENTS: pd.DataFrame(commitments), MACRO: pd.DataFrame(outturns)}
    sources = {
        source_id: released(load_manifest()[source_id], RELEASE)
        for source_id in ("ameco-net-lending", "ameco-gross-debt")
    }
    frame = assemble({}, sources, tables)
    return validate_table(frame, TABLE, schema=SCHEMA, key=KEY).set_index(list(KEY))


class TestPlannedValues:
    @pytest.mark.parametrize(
        ("second", "planned"),
        [
            pytest.param(commitment("2024-04-01", 2025, -4.1), -4.1, id="latest-of-two"),
            pytest.param(commitment("2024-09-30", 2025, -4.6), -4.6, id="day-before-the-cut"),
            pytest.param(commitment("2024-10-01", 2025, -5.0), -3.7, id="day-of-the-cut"),
            pytest.param(
                commitment("2024-04-01", 2025, -5.4, commitment_type="finance_law"),
                -3.7,
                id="type-that-is-not-a-plan",
            ),
            pytest.param(
                commitment("2024-04-01", 2025, 1.4, indicator="real_growth", unit="pct"),
                -3.7,
                id="later-document-with-another-indicator-only",
            ),
        ],
    )
    def test_the_plan_is_the_latest_counted_document_before_1_october_of_the_year_before(
        self, second: dict[str, object], planned: float
    ) -> None:
        rows = pd.DataFrame([second, commitment("2023-04-01", 2025, -3.7)])

        plans = planned_values(rows)

        assert plans.values["value"].tolist() == [planned]
        assert plans.unplanned == []

    def test_a_year_with_no_document_before_the_cut_has_no_plan_and_is_listed(self) -> None:
        rows = pd.DataFrame(
            [commitment("1998-12-01", 1999, -2.3), commitment("1998-12-01", 2002, -1.2)]
        )

        plans = planned_values(rows)

        assert list(plans.values["target_year"]) == [2002]
        assert plans.unplanned == [("net_lending", 1999)]

    def test_two_values_of_the_latest_date_stop_the_build(self) -> None:
        rows = pd.DataFrame(
            [commitment("2024-04-01", 2025, -4.1), commitment("2024-04-01", 2025, -4.0)]
        )

        with pytest.raises(ValueError, match=r"several values .*'net_lending', 2025"):
            planned_values(rows)

    def test_the_declared_plans_of_the_balance_are_those_of_the_committed_rows(self) -> None:
        # `highlights` credits its plans from this list, and the build does not see a missing one
        # when its year gives no entry.
        files = {
            source_id: [rows_path(DEFAULT_ROWS_DIR, source_id, fiscal_commitments.TABLE)]
            for source_id in fiscal_commitments.SOURCE_IDS
        }

        plans = planned_values(fiscal_commitments.assemble(files, load_manifest())).values

        assert set(plans.loc[plans["indicator"] == BALANCE, "source_id"]) == set(BALANCE_PLANS)


def test_both_tests_compare_their_value_with_the_same_plan() -> None:
    # Method pages of tests 2 and 3, "Rule A", examples of 2025.
    table = build(
        [
            commitment("2024-04-01", 2025, -4.1),
            commitment("2024-04-01", 2025, 113.1, indicator="gross_debt"),
            commitment(
                "2025-02-14", 2025, -5.4, commitment_type="finance_law", source_id="finance-law"
            ),
        ],
        [
            macro(2025, -5.06818),
            macro(2025, 115.68192, "gross_debt", "ameco-gross-debt"),
            macro(2025, 115.7, "gross_debt", "insee-debt-sector"),
        ],
    )

    rows = table.reset_index().set_index(["test", "indicator"]).to_dict("index")
    voted = rows[2, "net_lending"]
    outturn = rows[3, "net_lending"]
    debt = rows[3, "gross_debt"]
    assert voted["planned_value"] == outturn["planned_value"] == -4.1
    assert (voted["compared_value"], voted["deviation"]) == (-5.4, -1.3)
    assert voted["compared_source_id"] == "finance-law"
    assert (outturn["compared_value"], outturn["deviation"]) == (-5.06818, -0.96818)
    assert (debt["compared_value"], debt["deviation"]) == (115.68192, 2.58192)
    assert outturn["outturn_release_date"] == RELEASE
    assert pd.isna(voted["outturn_release_date"])


def test_a_result_with_no_input_keeps_its_plan_and_says_why() -> None:
    council = "net_primary_expenditure_growth_council"
    table = build(
        [
            commitment("2012-04-01", 2013, -3.0),
            commitment("2012-04-01", 2013, 89.2, indicator="gross_debt"),
            commitment("2025-04-01", 2026, -4.6, commitment_type="medium_term_plan"),
            commitment(
                "2025-04-01",
                2026,
                1.2,
                indicator=council,
                unit="pct",
                commitment_type="medium_term_plan",
            ),
            commitment("2026-02-19", 2026, -5.0, commitment_type="finance_law"),
        ],
        [macro(2013, -4.93842), macro(2026, -4.9, is_forecast=True)],
    )

    reasons = table["no_deviation_reason"].dropna().to_dict()
    assert reasons == {
        (2, 2013, "gross_debt"): "debt_is_a_stock",
        (2, 2013, "net_lending"): "no_voted_value",
        (2, 2026, council): "not_in_tables",
        (3, 2013, "gross_debt"): "no_outturn",
        (3, 2026, "net_lending"): "no_outturn",
        (3, 2026, council): "not_in_tables",
    }
    without = table[table["no_deviation_reason"].notna()]
    assert without["planned_value"].notna().all()
    assert without[["compared_value", "deviation"]].isna().all(axis=None)


def test_the_table_stops_at_the_last_year_with_a_vote_or_an_outturn(
    caplog: pytest.LogCaptureFixture,
) -> None:
    plans = [commitment("2024-04-01", year, -4.0) for year in (2024, 2025, 2026)]

    with caplog.at_level(logging.WARNING):
        table = build(
            [*plans, commitment("2025-02-14", 2025, -5.4, commitment_type="finance_law")],
            [macro(2024, -5.8)],
        )

    assert sorted(set(table.index.get_level_values("target_year"))) == [2025]
    assert "no document before the cut, no row: [('net_lending', 2024)]" in caplog.text


def test_an_ameco_entry_with_no_date_stops_the_build() -> None:
    source = dataclasses.replace(load_manifest()["ameco-net-lending"], last_update=None)

    with pytest.raises(ValueError, match="ameco-net-lending: no last_update"):
        release_date_of(source)
